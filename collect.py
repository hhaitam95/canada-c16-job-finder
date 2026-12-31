"""Public Toronto and Vancouver job discovery. No applicant data or tokens in the output."""
import os, json, re, time, datetime as dt, html, hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit, quote_plus, parse_qs, parse_qsl
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
import requests
from signals import signals
from bs4 import BeautifulSoup as Soup

today = dt.datetime.now(ZoneInfo('America/Toronto')).date()
date = today.isoformat()
from matching import classify, target_city, regions, eligible
import discovery
import enrichment
import threading
from functools import lru_cache
from copy import deepcopy
local=threading.local()
# Share request pacing across search and detail work in each process.
_rate_lock=threading.Lock()
_next_request={}
def paced(host,interval):
    with _rate_lock:
        start=max(time.monotonic(),_next_request.get(host,0))
        _next_request[host]=start+interval
    delay=start-time.monotonic()
    if delay>0:time.sleep(delay)

def bank_get(url,**kwargs):
    paced('jobbank',2)
    if not hasattr(local,'session'):
        local.session=requests.Session()
    return local.session.get(url,**kwargs)

now = dt.datetime.now(ZoneInfo('America/Toronto'))
def smart(board,name):
    return discovery.smart(board,name,get,row,day)
def clean(t):
    return ' '.join(html.unescape(re.sub('<[^>]*>',' ',html.unescape(t or ''))).split())
def eluta_get(url,**kwargs):
    paced('eluta',7)
    if not hasattr(local,'eluta_session'):
        local.eluta_session=requests.Session()
    return local.eluta_session.get(url,**kwargs)

def get(url):
    # Job Bank feeds respond substantially more slowly than ATS boards.
    host=urlsplit(url).hostname
    bank_request=host in ('www.jobbank.gc.ca','jobbank.gc.ca')
    eluta_request=host in ('www.eluta.ca','eluta.ca')
    fetch=bank_get if bank_request else eluta_get if host in ('www.eluta.ca','eluta.ca') else requests.get
    for attempt in range(2):
        try:
            r=fetch(url,timeout=(12,35) if bank_request else (4,10),headers={'User-Agent':'C16JobFinder/3.0 (+https://github.com/hhaitam95/canada-c16-job-finder)'})
            if r.status_code not in (429,502,503,504) or attempt or bank_request or eluta_request:
                r.raise_for_status()
                return r
        except (requests.Timeout,requests.ConnectionError):
            if attempt or bank_request or eluta_request:raise  # retry on another cycle or the Bank alternate endpoint
        time.sleep(2)
def text(node,sel):
    a=node.select_one(sel)
    return a.get_text(' ',strip=True) if a else ''
def row(company,title,location,url,body='',salary='',jid='',source='',agency=False):
    title=clean(title)
    location=clean(location)
    loc=target_city(location)
    if not loc or not company or not title or not isinstance(url,str) or not url.startswith('https://'):return
    body=clean(body)
    public=signals(title,body)
    bank=source=='Job Bank feed'
    tier=classify(dict(public,title=title,company=company),bank,body,pre=True)
    if not tier:return
    public['matchTier']=tier
    language=public['language']
    permit=public.pop('permit','Unknown')
    if not salary:
        found=re.search(r'\$[\d,]{5,8}(?:\.\d+)?\s*(?:-|–|to)\s*\$[\d,]{5,8}',body)
        if found and not re.search(r'USD|US\$',body[max(0,found.start()-20):found.end()+20],re.I):salary=found[0]
    fit='High' if tier=='Direct' and set(public['signals']) & {'SaaS','API','Diagnosis','Incidents','Systems','Data','Integration','Vault'} else 'Review'
    return dict(**public,id=str(jid or hashlib.sha256(url.split('?')[0].encode()).hexdigest()[:20]),company=company,title=title,city=loc,regions=regions(location),salary=salary or 'Unlisted',lang=language,permit=permit,url=url,fit=fit,notes=source+' • '+location[:120]+'. Verify requirements and permit support at source.')
def builtin(path,name):
    west=path.startswith('https://builtinvancouver.org/company/')
    base='https://builtinvancouver.org' if west else 'https://builtintoronto.com'
    if west:path=urlsplit(path).path
    time.sleep(.65)
    s=Soup(get(base+path+'/jobs').content,'html.parser')
    if not s.title or 'Built In' not in s.title.text:raise ValueError('Unexpected directory page')
    cards=s.select('a[data-id="job-card-title"]')
    rows=[]
    for a in cards:
        card=a.find_parent(class_='job-bounded-responsive')
        if not card: continue
        head=card.select_one('.row') or card
        loc=' '.join(t.get('data-bs-title','') for t in head.select('[data-bs-title]'))+' '+head.get_text(' ',strip=True).replace(name,'',1).replace(a.get_text(strip=True),'',1)
        rows.append(row(name,a.get_text(strip=True),loc,urljoin(base,a['href']),card.get_text(' ',strip=True),source='Built In Vancouver' if west else 'Built In Toronto'))
    return rows,len(cards)
def bilingual(n,url):
    s=Soup(get(url).content,'html.parser')
    cards=s.select('.matador-job-title a, a.wpjb-job_title')
    if not cards:raise ValueError('No job cards')
    rows=[]
    for a in cards:
        head=a.find_parent('header') or a.parent.parent
        loc=head.get_text(' ',strip=True)
        rows.append(row(n,a.get_text(strip=True),loc,urljoin(url,a['href']),loc,source=n,agency=True))
    return rows,len(cards)
def eluta(query,market='Toronto-ON'):
    base='https://www.eluta.ca/'
    url=base+query+'-jobs-in-'+market
    s=Soup(get(url).content,'html.parser')
    cards=s.select('.organic-job[data-url]')
    if not cards:
        # Distinguish genuine empty results from soft blocks. Retry only on a
        # later collection cycle, avoiding repeated requests to a stressed host.
        title=s.title.get_text(' ',strip=True) if s.title else ''
        body=s.get_text(' ',strip=True)
        if 'Eluta.ca' in title and re.search(r'\b(?:no jobs found|no matching jobs|no results found|0 jobs found)\b',body,re.I):
            return [],0
        raise ValueError('Eluta returned no readable result cards')
    return [row(text(a,'.employer'),text(a,'h2 a'),text(a,'.location'),urljoin(base,a['data-url'].split('?')[0]),text(a,'.description'),text(a,'.position-salary'),source='Eluta') for a in cards],len(cards)
def bank_params(query):
    province='BC' if query.startswith('BC:') else 'ON'
    query=query.removeprefix('BC:')
    return 'fprov='+province+'&fglo=1&sort=D&'+('fn21='+query if query.isdigit() else 'searchstring='+quote_plus(query))

# The interactive Job Bank search normally supplies both the NOC filter and its
# search term. Including the term avoids broad, slow facet-only search responses.
NOC_TERMS={'22221':'user support technician','22220':'computer network technician',
           '22222':'information systems testing technician','21221':'business systems specialist',
           '21222':'information systems specialist','21223':'database analyst'}

def bank_search(query):
    code=query.removeprefix('BC:')
    params=bank_params(query)
    if code in NOC_TERMS:params+='&searchstring='+quote_plus(NOC_TERMS[code])
    url='https://www.jobbank.gc.ca/jobsearch/jobsearch?'+params
    doc=Soup(get(url).content,'html.parser')
    return bank_cards(doc)

def bank_cards(doc):
    cards=doc.select('article a.resultJobItem')
    if not cards and text(doc,'#results-count')!='0':
        raise ValueError('Unrecognized Job Bank search')
    rows=[]
    for card in cards:
        path=re.match(r'^/jobsearch/jobposting/(\d+)(?:[;?]|$)',card.get('href',''))
        ref=re.search(r'Job number:\s*(\d+)',text(card,'.source'))
        if not path or not ref or not card.select_one('.postedonJB'):continue
        item=row(text(card,'.business'),text(card,'.noctitle'),text(card,'.location'),
                 'https://www.jobbank.gc.ca/jobsearch/jobposting/'+path[1],
                 salary=text(card,'.salary').removeprefix('Salary').strip(),jid=ref[1],source='Job Bank feed')
        if item:
            try:item['posted']=dt.datetime.strptime(text(card,'.date'),'%B %d, %Y').date().isoformat()
            except ValueError:pass
            rows.append(item)
    return rows,len(cards)

def bank_atom(query):
    url='https://www.jobbank.gc.ca/jobsearch/feed/jobSearchRSSfeed?'+bank_params(query)
    root=ET.fromstring(get(url).content)
    if root.tag!='{http://www.w3.org/2005/Atom}feed' or not root.findtext('{*}id','').startswith('https://www.jobbank.gc.ca/'):
        raise ValueError('Invalid Job Bank feed')
    entries=root.findall('{*}entry')
    rows=[]
    for e in entries:
        fields=[clean(x).split(': ',1)[-1] for x in re.split('<br[^>]*>',e.findtext('{*}summary') or '',flags=re.I)]
        link=e.find('{*}link')
        if len(fields)<3 or link is None:continue
        path=re.match(r'https://(?:[a-z.]+\.)?jobbank\.gc\.ca/jobsearch/jobposting/(\d+)',link.get('href',''))
        if not path:continue
        item=row(fields[2],e.findtext('{*}title'),fields[1],'https://www.jobbank.gc.ca/jobsearch/jobposting/'+path[1],salary=fields[3] if len(fields)>3 else '',jid=fields[0],source='Job Bank feed')
        if item:
            posted=day(e.findtext('{*}published'))
            if posted:item['posted']=posted
            rows.append(item)
    return rows,len(entries)

@lru_cache(maxsize=12)
def complete_national_noc(code):
    """Reuse a national NOC search for both regions only if the entire result fits."""
    query='searchstring='+quote_plus(NOC_TERMS[code])+'&fglo=1&sort=D&fn21='+code
    try:
        doc=Soup(get('https://www.jobbank.gc.ca/jobsearch/jobsearch?'+query).content,'html.parser')
    except requests.RequestException as exc:
        if isinstance(exc,requests.HTTPError) and exc.response is not None and exc.response.status_code in (403,429):raise
        # Memoize an unavailable optimization for this process only. Both
        # provinces still run their independent searches.
        print('National search unavailable',code,type(exc).__name__,flush=True)
        return None
    field=doc.select_one('input[name="querystring"]')
    filters=parse_qs(field.get('value','')) if field else {}
    if filters.get('fn21')!=[code] or filters.get('fglo')!=['1'] or filters.get('fprov'):
        return None
    count=text(doc,'#results-count').replace(',','').replace(' ','')
    cards=doc.select('article a.resultJobItem')
    # Never label a first page as full coverage when there are additional results.
    if not count.isdigit() or int(count)!=len(cards):
        return None
    rows,total=bank_cards(doc)
    for j in rows:j['bankSearchScope']='Complete national occupation results, filtered to target metro'
    return rows,total


def bank(query):
    # Small occupation categories can be retrieved in one complete nationwide
    # response rather than sending two slow regional facet queries.
    code=query.removeprefix('BC:')
    if code in NOC_TERMS:
        try:
            complete=complete_national_noc(code)
            if complete is not None:
                rows,total=complete
                metro='Vancouver' if query.startswith('BC:') else 'Toronto'
                return deepcopy([j for j in rows if metro in j['regions']]),total
        except (requests.RequestException,ValueError) as exc:
            if isinstance(exc,requests.HTTPError) and exc.response is not None and exc.response.status_code in (403,429):raise
            print('National Job Bank query unavailable:',code,type(exc).__name__,flush=True)
    # Search includes older still-open listings. Atom covers recent additions.
    primary,alternate=(bank_search,bank_atom) if query else (bank_atom,bank_search)
    try:return primary(query)
    except (requests.RequestException,ValueError,ET.ParseError) as exc:
        if isinstance(exc,requests.HTTPError) and exc.response is not None and exc.response.status_code in (403,429):raise
        print('Job Bank retry',query,type(exc).__name__,flush=True)
        time.sleep(2)
        return alternate(query)

def bamboohr(board,company):
    # Public employer careers board. Keep the full application form and
    # applicant fields outside the feed. A broken response must not clear jobs.
    if not re.fullmatch(r'[a-z0-9-]+',board):raise ValueError('Invalid employer board')
    base=f'https://{board}.bamboohr.com/careers'
    data=get(base+'/list').json()
    cards=data['result']
    if not isinstance(cards,list) or len(cards)!=int(data['meta']['totalCount']):
        raise ValueError('Incomplete BambooHR list')
    def location(card):
        for key in ('atsLocation','location'):
            place=card.get(key) or {}
            if place.get('city'):
                country=place.get('country') or place.get('addressCountry') or ''
                if country and country.lower() not in ('ca','canada'):return ''
                return ', '.join(filter(None,[place['city'],place.get('state') or place.get('province'),country]))
        return ''
    rows=[]
    for card in cards:
        title=card['jobOpeningName']
        oid=str(card['id'])
        if not oid.isdigit():raise ValueError('Invalid BambooHR posting ID')
        if not target_city(location(card)) or not classify({'title':title},pre=True):continue
        url=base+'/'+oid
        opening=get(url+'/detail').json()['result']['jobOpening']
        if opening['jobOpeningStatus']!='Open':continue
        if opening['jobOpeningShareUrl'].rstrip('/')!=url or not opening.get('description'):
            raise ValueError('BambooHR detail mismatch')
        item=row(company,opening['jobOpeningName'],location(opening),url,opening['description'],
                 jid=f'bamboohr-{board}-{oid}',source='BambooHR')
        if item:
            posted=day(opening.get('datePosted'))
            if posted:item['posted']=posted
            rows.append(item)
    return rows,len(cards)

def ats(k,b,name):
    if k=='bamboohr':return bamboohr(b,name)
    urls={'lever':f'https://api.lever.co/v0/postings/{b}?mode=json','greenhouse':f'https://boards-api.greenhouse.io/v1/boards/{b}/jobs?content=true','ashby':f'https://api.ashbyhq.com/posting-api/job-board/{b}'}
    data=get(urls[k]).json()
    jobs=data if k=='lever' else data['jobs']
    rows=[]
    for j in jobs:
        if j.get('isListed') is False:continue
        if k=='lever':
            t=j['text'];l=j['categories'].get('location','') or '';u=j['hostedUrl']
            desc=' '.join([j.get('descriptionPlain') or j.get('description') or '',
                           *[(x.get('text') or '')+' '+(x.get('content') or '') for x in j.get('lists') or []],
                           j.get('additionalPlain') or j.get('additional') or ''])
        elif k=='greenhouse':
            t=j['title'];l=j['location']['name'];u=j['absolute_url'];desc=j.get('content','')
        else:
            t=j['title'];l=j.get('location') or '';u=j['jobUrl'];desc=j.get('descriptionPlain','')
        extra=(j['categories'].get('allLocations') or []) if k=='lever' else (j.get('secondaryLocations') or [])
        l=' | '.join(dict.fromkeys(str(v) for v in [l,*[a.get('location') if isinstance(a,dict) else a for a in extra]] if v))
        if j.get('isRemote') or j.get('workplaceType')=='remote': l='Remote '+(l or '')
        item=row(name,t,l,u,desc,jid=j['id'],source=k.title())
        if item:
            item.update(enrichment.ats_fields(j))
            posted=day(j.get('first_published') or j.get('publishedAt') or j.get('datePosted'))
            if posted:item['posted']=posted
            if day(j.get('validThrough')):item['until']=day(j['validThrough'])
            rows.append(item)
    return rows,len(jobs)
def task(args):
    func,*args=args
    try:
        rows,n=func(*args)
        return {'date':date,'collectedAt':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),'rows':[x for x in rows if x], 'total':n,'channel':func.__name__}
    except Exception as exc:
        print('::warning::',args[0],str(exc)[:155],flush=True)
        status=getattr(getattr(exc,'response',None),'status_code',None)
        return {**({'httpStatus':status} if status else {}),'error':type(exc).__name__,'channel':func.__name__,'attemptedAt':dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
ELUTA_SEARCH_PAIRS=5
ELUTA_DETAIL_LIMIT=2

def paced_search_plan(tasks,prior):
    # The source has returned soft blocks after about 13 successful searches in
    # a single cycle. Keep combined search/detail traffic below that threshold.
    pairs={}
    for key,args in tasks.items():
        if args[0]==eluta:pairs.setdefault(args[1],[]).append(key)
    def last_attempt(key):
        previous=prior.get(key,{})
        return max(previous.get('attemptedAt') or '',previous.get('collectedAt') or '',previous.get('date') or '')
    def order(pair):
        return min(last_attempt(k) for k in pairs[pair])
    chosen=sorted(pairs,key=order)[:ELUTA_SEARCH_PAIRS]
    run={key:tasks[key] for pair in chosen for key in sorted(pairs[pair],key=last_attempt)}
    deferred={}
    for key,args in tasks.items():
        previous=prior.get(key,{})
        if args[0]!=eluta:run[key]=args
        elif key not in run:
            # Even a not-yet-attempted query is explicitly deferred, not passed.
            deferred[key]={'channel':'eluta','rows':[],**previous,'deferred':True}
    return run,deferred

def batch(tasks,n):
    deferred={}
    if any(args[0]==eluta for args in tasks.values()):
        prior=discovery.load('feed.json',{})
        tasks,deferred=paced_search_plan(tasks,prior)
        results={}
        blocked=False
        for key,args in tasks.items():
            if args[0]==eluta and blocked:
                deferred[key]={'channel':'eluta','rows':[],**prior.get(key,{}),'deferred':True}
                continue
            result=task(args)
            results[key]=result
            if args[0]==eluta and result.get('error'):
                # Stop hitting the host for the remainder of this cycle after
                # an unavailable response; remaining pairs stay on the queue.
                blocked=True
        return {**results,**deferred}
    with ThreadPoolExecutor(n) as pool:results=dict(zip(tasks,pool.map(task,tasks.values())))
    if tasks and all(args[0]==bank for args in tasks.values()):
        retry=[key for key,v in results.items() if v.get('error') in ('ReadTimeout','ConnectTimeout','Timeout','ConnectionError','ValueError','ParseError') or v.get('httpStatus') in (502,503,504)]
        # Bound the delayed second pass. Respect policy and rate-limit errors.
        deadline=time.monotonic()+120
        for key in retry[:6]:
            if time.monotonic()>=deadline:break
            time.sleep(4)
            results[key]=task(tasks[key])
    return results

def jobs(directory=None):
    # Group overlapping searches by occupation. Keep targeted searches for cross-category titles.
    sources={'Job Bank '+q:(bank,q) for q in ['22221','22220','22222','21221','21222','21223','technical support','application support','Veeva','implementation specialist','bilingual support','service desk','integration specialist']}
    sources.update({'Eluta '+q:(eluta,q) for q in 'Technical-Support Application-Support Bilingual-Technical-Support Product-Support Veeva Bilingual-IT-Support Bilingual-Customer-Service Software-Support IT-Support Support-Engineer Production-Support Integration-Specialist Implementation-Consultant Application-Support-Analyst Customer-Success Implementation-Specialist Bilingual-Support'.split()})
    paired={}
    for key,(handler,q) in list(sources.items()):
        paired[key]=(handler,q)
        if handler==bank:paired['Job Bank BC '+q]=(bank,'BC:'+q)
        else:paired['Eluta Vancouver '+q]=(eluta,q,'Vancouver-BC')
    sources=paired
    sources.update({'Beyond Bilingual':(bilingual,'Beyond Bilingual','https://beyondbilingual.net/jobs/'),'Bilingual Source':(bilingual,'Bilingual Source','https://bilingualsource.com/jobs/')})
    dirs={('Built In Vancouver ' if p.startswith('https://') else 'Built In ')+name:(builtin,p,name) for p,name in (directory or json.loads(Path('employers.json').read_text())).items()}
    atslist={k+' '+b:(ats,k,b,name) for k,b,name in json.loads(Path('boards.json').read_text())}
    atslist.update({'smart '+b:(smart,b,name) for b,name in discovery.load('smart.json',{}).items()})
    return [({k:v for k,v in sources.items() if v[0]==bank},1),({k:v for k,v in sources.items() if v[0]!=bank},1),(dirs,4),(atslist,7)]

def norm(s):
    return re.sub('[^a-z0-9]','',re.sub(r'\b(inc|corp|ltd|canada|limited|technologies|corporation)\b','',s.lower()))

def posting_key(url):
    # Trackers can differ between discovery channels. Preserve requisition
    # parameters and fragments (some employer sites use hash routing).
    u=urlsplit(url)
    query=tuple(sorted((k,v) for k,v in parse_qsl(u.query,keep_blank_values=True)
                       if not k.lower().startswith('utm_') and k.lower() not in ('gh_src','lever-source','gclid','fbclid')))
    return (u.scheme,u.netloc.lower(),u.path.rstrip('/'),query,u.fragment)

def listing_identity(j):
    # Conservative aliases observed across direct boards and marketplace mirrors.
    company=norm(j['company'])
    if company=='globalrelaycommunications':company='globalrelay'
    if company=='floatfinancialsolutions':company='float'
    if company=='interacinteracca':company='interac'
    return (company,norm(j['title']),norm(target_city(j.get('city')) or j['city']))

def day(value):
    try:
        return dt.date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return ''

def bank_relevant(job):
    return bool(classify(job,True))

def local_date(job):
    if 'Vancouver' in (job.get('regions') or regions(job.get('city'))):
        return now.astimezone(ZoneInfo('America/Vancouver')).date().isoformat()
    return date

def bank_eligible(job):
    checked=day(job.get('bankEligibilityChecked'))
    return (bank_relevant(job) and job.get('permit')=='International'
            and job.get('bankEligibility')=='International'
            and bool(checked) and 0 <= (today-dt.date.fromisoformat(checked)).days <= 14
            and bool(day(job.get('until'))) and job['until']>=local_date(job)
            and job.get('state')!='Closed')

def detail(job):
    """Check only known public job sites. Never follow links to social sites."""
    url = job['url']
    host = urlsplit(url).hostname
    bank = host in ('www.jobbank.gc.ca', 'jobbank.gc.ca')
    if not bank and host not in ('builtintoronto.com','www.builtintoronto.com','builtinvancouver.org','www.builtinvancouver.org','www.eluta.ca','eluta.ca',
                                'beyondbilingual.net','www.beyondbilingual.net','bilingualsource.com','www.bilingualsource.com'):
        return {'state':'Verify'}
    try:
        time.sleep(.45)
        for attempt in range(2):
            try:
                fetch=bank_get if bank else eluta_get if host in ('www.eluta.ca','eluta.ca') else requests.get
                r=fetch(url,timeout=(8,18) if bank else (4,9),allow_redirects=False,headers={'User-Agent':'C16JobFinder/3.0 (+https://github.com/hhaitam95/canada-c16-job-finder)'})
                if not bank or r.status_code not in (502,503,504) or attempt:break
            except (requests.Timeout,requests.ConnectionError):
                if not bank or attempt:raise
            time.sleep(2)
        if r.status_code in (404,410):return {'state':'Closed'}
        if r.status_code!=200:return {'state':'Verify'}
        s=Soup(r.content,'html.parser')
        content=' '.join((s.select_one('main') or s).get_text(' ',strip=True).split())
        if re.search(r'(?:this (?:job|position|posting|job posting|vacancy) (?:has (?:expired|closed|been filled)|is (?:closed|no longer (?:available|active|accepting applications)))|job posting expired|no longer accepting applications|job not found)',content,re.I):
            return {'state':'Closed'}
        if bank:
            # Atom's long ID is not the public number printed on the posting.
            ref=re.search(r'Job Bank\s*#\s*(\d+)\b',content,re.I)
            if not ref or not re.fullmatch(r'/jobsearch/jobposting/\d+',urlsplit(url).path):
                return {'state':'Verify'}
            if job.get('id') and ref[1]!=job['id'] and not re.fullmatch(r'\d{12,}',job['id']):
                return {'state':'Verify'}
            # Recover a queued URL whose previous search metadata was lost.
            # Accept only public identity fields on the exact posting.
            if not job.get('id'):
                main=s.select_one('main') or s
                title=text(main,'h1.title')
                company=re.sub(r'^Employer details\s*|\s*This link will open in a new window$','',text(main,'.business'))
                location=text(main,'.city')
                recovered=row(company,title,location,url,content,jid=ref[1],source='Job Bank feed')
                if not recovered:
                    return {'state':'Verify','bankEligibility':'Unverified','bankRef':ref[1],'reason':'Posting identity or profile match could not be established.'}
                job=recovered
            else:
                recovered=None
            out={'state':'Verify','bankRef':ref[1],**signals(job['title'],content),'bankEligibility':'Unverified','bankEligibilityChecked':date}
            out.update(enrichment.bank_fields(s,content,job))
            m=re.search(r'Advertised until\s+(\d{4}-\d\d-\d\d)',content,re.I)
            if m and day(m[1]):out.update(until=m[1],state='Active')
            m=re.search(r'Posted on (\w+ \d+, \d{4})',content)
            if m:
                try:out['posted']=dt.datetime.strptime(m[1],'%B %d, %Y').date().isoformat()
                except ValueError:pass
            # The actual eligibility section, not sitewide footer copy or a partner site's label.
            who=re.search(r'Who can apply for this job\??\s*(.*?)(?:Show how to apply|How to apply|Advertised until|Important notice|$)',content,re.I)
            eligibility=who[1] if who else ''
            if re.search(r'do not apply if you are not authorized|only (?:apply|accepts applications) if',eligibility,re.I):
                out.update(permit='Restricted',bankEligibility='Restricted',reason='Job Bank eligibility requires existing work authorization.')
            elif re.search(r'other candidates,?\s*with or without a valid Canadian work permit',eligibility,re.I) and out.get('permit')!='Restricted':
                out.update(permit='International',bankEligibility='International',reason='Job Bank eligibility explicitly accepts candidates with or without a valid Canadian work permit.')
            elif out.get('permit')!='Restricted':
                out.update(permit='Unknown',reason='Direct Job Bank overseas eligibility was not confirmed.')
            # Ignore partner-page and generic footer contacts. Research alternative contacts separately.
            apply=re.search(r'(?:Additional ways to apply|How to apply)\s*(.*?)(?:Advertised until|Important notice|$)',content,re.I)
            if apply and re.search(r'\bBy email\b',apply[1],re.I):
                email=re.search(r'\b[A-Z0-9._+%-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b',apply[1],re.I)
                if email:
                    out.update(applyMethod='email',applyRoute='Job Bank advertised email',applyEmail=email[0],applySource=url,applyChecked=date,applyNote='Application email published on this Job Bank posting; recheck before applying.')
            if recovered:out['candidate']=recovered
            return out
        for tag in s.select('script[type="application/ld+json"]'):
            try:data=json.loads(tag.get_text())
            except ValueError:continue
            entries=data if isinstance(data,list) else data.get('@graph',[data]) if isinstance(data,dict) else []
            for entry in entries:
                if not isinstance(entry,dict):continue
                kinds=entry.get('@type')
                if 'JobPosting' not in (kinds if isinstance(kinds,list) else [kinds]):continue
                if norm(clean(entry.get('title'))) != norm(job['title']):continue
                out={'state':'Active',**signals(job['title'],clean(entry.get('description')) or content)}
                for field,prop in [('posted','datePosted'),('until','validThrough')]:
                    if day(entry.get(prop)):out[field]=day(entry[prop])
                out.update(enrichment.structured_fields(entry))
                org=entry.get('hiringOrganization')
                logo=org.get('logo') if isinstance(org,dict) else None
                if isinstance(logo,dict):logo=logo.get('url')
                if isinstance(logo,str) and logo.startswith('https://') and '?' not in logo:out['logo']=logo
                return out
        heading=text(s,'h1')
        if not bank and norm(job['title']) in norm(heading) and re.search(r'\bapply (?:now|for this (?:job|position)|on|to)\b',content,re.I):
            return {'state':'Active',**signals(job['title'],content)}
    except (requests.RequestException,ValueError,TypeError,AttributeError):
        pass
    return {'state':'Verify'}

def verify(output):
    stamp=dt.datetime.now(dt.timezone.utc)
    checked_at=stamp.isoformat(timespec='seconds')
    old=discovery.load('feed.json',{})
    previous=old.get('Job Bank checks',{})
    prior_checks=previous.get('checks',{})
    queue={j['url']:j for j in discovery.load('jobbank.json',[])
           if eligible(j,True) and j.get('until','9999')>=local_date(j)}
    for j in previous.get('candidates',[]):
        if j.get('url') and j.get('until','9999')>=local_date(j) and bank_relevant(j):
            if day(j.get('seen')) and (today-dt.date.fromisoformat(j['seen'])).days<=14:queue.setdefault(j['url'],j)
    for group in output.values():
        for j in group['rows']:
            if group['channel']=='bank':
                if bank_relevant(j):queue.setdefault(j['url'],j)
            elif group.get('error'):
                j['state']='Verify'
            elif group['channel'] in ('ats','smart'):
                j.update(state='Active',checkedAt=checked_at)
            else:queue.setdefault(j['url'],j)
    def is_bank(url):
        u=urlsplit(url)
        return u.scheme=='https' and u.hostname in ('www.jobbank.gc.ca','jobbank.gc.ca') and bool(re.fullmatch('/jobsearch/jobposting/[0-9]+',u.path))
    def age_of_attempt(v):
        last=day(v.get('firstSeen') or v.get('attemptedAt') or v.get('checkedAt'))
        return (today-dt.date.fromisoformat(last)).days if last else 0
    # Migrate unresolved URLs from the old feed even if their source rows were pruned.
    for url,v in prior_checks.items():
        if is_bank(url) and v.get('state')=='Verify' and v.get('until','9999')>=local_date(v) and age_of_attempt(v)<=14:
            queue.setdefault(url,{'url':url})
    bank_urls={u:j for u,j in queue.items() if is_bank(u)}
    def age_hours(value):
        try:return (stamp-dt.datetime.fromisoformat(value)).total_seconds()/3600
        except (ValueError,TypeError):return float('inf')
    def needs_check(u):
        prev=prior_checks.get(u,{})
        if prev.get('state')=='Closed':return False
        # Keep fresh positive or negative observations. Do not renew their stamps.
        if prev.get('state')=='Active' and prev.get('bankEligibility') in ('International','Restricted','Unverified'):
            limit=1.5 if prev.get('until','9999')<=str(today+dt.timedelta(days=1)) else 4
            if prev.get('until','9999')>=local_date(bank_urls[u]) and 0<=age_hours(prev.get('checkedAt'))<limit:return False
        return True
    def priority(u):
        p=prior_checks.get(u,{})
        # Recheck imminent deadlines first, including newly curated vacancies
        # without an observation yet. Keep oldest-attempt ordering within tiers.
        expires=p.get('until') or bank_urls[u].get('until') or '9999'
        return (expires>str(today+dt.timedelta(days=1)),p.get('state')=='Active',
                p.get('attemptedAt') or p.get('checkedAt') or '',expires)
    due=[u for u in sorted(bank_urls,key=priority) if needs_check(u)]
    selected=due[:45]
    def check_bank():
        results={}
        deadline=time.monotonic()+540
        for u in selected:
            if time.monotonic()>deadline:break
            v=detail(bank_urls[u])
            results[u]=v
        return results
    def is_eluta(url):
        return urlsplit(url).hostname in ('www.eluta.ca','eluta.ca')
    prior_eluta={j['url']:j for g in old.values() if g.get('channel')=='eluta' for j in g.get('rows',[])}
    # Closed, restricted and rejected rows disappear from the visible feed.
    # Their detail observations must survive so the next snippet cannot revive
    # them or monopolize the two detail requests in every cycle.
    eluta_history={u:v for u,v in old.get('Eluta checks',{}).get('checks',{}).items()
                   if is_eluta(u) and 0<=age_hours(v.get('detailAttemptedAt'))<168}
    prior_eluta.update(eluta_history)
    eluta_jobs={u:j for u,j in queue.items() if is_eluta(u)}
    eluta_blocked=any(g.get('channel')=='eluta' and g.get('error') and not g.get('deferred') for g in output.values())
    eluta_due=[]
    eluta_checks={}
    for u,j in eluta_jobs.items():
        p=prior_eluta.get(u,{})
        old_check=p.get('checkedAt') or ''
        # A previous real check can be reused briefly, but not refreshed by
        # seeing a result card or deferring a request.
        observation={k:p[k] for k in ('state','checkedAt','until','posted','permit','reason','signals','language','salary','companyWebsite','logo','detailAttemptedAt') if k in p}
        negative=p.get('state')=='Closed' or p.get('permit')=='Restricted' or set(p.get('signals',[])) & {'Stretch','Credential'}
        fresh=0<=age_hours(old_check)<(24 if negative else 4)
        if not (fresh and p.get('state') in ('Active','Closed')):
            eluta_due.append(u)
            if p.get('state')!='Closed':observation['state']='Verify'
            # Use current card evidence when no detail was ever verified.
            if not old_check:observation={k:v for k,v in observation.items() if k in ('state','detailAttemptedAt')}
            if observation.get('permit') in ('International','Potential'):
                observation.pop('permit')
                observation.pop('reason',None)
        eluta_checks[u]=observation
    eluta_selected=sorted(eluta_due,key=lambda u:prior_eluta.get(u,{}).get('detailAttemptedAt',''))[:ELUTA_DETAIL_LIMIT] if not eluta_blocked else []
    with ThreadPoolExecutor(2) as pool:
        slow=pool.submit(check_bank)
        others={k:v for k,v in queue.items() if not is_bank(k) and not is_eluta(k)}
        with ThreadPoolExecutor(5) as workers:checks=dict(zip(others,workers.map(detail,others.values())))
        for result in checks.values():
            if result.get('state')=='Active':result['checkedAt']=checked_at
        for u in eluta_selected:
            result={**detail(eluta_jobs[u]),'detailAttemptedAt':checked_at}
            unavailable=result.get('state')=='Verify'
            if result.get('state') in ('Active','Closed'):
                result['checkedAt']=checked_at
            else:
                # Retain earlier deadlines and barriers without renewing proof.
                result={**eluta_checks[u],'detailAttemptedAt':checked_at}
            eluta_checks[u]=eluta_history[u]=result
            if unavailable:break
        checks.update(eluta_checks)
        checks.update(slow.result())
    # Preserve terminal negatives for curated rows and avoid reopening them on an outage.
    bank_checks={u:v for u,v in prior_checks.items() if is_bank(u) and v.get('state')=='Closed' and (u in bank_urls or age_of_attempt(v)<=30)}
    candidates=[]
    pending=0
    failed=0
    recovered_rows=[]
    existing_urls={x['url'] for group in output.values() for x in group['rows']}
    for u,j in bank_urls.items():
        prev=prior_checks.get(u,{})
        if u not in due:
            v=dict(prev)
        elif u not in checks:
            v={**prev,'state':'Verify','verificationStatus':'Queued'}
            pending+=1
        else:
            fresh=dict(checks[u])
            recovered=fresh.pop('candidate',None)
            if recovered:j=recovered
            complete=fresh.get('state')=='Closed' or (fresh.get('state')=='Active' and fresh.get('bankEligibility') in ('International','Restricted','Unverified'))
            if complete:
                v={**fresh,'checkedAt':checked_at,'attemptedAt':checked_at,'verificationStatus':'Checked'}
            else:
                failed+=1
                v={**prev,'state':'Verify','attemptedAt':checked_at,'verificationStatus':'Retry'}
                # Keep the last proven eligibility and deadline, never claim new proof.
                if fresh.get('bankEligibility') in ('Restricted','Unverified'):
                    # A live negative supersedes older positive evidence even if
                    # this response omitted a deadline or another detail field.
                    v.update(fresh,state='Verify',permit=fresh.get('permit','Unknown'))
        if v.get('until','9999')<local_date(j):v['state']='Closed'
        v.setdefault('firstSeen',prev.get('firstSeen') or day(prev.get('attemptedAt')) or day(j.get('seen')) or date)
        bank_checks[u]=v
        checks[u]=v
        if j.get('id') and v.get('state')!='Closed':
            candidate={**j,**v}
            if v.get('bankRef'):candidate['id']=v['bankRef']
            if v.get('state')=='Active':candidate['seen']=date
            candidate.setdefault('seen',date)
            candidates.append(candidate)
            if candidate['url'] not in existing_urls:
                recovered_rows.append(candidate)
    if recovered_rows:
        output.setdefault('Job Bank rolling checks',{'channel':'bank','date':date,'rows':[]})['rows'].extend(recovered_rows)
    for group in output.values():
        kept=[]
        for j in group['rows']:
            result=checks.get(j['url'])
            if result:
                j.update(result)
                if result.get('language'):j['lang']=result['language']
                if 'bankRef' in j:j['id']=j['bankRef']
                if result['state']=='Active' and not group.get('deferred'):j['seen']=date
            if j.get('state')!='Closed' and j.get('until','9999')>=local_date(j) and (group['channel']!='bank' or bank_eligible(j)):kept.append(j)
        group['rows']=kept
    output['Job Bank checks']={'channel':'bank','date':date,'rows':[],'checks':bank_checks,
        'candidates':candidates,'unconfirmed':sum(v.get('state')=='Verify' for v in bank_checks.values()),
        'queued':pending,'failed':failed,'attempted':sum(u in checks and u in due and bank_checks[u].get('verificationStatus')!='Queued' for u in bank_urls)}
    if eluta_history:
        recent=sorted(eluta_history.items(),key=lambda x:x[1]['detailAttemptedAt'],reverse=True)[:128]
        output['Eluta checks']={'channel':'eluta','rows':[],'checks':dict(recent)}
    print('Job Bank verification:',output['Job Bank checks']['attempted'],'attempted,',failed,'failed,',pending,'queued',flush=True)
    print('Detail checks:',{k:sum(v.get('state')==k for v in checks.values()) for k in ('Active','Closed','Verify')})

def publish(results):
    path=Path('feed.json')
    old=json.loads(path.read_text()) if path.exists() else {}
    output={}
    stats={}
    seen=set()
    # Board IDs precede marketplace matches. Preserve multiple direct requisitions.
    # Revalidate previous Job Bank hits even if the search that found them changed.
    carry={j['url']:j for group in old.values() if group.get('channel')=='bank' for j in group.get('rows',[]) if bank_eligible(j)}
    for source,res in sorted(results.items(),key=lambda x: (['ats','smart','bank','bilingual','builtin','eluta'].index(x[1]['channel']),bool(x[1].get('deferred')),bool(x[1].get('error')))):
        channel=res['channel']
        prior=old.get(source,{})
        if channel=='bank' and not prior.get('date'):
            prior=discovery.load('bank-cache.json',{}).get(source,{})
        counts=stats.setdefault(channel,[0,0,0,0])
        counts[0]+=1
        if res.get('deferred'):
            counts[0]-=1
            res={**res,'rows':[x for x in res.get('rows',[]) if day(res.get('date')) and (today-dt.date.fromisoformat(res['date'])).days<=1]}
        elif channel!='bank' and not res.get('total') and prior.get('rows') and not res.get('error') and not prior.get('emptyOnce'):
            res=dict(channel=channel,error='EmptyResponse',emptyOnce=True,attemptedAt=res.get('collectedAt'))
        if res.get('deferred'):
            pass
        elif 'error' in res:
            res={**prior,**res,'deferred':False,'rows':[x for x in prior.get('rows',[]) if day(prior.get('date')) and (today-dt.date.fromisoformat(prior['date'])).days<=3]}
        else:
            counts[1]+=1
            counts[2]+=res['total']
            if channel=='bank':
                # Atom only includes recent posts. Keep previous unverified hits briefly.
                for x in res['rows']:x['seen']=date
                res['rows'] += [x for x in prior.get('rows',[]) if x.get('seen') and (today-dt.date.fromisoformat(x['seen'])).days<=10]
        rows=[]
        for j in res['rows']:
            if not target_city(j.get('city')) or not classify(j,channel=='bank',pre=True):continue
            if channel=='bank' and (today-dt.date.fromisoformat(j.get('seen',date))).days>10: continue
            ident=listing_identity(j)
            url_key=posting_key(j['url'])
            if (channel!='bank' and j.get('until','9999')<local_date(j)) or j['id'] in seen or url_key in seen or (channel in ['builtin','eluta'] and ident in seen):continue
            seen.update([j['id'],url_key,ident])
            rows.append(j)
            if 'error' not in res and j.get('seen',date)==date:counts[3]+=int(not res.get('deferred'))
        output[source]={**res,'rows':rows}
    if carry:
        output['Job Bank rolling checks']={'channel':'bank','rows':[v for k,v in carry.items() if posting_key(k) not in seen],'date':date}
    lines=['| Source | Requested | OK | Scanned | Unique fresh |','|---|---:|---:|---:|---:|']+['| '+k+' | '+' | '.join(map(str,v))+' |' for k,v in stats.items()]
    print('\n'.join(lines))
    if os.getenv('GITHUB_STEP_SUMMARY'): Path(os.environ['GITHUB_STEP_SUMMARY']).write_text('\n'.join(lines)+'\n')
    if stats.get('bank') and stats['bank'][1]<stats['bank'][0]/2:
        print('::warning::Job Bank coverage degraded. Check feed errors and dated eligibility before applying.')
    if not sum(v[1] for v in stats.values()):raise RuntimeError('No boards responded')
    if sum(v[0] for v in stats.values())>=20 and sum(v[1] for v in stats.values())<sum(v[0] for v in stats.values())*.35:
        raise RuntimeError('Widespread source failure. Keep the last published snapshot.')
    verify(output)
    compile_feed(output,now,live=__name__=='__main__')
    if any(d.get('rows') for d in old.values()) and not any(d.get('rows') for d in output.values()) and any(d.get('error') for d in results.values()):
        raise RuntimeError('Suspicious empty refresh during errors, preserving last snapshot')
    intake=output['GTA intake']
    intake['generated']=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    intake['started']=now.isoformat(timespec='seconds')
    intake['runId']=os.getenv('GITHUB_RUN_ID','')
    intake['trigger']=os.getenv('GITHUB_EVENT_NAME','manual')
    intake['sources']=sum(not x.get('deferred') for x in results.values())
    intake['deferredSources']=sum(bool(x.get('deferred')) for x in results.values())
    intake['errors']={k:v['error'] for k,v in output.items() if v.get('error')}
    state=discovery.load('discovery.json',{})
    intake['agencyRun']=state.get('agencyRun')
    intake['agencySuccess']=state.get('agencySuccess')
    intake['agencyMatches']=state.get('agencyMatches')
    write_feed(path,output)
def write_feed(path,output):
    data=json.dumps(output,ensure_ascii=False,indent=1,allow_nan=False)+'\n'
    tmp=path.with_suffix('.tmp')
    tmp.write_text(data)
    if not isinstance(json.loads(tmp.read_text()),dict):raise ValueError('Invalid feed')
    tmp.replace(path)

def compile_feed(output,stamp,live=False):
    evidence=discovery.load('evidence.json',{})
    state=discovery.load('discovery.json',{})
    company_data=discovery.agencies(get,stamp,state,live)
    def allowed(j,bank=False):
        j.setdefault('regions',regions(j.get('city')))
        prior=evidence.get(j['id'],{})
        when=day(prior.get('date'))
        recent=bool(when and 0<=(today-dt.date.fromisoformat(when)).days<=14)
        if prior.get('permit')=='Restricted' and (recent or not prior.get('date')) and (not bank or when>=j.get('bankEligibilityChecked','')):return False
        j['signals']=sorted(set(j.get('signals',[])+(prior.get('signals',[]) if recent else [])))
        return eligible(j,bank) and j.get('until','9999')>=local_date(j) and j.get('state')!='Closed'
    checks=output.get('Job Bank checks',{}).get('checks',{})
    official=[]
    known=set()
    for entry in discovery.load('jobbank.json',[]):
        j={**entry,**checks.get(entry['url'],{})}
        if j.get('bankRef') and j['bankRef']!=entry['id']:continue
        if allowed(j,True) and bank_eligible(j) and posting_key(j['url']) not in known:
            official.append(j)
            known.add(posting_key(j['url']))
    for group in output.values():
        bank=group['channel']=='bank'
        keep=[]
        for j in group['rows']:
            if posting_key(j['url']) in known or not allowed(j,bank) or (bank and not bank_eligible(j)):continue
            j['matchTier']=classify(j,bank)
            keep.append(j)
            known.add(posting_key(j['url']))
        group['rows']=keep
    # A manually indexed mirror can have its own URL. Retain the direct
    # posting on exact company, role and city matches. Never collapse two
    # direct requisitions or different cities.
    direct={listing_identity(j) for group in output.values() if group.get('channel') in ('ats','smart','bamboohr','builtin','eluta') for j in group.get('rows',[]) if j.get('state')!='Verify' and not group.get('error')}
    indexed=[]
    for j in discovery.load('linkedin.json',[]):
        if not day(j.get('seen')) or not 0<=(today-dt.date.fromisoformat(j['seen'])).days<=14:continue
        if allowed(j) and posting_key(j['url']) not in known and listing_identity(j) not in direct:
            indexed.append(j)
            known.add(posting_key(j['url']))
    if os.getenv('GITHUB_STEP_SUMMARY') and live:
        with open(os.environ['GITHUB_STEP_SUMMARY'],'a') as summary:
            print('Qualified rows:',sum(len(g['rows']) for g in output.values()),'Curated Job Bank:',len(official),'Indexed:',len(indexed),'Recruiters:',len(company_data),file=summary)
    output['GTA intake']={'channel':'intake','date':date,'rows':[],'official':official,'indexed':indexed,'agencies':company_data,'agencyHistory':state.get('agencyHistory',[]),'generated':stamp.isoformat()}
    if live:
        enrichment.enrich(output,state,get,stamp)
        write_feed(Path('discovery.json'),state)
    return output

if __name__=='__main__':
    import vanboards
    directory,state=discovery.companies(get,now)
    vanboards.discover(get,now,directory,state)
    write_feed(Path('discovery.json'),state)
    with ThreadPoolExecutor(4) as pool:
        publish({k:v for group in pool.map(lambda p:batch(*p),jobs(directory)) for k,v in group.items()})
