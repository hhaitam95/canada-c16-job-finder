"""Conservative public posting signals. Never store raw forms or responses."""
import re

PATTERNS = {
    'SaaS': r'\bsaas\b|enterprise software|cloud platform',
    'API': r'\bapis?\b|restful|postman|webhooks?',
    'Data': r'\bsql\b|mysql|postgres|\bdatabases?\b|\b(?:data|database|sql|vql) queries\b|\bvql\b|pl/sql',
    'Systems': r'\blinux\b|\blogs\b|networking|windows server',
    'Integration': r'\bintegrations?\b|oauth|saml|authentication|\bsso\b',
    'Diagnosis': r'troubleshoot|debug|diagnos|root cause|research and implement solutions|reproduce (?:bugs|defects)',
    'Regulated': r'life sciences|pharma|regulatory affairs|pharmacovigilance',
    'Vault': r'\bveeva\b|vault rim|regulatory information management',
    'Incidents': r'incident|escalat|outage|root cause|triage|problem management',
    'Ownership': r'case management|tickets?|zendesk|customer communication|\bslas?\b',
    'Credential': (r'\b(?:ccna|cissp|pmp|cpa|itil|microsoft sql)(?: certification)? (?:is )?(?:mandatory|required)\b|'
                   r'certificates, licen[cs]es, memberships, and courses\s*:?\s*'
                   r'(?:microsoft sql certification|ccna|cissp|pmp|itil)\b(?! (?:is )?(?:an asset|optional|preferred))'),
    'Support': r'application support|product support|technical support|software support|support engineer',
}

# A range such as 2-6 years includes an applicant with three years. Only
# evaluate the lower bound. Keep this check identical for cards and details.
_EXPERIENCE = re.compile(
    r'\b(?P<mandatory>minimum(?: of)? |at least |must have |requires? )?'
    r'(?P<lo>\d{1,2})(?P<plus>\+)?(?:\s*(?:to|[-–—])\s*\d{1,2})? years?\b'
    r'(?P<experience> (?:of )?(?:relevant |professional |technical |related |industry |work |IT |support )*experience)?', re.I)

def stretch(body):
    # These are specialist prerequisites, not a passing mention of an ERP
    # or electrical client. Do not penalize common tools or a customer's sector.
    if re.search(r'\b(?:expert depth in (?:at least )?(?:two|[2-9]) SuccessFactors modules|'
                 r'extensive electrical engineering experience on (?:PCS|transformer))\b',body,re.I):
        return True
    for match in _EXPERIENCE.finditer(body):
        years = int(match['lo'])
        in_role=match['plus'] and re.match(r' in (?:a |an )?(?:team responsible for|technical support role|support role|similar role)\b',
                                             body[match.end():],re.I)
        if years >= 5 and (match['mandatory'] or in_role or
                (match['experience'] and (match['plus'] or years >= 6))):
            return True
    return False

def signals(title, body):
    body = ' '.join(body.split())
    full = title + '. ' + body
    tags = [key for key, pattern in PATTERNS.items() if re.search(pattern, full, re.I)]
    if stretch(body):tags.append('Stretch')
    french = 'Unknown'
    optional = 0
    for line in re.split(r'[.!?\n]', full):
        if re.search(r"even cooler if|nice.to.haves?|bonus points|it would be great if|preferred qualifications", line, re.I):
            optional = 4
        elif re.search(r"minimum qualifications|requirements|must have|what you.ll bring", line, re.I):
            optional = 0
        elif optional:
            optional -= 1
        if not re.search(r'french|français', line, re.I):
            continue
        if (optional and not re.search(r'mandatory|must|requir(?:e|ed)',line,re.I)) or re.search(r'asset|bonus|nice.to.have|a plus|un atout|optional|not (?:required|mandatory)|not a requirement', line, re.I):
            if french != 'Preferred':french = 'Asset'
        elif re.search('prefer|desirable|souhait', line, re.I):
            french = 'Preferred'
        elif re.search('must|required|mandatory|fluency|fluent|biling|obligatoire', line, re.I):
            french = 'Required'
            break
        elif french == 'Unknown':
            french = 'Unclear'
    if french == 'Unknown' and re.search(r'English.only\b', full, re.I):
        french = 'English only'
    out = {'signals': tags, 'language': french}
    for pattern, level, reason in [
        (r'\b(?:must|are required to) (?:already |currently )?'
         r'(?:have (?:a )?(?:valid |existing )?Canadian work (?:authorization|permit)|'
         r'be (?:legally )?(?:authori[zs]ed|eligible|entitled) to work in Canada|'
         r'(?:have|possess|hold) (?:the )?(?:legal )?right to work in Canada|'
         r'(?:possess|hold|have) (?:a )?(?:valid )?(?:Canadian )?work permit|'
         r'be (?:a )?(?:Canadian citizen|permanent resident of Canada)|'
         r'reside in Canada|be (?:based|located|living) in Canada)\b|'
         r'must (?:already|currently) (?:reside|live|be based) in (?:the )?(?:Toronto|Vancouver|GTA|Greater Toronto|Metro Vancouver)\b|'
         r'only (?:consider(?:ing)?|accept(?:ing)?)(?: applications from)? (?:applicants|candidates) '
         r'(?:who )?(?:currently )?(?:live|reside) in Canada|'
         r'only (?:consider(?:ing)?|accept(?:ing)?)(?: applications from)? (?:applicants|candidates) '
         r'(?:who are )?(?:already |currently )?(?:legally )?(?:authori[sz]ed|eligible) to work in Canada|'
         r'do not apply if you are not authorized|work eligibility: legally entitled to work in canada|'
         r'current work authorization for canada is required|canadian work authorization is a precondition',
         'Restricted', 'Posting requires existing eligibility or residence.'),
        (r'(?:visa|work permit|immigration) sponsorship (?:is )?(?:unavailable|not (?:provided|offered|available))|'
         r'work (?:legally )?in Canada without (?:the need for )?(?:visa |immigration |employment |employer )?sponsorship\b(?!\s*\?)|'
         r"(?:will not|won['’]t|do not|does not) sponsor (?:visa|work permit|applicants|candidates)|"
         r'(?:cannot|(?:will|do|does) not) (?:provide|offer) (?:visa |work permit |immigration(?:-related)? )?sponsorship|'
         r'\bno (?:visa |immigration )?sponsorship|(?:unable|not able) to (?:provide )?sponsor|'
         r'not (?:currently )?sponsoring (?:visa|work permit|immigration)\b|'
         r'cannot sponsor|sponsorship is not available|sponsorship: no',
         'Restricted', 'Posting excludes sponsorship. Check any exception directly.'),
        (r'with or without a valid Canadian work permit|we welcome applications from (?:candidates outside Canada|international applicants)', 'International', 'Posting explicitly welcomes international applicants.'),
        (r'(?:authori[zs]ed|eligible|entitled|right) to work (?:in|at) (?:Canada|the (?:stated )?(?:region|location|country))|'
         r'require (?:visa |employment |immigration )?sponsorship|without (?:visa |employment |immigration |employer )?sponsorship|'
         r'(?:sponsor you for a work permit|sponsorship would you require)', 'Screening', 'Posting mentions work authorization or sponsorship.'),
    ]:
        if re.search(pattern, body, re.I):
            out.update(permit=level, reason=reason)
            break
    if out.get('permit')!='Restricted' and re.search(r'(?:we (?:support|offer)|employer (?:supports|offers)) (?:the )?(?:francophone mobility|mobilité francophone)',body,re.I):
        out.update(permit='Potential',reason='Posting mentions employer support for Francophone Mobility. Verify this vacancy.')
    return out
