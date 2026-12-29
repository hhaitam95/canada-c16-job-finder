"""Public GTA job discovery. No applicant data or tokens in the output."""
import os, json, re, time, datetime as dt, html, hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit, quote_plus
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
import requests
from signals import signals
from bs4 import BeautifulSoup as Soup

today = dt.datetime.now(ZoneInfo('America/Toronto')).date()
date = today.isoformat()
city = re.compile(r'\b(Toronto|Mississauga|Oakville|Brampton|Burlington|Markham|Vaughan|North York|Etobicoke|Richmond Hill|Scarborough|Ajax|Pickering|Whitby|Oshawa|Milton|Newmarket|Aurora|Concord|Thornhill|GTA)\b(?!,? (?:MA|VT|WA|CO|IL|OH|Ohio|California|Massachusetts|Vermont|Colorado|Minnesota|US)\b)', re.I)
target = re.compile(r'\b(?:support|service desk|help ?desk|application[s]? (?:analyst|specialist|consultant)|business systems? (?:specialist|analyst)|information (?:technology|systems?) (?:\(IT\) )?(?:specialist|analyst|technician)|implementation|customer success|technical (?:services|account|consultant)|integration (?:consultant|specialist|engineer)|IT analyst|soutien|assistance technique|veeva|regulatory systems|vault rim|product specialist|client solutions engineer)\b',re.I)
biling = re.compile(r'biling|french|fran[cç](?:ais|ophone)',re.I)
exclude = re.compile(r'personal support|family support|sales support|administrative support|community support|support worker|residential support|child support|legal support|disability support|clinical support|home support|caregiver|office support|litigation support|education support|developmental support|learning support|dental support|peer support|support aide|behavio[u]?ral support|nursing|support staff|supportive housing|kitchen|warehouse|operation[s]? support|investment support|executive support|retail support|field service technician|bilingual (?:spanish|german|japanese|mandarin|portuguese)|(?:spanish|mandarin|japanese|korean|german) speaking',re.I)
def clean(t):
    return ' '.join(html.unescape(re.sub('<[^>]*>',' ',html.unescape(t or ''))).split())
def get(url):
    r=requests.get(url,timeout=(45,60) if "jobbank.gc.ca" in url else (13,28),headers={'User-Agent':'C16JobFinder/2.0 (+https://github.com/hhaitam95/canada-c16-job-finder)'})
    r.raise_for_status()
    return r
def text(node,sel):
    a=node.select_one(sel)
    return a.get_text(' ',strip=True) if a else ''
def row(company,title,location,url,body='',salary='',jid='',source='',agency=False):
    title=clean(title)
    location=clean(location)
    # Broaden only Job Bank: the relocation-first search includes plausible bridge roles.
    bridge = source == 'Job Bank feed' and re.search(r'\b(?:customer service(?: representative| agent| supervisor)?|call cent(?:re|er)|client service(?: representative| agent)?|administrative assistant|operations coordinator|office administrator)\b',title,re.I) and not re.search(r'cashier|retail|restaurant|food|medical|dental|legal',title,re.I)
    if not title or not company or not url.startswith('https://') or (exclude.search(title) and not bridge):return
    if re.search(r'Portuguese|Mandarin|Cantonese|Japanese|Spanish|Italian|German|Korean|Italiano|Italien',title,re.I) and not re.search('French|français',title,re.I):return
    if re.search('mortgage|air support|hr service|decision support|trade services|branch manager|order management|investor services|customer administration|trading support|dealer support|regulatory response|support in test|support engineer in test',title,re.I):return
    french=biling.search(title) or agency
    if not bridge and not target.search(title) and not (french and re.search('customer|client|service|expérience|technicien|technician',title,re.I)):return
    match=city.search(location)
    if match: loc=match[0]
    elif re.search(r'Canada|Ontario',location,re.I) and re.search('remote|télétravail',location,re.I) and not re.search(r'qu[eé]bec only|(?:british columbia|alberta|qu[eé]bec|BC) (?:residents|only)',location,re.I):loc='Remote Canada'
    else:return
    body=clean(body)
    public=signals(title,body)
    language=public['language']
    permit=public.pop('permit','Unknown')
    if not salary:
        found=re.search(r'\$[\d,]{5,8}(?:\.\d+)?\s*(?:-|–|to)\s*\$[\d,]{5,8}',body)
        if found:salary=found[0]
    fit='High' if re.search('technical support|product support|application support|software support|support engineer|veeva|vault rim|soutien technique',title,re.I) else 'Review'
    if re.search('manager|director|principal|head of|vp,',title,re.I):fit='Review'
    return dict(**public,id=str(jid or hashlib.sha256(url.split('?')[0].encode()).hexdigest()[:20]),company=company,title=title,city=loc,salary=salary or 'Unlisted',lang=language,permit=permit,url=url,fit=fit,notes=source+' • '+location[:120]+'. Verify requirements and permit support at source.')
def builtin(path,name):
    base='https://builtintoronto.com'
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
        rows.append(row(name,a.get_text(strip=True),loc,urljoin(base,a['href']),card.get_text(' ',strip=True),source='Built In Toronto'))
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
def eluta(query):
    base='https://www.eluta.ca/'
    s=Soup(get(base+query+'-jobs-in-Toronto-ON').content,'html.parser')
    cards=s.select('.organic-job[data-url]')
    if not cards:raise ValueError('No job cards')
    return [row(text(a,'.employer'),text(a,'h2 a'),text(a,'.location'),urljoin(base,a['data-url'].split('?')[0]),text(a,'.description'),text(a,'.position-salary'),source='Eluta') for a in cards],len(cards)
def bank(query):
    url='https://www.jobbank.gc.ca/jobsearch/feed/jobSearchRSSfeed?fprov=ON'+('&searchstring='+quote_plus(query) if query else '')
    entries=ET.fromstring(get(url).content).findall('{*}entry')
    rows=[]
    for e in entries:
        fields=[clean(x).split(': ',1)[-1] for x in re.split('<br[^>]*>',e.findtext('{*}summary') or '')]
        if len(fields)<3:continue
        rows.append(row(fields[2],e.findtext('{*}title'),fields[1],e.find('{*}link').get('href'),salary=fields[3] if len(fields)>3 else '',jid=fields[0],source='Job Bank feed'))
        if rows[-1]:
            link=re.match(r'https://(?:[a-z.]+\.)?jobbank\.gc\.ca/jobsearch/jobposting/(\d+)',rows[-1]['url'])
            if link:rows[-1]['url']='https://www.jobbank.gc.ca/jobsearch/jobposting/'+link[1]
            posted=day(e.findtext('{*}published'))
            if posted:rows[-1]['posted']=posted
    return rows,len(entries)
def ats(k,b,name):
    urls={'lever':f'https://api.lever.co/v0/postings/{b}?mode=json','greenhouse':f'https://boards-api.greenhouse.io/v1/boards/{b}/jobs?content=true','ashby':f'https://api.ashbyhq.com/posting-api/job-board/{b}'}
    data=get(urls[k]).json()
    jobs=data if k=='lever' else data['jobs']
    rows=[]
    for j in jobs:
        if k=='lever':
            t=j['text'];l=j['categories'].get('location','') or '';u=j['hostedUrl'];desc=' '.join(x.get('content','') for x in j.get('lists',[]))+' '+(j.get('descriptionPlain') or '')+' '+(j.get('additionalPlain') or '')
        elif k=='greenhouse':
            t=j['title'];l=j['location']['name'];u=j['absolute_url'];desc=j.get('content','')
        else:
            t=j['title'];l=j.get('location') or '';u=j['jobUrl'];desc=j.get('descriptionPlain','')
        if j.get('isRemote') or j.get('workplaceType')=='remote': l='Remote '+(l or '')
        item=row(name,t,l,u,desc,jid=j['id'],source=k.title())
        if item:
            posted=day(j.get('first_published') or j.get('publishedAt') or j.get('datePosted'))
            if posted:item['posted']=posted
            if day(j.get('validThrough')):item['until']=day(j['validThrough'])
            rows.append(item)
    return rows,len(jobs)
def task(args):
    func,*args=args
    try:
        rows,n=func(*args)
        return {'date':date,'rows':[x for x in rows if x], 'total':n,'channel':func.__name__}
    except Exception as exc:
        print('::warning::',args[0],str(exc)[:155],flush=True)
        return {'error':type(exc).__name__,'channel':func.__name__}
def batch(tasks,n):
    with ThreadPoolExecutor(n) as pool:return dict(zip(tasks,pool.map(task,tasks.values())))
def jobs():
    sources={'Job Bank '+(q or 'Ontario'):(bank,q) for q in ['', 'bilingual','analyst','technical','software','support','user support','business systems','service desk','application support','information systems','integration','Veeva','network support','IT specialist','customer service representative','call centre','administrative assistant','operations coordinator','client service']}
    sources.update({'Eluta '+q:(eluta,q) for q in 'Technical-Support Application-Support Bilingual-Technical-Support Product-Support Veeva Bilingual-IT-Support Bilingual-Customer-Service Software-Support IT-Support Support-Engineer Customer-Success Implementation-Specialist Bilingual-Support'.split()})
    sources.update({'Beyond Bilingual':(bilingual,'Beyond Bilingual','https://beyondbilingual.net/jobs/'),'Bilingual Source':(bilingual,'Bilingual Source','https://bilingualsource.com/jobs/')})
    dirs={'Built In '+name:(builtin,p,name) for p,name in json.loads(Path('employers.json').read_text()).items()}
    atslist={k+' '+b:(ats,k,b,name) for k,b,name in json.loads(Path('boards.json').read_text())}
    return [({k:v for k,v in sources.items() if v[0]==bank},1),({k:v for k,v in sources.items() if v[0]!=bank},3),(dirs,4),(atslist,7)]

def norm(s):
    return re.sub('[^a-z0-9]','',re.sub(r'\b(inc|corp|ltd|canada|limited|technologies|corporation)\b','',s.lower()))
def day(value):
    try:
        return dt.date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return ''

def bank_relevant(job):
    title=job.get('title','')
    company=job.get('company','')
    if re.search(r'\bmercor\b',company,re.I) or re.search(r'\b(?:manager|director|principal|head of|vice president|intern|co-op)\b',title,re.I):
        return False
    if exclude.search(title) or re.search(r'\b(?:medical|dental|legal|retail|restaurant|food|cashier)\b.*\b(?:administrative assistant|office administrator|customer service|client service)\b',title,re.I):
        return False
    if any(t in job.get('signals',[]) for t in ('Stretch','Credential')):
        return False
    return bool(target.search(title) or re.search(r'\b(?:information systems technical specialist|customer service|customer support representative|call cent(?:re|er)|client service|administrative assistant|office administrator|operations coordinator)\b',title,re.I))

def bank_eligible(job):
    checked=day(job.get('bankEligibilityChecked'))
    return (bank_relevant(job) and job.get('permit')=='International'
            and job.get('bankEligibility')=='International'
            and bool(checked) and 0 <= (today-dt.date.fromisoformat(checked)).days <= 14
            and bool(day(job.get('until'))) and job['until']>=date
            and job.get('state')!='Closed')

def detail(job):
    """Check only known public job sites. Never follow links to social sites."""
    url = job['url']
    host = urlsplit(url).hostname
    bank = host in ('www.jobbank.gc.ca', 'jobbank.gc.ca')
    if not bank and host not in ('builtintoronto.com','www.builtintoronto.com','www.eluta.ca',
                                'beyondbilingual.net','www.beyondbilingual.net','bilingualsource.com','www.bilingualsource.com'):
        return {'state':'Verify'}
    try:
        time.sleep(.45)
        r=requests.get(url,timeout=(8,22) if bank else (4,9),allow_redirects=False,headers={'User-Agent':'C16JobFinder/2.1 (+https://github.com/hhaitam95/canada-c16-job-finder)'})
        if r.status_code in (404,410):return {'state':'Closed'}
        if r.status_code!=200:return {'state':'Verify'}
        s=Soup(r.content,'html.parser')
        content=(s.select_one('main') or s).get_text(' ',strip=True)
        if re.search(r'(?:this (?:job|position|posting|job posting|vacancy) (?:has (?:expired|closed|been filled)|is (?:closed|no longer (?:available|active|accepting applications)))|job posting expired|no longer accepting applications|job not found)',content,re.I):
            return {'state':'Closed'}
        if bank:
            # Atom's long ID is not the public number printed on the posting.
            ref=re.search(r'Job Bank\s*#\s*(\d+)\b',content,re.I)
            if not ref or not re.fullmatch(r'/jobsearch/jobposting/\d+',urlsplit(url).path):
                return {'state':'Verify'}
            if ref[1]!=job['id'] and not re.fullmatch(r'\d{12,}',job['id']):
                return {'state':'Verify'}
            out={'state':'Verify','bankRef':ref[1],**signals(job['title'],content),'bankEligibility':'Unverified','bankEligibilityChecked':date}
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
            return out
        for tag in s.select('script[type="application/ld+json"]'):
            try:data=json.loads(tag.get_text())
            except ValueError:continue
            entries=data if isinstance(data,list) else data.get('@graph',[data]) if isinstance(data,dict) else []
            for entry in entries:
                if not isinstance(entry,dict) or entry.get('@type')!='JobPosting':continue
                if norm(clean(entry.get('title'))) != norm(job['title']):continue
                out={'state':'Active',**signals(job['title'],clean(entry.get('description')) or content)}
                for field,prop in [('posted','datePosted'),('until','validThrough')]:
                    if day(entry.get(prop)):out[field]=day(entry[prop])
                logo=(entry.get('hiringOrganization') or {}).get('logo')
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
    now=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    supplemental=json.loads(Path('jobbank.json').read_text())
    queue={j['url']:j for j in supplemental}
    for group in output.values():
        for j in group['rows']:
            if group['channel']=='bank' and not bank_relevant(j):continue
            if group.get('error'):
                j['state']='Verify'
                if group['channel']=='bank':queue.setdefault(j['url'],j)
            elif group['channel']=='ats':
                j.update(state='Active',checkedAt=now)
            else:queue.setdefault(j['url'],j)
    with ThreadPoolExecutor(5) as pool:
        checks=dict(zip(queue,pool.map(detail,queue.values())))
    for url,v in checks.items():
        v['checkedAt']=now
        if v.get('until','9999')<date:v['state']='Closed'
    for group in output.values():
        kept=[]
        for j in group['rows']:
            result=checks.get(j['url'])
            if result:
                j.update(result)
                if result['state']=='Active':j['seen']=date
            if j.get('state')!='Closed' and j.get('until','9999')>=date and (group['channel']!='bank' or bank_eligible(j)):kept.append(j)
        group['rows']=kept
    # Keep negative checks so the separate curated list cannot reintroduce a closed role.
    output['Job Bank checks']={'channel':'bank','date':date,'rows':[],
        'checks':{j['url']:checks[j['url']] for j in supplemental}}
    print('Detail checks:',{k:sum(v['state']==k for v in checks.values()) for k in ('Active','Closed','Verify')})

def publish(results):
    path=Path('feed.json')
    old=json.loads(path.read_text()) if path.exists() else {}
    output={}
    stats={}
    seen=set()
    # Board IDs precede marketplace matches. Preserve multiple direct requisitions.
    for source,res in sorted(results.items(),key=lambda x: ['ats','bank','bilingual','builtin','eluta'].index(x[1]['channel'])):
        channel=res['channel']
        prior=old.get(source,{})
        if channel=='bank' and not prior.get('date'):
            prior=json.loads(Path('bank-cache.json').read_text()).get(source,{})
        counts=stats.setdefault(channel,[0,0,0,0])
        counts[0]+=1
        if 'error' in res:
            res={**prior,**res,'rows':[x for x in prior.get('rows',[]) if (today-dt.date.fromisoformat(prior['date'])).days<=3]}
        else:
            counts[1]+=1
            counts[2]+=res['total']
            if channel=='bank':
                # Atom only includes recent posts. Keep previous unverified hits briefly.
                for x in res['rows']:x['seen']=date
                res['rows'] += [x for x in prior.get('rows',[]) if x.get('seen') and (today-dt.date.fromisoformat(x['seen'])).days<=10]
        rows=[]
        for j in res['rows']:
            if channel=='bank' and (today-dt.date.fromisoformat(j.get('seen',date))).days>10: continue
            ident=(norm(j['company']),norm(j['title']))
            if j.get('until','9999')<date or j['id'] in seen or j['url'] in seen or (channel in ['builtin','eluta'] and ident in seen):continue
            seen.update([j['id'],j['url'],ident])
            rows.append(j)
            if 'error' not in res and j.get('seen',date)==date:counts[3]+=1
        output[source]={**res,'rows':rows}
    lines=['| Source | Requested | OK | Scanned | Unique fresh |','|---|---:|---:|---:|---:|']+['| '+k+' | '+' | '.join(map(str,v))+' |' for k,v in stats.items()]
    print('\n'.join(lines))
    if os.getenv('GITHUB_STEP_SUMMARY'): Path(os.environ['GITHUB_STEP_SUMMARY']).write_text('\n'.join(lines)+'\n')
    if not sum(v[1] for v in stats.values()):raise RuntimeError('No boards responded')
    verify(output)
    path.write_text(json.dumps(output,ensure_ascii=False,indent=1)+'\n')
if __name__=='__main__':
    with ThreadPoolExecutor(4) as pool:
        publish({k:v for group in pool.map(lambda p:batch(*p),jobs()) for k,v in group.items()})
