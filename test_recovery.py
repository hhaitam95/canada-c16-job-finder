import copy,datetime as dt,json,tempfile,unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch,Mock
import collect as c

class Recovery(unittest.TestCase):
    def item(self,num):
        return dict(id=str(num),company='Example',title='User Support Technician',city='Toronto',url=f'https://www.jobbank.gc.ca/jobsearch/jobposting/{num}',seen=c.date)
    def observation(self,j,state='Active',permit='International'):
        return dict(state=state,bankRef=j['id'],permit=permit,bankEligibility=permit,bankEligibilityChecked=c.date,until=str(c.today+dt.timedelta(days=5)))
    def test_persistent_pending_and_fresh_cache(self):
        j=self.item(1234567);u=j['url']
        with tempfile.TemporaryDirectory() as temp,chdir(temp):
            Path('jobbank.json').write_text('[]')
            a={'bank':{'channel':'bank','rows':[copy.deepcopy(j)]}}
            with patch.object(c,'detail',return_value={'state':'Verify'}):
                c.verify(a)
            self.assertEqual(a['bank']['rows'],[])
            self.assertEqual(a['Job Bank checks']['candidates'][0]['url'],u)
            Path('feed.json').write_text(json.dumps(a))
            with patch.object(c,'detail',return_value=self.observation(j)) as detail:
                b={};c.verify(b);detail.assert_called_once()
            self.assertEqual(b['Job Bank checks']['unconfirmed'],0)
            self.assertEqual(b['Job Bank rolling checks']['rows'][0]['url'],u)
            proof=b['Job Bank checks']['checks'][u]['checkedAt']
            Path('feed.json').write_text(json.dumps(b))
            with patch.object(c,'detail') as detail:
                d={};c.verify(d);detail.assert_not_called()
            self.assertEqual(d['Job Bank checks']['checks'][u]['checkedAt'],proof)
    def test_negative_does_not_revive(self):
        j=self.item(1234567);u=j['url']
        with tempfile.TemporaryDirectory() as temp,chdir(temp):
            v={**self.observation(j,state='Closed'),'checkedAt':c.now.isoformat()}
            Path('feed.json').write_text(json.dumps({'Job Bank checks':{'checks':{u:v}}}))
            a={'bank':{'channel':'bank','rows':[j]}}
            with patch.object(c,'detail') as detail:
                c.verify(a);detail.assert_not_called()
            self.assertEqual(a['bank']['rows'],[])
            self.assertEqual(a['Job Bank checks']['checks'][u]['state'],'Closed')
    def test_orphan_public_identity(self):
        html=b'<main><h1 class="title">User support technician</h1><span class="business">Employer details Example</span><span class="city">Burnaby, BC</span>Job Bank #1234567 Who can apply for this job? Other candidates, with or without a valid Canadian work permit How to apply Advertised until 2030-01-02</main>'
        with patch.object(c,'bank_get',return_value=Mock(status_code=200,content=html)),patch.object(c.time,'sleep'):
            v=c.detail({'url':'https://www.jobbank.gc.ca/jobsearch/jobposting/123'})
        self.assertEqual(v['candidate']['city'],'Burnaby')
        self.assertEqual(v['bankRef'],'1234567')
        self.assertEqual(v['bankEligibility'],'International')
    def test_eluta_empty_is_not_soft_failure(self):
        html=b'<html><title>Technical Support jobs | Eluta.ca</title><p>No matching jobs</p></html>'
        with patch.object(c,'get',return_value=Mock(content=html)):
            self.assertEqual(c.eluta('Technical-Support'),([],0))
        with patch.object(c,'get',return_value=Mock(content=b'<html>temporary error</html>')) as get:
            with self.assertRaises(ValueError):c.eluta('Technical-Support')
            self.assertEqual(get.call_count,1)
    def test_paired_rotation(self):
        tasks={k:v for t,n in c.jobs({}) for k,v in t.items() if v[0]==c.eluta}
        prior={k:{'date':'2026-01-01','collectedAt':'2026-01-01T00:00:00+00:00','total':10,'rows':[]} for k in tasks}
        for k in prior:
            if k.endswith('Bilingual-Support'):
                prior[k].pop('collectedAt');prior[k].pop('date')
                prior[k]['error']='ValueError'
        seen=set()
        for hour in range(1,5):
            run,deferred=c.paced_search_plan(tasks,prior)
            self.assertEqual(len(run),10)
            self.assertEqual(len(deferred),24)
            if hour==1:self.assertIn('Eluta Bilingual-Support',run)
            for key in run:
                if 'Vancouver' in key:self.assertIn(key.replace('Vancouver ',''),run)
            for key in deferred:self.assertTrue(deferred[key]['deferred'])
            for key in run:
                prior[key].update(date='2026-01-01',collectedAt=f'2026-01-01T0{hour}:00:00+00:00');prior[key].pop('error',None)
            seen.update(run)
        self.assertEqual(seen,set(tasks))

    def test_stops_after_unavailable_eluta_search(self):
        tasks={k:v for t,n in c.jobs({}) for k,v in t.items() if v[0]==c.eluta}
        with patch.object(c.discovery,'load',return_value={}),patch.object(c,'task',return_value={'channel':'eluta','error':'ValueError'}) as run:
            results=c.batch(tasks,1)
        self.assertEqual(run.call_count,1)
        self.assertEqual(sum(bool(x.get('deferred')) for x in results.values()),len(tasks)-1)
        self.assertEqual(sum(bool(x.get('error')) for x in results.values()),1)
    def test_eluta_detail_budget(self):
        with tempfile.TemporaryDirectory() as temp,chdir(temp):
            Path('jobbank.json').write_text('[]')
            rows=[dict(self.item(i),url=f'https://www.eluta.ca/spl/test-{i}',id=str(i)) for i in range(5)]
            output={'e':{'channel':'eluta','rows':rows}}
            with patch.object(c,'detail',return_value={'state':'Active'}) as detail:
                c.verify(output)
            self.assertEqual(detail.call_count,2)
            self.assertEqual(sum(x.get('state')=='Active' for x in output['e']['rows']),2)
            self.assertEqual(sum(x.get('state')=='Verify' for x in output['e']['rows']),3)

    def test_complete_national_query_reused_for_both_metros(self):
        def card(num,city):
            return f'<article><a class="resultJobItem" href="/jobsearch/jobposting/{num}"><span class="source">Job number: {num}</span><span class="postedonJB"></span><span class="noctitle">User support technician</span><span class="business">Test</span><span class="location">{city}</span></a></article>'
        header='<input name="querystring" value="fn21=22221&amp;fglo=1"><span id="results-count">2</span>'
        html=(header+card(1,'Toronto (ON)')+card(2,'Vancouver (BC)')).encode()
        c.complete_national_noc.cache_clear()
        with patch.object(c,'get',return_value=Mock(content=html)) as get:
            self.assertEqual(c.bank('22221')[0][0]['city'],'Toronto')
            self.assertEqual(c.bank('BC:22221')[0][0]['city'],'Vancouver')
            self.assertEqual(get.call_count,1)
        c.complete_national_noc.cache_clear()
        with patch.object(c,'get',return_value=Mock(content=html.replace(b'>2</span>',b'>42</span>'))):
            self.assertIsNone(c.complete_national_noc('22221'))
        c.complete_national_noc.cache_clear()
