import unittest
from unittest.mock import patch, Mock
import collect as c

class BothMarkets(unittest.TestCase):
    def test_equal_queries(self):
        bank, other, dirs, _ = c.jobs({'https://builtinvancouver.org/company/a':'A','/company/a':'A'})
        self.assertEqual(other[1],1)
        queries=[q for q in other[0].values() if q[0]==c.eluta]
        self.assertEqual([x[1] for x in queries[::2]],[x[1] for x in queries[1::2]])
        for _,q in bank[0].values():
            if not q.startswith('BC:'):
                self.assertEqual(c.bank_params('BC:'+q), c.bank_params(q).replace('fprov=ON','fprov=BC'))
                self.assertIn('Job Bank BC '+q,bank[0])
        for fn,q,*market in other[0].values():
            if fn==c.eluta and not market:
                self.assertEqual(other[0]['Eluta Vancouver '+q],(fn,q,'Vancouver-BC'))
        self.assertEqual(len(dirs[0]),2)

    def test_secondary(self):
        j=dict(id='a',location='Toronto, ON',secondaryLocations=[dict(location='Burnaby, BC')],title='Product Support Engineer',jobUrl='https://example.org',descriptionPlain='Troubleshoot SaaS incidents')
        with patch.object(c,'get',return_value=Mock(json=lambda:dict(jobs=[j]))):
            rows,_=c.ats('ashby','a','A')
        self.assertEqual([x['regions'] for x in rows],[['Toronto','Vancouver']])

    def test_west_deadline(self):
        with patch.object(c,'now',c.dt.datetime(2027,1,6,1,tzinfo=c.ZoneInfo('America/Toronto'))):
            self.assertEqual(c.local_date(dict(city='Surrey, BC')),'2027-01-05')
