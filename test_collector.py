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

    def test_social_links_never_fetched(self):
        with patch.object(c.requests,'get') as get:
            self.assertEqual(c.detail({'url':'https://www.linkedin.com/jobs/view/123'})['state'],'Verify')
            get.assert_not_called()


if __name__ == '__main__':
    unittest.main()
