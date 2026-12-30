"""Conservative public posting signals. Never store raw forms or responses."""
import re

PATTERNS = {
    'SaaS': r'\bsaas\b|enterprise software|cloud platform',
    'API': r'\bapis?\b|restful|postman|webhooks?',
    'Data': r'\bsql\b|mysql|postgres|database|queries|\bvql\b|pl/sql',
    'Systems': r'\blinux\b|\blogs\b|networking|windows server',
    'Integration': r'integration|oauth|saml|authentication|\bsso\b',
    'Diagnosis': r'troubleshoot|debug|diagnos|root cause|research and implement solutions|reproduce (?:bugs|defects)',
    'Regulated': r'life sciences|pharma|regulatory affairs|pharmacovigilance',
    'Vault': r'\bveeva\b|vault rim|regulatory information management',
    'Incidents': r'incident|escalat|outage|root cause|triage|problem management',
    'Ownership': r'case management|tickets?|zendesk|customer communication|\bslas?\b',
    'Stretch': r'\b(?:[6-9]|1\d)\+? years? (?:of )?(?:relevant |professional |technical )?experience',
    'Credential': r'(?:ccna|cissp|pmp|cpa|itil)(?: certification)? (?:is )?(?:mandatory|required)',
    'Support': r'application support|product support|technical support|software support|support engineer',
}

def signals(title, body):
    full = title + '. ' + body
    tags = [key for key, pattern in PATTERNS.items() if re.search(pattern, full, re.I)]
    french = 'Unknown'
    for line in re.split(r'[.!?\n]', full):
        if not re.search(r'french|français', line, re.I):
            continue
        if re.search('asset|bonus|nice.to.have|a plus|un atout', line, re.I):
            french = 'Asset'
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
        (r'\b(?:must|are required to) (?:already |currently )?(?:have (?:valid |existing )?(?:Canadian work (?:authorization|permit))|be (?:legally )?(?:authori[zs]ed|eligible) to work in Canada|reside in Canada)|do not apply if you are not authorized|legally entitled to work in Canada[.]|work eligibility: legally entitled to work in canada|current work authorization for canada is required|canadian work authorization is a precondition', 'Restricted', 'Posting requires existing eligibility or residence.'),
        (r'cannot (?:provide|offer) (?:visa |work permit )?sponsorship|must (?:already )?be (?:based|located|living) in Canada|must (?:already )?(?:possess|hold|have) (?:a )?(?:valid )?(?:Canadian )?work permit|no (?:visa |immigration )?sponsorship|(?:unable|not able) to (?:provide )?sponsor|cannot sponsor|(?:will|do|does) not (?:offer|provide) (?:visa |immigration(?:-related)? )?sponsorship|sponsorship is not available|sponsorship: no', 'Restricted', 'Posting excludes sponsorship. Check any exception directly.'),
        (r'with or without a valid Canadian work permit|we welcome applications from (?:candidates outside Canada|international applicants)', 'International', 'Posting explicitly welcomes international applicants.'),
        (r'(?:authori[zs]ed|eligible|entitled) to work in Canada|require (?:visa |immigration )?sponsorship|without (?:visa )?sponsorship', 'Screening', 'Posting mentions work authorization or sponsorship.'),
    ]:
        if re.search(pattern, body, re.I):
            out.update(permit=level, reason=reason)
            break
    if out.get('permit')!='Restricted' and re.search(r'(?:we (?:support|offer)|employer (?:supports|offers)) (?:the )?(?:francophone mobility|mobilité francophone)',body,re.I):
        out.update(permit='Potential',reason='Posting mentions employer support for Francophone Mobility. Verify this vacancy.')
    return out
