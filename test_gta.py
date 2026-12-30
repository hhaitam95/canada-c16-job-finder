import unittest,datetime as dt,json,tempfile
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch,Mock
import collect as c
from matching import gta,classify
from discovery import agency_signals,gta_evidence,agencies,due

class GtaTests(unittest.TestCase):
    def test_locations(self):
        for v in ['Vancouver','Surrey, BC','Remote Canada','Burlington, VT','Toronto, Ohio','Hamilton','Waterloo','London ON','Milton, MA','Aurora, CO','outside Toronto','Canada','New York']:
            self.assertFalse(gta(v),v)
        for v in ['Toronto, ON','Hybrid - Etobicoke','Ajax','Whitby, Ontario','Halton Hills','Markham, ON','Vaughan','Mississauga','Richmond Hill','Oshawa','Greater Toronto Area']:
            self.assertTrue(gta(v),v)
    def test_profile(self):
        for title in ['Marketing Manager','Product Manager - Veeva','Crypto Client Support Specialist','Office Administrator','Data Engineer','Software Developer','Personal Support Worker']:
            self.assertFalse(classify(dict(title=title,signals=['SaaS','API']),True),title)
        self.assertEqual(classify(dict(title='Systems Testing Technician'),True),'IT bridge')
        self.assertFalse(classify(dict(title='Customer Success Specialist',signals=['Ownership'])))
        self.assertEqual(classify(dict(title='Integration Specialist',signals=['Integration','API'])),'Transferable')
        for body in ['Must be authorized to work in Canada','Must have a valid work permit','Requires 8 years experience','CCNA required']:
            self.assertIsNone(c.row('A','Application Support','Toronto','https://example.org','SQL '+body),body)
    def test_indexed(self):
        with tempfile.TemporaryDirectory() as path,chdir(path):
            j=dict(title='Product Support Engineer',company='Example',url='https://example.org',city='North York',id='one',seen=c.date,signals=['API','Diagnosis'])
            Path('linkedin.json').write_text(json.dumps([j,dict(j,id='two',city='Vancouver',url='https://example.net'),dict(j,id='three',seen='2000-01-01')]))
            self.assertEqual(len(c.compile_feed({},c.now)['GTA intake']['indexed']),2)
            Path('evidence.json').write_text(json.dumps({'one':{'permit':'Restricted'}}))
            self.assertEqual([x['id'] for x in c.compile_feed({},c.now)['GTA intake']['indexed']],['two'])
    def test_agencies(self):
        self.assertFalse(agency_signals('Toronto recruiter. English and French'))
        self.assertFalse(gta_evidence('outside the GTA'))
        self.assertEqual(agency_signals('C16 recruitment Toronto'),'C16 signal')
        self.assertEqual(agency_signals('International recruitment in Toronto'),'International')
        self.assertFalse(due(c.now.isoformat(),c.now,6))
        self.assertTrue(due((c.now-dt.timedelta(hours=7)).isoformat(),c.now,6))
        with tempfile.TemporaryDirectory() as path,chdir(path):
            a=dict(id='one',url='https://example.org',company='Test',notes='',title='Recruiter',permit='International',gtaCity='Toronto',gtaSource='https://example.org',recruitmentSource='https://example.org',agencyChecked=c.date)
            Path('agencies.json').write_text(json.dumps([a,dict(a,id='two',url='https://example.net',gtaCity='Surrey'),dict(a,id='three',url='https://example.ca',notes='Northern Ontario talent pool. Separate from Toronto.')]))
            self.assertEqual(len(agencies(None,c.now,{},False)),1)
            self.assertFalse(agencies(None,c.now+dt.timedelta(days=15),{},False))
    def test_smart_pages(self):
        def get(url):
            if 'offset=0' in url:return Mock(json=lambda:dict(totalFound=2,offset=0,content=[dict(id='1',name='Product Support Engineer',location=dict(city='Toronto',country='ca'))]))
            if 'offset=1' in url:return Mock(json=lambda:dict(totalFound=2,offset=1,content=[dict(id='2',name='Product Support Engineer',location=dict(city='Vancouver',country='ca'))]))
            return Mock(json=lambda:dict(jobAd={'sections':{'details':{'text':'Troubleshoot SQL and API integrations'}}}))
        with patch.object(c,'get',get):
            rows,total=c.smart('Example','Example')
            self.assertEqual((len(rows),total),(2,2))
    def test_outage_and_expiry(self):
        with tempfile.TemporaryDirectory() as path,chdir(path):
            Path('feed.json').write_text('{}')
            with self.assertRaises(RuntimeError):c.publish({'x':dict(error='Timeout',channel='ats')})
            self.assertEqual(Path('feed.json').read_text(),'{}')
            j=dict(id='1234567',title='User Support Technician',company='A',city='Toronto',url='https://www.jobbank.gc.ca/jobsearch/jobposting/123',bankEligibility='International',bankEligibilityChecked=c.date,permit='International',until=c.date)
            Path('jobbank.json').write_text(json.dumps([j]))
            Path('feed.json').write_text(json.dumps({'Job Bank checks':{'checks':{j['url']:{'state':'Closed'}}}}))
            out={}
            with patch.object(c,'detail',return_value={'state':'Verify'}):c.verify(out)
            self.assertFalse(c.compile_feed(out,c.now)['GTA intake']['official'])
