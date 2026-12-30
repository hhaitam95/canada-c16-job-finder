"""Public role criteria only. Location must come from the vacancy location field."""
import re
from urllib.parse import urlsplit

PLACES = """Toronto|North York|Etobicoke|Scarborough|East York|York Region|Greater Toronto Area|GTA|Mississauga|Brampton|Caledon|Bolton|Oakville|Burlington|Milton|Halton Hills|Georgetown|Acton|Vaughan|Woodbridge|Concord|Thornhill|Maple|Markham|Unionville|Richmond Hill|Aurora|Newmarket|King City|King Township|East Gwillimbury|Georgina|Whitchurch[- ]Stouffville|Stouffville|Pickering|Ajax|Whitby|Oshawa|Clarington|Bowmanville|Uxbridge|Scugog|Port Perry|Brock Township"""
city = re.compile(r'\b('+PLACES+r')\b',re.I)
def gta(value):
    for part in re.split(r'[;|/\n]',value or ''):
        if re.search(r'\b(?:USA?|United States|British Columbia|Quebec|Vancouver|BC|QC|AB|Alberta|Nova Scotia|New Brunswick|United Kingdom|Australia|California|Massachusetts|Vermont|Colorado|Ohio|Minnesota|Washington|New York|England|Germany|India|France)\b',part,re.I) and not re.search(r'\b(?:ON|Ontario),? Canada\b',part,re.I):continue
        m=city.search(part)
        if not m:continue
        if re.search(r'\b(?:outside|except|excluding|non)[ -]+(?:of )?(?:the )?'+re.escape(m[0])+r'\b',part,re.I):continue
        if re.search(r'\b(?:NY|TX|NC|FL|GA|NJ|MD|PA|MI|IL|VT|WA|CO|OH|MA|MN|OR|CT|IN|VA|NH|WI)\b',part):continue
        tail=part[m.end():]
        if re.match(r'^\s*,?\s*(?!ON\b|CA\b|UKG\b)[A-Z]{2}\b',tail):continue
        if m[0].lower() in ('maple','acton','concord','georgetown','aurora','richmond hill','burlington','milton','ajax','king city','uxbridge') and not re.search(r'\b(ON|Ontario|Canada|GTA)\b',part,re.I) and part.strip().lower()!=m[0].lower():continue
        return m[0]
    return ''

direct=re.compile(r'\b(?:(?:product|platform|production|application[s]?|software|saas|technical|IT|user|systems?|technology|desktop|network|enterprise|integration|customer technical) support|support (?:engineer|analyst|technician)|help ?desk|service desk|technical help|soutien technique|assistance technique)\b',re.I)
related=re.compile(r'\b(?:technical (?:account manager|consultant|services|customer success)|implementation (?:specialist|consultant|analyst|engineer)|integration (?:consultant|specialist|engineer)|(?:business systems?|information systems?|IT|applications?|IT application|regulatory systems?) (?:technical )?(?:specialist|analyst|consultant)|customer (?:support|success)|client support|veeva|vault rim|pharmacovigilance systems|solutions? support)\b',re.I)
bridge=re.compile(r'\b(?:information technology (?:\(IT\) )?(?:specialist|analyst|technician)|network administrator|computer network technician|systems testing technician|software tester|database analyst|data warehouse analyst|data analyst\s*[-–—]\s*informatics and systems|IT technician)\b',re.I)
reject=re.compile(r'\b(?:team lead|lead, technical|crypto|derivatives|director|principal|staff engineer|head of|vp|vice president|intern(?:ship)?|co-op|architect|sales|product manager|field service|caregiver|personal support|family support|community support|support worker|operations support|trading support|investment support|hardware repair|executive support|administrative support|medical device|retail|nursing|construction|mortgage|legal support|decision support|customer success manager|clinical research associate|account executive|developer|scientist|VIE)\b|^\(US\)|support engineer in test',re.I)
tech={'SaaS','API','Data','Systems','Integration','Vault','Regulated'}
work={'Incidents','Diagnosis','Ownership'}
def classify(job,bank=False,body='',pre=False):
    title=job.get('title','')
    tags=set(job.get('signals') or [])
    if reject.search(title) or re.search(r'\bmanager\b',title,re.I) and not re.search('technical account manager',title,re.I):return
    if re.search(r'\b(?:mandarin|cantonese|spanish|japanese|korean|german|portuguese|italian)\b',title,re.I):return
    if job.get('permit') in ('Restricted','Declined') or tags & {'Stretch','Credential'}:return
    if re.search(r'\b(?:minimum(?: of)?|at least|must have|requires?)\s+(?:[5-9]|1\d)\+? years|\b[5-9]\+ years (?:of )?(?:professional |relevant |technical )?experience|(?:fluen\w*|proficien\w*) in (?:Mandarin|Spanish|German|Japanese) (?:required|mandatory)',body,re.I):return
    if bank and re.search(r'\bmercor\b',job.get('company',''),re.I):return
    if not bank and re.search(r'\b(?:technical account manager|field engineer|hardware support|desktop deployment|field technician)\b',title,re.I) and not (tags & {'Vault','API','SaaS','Integration'}):return
    if not bank and not pre and re.search(r'\b(?:customer success|customer support|client support)\b',title,re.I) and not (tags & {'Vault','API','SaaS','Integration','Data'} and tags & work):return
    if direct.search(title):
        if not bank and not pre and not (tags & (work|tech)):return
        return 'Direct'
    if related.search(title) and (pre or bank or (tags & tech and (tags & work or len(tags & tech)>=2))):return 'Transferable'
    if bank and bridge.search(title):return 'IT bridge'

def eligible(j,bank=False):
    u=urlsplit(j.get('url',''))
    if bank and (u.hostname not in ('www.jobbank.gc.ca','jobbank.gc.ca') or not re.fullmatch('/jobsearch/jobposting/[0-9]+',u.path)):return False
    return bool(u.scheme=='https' and u.hostname and j.get('company') and j.get('id') and gta(j.get('city')) and classify(j,bank))
