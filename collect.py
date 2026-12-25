"""Public vacancy feeds only. Preserve the last snapshot for a failed board."""
import os,json,re,datetime,urllib.request
from pathlib import Path
boards={'air-tek':'Air-tek','numeris':'Numeris','chargelab-inc':'ChargeLab Inc.','tali-ai':'Tali AI','capintel':'CapIntel'}
path=Path('feed.json')
feed=json.loads(path.read_text()) if path.exists() else {}
cities='Toronto|Mississauga|Oakville|Brampton|Burlington|Markham|Vaughan|North York|Etobicoke|Richmond Hill|Scarborough'
def read(key,name):
    gh=key=='capintel'
    url=('https://boards-api.greenhouse.io/v1/boards/'+key+'/jobs?content=true' if gh else 'https://api.lever.co/v0/postings/'+key+'?mode=json')
    with urllib.request.urlopen(url,timeout=18) as res:
        data=json.load(res)
    rows=[]
    for job in data['jobs'] if gh else data:
        title=job['title' if gh else 'text']
        location=job['location']['name'] if gh else job['categories'].get('location','')
        match=re.search(cities,location or '',re.I)
        if not match or not re.search('support|service desk|implementation|application analyst|customer success|soutien|assistance|veeva',title,re.I): continue
        rows.append(dict(id=str(job['id']),company=name,title=title,city=match[0],salary='Unlisted',lang='Check French' if re.search('biling|french|français',title,re.I) else 'Review',url=job['absolute_url' if gh else 'hostedUrl'],permit='Unknown',notes='Found on the company job board. Verify requirements before applying.',fit='Review'))
    return rows, len(data["jobs"] if gh else data)
summary=["| Employer | Published | GTA matches |","|---|---:|---:|"]
success=0
for key,name in boards.items():
    try:
        rows,total=read(key,name)
        summary.append(f"| {name} | {total} | {len(rows)} |")
        feed[name]=dict(date=datetime.date.today().isoformat(),rows=rows,total=total)
        print(name,len(feed[name]['rows']))
        success+=1
    except Exception as exc:
        print('::warning::',name,exc)
        summary.append(f"| {name} | Failed | — |")
if os.getenv("GITHUB_STEP_SUMMARY"):
    Path(os.environ["GITHUB_STEP_SUMMARY"]).write_text("\n".join(summary)+"\n")
if not success: raise RuntimeError('No boards responded')
path.write_text(json.dumps(feed,indent=2,ensure_ascii=False)+'\n')
