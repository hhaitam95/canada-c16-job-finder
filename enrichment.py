"""Public vacancy and organization metadata. Avoid inferring HQ from vacancy city."""
import re,datetime as dt
from urllib.parse import urlsplit
from concurrent.futures import ThreadPoolExecutor
from bs4 import BeautifulSoup
from discovery import due

def origin(url):
    try:
        u=urlsplit(str(url))
        host=u.hostname or ''
        if u.scheme in ('http','https') and re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}',host) and not re.search(r'(?:^|\.)(?:jobbank\.gc\.ca|linkedin\.com|facebook\.com|indeed\.com|lever\.co|greenhouse\.io|ashbyhq\.com|myworkdayjobs\.com|builtintoronto\.com|builtinvancouver\.org|google\.com)$',host):
            return 'https://'+host
    except ValueError:pass
    return ''

def bank_fields(doc,body,job):
    out={}
    for link in doc.select('main a.external[href]'):
        if job.get('company') and job['company'].casefold() in link.get_text(' ',strip=True).casefold():
            website=origin(link['href'])
            if website:out['companyWebsite']=website
            break
    m=re.search(r'Salary\s+\$\s*([\d,.]+)(?:\s+to\s+\$?\s*([\d,.]+))?\s+(?:HOUR\s+)?hourly\s*/\s*(\d+(?:\.\d+)?)(?:\s+to\s+(\d+(?:\.\d+)?))? hours per week',body,re.I)
    if m:
        lo,hi,h1,h2=m.groups()
        if 0<float(h1)<=float(h2 or h1)<=80:
            out['salary']='$'+lo+(' – $'+hi if hi else '')+'/hr · '+h1+('–'+h2 if h2 else '')+' hours/week'
    return out

def pay(data,unit,currency):
    if str(currency).upper()!='CAD' or str(unit).lower() not in ('year','yearly','annual','hour','hourly'):return {}
    lo=data.get('minValue',data.get('min',data.get('value')))
    hi=data.get('maxValue',data.get('max',lo))
    if not all(isinstance(v,(float,int)) and v>0 for v in (lo,hi)) or hi<lo:return {}
    return {'salary':f'${lo:,}'+(f' – ${hi:,}' if hi!=lo else '')+('/hr' if 'hour' in unit.lower() else '/year')}

def ats_fields(j):
    d=j.get('salaryRange') or {}
    return pay(d,d.get('interval'),d.get('currency')) if isinstance(d,dict) else {}

def structured_fields(entry):
    out={}
    salary=entry.get('baseSalary') or {}
    if isinstance(salary,dict) and isinstance(salary.get('value'),dict):
        out.update(pay(salary['value'],salary['value'].get('unitText'),salary.get('currency')))
    org=entry.get('hiringOrganization') or {}
    if isinstance(org,dict):
        site=origin(org.get('sameAs') or org.get('url'))
        if site:out['companyWebsite']=site
        if isinstance(org.get('industry'),str):out['companyIndustry']=org['industry'][:100]
    return out

def profile(path,get):
    west=path.startswith('https://builtinvancouver.org/company/')
    if west:path=urlsplit(path).path
    if not re.fullmatch('/company/[a-zA-Z0-9_-]+',path):return {}
    url=('https://builtinvancouver.org' if west else 'https://builtintoronto.com')+path
    doc=BeautifulSoup(get(url).content,'html.parser')
    canonical=doc.select_one('link[rel=canonical]')
    if not canonical or urlsplit(canonical.get('href','')).path.rstrip('/')!=path:return {}
    out={'profileSource':url}
    site=next((origin(a['href']) for a in doc.select('a[href]') if a.get_text(strip=True)=='View Website'),'')
    if site:out['website']=site
    industries=list(dict.fromkeys(a.get_text(' ',strip=True) for a in doc.select('a[href^="/companies/type/"] .industry')))
    if industries:out['industry']=', '.join(industries[:3])
    # Only an explicit headquarters label is evidence of HQ.
    for node in doc.select('dt,th'):
        if node.get_text(strip=True).lower().rstrip(':') in ('headquarters','global headquarters','hq'):
            value=node.find_next_sibling(['dd','td'])
            if value and 1<len(value.get_text(strip=True))<90:out['hq']=value.get_text(' ',strip=True)
    for label in doc.select('.office-name > span'):
        if label.get_text(strip=True).lower() in ('hq','headquarters','global headquarters'):
            city=label.find_next_sibling('span')
            if city and 1<len(city.get_text(strip=True))<90:
                out['hq']=city.get_text(strip=True)
                break
    return out if len(out)>1 else {}

def enrich(output,state,get,stamp):
    from discovery import load
    import base64
    directory=load('employers.json',{})
    companies=state.setdefault('profiles',{})
    intake=output['GTA intake']
    jobs=intake['official']+intake['indexed']+[j for g in output.values() for j in g.get('rows',[])]
    targets={j['company'] for j in jobs}
    candidates=[(path,name) for path,name in directory.items() if isinstance(name,str)]
    candidates.sort(key=lambda t:(t[1] not in targets,companies.get(t[1],{}).get('attempt','')))
    pending=[t for t in candidates if companies.get(t[1],{}).get('version')!=2 or due(companies.get(t[1],{}).get('attempt'),stamp,168 if companies.get(t[1],{}).get('website') else 24)][:32]
    def lookup(pair):
        try:return profile(pair[0],get)
        except Exception:return {}
    with ThreadPoolExecutor(4) as pool:
        for (_,name),fields in zip(pending,pool.map(lookup,pending)):
            record=companies.setdefault(name,{})
            record.update(attempt=stamp.isoformat(),version=2)
            if fields:record.update(fields,checked=stamp.date().isoformat())
    profiles={k:{a:b for a,b in v.items() if a not in ('attempt','version')} for k,v in companies.items() if v.get('checked')}
    for j in jobs:
        p=profiles.setdefault(j['company'],{})
        for k,field in [('companyWebsite','website'),('companyIndustry','industry'),('companyHQ','hq')]:
            if j.get(k):p.setdefault(field,j[k])
            elif p.get(field):j[k]=p[field]
    intake['profiles']={k:v for k,v in profiles.items() if v}
    # Cache small raster icons only. The image service receives a public hostname only.
    icons=state.setdefault('icons',{})
    hosts=[]
    # Refresh the existing curated domain mappings as well as discovered sites.
    from pathlib import Path
    html=Path('index.html').read_text() if Path('index.html').exists() else ''
    mapping=re.search(r'for\(const pair of `([^`]+)`',html)
    known=[pair.split(':',1)[1] for pair in mapping[1].split('|') if ':' in pair] if mapping else []
    for site in [j.get('companyWebsite') for j in jobs]+[a['url'] for a in intake['agencies']]+[p.get('website') for p in profiles.values()]:
        if origin(site):hosts.append(urlsplit(origin(site)).hostname)
    hosts.extend(h for h in known if origin('https://'+h))
    def icon(host):
        try:
            r=get('https://www.google.com/s2/favicons?sz=64&domain='+host)
            if r.content.startswith(b'\x89PNG\r\n\x1a\n') and len(r.content)<=12288:
                return base64.b64encode(r.content).decode('ascii')
        except Exception:pass
    pending=[h for h in dict.fromkeys(hosts) if due(icons.get(h,{}).get('attempt'),stamp,336 if icons.get(h,{}).get('png') else 24)][:40]
    with ThreadPoolExecutor(4) as pool:
        for host,png in zip(pending,pool.map(icon,pending)):
            record=icons.setdefault(host,{})
            record['attempt']=stamp.isoformat()
            if png:record.update(png=png,checked=stamp.date().isoformat())
    # Keep the feed small enough for GitHub's contents endpoint.
    intake['icons']={}
    budget=290000
    for host in dict.fromkeys(hosts):
        png=icons.get(host,{}).get('png')
        if png and len(png)<=budget:
            intake['icons'][host]=png
            budget-=len(png)
    intake['profileAttempts']=len([v for v in companies.values() if v.get('attempt')==stamp.isoformat()])
    intake['iconAttempts']=len(pending)
