from unittest import TestCase
from unittest.mock import patch, Mock
import collect as c

class BambooHR(TestCase):
    def setUp(self):
        self.card={'id':'123','jobOpeningName':'Technical Support Representative (French)',
                   'location':{'city':'Vancouver','state':'British Columbia'}}
        self.opening=dict(self.card,jobOpeningShareUrl='https://example.bamboohr.com/careers/123',
                          jobOpeningStatus='Open',datePosted='2026-12-16',
                          description='Diagnose API failures and troubleshoot software. French required.')
    def response(self,card):
        return Mock(json=lambda:card)
    def collect(self,cards,opening):
        payload={'meta':{'totalCount':len(cards)},'result':cards}
        with patch.object(c,'get',side_effect=[self.response(payload),self.response({'result':{'jobOpening':opening}})]) as get:
            result=c.ats('bamboohr','example','Employer')
            return result,get.call_count
    def test_selective(self):
        other=dict(self.card,atsLocation={'city':'Vancouver','state':'Washington','country':'United States'})
        unrelated=dict(self.card,jobOpeningName='Account Executive')
        (rows,total),calls=self.collect([other,unrelated,self.card],self.opening)
        self.assertEqual((len(rows),total,calls),(1,3,2))
        self.assertEqual(rows[0]['posted'],'2026-12-16')
        self.assertEqual(rows[0]['language'],'Required')
        self.assertEqual(rows[0]['id'],'bamboohr-example-123')
        self.assertEqual(rows[0]['url'],self.opening['jobOpeningShareUrl'])
    def test_closure_and_restriction(self):
        for update in [dict(jobOpeningStatus='Closed'),dict(description='Troubleshoot APIs. We do not sponsor work permits.')]:
            self.assertFalse(self.collect([self.card],dict(self.opening,**update))[0][0])
    def test_invalid_result(self):
        with self.assertRaises(ValueError):
            self.collect([self.card],dict(self.opening,jobOpeningShareUrl='https://example.org'))
        with patch.object(c,'get',return_value=self.response({'meta':{'totalCount':2},'result':[]})):
            with self.assertRaises(ValueError):c.ats('bamboohr','example','Employer')
