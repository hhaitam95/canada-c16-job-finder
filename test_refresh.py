import unittest,datetime as dt
from unittest.mock import patch,Mock
from bs4 import BeautifulSoup
import collect as c
import enrichment as e

class Refresh(unittest.TestCase):
    def test_atom_empty(self):
        with patch.object(c,'get',return_value=Mock(content=b'<feed xmlns="http://www.w3.org/2005/Atom"><id>https://www.jobbank.gc.ca/feed</id></feed>')):
            self.assertEqual(c.bank_atom('support'),([],0))
        with patch.object(c,'get',return_value=Mock(content=b'<html/>')):
            with self.assertRaises(ValueError):c.bank_atom('support')
    def test_search(self):
        html=b'<article><a class="resultJobItem" href="/jobsearch/jobposting/123;jsessionid=x?source=y"><span class="postedonJB"></span><span class="source">Job number: 1234567</span><span class="location">Toronto (ON)</span><span class="business">Test</span><span class="noctitle">user support technician</span></a></article>'
        with patch.object(c,'get',return_value=Mock(content=html)):
            rows,n=c.bank_search('22221')
            self.assertEqual(rows[0]['url'],'https://www.jobbank.gc.ca/jobsearch/jobposting/123')
            self.assertFalse(c.bank_eligible(rows[0]))
    def test_retry(self):
        with patch.object(c,'bank_search',side_effect=c.requests.Timeout),patch.object(c,'bank_atom',return_value=([],0)),patch.object(c.time,'sleep'):
            self.assertEqual(c.bank('support'),([],0))
    def test_pay(self):
        self.assertEqual(e.bank_fields(BeautifulSoup('','html.parser'),'Salary $ 37.00 HOUR hourly / 30 to 40 hours per week',{})['salary'],'$37.00/hr · 30–40 hours/week')
        self.assertFalse(e.pay({'min':42000},'year','USD'))
        self.assertEqual(e.pay({'min':50000,'max':60000},'year','CAD')['salary'],'$50,000 – $60,000/year')
    def test_profile(self):
        html=b'<link rel="canonical" href="https://builtintoronto.com/company/test"><a href="https://example.org/?ref=src">View Website</a><a href="/companies/type/cloud"><div class="industry">Cloud</div></a>Toronto office'
        profile=e.profile('/company/test',lambda url:Mock(content=html))
        self.assertNotIn('hq',profile)
        self.assertEqual(profile['industry'],'Cloud')
        self.assertEqual(profile['website'],'https://example.org')
    def test_no_social_icon(self):
        self.assertFalse(e.origin('https://ca.linkedin.com/jobs'))
        self.assertFalse(e.origin('https://127.0.0.1'))

    def test_explicit_hq(self):
        html=b'<link rel="canonical" href="https://builtintoronto.com/company/test"><div class="office-name"><span>HQ</span><span>Oakville, Ontario, CAN</span></div>'
        self.assertEqual(e.profile('/company/test',lambda url:Mock(content=html))['hq'],'Oakville, Ontario, CAN')
