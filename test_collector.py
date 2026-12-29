import datetime as dt
import json
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch
import collect as c
from signals import signals


class CollectorTests(unittest.TestCase):
    def test_evidence(self):
        for text, expected in [
            ('Are you authorized to work in Canada?', 'Screening'),
            ('Must be authorized to work in Canada.', 'Restricted'),
            ('GM DOES NOT PROVIDE IMMIGRATION-RELATED SPONSORSHIP', 'Restricted'),
            ('Work eligibility: legally entitled to work in Canada', 'Restricted'),
            ('With or without a valid Canadian work permit', 'International'),
            ('French required. Francophone Mobility information', 'Unknown'),
        ]:
            self.assertEqual(signals('', text).get('permit', 'Unknown'), expected)
        self.assertEqual(signals('', 'French is an asset')['language'], 'Asset')
        self.assertEqual(signals('', 'French preferred')['language'], 'Preferred')
        self.assertEqual(signals('', 'French required')['language'], 'Required')

    def test_job_bank_bridge_roles(self):
        for title in ['Customer Service Representative','Administrative Assistant','Operations Coordinator']:
            self.assertIsNotNone(c.row('Test',title,'Toronto','https://example.org',source='Job Bank feed'))
            self.assertIsNone(c.row('Test',title,'Toronto','https://example.org',source='Other'))
        self.assertIsNone(c.row('Test','Medical Administrative Assistant','Toronto','https://example.org',source='Job Bank feed'))

    def test_locations(self):
        for place in ['Toronto, Ohio', 'Burlington, VT', 'Remote Canada - Quebec only']:
            self.assertIsNone(c.row('Test', 'Product Support', place, 'https://example.org'))
        self.assertIsNotNone(c.row('Test', 'Product Support', 'Toronto, ON', 'https://example.org'))

    def test_deduplication_expiry_and_failure(self):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp), patch.object(c, 'detail', return_value={'state':'Verify'}):
            Path('jobbank.json').write_text('[]')
            j=c.row('Test','Product Support','Toronto','https://example.org')
            src=dict(rows=[j,j,dict(j,id='expired',url='https://example.org/2',until='2000-01-01')],channel='ats',total=3)
            def run():
                c.publish({'board':src,'failed':dict(channel='ats',error='TimeoutError')})
                return json.loads(Path('feed.json').read_text())
            self.assertEqual(len(run()['board']['rows']),1)
            for days in [2,4]:
                old=dict(rows=[dict(j,id='old',url='https://example.org/3')],date=str(c.today-dt.timedelta(days=days)))
                Path('feed.json').write_text(json.dumps({'failed':old}))
                self.assertEqual([x['state'] for x in run()['failed']['rows']],['Verify'] if days==2 else [])

    @patch.object(c.time, 'sleep')
    @patch.object(c.requests, 'get')
    def test_bank_feed_id_and_public_number(self,get,sleep):
        get.return_value.status_code=200
        get.return_value.content=b'<main>Source Job Bank #1234567 <p>Who can apply for this job?</p> The employer accepts applications from: other candidates, with or without a valid Canadian work permit <p>How to apply</p> By email jobs@example.org <p>Advertised until 2030-01-02</p></main>'
        job=dict(id='652213024125293585',title='User support technician',url='https://www.jobbank.gc.ca/jobsearch/jobposting/50999612')
        result=c.detail(job)
        self.assertEqual((result['state'],result['bankRef'],result['permit']),('Active','1234567','International'))
        self.assertEqual(result['applyEmail'], 'jobs@example.org')
        self.assertEqual(c.detail(dict(job,id='1234568'))['state'],'Verify')
        get.return_value.content=b'<main>Job Bank #1234567 <p>Advertised until 2030-01-02</p> Footer with or without a valid Canadian work permit</main>'
        self.assertNotEqual(c.detail(job).get('permit'), 'International')
        get.return_value.content=b'<main>Advertised until 2030-01-02</main>'
        self.assertEqual(c.detail(job)['state'],'Verify')

    def test_social_links_never_fetched(self):
        with patch.object(c.requests,'get') as get:
            self.assertEqual(c.detail({'url':'https://www.linkedin.com/jobs/view/123'})['state'],'Verify')
            get.assert_not_called()


if __name__ == '__main__':
    unittest.main()
