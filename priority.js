// Public evidence and private records stay separate. No write requests.
let research={}
function assess(x){
 const r=research[x.packetKey||x.id]||{},d=info(x)
 const recent=age(r.date)<=14
 const source=x.channel==='Job Bank'&&x.bankEligibility==='International'?x:recent&&r.permit&&(x.permit!=='Restricted'||r.permit==='Restricted')?r:x
 x.proof={reason:source.reason||'No explicit hiring policy verified. Check the original listing.',url:source.url,date:source===r?r.date:x.bankEligibilityChecked||x.checked}
 x.check=r.check||''
 x.permit=source.permit||'Unknown'
 const f=x.language&&x.language!=='Unknown'?x.language:recent?r.language:null
 x.lang=f&&f!=='Unknown'?f:({Fluent:'Required',Required:'Required',Preferred:'Preferred','Check French':'Unclear'}[x.lang]||'Unknown')
 let tags=new Set(x.signals?.length?x.signals:recent?r.signals||[]:[])
 const t=x.title,parts=[]
 const add=(n,s)=>{if(n)parts.push([n,s])}
 const direct=x.matchTier==='Direct'||/technical support|product support|application support|software support|support engineer|soutien technique|production support|user support|service desk/i.test(t)
 const vault=tags.has('Vault')||/veeva|vault rim|regulatory information management/i.test(t)
 add(direct||vault?20:tags.has('SaaS')||tags.has('Support')?15:/support|implementation|service desk|analyst|integration/i.test(t)?10:0,'Software / support alignment')
 const skills=['API','Data','Systems','Integration','Diagnosis'].filter(v=>tags.has(v))
 add(Math.min(20,skills.length*5),skills.join(', '))
 add(vault?15:tags.has('Regulated')?10:0,'Vault / regulated software')
 const lead=/manager|director|principal|head of|vp,|staff engineer/i.test(t)
 add(lead||tags.has('Stretch')?-10:/senior|lead\b/i.test(t)?6:15,lead||tags.has('Stretch')?'Seniority gap':'Seniority estimate')
 add(({Required:15,Preferred:15,Asset:12})[x.lang],'French '+x.lang.toLowerCase())
 add(5*(+tags.has('Incidents') + +tags.has('Ownership')),'Incident / case ownership')
 add(/toronto|gta|remote canada|mississauga|oakville|brampton|markham|vaughan|concord|etobicoke|richmond hill|scarborough|north york|burlington|waterloo|pickering|ajax/i.test(x.city)?5:0,'Location')
 if(tags.has('Credential'))add(-15,'Check mandatory credential')
 if(/simulation|hardware design|sales engineer|account executive/i.test(t))add(-15,'Specialization gap')
 x.score=Math.min(100,Math.max(0,parts.reduce((s,p)=>s+p[0],0)))
 x.parts=parts
 x.fit=x.score>=55||vault&&x.score>=45?'High':x.score>=35?'Medium':'Review'
 x.category=vault?'Vault / RIM':direct?'Technical support':/implementation|integration/i.test(t)?'Implementation':/desk|helpdesk/i.test(t)?'Service desk':'Other'
 x.blocked=!!(x.check||lead||tags.has('Stretch')||tags.has('Credential')||['Restricted','Declined'].includes(x.permit)||['Restricted','Declined'].includes(d.permit)||packets.jobs?.[x.packetKey||x.id]?.restricted)
 const rights=d.permit||x.permit
 const days=(Date.parse(x.until)-Date.parse(localDay()))/86400000
 x.rank=x.score+(['C16 confirmed','Confirmed'].includes(rights)?25:rights==='International'?16:rights==='Potential'?5:0)+(days<=7?8:0)+(vault?8:0)
 return x
}
// Ranking prioritizes credible access from abroad, not predicted hiring probability.
const jobBankAbroad=x=>x.channel==='Job Bank'&&!x.archived&&bankEligible(x)
function priorityTier(x){
 if(x.archived||life(x)==='Closed'||applied(x)||status(x)==='Ignored'||['Restricted','Declined'].includes(x.permit)||['Restricted','Declined'].includes(info(x).permit))return 3
 if(jobBankAbroad(x))return 0
 if(['Required','Preferred','Asset'].includes(x.lang))return 1
 return 2
}
const eligible=x=>life(x)==='Active'&&!applied(x)&&status(x)!=='Ignored'&&!x.blocked
function details(x){
 const d=info(x),p=x.proof||{}
 return '<section class="advice"><b>'+x.score+'/100 · '+esc(x.category)+'</b><p>'+x.parts.map(([n,s])=>esc(s)+' '+(n>0?'+':'')+n).join(' · ')+'</p><b>'+esc(x.permit)+'</b> · '+esc(p.date||'Undated')+' <a class="link" target="_blank" rel="noreferrer" href="'+safe(p.url)+'">Evidence ↗</a><p>'+esc(p.reason)+'</p>'+esc(x.check||'')+(d.permit?' <p>Private assessment · '+esc(d.permit)+' · '+esc(d.assessed||'undated')+'</p>':'')+'</section>'
}
function history(company){
 const group=jobs().filter(x=>norm(x.company)===norm(company))
 const org=info({id:'org-'+company})
 return '<section class="advice"><b>Employer history</b><p>'+group.filter(applied).length+' applications · '+group.filter(x=>['Interview','Offer'].includes(status(x))||info(x).interviewed).length+' interviews</p>'+esc(org.permit||'No company policy recorded')+' · '+esc(org.assessed||'undated')+'<p>'+esc(org.notes)+'</p>'+group.map(x=>'<p>'+esc(x.title)+' · '+esc(status(x))+' · '+esc(info(x).permit||x.permit)+' '+esc(info(x).reason||'')+'</p>').join('')+'</section>'
}
function metrics(rows){
 const interviewed=x=>info(x).interviewed||['Interview','Offer'].includes(status(x))
 const replied=x=>info(x).replied||interviewed(x)
 const active=x=>['Interview','Offer'].includes(status(x))||status(x)==='Applied'&&replied(x)
 const pct=(n,total)=>total?Math.round(100*n/total)+'%':'—'
 const split=key=>[...new Set(rows.map(key))].map(k=>{
  const g=rows.filter(x=>key(x)===k)
  return '<p>'+esc(k)+' · '+g.length+' applied · '+pct(g.filter(replied).length,g.length)+' replied · '+pct(g.filter(interviewed).length,g.length)+' interviewed</p>'
 }).join('')
 panel('Application results','<p>Based on records saved in this browser. Rejections alone do not count as recruiter conversations.</p><section class="advice">'+rows.length+' applications · '+rows.filter(replied).length+' replies · '+rows.filter(interviewed).length+' interviews · '+rows.filter(x=>status(x)==='Offer').length+' offers<p>'+rows.filter(x=>status(x)==='Rejected').length+' rejected · '+rows.filter(x=>status(x)==='Rejected'&&info(x).reason==='Work authorization').length+' for work authorization</p><p>'+new Set(rows.filter(active).map(x=>norm(x.company))).size+' employers in conversation · '+new Set(rows.filter(x=>['C16 confirmed','Confirmed','Open to C16'].includes(info(x).permit||x.permit)).map(x=>norm(x.company))).size+' open to C16</p></section><h3>By source</h3>'+split(x=>x.channel||'Manual')+'<h3>By role</h3>'+split(x=>x.category),()=>{})
}
function connect(){
 panel('Private Drive links','<p>Choose Dashboard-links.json from your private Drive download. Links stay in this browser. Import the latest file after new packages are added. Keep this file and backups private.</p>'+field('links','Private link file','','file')+'<button type="button" class="box" id="unlink">Disconnect</button>',()=>{})
 $('#unlink').onclick=()=>{delete db.packets;packets={};persist();modal.close();refresh()}
 $('[name=links]').onchange=async e=>{
  try{
   const a=JSON.parse(await e.target.files[0].text())
   if(!driveId(a.root)||!driveId(a.tracker)||!a.jobs||!Object.values(a.jobs).every(r=>driveId(r.folder)))throw Error()
   db.packets=packets=a;persist();modal.close();refresh()
  }catch{alert('Select the private Dashboard-links.json file.')}
 }
}
