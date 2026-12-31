"""Public role criteria only. Location must come from the vacancy location field."""
import re
from urllib.parse import urlsplit
from signals import stretch

PLACES = """Toronto|North York|Etobicoke|Scarborough|East York|York Region|Greater Toronto Area|GTA|Mississauga|Brampton|Caledon|Bolton|Oakville|Burlington|Milton|Halton Hills|Georgetown|Acton|Vaughan|Woodbridge|Concord|Thornhill|Maple|Markham|Unionville|Richmond Hill|Aurora|Newmarket|King City|King Township|East Gwillimbury|Georgina|Whitchurch[- ]Stouffville|Stouffville|Pickering|Ajax|Whitby|Oshawa|Clarington|Bowmanville|Uxbridge|Scugog|Port Perry|Brock Township"""
VANCOUVER_PLACES = """Metro Vancouver|Greater Vancouver Area|Greater Vancouver|Vancouver|Burnaby|Surrey|Richmond|New Westminster|North Vancouver|West Vancouver|Coquitlam|Port Coquitlam|Port Moody|Pitt Meadows|Maple Ridge|Langley|Langley Township|Township of Langley|Delta|White Rock|Anmore|Belcarra|Bowen Island|Lions Bay|Tsawwassen|Ladner|Aldergrove|Cloverdale|Fort Langley|GVRD"""
_CITIES = {name.lower(): (metro, name)
           for metro, names in [('Toronto', PLACES.replace('[- ]','-')), ('Vancouver', VANCOUVER_PLACES)]
           for name in names.split('|')}
_NAMES = '|'.join(map(re.escape, sorted(_CITIES, key=len, reverse=True)))
_CITY = re.compile(r'\b(' + _NAMES + r')\b', re.I)
_SPLIT = re.compile(r'[;|/\n•]|(?:,|&|\bor\b|\band\b)\s*(?=(?:' + _NAMES + r')\b)', re.I)
_OTHER = re.compile(r'\b(?:USA?|United States|Quebec|QC|AB|Alberta|Nova Scotia|New Brunswick|United Kingdom|UK|Australia|California|Massachusetts|Vermont|Colorado|Ohio|Minnesota|Washington|New York|England|Germany|India|France|Virginia|Texas|Georgia|Kentucky|Michigan|Illinois|South Africa|New Zealand)\b', re.I)
_EXCLUDED = re.compile(r'\b(?:outside|except|excluding|non)[ -]+(?:of )?(?:the )?$',re.I)

def _locations(value):
    text = re.sub(r'\bB\.C\.?', 'BC', value or '', flags=re.I)
    text = re.sub('Whitchurch Stouffville','Whitchurch-Stouffville',text,flags=re.I)
    for part in _SPLIT.split(text):
        m = _CITY.search(part)
        if not m or _OTHER.search(part) or _EXCLUDED.search(part[:m.start()]):
            continue
        metro, name = _CITIES[m[0].lower()]
        tail = part[m.end():]
        if re.match(r'^\s*[,(-]?\s*(?!ON\b|BC\b|CA\b)[A-Z]{2}\b',tail):
            continue
        if metro == 'Toronto':
            if re.search(r'\b(?:BC|British Columbia)\b',part,re.I):
                continue
            if name in ('Maple','Acton','Concord','Georgetown','Aurora','Richmond Hill','Burlington','Milton','Ajax','King City','Uxbridge') and not re.search(r'\b(ON|Ontario|Canada|GTA)\b',part,re.I) and part.strip().lower()!=name.lower():
                continue
        else:
            if re.search(r'\b(?:Ontario|Vancouver Island|Richmond Hill|Richmond West|Vancouver,? wa)\b',part,re.I) or re.match(r'\s*[,(-]?\s*on\b',tail,re.I):
                continue
            if name in ('Delta','Richmond','Surrey','Cloverdale','Langley') and part.strip().lower()!=name.lower() and not re.search(r'\b(?:BC|British Columbia|Canada|Vancouver)\b',part,re.I):
                continue
        yield metro, name

def gta(value):
    return next((name for metro,name in _locations(value) if metro == 'Toronto'), '')

def target_city(value):
    return next((name for _,name in _locations(value)), '')

def regions(value):
    return list(dict.fromkeys(metro for metro,_ in _locations(value)))

direct=re.compile(r'\b(?:(?:product|platform|production|application[s]?|software|saas|technical|IT|user|systems?|technology|desktop|network|enterprise|integration|customer technical|developer|API|cloud) support|support (?:engineer|analyst|technician)|help ?desk|service desk|technical help|soutien technique|assistance technique)\b',re.I)
related=re.compile(r'\b(?:technical (?:account manager|consultant|services|customer success)|implementation (?:specialist|consultant|analyst|engineer)|integration (?:consultant|specialist|engineer)|(?:business systems?|information systems?|IT|applications?|IT application|regulatory systems?) (?:technical )?(?:specialist|analyst|consultant)|customer (?:support|success)|client support|veeva|vault rim|pharmacovigilance systems|solutions? support|(?:technical|software|saas) onboarding (?:specialist|consultant)|(?:incident|problem) management (?:analyst|specialist)|(?:application|software|product|platform) (?:services|operations) (?:specialist|analyst)|support (?:specialist|consultant)|regulatory information management)\b',re.I)
bridge=re.compile(r'\b(?:information technology (?:\(IT\) )?(?:specialist|analyst|technician)|network administrator|computer network technician|systems testing technician|software tester|database analyst|data warehouse analyst|data analyst\s*[-–—]\s*informatics and systems|IT technician)\b',re.I)
reject=re.compile(r'\b(?:future opportunit(?:ies|y)|talent (?:community|pool|network)|expression of interest|team lead|lead, technical|support lead|lead (?:support|technical support)|staff (?:technical |customer )?support engineer|assembly technical support|SAP integration specialist(?= \(SAP PO\))|equipment parts|auto parts (?:specialist|technician)|mainframe|crypto|derivatives|director|principal|staff engineer|head of|vp|vice president|intern(?:ship)?|co-op|architect|sales|product manager|field service|caregiver|personal support|family support|community support|support worker|operations support|trading support|investment support|hardware repair|executive support|administrative support|medical device|retail|nursing|construction|mortgage|legal support|decision support|customer success manager|clinical research associate|account executive|developer(?! support)|scientist|VIE)\b|^\(US\)|support engineer in test',re.I)
tech={'SaaS','API','Data','Systems','Integration','Vault','Regulated'}
work={'Incidents','Diagnosis','Ownership'}
def classify(job,bank=False,body='',pre=False):
    title=job.get('title','')
    tags=set(job.get('signals') or [])
    if reject.search(title) or re.search(r'\bmanager\b',title,re.I) and not re.search('technical account manager',title,re.I):return
    if re.search(r'\b(?:mandarin|cantonese|spanish|japanese|korean|german|portuguese|italian)\b',title,re.I):return
    if job.get('permit') in ('Restricted','Declined') or tags & {'Stretch','Credential'}:return
    if stretch(body) or re.search(r'(?:fluen\w*|proficien\w*) in (?:Mandarin|Spanish|German|Japanese) (?:required|mandatory)',body,re.I):return
    if bank and re.search(r'\bmercor\b',job.get('company',''),re.I):return
    if not bank and re.search(r'\b(?:technical account manager|field engineer|hardware support|desktop deployment|field technician)\b',title,re.I) and not (tags & {'Vault','API','SaaS','Integration'}):return
    if not bank and not pre and re.search(r'\b(?:customer success|customer support|client support)\b',title,re.I) and not (tags & {'Vault','API','SaaS','Integration','Data'} and tags & work):return
    if direct.search(title):
        if not bank and not pre and not (tags & (work|tech)):return
        return 'Direct'
    if related.search(title):
        # Generic support and operations titles need evidence of technical work
        # even on Job Bank. Let the collector inspect details before deciding.
        generic = re.search(r'\b(?:support (?:specialist|consultant)|(?:product|platform) operations (?:specialist|analyst))\b', title, re.I)
        if pre or (bank and not generic) or (tags & tech and (tags & work or len(tags & tech)>=2)):return 'Transferable'
    if bank and bridge.search(title):return 'IT bridge'

def eligible(j,bank=False):
    u=urlsplit(j.get('url',''))
    if bank and (u.hostname not in ('www.jobbank.gc.ca','jobbank.gc.ca') or not re.fullmatch('/jobsearch/jobposting/[0-9]+',u.path)):return False
    return bool(u.scheme=='https' and u.hostname and j.get('company') and j.get('id') and target_city(j.get('city')) and classify(j,bank))
