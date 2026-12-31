/** Bind this script to the private tracker. Run setupC16 once as its owner.
 * No publishing, mail sending, draft editing or external storage of private data.
 */
const TABS=['Job tracker','Agency tracker'];
const STAGES=[['Unreviewed','In Progress','Applied','Interview','Archived'],['New','Scheduled','Contacted','Replied','Archived']];
const FEED_URL='https://raw.githubusercontent.com/hhaitam95/canada-c16-job-finder/main/feed.json';
function onOpen(){
 SpreadsheetApp.getUi().createMenu('C16').addItem('Open private dashboard','openDashboard')
  .addItem('Refresh now','refreshC16').addItem('Export private snapshot','exportSnapshot')
  .addSeparator().addItem('Enable hourly sync','setupC16').addItem('Stop hourly sync','stopC16').addToUi();
}
function prop_(){return PropertiesService.getUserProperties()}
function one_(it){
 if(!it.hasNext())throw Error('Required Drive item missing');
 const f=it.next();if(it.hasNext())throw Error('Ambiguous Drive item');return f;
}
function setupC16(){
 const ss=SpreadsheetApp.getActiveSpreadsheet(),file=DriveApp.getFileById(ss.getId());
 if(file.getOwner().getEmail()!==Session.getEffectiveUser().getEmail()||file.getSharingAccess()!==DriveApp.Access.PRIVATE||file.getEditors().length||file.getViewers().length)throw Error('Use an owner-only private tracker.');
 const parent=one_(file.getParents()),root=one_(parent.getParents());
 const jobs=one_(root.getFoldersByName('02 - Applications'));
 const agencies=one_(one_(root.getFoldersByName('03 - Agency Outreach')).getFoldersByName('Agency Applications'));
 const ui=one_(parent.getFilesByName('C16 dashboard.html'));
 verifyHtml_(ui);
 prop_().setProperties({book:ss.getId(),jobRoot:jobs.getId(),agencyRoot:agencies.getId(),ui:ui.getId(),home:parent.getId()});
 refreshC16();
 if(!ScriptApp.getProjectTriggers().some(t=>t.getHandlerFunction()==='refreshC16'))ScriptApp.newTrigger('refreshC16').timeBased().everyHours(1).create();
 onOpen();ss.toast('Hourly tracker sync enabled. Open C16 → Open private dashboard.');
}
function stopC16(){
 ScriptApp.getProjectTriggers().filter(t=>t.getHandlerFunction()==='refreshC16').forEach(t=>ScriptApp.deleteTrigger(t));
}
function book_(){
 const id=prop_().getProperty('book');if(!id)throw Error('Run setupC16 from the tracker first.');
 const f=DriveApp.getFileById(id);
 if(f.getOwner().getEmail()!==Session.getEffectiveUser().getEmail()||f.getSharingAccess()!==DriveApp.Access.PRIVATE||f.getEditors().length||f.getViewers().length)throw Error('Tracker sharing changed. Restore owner-only access.');
 return SpreadsheetApp.openById(id);
}
function verifyHtml_(file){
 const src=file.getBlob().getDataAsString('UTF-8');
 const digest=Utilities.computeDigest(Utilities.DigestAlgorithm.SHA_256,src,Utilities.Charset.UTF_8).map(b=>('0'+(b&255).toString(16)).slice(-2)).join('');
 if(digest!=='caf75ca61134916d27015ed1f3e2e9306ec1312c842e19a270780eaf5d00ecc6')throw Error('Dashboard file version mismatch. Reinstall the matching dashboard.');
 return src;
}
function openDashboard(){
 book_();
 const html=verifyHtml_(DriveApp.getFileById(prop_().getProperty('ui')));
 SpreadsheetApp.getUi().showModalDialog(HtmlService.createHtmlOutput(html).setWidth(1480).setHeight(900),'C16 • Private dashboard');
}
function locked_(fn){
 const lock=LockService.getScriptLock();lock.waitLock(20000);
 try{return fn()}finally{SpreadsheetApp.flush();lock.releaseLock()}
}
function tables_(ss){
 return TABS.map((n,k)=>{
  const sheet=ss.getSheetByName(n);
  if(!sheet||sheet.getLastRow()<2)throw Error('Missing tracker '+n);
  const grid=sheet.getRange(1,1,sheet.getLastRow(),20).getDisplayValues(),h=grid.shift();
  if(h[8]!=='Record ID'||h[2]!=='Status'||h[11]!=='Folder ID'||h[19]!=='Last change')throw Error('Tracker columns changed. No write performed.');
  const ids=new Map();
  grid.forEach((r,i)=>{
   if(!r[8]||!STAGES[k].includes(r[2]))throw Error('Check '+n+' row '+(i+2));
   for(const id of [r[8],r[18]].filter(Boolean)){if(ids.has(id))throw Error('Duplicate key in '+n);ids.set(id,i)}
  });
  return {sheet,grid,ids,k};
 });
}
function version_(r){return JSON.stringify([r[2],r[3],r[16],r[19]])}
function snapshot_(ts){
 return {schema:'c16-tracker-1',rows:ts.flatMap(({k,grid})=>grid.map(r=>({
  type:k?'A':'J',id:r[8],company:r[0],title:r[1],status:r[2],date:r[3],folder:r[11],url:r[17],city:r[14],channel:r[15],saved:r[16]==='yes',alias:r[18],prep:r[6],version:version_(r)
 })))};
}
function readDashboard(){return snapshot_(tables_(book_()))}
function exportSnapshot(){
 const data=readDashboard(),home=DriveApp.getFolderById(prop_().getProperty('home'));
 const name='C16 private tracker.json',it=home.getFilesByName(name),s=JSON.stringify(data);
 if(it.hasNext())one_(it).setContent(s);else home.createFile(name,s,MimeType.PLAIN_TEXT);
 SpreadsheetApp.getActiveSpreadsheet().toast('Snapshot saved under 01 - Application Tracker.');
}
function day_(d){return Utilities.formatDate(d,'Europe/Budapest','yyyy-MM-dd')}
function changeDashboard(p){
 return locked_(()=>{
  const ts=tables_(book_()),found=ts.filter(t=>t.ids.has(p.id));
  if(found.length!==1)throw Error('Record missing or ambiguous.');
  const t=found[0],i=t.ids.get(p.id),r=t.grid[i],row=i+2;
  if(version_(r)!==p.version)throw Error('Record changed since last sync.');
  if(p.status!=null){
   if(!STAGES[t.k].includes(p.status)||p.status==='Scheduled')throw Error('Invalid stage.');
   const dt=r[3]||(['Applied','Contacted'].includes(p.status)?day_(new Date()):'');
   r[2]=p.status;r[3]=dt;t.sheet.getRange(row,3,1,2).setNumberFormat('@').setValues([[p.status,dt]]);
  }
  if(typeof p.saved==='boolean'&&!t.k){r[16]=p.saved?'yes':'';t.sheet.getRange(row,17).setValue(r[16])}
  r[19]=new Date().toISOString();t.sheet.getRange(row,20).setNumberFormat('@').setValue(r[19]);
  return snapshot_(ts);
 });
}
function onEdit(e){
 const s=e.range.getSheet(),k=TABS.indexOf(s.getName());
 if(k<0||e.range.getColumn()!==3||e.range.getRow()<2||e.range.getNumColumns()!==1)return;
 for(let i=0;i<e.range.getNumRows();i++){
  const n=e.range.getRow()+i,st=s.getRange(n,3).getValue(),dt=s.getRange(n,4);
  if(['Applied','Contacted'].includes(st)&&dt.isBlank())dt.setNumberFormat('@').setValue(day_(new Date()));
  s.getRange(n,20).setNumberFormat('@').setValue(new Date().toISOString());
 }
}
function normalize_(s){return String(s||'').toLowerCase().replace(/\b(inc|corp|ltd|canada|limited|technologies|corporation)\b/g,'').replace(/[^a-z0-9]/g,'')}
function validUrl_(s){return /^https:\/\/[^\s]+$/i.test(s||'')?s:''}
function incoming_(feed){
 const d=feed['GTA intake'];if(!d||!Array.isArray(d.official)||!Array.isArray(d.indexed)||!Array.isArray(d.agencies))throw Error('Invalid feed');
 const jobs=[...d.official.map(x=>({...x,channel:'Job Bank'}))];
 for(const group of Object.values(feed))for(const x of group.rows||[])jobs.push({...x,channel:({bank:'Job Bank',eluta:'Eluta',builtin:'Built In',ats:'Direct'})[group.channel]||x.channel||'Direct'});
 jobs.push(...d.indexed.map(x=>({...x,channel:x.board||'LinkedIn'})));
 const results=[],seen=new Set(),urls=new Set(),keys=new Set();
 for(const x of jobs){
  const key=[x.company,x.title,x.city].map(normalize_).join('/');
  const day=Utilities.formatDate(new Date(),x.regions?.[0]==='Vancouver'?'America/Vancouver':'America/Toronto','yyyy-MM-dd');
  if(!x.company||!x.title||!x.id||!validUrl_(x.url)||seen.has(x.id)||urls.has(x.url)||x.state==='Closed'||x.until&&x.until<day||['Restricted','Declined'].includes(x.permit))continue;
  if(x.channel==='Job Bank'&&(x.bankEligibility!=='International'||x.permit!=='International'||!x.until))continue;
  if(keys.has(key)&&['Eluta','LinkedIn','Built In'].includes(x.channel))continue;
  seen.add(x.id);keys.add(key);urls.add(x.url);results.push(x);
 }
 return [results,[...d.agencies,...(d.agencyHistory||[])].filter(x=>x.id&&x.company&&validUrl_(x.url))];
}
function rich_(s,url){return SpreadsheetApp.newRichTextValue().setText(s).setLinkUrl(url).build()}
function clean_(s){return String(s||'').replace(/^[\s=+@-]+/,'').slice(0,2000)}
function intake_(t,rows,until){
 const root=DriveApp.getFolderById(prop_().getProperty(t.k?'agencyRoot':'jobRoot'));
 if(root.getSharingAccess()!==DriveApp.Access.PRIVATE||root.getEditors().length||root.getViewers().length)throw Error('Check destination folder privacy.');
 const urls=new Set(t.grid.map(r=>r[17]).filter(Boolean)), companies=new Set(t.grid.map(r=>normalize_(r[0])));
 let count=0;
 for(const x of rows){
  if(t.ids.has(String(x.id))||urls.has(x.url)||t.k&&companies.has(normalize_(x.company)))continue;
  if(Date.now()>until||count>=15)break;
  const name=t.k?x.company.replace(/ ?\/ ?/g,' – '):x.company+' - '+x.title+' ['+x.id+']';
  const it=root.getFoldersByName(name),folder=it.hasNext()?one_(it):root.createFolder(name);
  const link=validUrl_(x.applyUrl)||x.url;
  const raw=[x.company,t.k?x.gtaCity:x.title,t.k?'New':'Unreviewed','','Open','Folder','Needs preparation','',String(x.id),x.applyEmail||'','',folder.getId(),link,x.until||'',x.city||'',t.k?'Agency':x.channel,'',x.url,'',new Date().toISOString()];
  const values=raw.map(clean_);if(values[8]!==raw[8])throw Error('Invalid incoming ID');
  const n=t.sheet.getLastRow()+1;if(n>t.sheet.getMaxRows())t.sheet.insertRowsAfter(n-1,100);
  t.sheet.getRange(n,1,1,20).setNumberFormat('@').setValues([values]);
  t.sheet.getRange(n,5,1,2).setRichTextValues([[rich_('Open',link),rich_('Folder',folder.getUrl())]]);
  t.ids.set(values[8],t.grid.length);t.grid.push(values);urls.add(x.url);companies.add(normalize_(x.company));count++;
 }
 return count;
}
function email_(s){return String(s||'').trim().replace(/^.*<([^>]+)>$/,'$1').toLowerCase()}
function matches_(ts,m){
 const subject=m.subject||'',txt=normalize_(subject+' '+m.body),hits=[];
 if(m.sent){
  const n=subject.match(/^Application\b.*?Job Bank\s*#(\d{7})\b/i);
  const agency=/^Product Support Engineer.*Francophone Mobility/i.test(subject);
  if(!n&&!agency||m.to.includes(','))return hits;
  const t=ts[agency?1:0];
  t.grid.forEach((r,i)=>{
   if(r[9]&&email_(r[9])===email_(m.to)&&(agency||r[8]===n[1]))hits.push([t.k,i])
  });
 }else{
  if(!/(?:thank you for (?:applying|submitting your application)|we(?:'ve| have) received your application|application (?:has been )?received|application (?:was )?submitted)/i.test(subject+' '+m.body))return hits;
  if(/unfortunately|not (?:be )?moving forward|will not proceed|unsuccessful|application update|job alert|incomplete|finish (?:your )?application/i.test(subject+' '+m.body))return hits;
  ts[0].grid.forEach((r,i)=>{
   const org=normalize_(r[0]),title=normalize_(r[1]);
   if(org.length>=4&&title.length>=8&&txt.includes(org)&&txt.includes(title))hits.push([0,i]);
  });
 }
 return hits;
}
function scan_(ts){
 const my=Session.getEffectiveUser().getEmail().toLowerCase(),now=Date.now();
 const start=Number(prop_().getProperty('lastMail'))||now-7*86400000;
 const since=Math.floor((start-3600000)/1000);
 // Thread search is narrowed a second time to individual messages.
 const skip=new Set();
 const searches=['in:scheduled','in:sent {subject:"Job Bank" subject:"Francophone Mobility"}','-in:sent -in:drafts {subject:application subject:"thank you for applying" subject:"thank you for your interest"}'];
 const results=[];
 for(let q=0;q<searches.length;q++){
  const query=searches[q]+' after:'+since;
  for(let offset=0;offset<500;offset+=50){
   const threads=GmailApp.search(query,offset,50);
   if(q===0)threads.forEach(t=>skip.add(t.getId()));
   else for(const th of threads){
    if(skip.has(th.getId()))continue;
    for(const msg of th.getMessages()){
     const time=msg.getDate().getTime(),out=email_(msg.getFrom())===my;
     if(time<since*1000||time>now||msg.isDraft()||out!==(q===1))continue;
     const m={sent:out,to:msg.getTo(),subject:msg.getSubject(),body:out?'':msg.getPlainBody().slice(0,900),time,id:msg.getId()};
     if(out&&(msg.getCc()||msg.getBcc()))continue;
     const hits=matches_(ts,m);
     if(hits.length===1)results.push({k:hits[0][0],i:hits[0][1],m});
    }
   }
   if(threads.length<50)break;
   if(offset===450)throw Error('Mail volume exceeds scan window. Review before advancing.');
  }
 }
 for(const {k,i,m} of results.sort((a,b)=>a.m.time-b.m.time)){
  const t=ts[k],r=t.grid[i],n=i+2;
  if(r[3]||r[10]===m.id&&r[6]!=='Scheduled'&&!/^Draft/.test(r[6])||!(k?['New','Scheduled']:['Unreviewed','In Progress']).includes(r[2]))continue;
  if(!m.sent&&/Prior rejection|Check form/.test(r[6]))continue;
  if(t.sheet.getRange(n,9).getDisplayValue()!==r[8]||t.sheet.getRange(n,3).getDisplayValue()!==r[2])continue;
  r[2]=k?'Contacted':'Applied';r[3]=day_(new Date(m.time));r[6]=m.sent?'Sent':'Receipt';r[10]=m.id;
  t.sheet.getRange(n,3,1,2).setNumberFormat('@').setValues([[r[2],r[3]]]);
  t.sheet.getRange(n,7).setValue(r[6]);
  t.sheet.getRange(n,8).setRichTextValue(rich_('Gmail','https://mail.google.com/mail/u/0/#all/'+m.id));
  t.sheet.getRange(n,11).setNumberFormat('@').setValue(m.id);
  t.sheet.getRange(n,20).setNumberFormat('@').setValue(new Date().toISOString());
 }
 prop_().setProperty('lastMail',String(now));
}
function refreshC16(){
 const ss=book_(),start=Date.now(),failures=[];
 try{locked_(()=>scan_(tables_(ss)))}catch(e){failures.push('Gmail: '+e.message)}
 try{
  const res=UrlFetchApp.fetch(FEED_URL,{followRedirects:false,muteHttpExceptions:true});
  if(res.getResponseCode()!==200)throw Error('Feed unavailable');
  const incoming=incoming_(JSON.parse(res.getContentText()));
  locked_(()=>{const ts=tables_(ss);ts.forEach((t,k)=>intake_(t,incoming[k],start+215000))});
 }catch(e){failures.push('Intake: '+e.message)}
 const note=failures.length?'Last attempt had errors. Check Apps Script executions.':'Last successful sync';
 TABS.forEach(n=>ss.getSheetByName(n).getRange(1,3).setNote(note+' '+new Date().toISOString()));
 if(failures.length)throw Error(failures.join(' / '));
}
