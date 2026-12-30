import datetime as dt
import unittest
from unittest.mock import patch,Mock
from discovery import agencies,agency_places

class AgencyMarkets(unittest.TestCase):
    def test_locations(self):
        for text in ['Vancouver, WA','Vancouver Island','outside the GTA','Surrey, England','Richmond, Virginia','not serving Vancouver']:
            self.assertFalse(agency_places(text),text)
        self.assertEqual(agency_places('Richmond Hill and Surrey, BC'),{'Toronto':'Richmond Hill','Vancouver':'Surrey'})
        self.assertEqual(agency_places('Burnaby, Canada'),{'Vancouver':'Burnaby'})

    def test_offices_and_history(self):
        now=dt.datetime(2026,12,30)
        seed=dict(id='old',url='https://a.example/',notes='old',license='ON active')
        inactive=dict(id='other',url='https://b.example/',notes='old')
        def get(url):
            text={'https://a.example/':'Toronto international recruitment <a href="/contact/">Contact</a>',
                  'https://a.example/contact/':'Vancouver Office',
                  'https://c.example/':'Recruiting foreign workers in Surrey, BC'}.get(url,'')
            return Mock(url=url,content=(text+' more information'*10).encode())
        state={'profiles':{'Agency C':{'industry':'Staffing','website':'https://c.example/'}}}
        with patch('discovery.load',return_value=[seed,inactive]):
            rows=agencies(get,now,state)
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]['regions'],['Toronto','Vancouver'])
            self.assertEqual(rows[0]['license'],'ON/BC unverified')
            self.assertEqual(rows[1]['license'],'BC unverified')
            self.assertEqual(rows[1]['gtaCity'],'Surrey')
            self.assertEqual(state['agencyHistory'],[inactive])
            self.assertEqual(agencies(None,now,state,False),rows)
            self.assertFalse(agencies(None,now+dt.timedelta(days=15),state,False))
            self.assertEqual(len(state['agencyHistory']),3)
