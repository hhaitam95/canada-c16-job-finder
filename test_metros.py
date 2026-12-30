import unittest
from matching import eligible, gta, regions, target_city

class MetroTests(unittest.TestCase):
    def test_locations(self):
        for location, expected in [('VANCOUVER, BC','Vancouver'),('North Vancouver, B.C.','North Vancouver'),
                                   ('Maple Ridge','Maple Ridge'),('Richmond Hill, ON','Richmond Hill'),
                                   ('Richmond, British Columbia','Richmond'),('Port Coquitlam','Port Coquitlam'),
                                   ('Surrey, BC','Surrey'),('Hybrid - toronto','Toronto')]:
            self.assertEqual(target_city(location), expected, location)
        self.assertFalse(gta('Maple Ridge, BC'))
        self.assertEqual(regions('Vancouver, BC, Toronto, ON / Surrey, BC'), ['Vancouver','Toronto'])
        self.assertEqual(regions('Richmond Hill and Vancouver'), ['Toronto','Vancouver'])
        self.assertEqual(regions('Maple Ridge'), ['Vancouver'])

    def test_exclusions(self):
        for location in ('Vancouver Island, BC','Vancouver, WA','Vancouver, Washington',
                         'Richmond, VA','Surrey, England','Victoria, BC','Seattle','Abbotsford',
                         'outside Metro Vancouver','Remote Canada','BC','Burlington, VT','Toronto, Ohio'):
            self.assertFalse(target_city(location), location)

    def test_eligibility(self):
        job = dict(id='a',url='https://example.org',company='Employer',signals=['API'])
        for location in ('Burnaby, BC','Mississauga, ON'):
            self.assertTrue(eligible(dict(job,city=location,title='Product Support Engineer')))
            self.assertFalse(eligible(dict(job,city=location,title='Marketing Manager')))
            self.assertFalse(eligible(dict(job,city=location,title='Product Support Engineer',permit='Restricted')))
