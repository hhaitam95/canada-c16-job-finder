"""Regression cases for public posting eligibility, cache rotation and mirrors."""
import datetime as dt
import json
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import Mock, patch

import collect as c
from matching import classify
from signals import signals


class PublicFilters(unittest.TestCase):
    def test_explicit_barriers_and_screening(self):
        for body in [
            'Our company is not currently sponsoring work permit applications and the applicant must be authorized to work in the country where this position is located.',
            'We only accept candidates who live in Canada and are eligible to work there.',
            'Visa sponsorship is not offered.',
            'You must be legally entitled to work in Canada.',
            'Applicants must already have the legal right to work in Canada.',
            'We do not sponsor work permits.',
            'Work legally in Canada without immigration sponsorship.',
        ]:
            with self.subTest(body=body):
                self.assertEqual(signals('', body)['permit'], 'Restricted')
        for question in ['Are you currently authorized to work in the country in which this job is based?',
                         'Please confirm whether you are legally entitled to work in Canada.',
                         'Will you require employment sponsorship?',
                         'Can you work legally in Canada without immigration sponsorship?',
                         'What sponsorship would you require for this role?']:
            self.assertEqual(signals('', question)['permit'], 'Screening')

    def test_explicit_credential_section(self):
        body='Credentials\nCertificates, licences, memberships, and courses\nMicrosoft SQL Certification\nExperience'
        self.assertIn('Credential',signals('',body)['signals'])
        self.assertIn('Credential',signals('','Microsoft SQL Certification required')['signals'])
        self.assertNotIn('Credential',signals('','Experience with Microsoft SQL Server is an asset.')['signals'])

    def test_eligibility_wins_over_french_signal(self):
        body='We offer Francophone Mobility. Applicants must currently reside in Canada.'
        self.assertEqual(signals('', body)['permit'], 'Restricted')
        self.assertEqual(signals('', 'French is not required.')['language'], 'Asset')
        self.assertEqual(signals('', 'It’d be even cooler if you had: Experience with SaaS. Bilingual in English and French.')['language'], 'Asset')
        self.assertEqual(signals('', 'French preferred. Applicants must be fluent in French.')['language'], 'Required')

    def test_experience_range(self):
        for text in ['2–6 years of experience', '3 to 7 years of relevant experience', '1 - 8 years experience']:
            self.assertNotIn('Stretch',signals('',text)['signals'])
            self.assertIsNotNone(c.row('Test','Application Support','Toronto','https://example.org','SQL '+text))
        for text in ['Minimum 6 years’ experience','at least 5 years of experience','7+ years of IT experience']:
            self.assertIn('Stretch',signals('',text)['signals'])

    def test_matched_and_irrelevant_roles(self):
        evidence=['API','Diagnosis','SaaS']
        for title in ['Developer Support Engineer','API Support Specialist','Incident Management Analyst',
                      'Technical Onboarding Specialist','Regulatory Information Management Consultant']:
            self.assertTrue(classify(dict(title=title,signals=evidence)), title)
        for title in ['Equipment Parts Technical Support','Customer Support - Future Opportunities',
                      'Java Production Support Lead','Mainframe Production Support Analyst','Software Developer']:
            self.assertFalse(classify(dict(title=title,signals=evidence)), title)
        self.assertFalse(classify(dict(title='Support Specialist',signals=['Ownership'])))
        self.assertNotIn('Data',signals('Customer Support','Respond to queries on the phone.')['signals'])

    def test_lever_optional_qualifications_and_null_lists(self):
        item=dict(id='one',text='Technical Support Specialist',categories={'location':'Burnaby, BC'},
                  hostedUrl='https://example.org/job',descriptionPlain='Troubleshoot APIs.',
                  lists=[dict(text='It’d be even cooler if you had',content='<li>Fluent French.</li>')])
        board=[item,dict(item,id='two',lists=None)]
        with patch.object(c,'get',return_value=Mock(json=lambda:board)):
            rows,n=c.ats('lever','sample','Company')
        self.assertEqual((len(rows),n),(2,2))
        self.assertEqual(rows[0]['language'],'Asset')


class FeedAudit(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        loc=chdir(tmp.name)
        loc.__enter__()
        self.addCleanup(loc.__exit__,None,None,None)
        self.j=c.row('Company','Technical Support Engineer','Vancouver, BC','https://www.eluta.ca/spl/test','Troubleshoot SQL')

    def feed(self):
        return {'Eluta Vancouver':dict(channel='eluta',date=c.date,total=1,rows=[dict(self.j)])}

    def test_exclusions_survive_snippets(self):
        for observation in [dict(state='Closed'),dict(state='Active',permit='Restricted'),dict(state='Active',signals=['Stretch'])]:
            Path('feed.json').unlink(missing_ok=True)
            with self.subTest(observation=observation),patch.object(c,'detail',return_value=observation) as detail:
                for _ in range(2):
                    data=self.feed()
                    c.verify(data)
                    c.compile_feed(data,c.now)
                    self.assertFalse(data['Eluta Vancouver']['rows'])
                    Path('feed.json').write_text(json.dumps(data))
                self.assertEqual(detail.call_count,1)

    def test_older_negative_is_rechecked(self):
        stamp=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(hours=25)).isoformat()
        old={'Eluta checks':{'checks':{self.j['url']:dict(state='Closed',checkedAt=stamp,detailAttemptedAt=stamp)}}}
        Path('feed.json').write_text(json.dumps(old))
        with patch.object(c,'detail',return_value=dict(state='Active',signals=['API'])) as detail:
            data=self.feed()
            c.verify(data)
            detail.assert_called_once()
            self.assertEqual(data['Eluta Vancouver']['rows'][0]['state'],'Active')

    def test_job_bank_negative_during_partial_response(self):
        j=dict(self.j,id='1234567',url='https://www.jobbank.gc.ca/jobsearch/jobposting/12345',
               permit='International',bankEligibility='International',bankEligibilityChecked=c.date,
               until=str(c.today+dt.timedelta(days=2)))
        prior={'Job Bank checks':{'checks':{j['url']:dict(j,state='Active')}}}
        Path('feed.json').write_text(json.dumps(prior))
        Path('jobbank.json').write_text(json.dumps([j]))
        with patch.object(c,'detail',return_value=dict(state='Verify',permit='Restricted',bankEligibility='Restricted')):
            data={}
            c.verify(data)
            self.assertFalse(c.compile_feed(data,c.now)['GTA intake']['official'])
            self.assertEqual(data['Job Bank checks']['unconfirmed'],1)
            self.assertEqual(data['Job Bank checks']['checks'][j['url']]['permit'],'Restricted')

    def test_real_detail_date_and_retained_deadline(self):
        j=dict(self.j,url='https://builtintoronto.com/job/1',until=c.date)
        data={'Built In':dict(channel='builtin',rows=[j])}
        with patch.object(c,'detail',return_value=dict(state='Active',signals=['API'])):
            c.verify(data)
        self.assertEqual(j['until'],c.date)
        self.assertTrue(j['checkedAt'])

    def test_dedup_without_collapsing_distinct_requisitions(self):
        base='https://careers.example.org/jobs?gh_jid='
        board=[dict(self.j,id='A',company='Global Relay',url=base+'1&gh_src=app'),
               dict(self.j,id='B',company='Global Relay',url=base+'2')]
        mirror=dict(self.j,company='Global Relay Communications Inc.')
        other=dict(self.j,id='C',company='Different',url=base+'1&utm_source=search')
        c.publish({'Direct':dict(channel='ats',date=c.date,total=2,rows=board),
                   'Eluta':dict(channel='eluta',date=c.date,total=2,rows=[mirror,other])})
        data=json.loads(Path('feed.json').read_text())
        self.assertEqual([j['id'] for j in data['Direct']['rows']],['A','B'])
        self.assertFalse(data['Eluta']['rows'])

    def test_dated_evidence_expires(self):
        j=dict(self.j,seen=c.date)
        old=str(c.today-dt.timedelta(days=15))
        Path('linkedin.json').write_text(json.dumps([j]))
        for when,expected in [(c.date,0),(old,1)]:
            Path('evidence.json').write_text(json.dumps({j['id']:dict(date=when,permit='Restricted')}))
            self.assertEqual(len(c.compile_feed({},c.now)['GTA intake']['indexed']),expected)

    def test_indexed_mirror_keeps_other_city(self):
        j=dict(self.j,seen=c.date,city='Toronto')
        other=dict(j,city='Vancouver',id='west',url='https://example.com/west')
        Path('linkedin.json').write_text(json.dumps([j,other]))
        group=dict(channel='ats',rows=[dict(j,id='direct',url='https://example.com/job')])
        feed=c.compile_feed({'Direct':group},c.now)
        self.assertEqual([x['id'] for x in feed['GTA intake']['indexed']],['west'])

    def test_retry_503_but_respect_access_and_rate_limits(self):
        for status in [503,403,429]:
            response=c.requests.Response()
            response.status_code=status
            err=c.requests.HTTPError(response=response)
            with patch.object(c,'bank_search',side_effect=[err,([],0)]) as primary,patch.object(c,'bank_atom',side_effect=err),patch.object(c.time,'sleep'):
                result=c.batch({'job':(c.bank,'support')},1)['job']
                self.assertEqual(primary.call_count,2 if status==503 else 1)
                self.assertEqual(result.get('httpStatus'),None if status==503 else status)

    def test_no_repeat_when_shared_national_query_times_out(self):
        c.complete_national_noc.cache_clear()
        self.addCleanup(c.complete_national_noc.cache_clear)
        with patch.object(c,'get',side_effect=c.requests.Timeout) as request,patch.object(c,'bank_search',return_value=([],0)) as region:
            c.bank('22221')
            c.bank('BC:22221')
        self.assertEqual(request.call_count,1)
        self.assertEqual(region.call_count,2)

    def test_program_is_not_c16_confirmation(self):
        check=c.discovery.agency_signals
        self.assertIsNone(check('International mobility policy for customers'))
        self.assertIsNone(check('Rejoindre notre équipe au Canada'))
        self.assertEqual(check('Rejoindre ALTEN Canada. Votre Visa, ainsi que vos frais de voyage sont pris en charge.'),'International')
        self.assertEqual(check('International mobility. Job offers in Ontario.'),'International')

    def test_indexed_duplicate_fallback_and_restriction(self):
        row=dict(self.j,company='Interac Corp.',seen=c.date)
        board=dict(row,company='Interac (interac.ca)',url='https://example.com/vacancy',id='direct')
        Path('linkedin.json').write_text(json.dumps([row]))
        for state,n in [('Active',0),('Verify',1)]:
            group=dict(channel='builtin',rows=[dict(board,state=state)])
            feed=c.compile_feed({'Built In':group},c.now)
            self.assertEqual(len(feed['GTA intake']['indexed']),n)

    def test_deadline_before_alphabetical_queue(self):
        def job(n,days):
            return dict(self.j,company='Example',id=str(n),title='User Support Technician',
                        url='https://www.jobbank.gc.ca/jobsearch/jobposting/'+str(n),
                        until=str(c.today+dt.timedelta(days=days)),seen=c.date)
        later,urgent=job(1000001,9),job(1000002,1)
        Path('jobbank.json').write_text(json.dumps([later,urgent]))
        with patch.object(c,'detail',return_value={'state':'Verify'}) as check:
            c.verify({})
        self.assertEqual(check.call_args_list[0].args[0]['id'],urgent['id'])

    def test_domain_and_experience_requirements(self):
        for body in ['5+ years in a team responsible for IT support',
                     'Expert depth in at least two SuccessFactors modules',
                     'Extensive electrical engineering experience on PCS and transformer specification']:
            self.assertIn('Stretch',signals('Support Engineer',body)['signals'])
        for body in ['1+ years with Python for software used by electrical contractors',
                     'For 25+ years in business, we have helped customers. Experience with SAP is a plus.',
                     '2-5 years in a similar role', 'Five employees in a team responsible for support']:
            self.assertNotIn('Stretch',signals('Support Engineer',body)['signals'])
        for title in ['Assembly Technical Support','SAP Integration Specialist (SAP PO)']:
            self.assertFalse(classify({'title':title,'signals':['Support','API','Diagnosis','Integration']}))
