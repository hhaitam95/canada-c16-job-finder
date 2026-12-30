"""Public directories and recruiter evidence. Keep candidates separate from published matches."""
import json,re,datetime as dt
from pathlib import Path
from urllib.parse import urlsplit,urljoin,quote
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
from matching import gta

def load(path,default):
    return json.loads(Path(path).read_text()) if Path(path).exists() else default

def due(last,now,hours):
    try:return (now-dt.datetime.fromisoformat(last)).total_seconds()>=3600*hours
    except (ValueError,TypeError):return True

def companies(get,now):
    base=load('employers.json',{})
    state=load('discovery.json',{})
    if due(state.get('directory'),now,24):
        # Revisit the newest pages plus rotate through deeper directory pages.
        page=state.get('next',2)
        paths={}
        for p in [1,*range(page,page+4)]:
            try:
                doc=BeautifulSoup(get('https://builtintoronto.com/companies?page='+str(p)).content,'html.parser')
                for a in doc.select('a[href]'):
                    path=urlsplit(urljoin('https://builtintoronto.com',a['href']))
                    name=' '.join(a.stripped_strings)
                    if path.hostname=='builtintoronto.com' and re.fullmatch('/company/[a-zA-Z0-9_-]+/?',path.path) and 1<len(name)<85 and not re.search('view|jobs|profile|learn more',name,re.I):
                        paths.setdefault(path.path.rstrip('/'),name)
            except Exception as exc:print('Directory',p,type(exc).__name__)
        if paths:
            state.update(directory=now.isoformat(),next=page+4 if page<98 else 2)
            for key,name in paths.items():base.setdefault(key,name)
            Path('employers.json').write_text(json.dumps(base,ensure_ascii=False,indent=1)+'\n')
        else:print('::warning::No employer directory cards verified')
    return base,state

def smart(board,name,get,row,day):
    base='https://api.smartrecruiters.com/v1/companies/'+quote(board,safe='')+'/postings'
    offset=0
    rows=[]
    while True:
        page=get(f'{base}?country=ca&limit=100&offset={offset}').json()
        cards=page['content']
        if not cards:
            if offset<int(page['totalFound']):raise ValueError('incomplete page')
            break
        for j in cards:
            loc=j.get('location') or {}
            if loc.get('country','ca').lower()!='ca':continue
            city=loc.get('city','')+', '+(loc.get('region') or 'ON')
            uid=quote(str(j['id']),safe='')
            url='https://jobs.smartrecruiters.com/'+board+'/'+uid
            if not row(name,j['name'],city,url,source='SmartRecruiters'):continue
            full=get(base+'/'+uid).json()
            body=' '.join(str(v.get('text') or '') for v in full['jobAd']['sections'].values() if isinstance(v,dict))
            item=row(name,j['name'],city,full.get('postingUrl') or url,body,jid='sr-'+uid,source='SmartRecruiters')
            if item:
                item['posted']=day(j.get('releasedDate'))
                if day(full.get('validThrough')):item['until']=day(full['validThrough'])
                rows.append(item)
        offset+=len(cards)
        if offset>=int(page['totalFound']):break
        if not page.get('offset',offset-len(cards))==offset-len(cards):raise ValueError('pagination mismatch')
    return rows,offset

def agency_signals(body):
    route=re.search(r'francophone mobility|mobilit[ée] francophone|\bC16\b',body,re.I)
    international=re.search(r'international (?:talent|recruitment|staffing|candidates|workers|hiring)|foreign (?:talent|workers|recruitment)|overseas (?:applicants|recruitment|candidates)|recrutement international|travailleurs [ée]trangers|hiring internationally',body,re.I)
    recruiter=re.search(r'recruit(?:ment|ing|ers?)|staffing|placement agency|recrutement|recruter',body,re.I)
    if recruiter and (route or international):return 'C16 signal' if route else 'International'

def check_agency(x,get,now):
    url=x['url']
    host=urlsplit(url).hostname or ''
    if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}',host) or not url.startswith('https://') or 'linkedin.com' in host:return
    places=signal=place_url=signal_url=None
    root='https://'+host+'/'
    pages=list(dict.fromkeys([url,root]))
    extra=False
    for link in pages:
        try:
            r=get(link)
            if urlsplit(r.url).hostname.removeprefix('www.')!=host.removeprefix('www.'):continue
            s=BeautifulSoup(r.content,'html.parser')
            body=' '.join(s.stripped_strings)
            if len(body)<120:continue
            if not extra:
                for a in s.select('a[href]'):
                    dest=urlsplit(urljoin(root,a['href']))
                    if dest.scheme=='https' and dest.hostname==host and re.search(r'francophone-mobility|mobilite-francophone|international-recruitment|foreign-workers|toronto-office',dest.path,re.I):
                        extra=True
                        candidate='https://'+host+dest.path
                        if candidate not in pages:pages.append(candidate)
                        break
            location=gta_evidence(body)
            if location:places,place_url=location,link
            value=agency_signals(body)
            if value and signal!='C16 signal':signal,signal_url=value,link
            if places and signal=='C16 signal':break
        except Exception:continue
    if places and signal:
        return dict(x,permit=signal,gtaSource=place_url,recruitmentSource=signal_url,agencyChecked=now.date().isoformat(),gtaCity=places)

def gta_evidence(body):
    for line in re.split(r'[\n|•]|(?<=\.) ',body):
        match=re.search(r'\b(Toronto|Greater Toronto Area|GTA|Mississauga|Brampton|Markham|Vaughan|North York|Oakville|Richmond Hill|Scarborough|Etobicoke|Oshawa|Pickering|Ajax|Milton|Whitby|Burlington)\b',line,re.I)
        if match and not re.search('outside (?:of )?(?:the )?(?:GTA|Toronto)|not (?:in|serving) Toronto|not in major cities|outside major cities|Burlington,? VT',line,re.I):
            return match[0]

def agencies(get,now,state,live=True):
    saved={x['id']:x for x in state.get('agencies',[])}
    seeds=[x for x in load('agencies.json',[]) if not re.search(
        r'outside (?:the )?GTA|separate from Toronto|Northern Ontario talent pool|BC only|not serving Toronto',
        x.get('notes',''),re.I)]
    # Screen newly discovered staffing firms with the same geographic and
    # international recruitment evidence gates as the original directory.
    hosts={urlsplit(x['url']).hostname for x in seeds}
    for name,p in state.get('profiles',{}).items():
        site=p.get('website','')
        host=urlsplit(site).hostname
        if host and host not in hosts and re.search(r'\b(?:recruiting|recruitment|staffing)\b',p.get('industry',''),re.I):
            seeds.append(dict(id=site,url=site,company=name,kind='Agencies',title=name,notes='',agencyType='Recruitment'))
            hosts.add(host)
    if live and due(state.get('agencyRun'),now,0.8):
        with ThreadPoolExecutor(5) as pool:
            checked=list(pool.map(lambda x:check_agency(x,get,now),seeds))
        fresh={x['id']:x for x in checked if x}
        saved.update(fresh)
        state['agencyRun']=now.isoformat()
        state['agencyMatches']=len(fresh)
        if fresh:state['agencySuccess']=now.isoformat()
        if not fresh:print('::warning::No fresh agency matches. Retaining dated evidence only.')
    active={}
    for x in seeds:
        record=saved.get(x['id'],x)
        if x.get('agencyChecked','')>record.get('agencyChecked',''):record=x
        if not all(record.get(k) for k in ('agencyChecked','gtaSource','recruitmentSource','gtaCity')):continue
        if not gta(record['gtaCity']) or record.get('permit') not in ('Explicit pathway','C16 signal','International'):continue
        if not all(record[k].startswith('https://') for k in ('gtaSource','recruitmentSource')):continue
        try:age=(now.date()-dt.date.fromisoformat(record['agencyChecked'])).days
        except ValueError:continue
        if not 0<=age<=14:continue
        y={**record,**{k:x[k] for k in ('notes','license','company','title') if k in x}}
        active.setdefault(urlsplit(y['url']).hostname.removeprefix('www.'),y)
    state['agencies']=list(active.values())
    return [dict(y,license='ON unverified',notes=y.get('notes','')+' • '+y['gtaCity']+' • Public evidence '+y['agencyChecked']+'. Verify recruitment scope, current licence and fees. '+y['gtaSource']+' '+y['recruitmentSource']) for y in active.values()]
