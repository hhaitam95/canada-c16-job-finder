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
            city=', '.join(filter(None,[loc.get('city'),loc.get('region'),'Canada']))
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
    # French employer mobility pages may describe concrete relocation support
    # without using the term recruitment. Neither signal is proof of C16.
    if re.search(r'votre visa.{0,100}pris en charge',body,re.I) and re.search(r'rejoindre.{0,60}canada',body,re.I):
        return 'International'
    if re.search('international mobility',body,re.I) and re.search(r'(?:job offers|open positions|vacancies)',body,re.I):
        return 'International'

# Public office or service evidence. Do not infer either market from a
# province, a licence, or a national recruiting claim alone.
_AGENCY_CITIES={
    'Toronto':r'Greater Toronto Area|Toronto|GTA|Mississauga|Brampton|Markham|Vaughan|North York|Oakville|Richmond Hill|Scarborough|Etobicoke|Oshawa|Pickering|Ajax|Milton|Whitby|Burlington|Caledon|Halton Hills|Clarington|Newmarket|Thornhill|East York|York Region|Stouffville|Aurora|Woodbridge|Bolton|Georgetown|King City|Concord|East Gwillimbury|Georgina|Uxbridge|Scugog|Brock Township',
    'Vancouver':r'(?:Greater |Metro |North |West |City of )?Vancouver|Burnaby|Coquitlam|Port Coquitlam|New Westminster|Port Moody|Pitt Meadows|Maple Ridge|White Rock|Surrey|Richmond(?! Hill)|Langley|Delta|Tsawwassen|Bowen Island|Anmore|Belcarra|Lions Bay'
}
_AGENCY_PATTERNS={k:re.compile(r'\b('+v+r')\b',re.I) for k,v in _AGENCY_CITIES.items()}

def agency_places(body):
    places={}
    for line in re.split(r'[\n|•]|(?<=\.) ',body):
        for region,pattern in _AGENCY_PATTERNS.items():
            if region in places:continue
            for match in pattern.finditer(line):
                city=match[0]
                before,after=line[:match.start()],line[match.end():]
                if re.search(r'(?:outside|except|excluding|separate from|not(?: (?:in|serving|covering))?|do not serve) (?:of )?(?:the )?$',before,re.I):continue
                if re.match(r'\s*,?\s*(?:Island|Washington|WA|USA?|Ohio|OH|Virginia|VA|California|CA USA|United Kingdom|UK|England|Vermont|VT|Massachusetts|MA|New Jersey|NJ|Texas|TX)\b',after,re.I):continue
                if region=='Vancouver':
                    if re.match(r'\s*,?\s*(?:ON|Ontario)\b',after,re.I):continue
                    if city.lower() in ('surrey','richmond','langley','delta','white rock') and not re.search(r'\b(?:B\.?C\.?|British Columbia|Canada|Vancouver)\b',line,re.I):continue
                elif re.match(r'\s*,?\s*(?:BC|British Columbia)\b',after,re.I):continue
                elif city.lower() in ('aurora','concord','bolton','georgetown','woodbridge','king city','uxbridge','milton','burlington','ajax') and not re.search(r'\b(?:ON|Ontario|Canada|GTA|Toronto)\b',line):continue
                places[region]=city
                break
    return places

def gta_evidence(body):
    return agency_places(body).get('Toronto')

def check_agency(x,get,now):
    url=x['url']
    host=(urlsplit(url).hostname or '').removeprefix('www.')
    if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}',host) or not url.startswith('https://') or 'linkedin.com' in host:return
    places,sources={},{}
    signal=signal_url=None
    root='https://'+urlsplit(url).hostname+'/'
    pages=list(dict.fromkeys([url,root]))
    # Revisit the precise office and recruitment evidence even when a redesign
    # removes internal links. Never follow a seed to an unrelated host.
    for field in ('gtaSource','recruitmentSource'):
        candidate=x.get(field) or ''
        dest=urlsplit(candidate)
        if dest.scheme=='https' and dest.netloc.removeprefix('www.')==host and candidate not in pages:
            pages.append(candidate)
    # Bound follow-up requests. One office page for each market and one
    # shared directory and recruitment page can supplement the landing page.
    links={}
    for link in pages:
        try:
            r=get(link)
            if (urlsplit(r.url).hostname or '').removeprefix('www.')!=host or not r.url.startswith('https://'):continue
            s=BeautifulSoup(r.content,'html.parser')
            body=' '.join(s.stripped_strings)
            if len(body)<120:continue
            for a in s.select('a[href]'):
                dest=urlsplit(urljoin(r.url,a['href']))
                if dest.scheme!='https' or (dest.hostname or '').removeprefix('www.')!=host:continue
                for key,pattern in [('route','francophone-mobility|mobilite-francophone|international-recruitment|foreign-workers'),('offices',r'/(?:contact(?:-us)?|locations|offices)/?$'),('Toronto','toronto'),('Vancouver','vancouver')]:
                    if key not in links and re.search(pattern,dest.path,re.I):
                        candidate='https://'+dest.hostname+dest.path
                        links[key]=candidate
                        if candidate not in pages:pages.append(candidate)
                        break
            for region,city in agency_places(body).items():
                places.setdefault(region,city)
                sources.setdefault(region,r.url)
            value=agency_signals(body)
            if value and signal!='C16 signal':signal,signal_url=value,r.url
            if len(places)==2 and signal=='C16 signal':break
        except Exception:continue
    if places and signal:
        primary=next(iter(places))
        return dict(x,permit=signal,gtaSource=sources[primary],recruitmentSource=signal_url,agencyChecked=now.date().isoformat(),
                    gtaCity=places[primary],regions=list(places),regionCities=places,regionSources=sources)

def agencies(get,now,state,live=True):
    saved={x['id']:x for x in state.get('agencies',[])}
    seeds=load('agencies.json',[])
    history={x['id']:x for x in state.get('agencyHistory',[])+seeds}
    hosts={urlsplit(x['url']).hostname.removeprefix('www.') for x in seeds}
    for name,p in state.get('profiles',{}).items():
        site=p.get('website') or ''
        host=(urlsplit(site).hostname or '').removeprefix('www.')
        if host and host not in hosts and re.search(r'\b(?:recruiting|recruitment|staffing)\b',p.get('industry') or '',re.I):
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
    history.update(saved)
    for x in seeds:
        record=saved.get(x['id'],x)
        if x.get('agencyChecked','')>record.get('agencyChecked',''):record=x
        if not all(record.get(k) for k in ('agencyChecked','gtaSource','recruitmentSource','gtaCity')):continue
        if record.get('permit') not in ('Explicit pathway','C16 signal','International'):continue
        if not all(record[k].startswith('https://') for k in ('gtaSource','recruitmentSource')):continue
        try:age=(now.date()-dt.date.fromisoformat(record['agencyChecked'])).days
        except ValueError:continue
        if not 0<=age<=14:continue
        y={**record,**{k:x[k] for k in ('notes','company','title') if k in x}}
        cities=y.get('regionCities') or agency_places(y['gtaCity'])
        sources=y.get('regionSources') or {r:y['gtaSource'] for r in cities}
        regions=[r for r in cities if r in _AGENCY_PATTERNS and _AGENCY_PATTERNS[r].fullmatch(cities[r]) and sources.get(r,'').startswith('https://')]
        if re.search(r'outside (?:the )?GTA|separate from Toronto|Northern Ontario talent pool|BC only|not serving Toronto',y.get('notes',''),re.I):
            regions=[r for r in regions if r!='Toronto']
        if not regions:continue
        y.update(regions=regions,gtaCity=cities[regions[0]],gtaSource=sources[regions[0]],
                 regionCities={r:cities[r] for r in regions},regionSources={r:sources[r] for r in regions},
                 license=('ON/BC' if len(regions)>1 else 'ON' if 'Toronto' in regions else 'BC')+' unverified')
        active.setdefault(urlsplit(y['url']).hostname.removeprefix('www.'),y)
        history.pop(y['id'],None)
    state['agencyHistory']=list(history.values())
    state['agencies']=list(active.values())
    return [dict(y,notes=y.get('notes','')+' • '+', '.join(y['regionCities'].values())+' • Public evidence '+y['agencyChecked']+'. Verify recruitment scope, current licence and fees. '+' '.join(dict.fromkeys([*y['regionSources'].values(),y['recruitmentSource']]))) for y in active.values()]
