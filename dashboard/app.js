/* No framework, remote resources or analytics. Only the session key is held in this tab. */
(() => {
'use strict';
const $ = s => document.querySelector(s);
const main = $('#main'), modal = $('#modal'), captureModal = $('#captureModal');
const {dateOf, dateLabel, daysAgo, offset, palette, accuracy, sum, mean, buckets, spark, lines, donut} = Charts;
let token = location.hash.slice(1);
history.replaceState(null,'',location.pathname);
try {
  if (/^[a-f0-9]{64}$/.test(token)) sessionStorage.setItem('solvealoud-key',token);
  else token = sessionStorage.getItem('solvealoud-key');
} catch { /* A private window may disable session storage. */ }
async function api(path, data) {
  const options = {headers:{Authorization:'Bearer '+token}, credentials:'omit', redirect:'error'};
  if (data !== undefined) {
    options.headers['Content-Type']='application/json';
    options.method='POST';
    options.body=JSON.stringify(data);
  }
  const response = await fetch('/api/'+path,options).catch(() => { throw Error('SolveAloud disconnected. Restart the launcher to reconnect.'); });
  if (response.ok && path.startsWith('image/')) return response.blob();
  const result = await response.json();
  if (!response.ok) throw Error(result.error || 'The request could not be completed.');
  return result;
}
const esc = v => String(v ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon = (name,size=18) => `<svg class="ico" width="${size}" height="${size}" aria-hidden="true"><use href="/icons.svg#${name}"/></svg>`;
const action = (a,label,cls='',extra='') => `<button type="button" data-action="${a}" class="${cls}" ${extra}>${label}</button>`;
const tool = (a,name,label,extra='') => action(a,icon(name),'iconBtn',`aria-label="${label}" title="${label}" ${extra}`);
const dot = color => `<i class="dot" style="--t:${color}"></i>`;
const number = n => n.toLocaleString('en-US');
const pct = n => n==null?'—':n+'%';
const plural = (n,s) => number(n)+' '+s+(n===1?'':'s');
const timestamp = at => dateOf(at).toLocaleString('en-US',{month:'short',day:'numeric',hour:'numeric',minute:'2-digit'});
const median = values => {
  if (!values.length) return null;
  const a = [...values].sort((x,y)=>x-y), i=Math.floor(a.length/2);
  return (a[i]+a[a.length-1-i])/2;
};
const timing = ms => ms==null?'—':ms<1000?Math.round(ms)+' ms':(ms/1000).toFixed(1)+' s';
const avg = n => n==null?'—':n.toFixed(1);
const isSummary = e => ['summary','extract'].includes(e.task);
const isModel = e => !['extract','score'].includes(e.task) && e.check!=='exact';
const sources = {quest:'Quest',image:'Image',glasses:'Glasses',text:'Text',table:'Table',pdf:'PDF',camera:'Camera'};
const sourceIcon = {quest:'glasses',glasses:'glasses',image:'image',camera:'camera',pdf:'file-text',table:'file-spreadsheet',text:'notebook-pen'};
const nav = {
  overview:['layout-dashboard','Overview'], vault:['library','Knowledge vault'], summaries:['sparkles','Summaries'],
  images:['images','Images'], progress:['chart-no-axes-combined','Study progress'], benchmarks:['gauge','Benchmarks'],
  devices:['glasses','Devices & audio']
};
const tasks={ask:'Question',extract:'Extract',summary:'Summary',explain:'Explanation',score:'Practice',verify:'Review',translate:'Translation',quiz:'Quiz',guide:'Study guide',continue:'Continuation'};
let state, books=[], events=[], subjects=[], view='overview', period=30, subject='', search='', sort='newest', source='';
let book, page=0, selected=0, reply=null, pending=false, receipt=null, pairToken='', ranges, renderId=0;
let imageObserver, cleanupVoice, cleanupCapture, timeout, loadedImages=[], pagination=60;
const byId = id => books.find(b=>b.id===id);
const colorFor = s => palette[Math.min(5,Math.max(0,subjects.findIndex(g=>g[0]===s)))];
function toast(message) {
  const t=$('#toast');
  t.hidden=false;
  t.textContent=message;
  clearTimeout(timeout);
  timeout=setTimeout(()=>{t.hidden=true;},5000);
}
window.SolveAloudToast=toast;
function fail(e) {
  const dialog = $('dialog[open] .error');
  if (dialog) dialog.textContent=e.message;
  else toast(e.message);
}
function badge(name,color=palette[0]) {
  return `<span class="chip" style="--t:${color}">${esc(name)}</span>`;
}
function blank(title,info,button='',symbol='book-open') {
  return `<div class="blank">${icon(symbol,26)}<h3>${esc(title)}</h3><p>${esc(info)}</p>${button}</div>`;
}
function link(label,to) { return action('go',label+icon('arrow-right',14),'link',`data-to="${to}"`); }
function captureButton(label='New capture') {return action('capture',icon('scan-line',17)+label,'primary');}
function updateData(data) {
  state=data;
  books=state.books;
  events=state.events;
  const groups=new Map();
  for (const b of books) groups.set(b.subject,(groups.get(b.subject)||0)+1);
  subjects=Array.from(groups).sort((a,b)=>b[1]-a[1] || a[0].localeCompare(b[0]));
  if (!groups.has(subject)) subject='';
  ranges = n => events.filter(e=>offset(e.at)>=n*period && offset(e.at)<(n+1)*period);
}
function navItem(k) {
  const active=view===k || view==='reading' && k==='vault';
  return action('go',icon(nav[k][0])+nav[k][1]+(k==='vault'?`<span class="count">${books.length}</span>`:''),'navItem',`data-to="${k}" ${active?'aria-current="page"':''}`);
}
function shell() {
  $('#sidebar').innerHTML=`<div class="brand"><img src="/solvealoud.svg" width="34" height="34" alt="">SolveAloud${action('menu',icon('x'),'mobile iconBtn','aria-label="Close menu"')}</div>
    <nav><div class="eyebrow">Workspace</div>${['overview','vault','summaries','images'].map(navItem).join('')}
    <div class="eyebrow">Insights</div>${['progress','benchmarks'].map(navItem).join('')}
    ${subjects.length?`<div class="eyebrow">Subjects</div>${subjects.slice(0,5).map(([name,n],i)=>
      action('subject',dot(palette[i])+`<span class="truncate">${esc(name)}</span><small>${n}</small>`,'navItem sub',`data-value="${esc(name)}"`)).join('')}`:''}</nav>
    <div class="base">${navItem('devices')}<div class="status">${icon(state.tutor?'cpu':'shield-check',19)}<div><b>${state.tutor?'Qwen4 connected':'Local workspace'}</b><small>${state.tutor?'Desktop tutor':'Stored on this device'}</small></div></div></div>`;
  $('#bar').innerHTML=`${action('menu',icon('menu',21),'mobile iconBtn','aria-label="Open menu" aria-controls="sidebar"')}
    <label class="searchBox">${icon('search',17)}<input id="search" type="search" autocomplete="off" aria-label="Search vault" placeholder="Search your vault…" value="${esc(search)}"><kbd>/</kbd></label>
    <div class="barRight"><button class="quiet deviceStatus" data-action="go" data-to="devices">${dot(palette[1])}${state.tutor?'Tutor online':'Local mode'}</button>
    ${tool('refresh','refresh-cw','Refresh vault')}${captureButton()}</div>`;
  announceCapture(state.glasses);
  voiceButton();
}
function voiceButton() {
  $('#voiceStop')?.remove();
  if (SolveAloudVoice.speaking || SolveAloudVoice.listening) $('.barRight')?.insertAdjacentHTML('afterbegin',action('stop',icon('square',14)+'Stop','stop','id="voiceStop"'));
}
function announceCapture(g) {
  $('#incoming')?.remove();
  if(g?.pending) $('#bar').insertAdjacentHTML('afterend',action('incoming',icon('glasses')+'Review glasses capture'+icon('arrow-right'),'incoming','id="incoming"'));
}
function heading(title,sub='',right='') {
  return `<div class="heading"><div><h1>${esc(title)}</h1>${sub?`<p>${esc(sub)}</p>`:''}</div>${right}</div>`;
}
function range() {
  return `<label class="dateSel">${icon('calendar-days',16)}<select id="period" aria-label="Date range">${[7,14,30,90].map(n=>`<option value="${n}" ${period===n?'selected':''}>Last ${n} days</option>`).join('')}</select>${icon('chevron-down',14)}</label>`;
}
function panel(title,body,right='',cls='') {
  return `<section class="panel ${cls}"><div class="panelTop"><h2>${esc(title)}</h2>${right}</div>${body}</section>`;
}
function delta(value,old,unit='') {
  if (old==null || value==null || (!unit && !old)) return 'No prior baseline';
  const diff=unit?value-old:100*(value-old)/old;
  const n=Math.round(diff*10)/10;
  return `<span class="${n>0?'up':n<0?'down':''}">${n?icon(n>0?'arrow-up-right':'arrow-down-right',14):''}${Math.abs(n)}${unit||'%'}</span> vs prior ${period}d`;
}
function metric(title,ico,color,value,note,series=[]) {
  return `<article class="metric panel" style="--t:${color}"><div class="row"><span class="mini">${icon(ico,16)}</span>${esc(title)}</div><strong>${esc(value)}</strong>${spark(series,color)}<small>${note}</small></article>`;
}
function stats() {
  const now=ranges(0), before=ranges(1);
  const added = n => books.filter(b=>offset(b.updated)>=n*period && offset(b.updated)<(n+1)*period);
  const entry=(title,ico,i,data,past)=>metric(title,ico,palette[i],number(data.length),delta(data.length,past.length),buckets(data,period));
  const answered=now.filter(e=>e.task==='score');
  return `<div class="metrics">
    ${entry('Readings updated','book-open',0,added(0),added(1))}
    ${entry('Tutor responses','messages-square',1,now.filter(isModel),before.filter(isModel))}
    ${entry('Summaries','sparkles',2,now.filter(isSummary),before.filter(isSummary))}
    ${metric('Quiz accuracy','target',palette[3],pct(accuracy(answered)),delta(accuracy(answered),accuracy(before),' pts'),buckets(answered,period,accuracy))}
  </div>`;
}
function activity() {
  const now=ranges(0);
  return panel('Study activity', now.some(e=>isModel(e)||e.task==='score')?lines([
    ['Tutor responses',buckets(now.filter(isModel),period),palette[0]],
    ['Practice answers',buckets(now.filter(e=>e.task==='score'),period,l=>sum(l,'total')),palette[1]]
  ]):blank('Your timeline starts here','Ask the tutor a question or practice a reading to start charting your activity.',link('Open vault','vault'),'activity'),`<small>Daily totals</small>`,'graph');
}
function breakdown() {
  const groups = subjects.length>6 ? [...subjects.slice(0,5),['Other subjects',subjects.slice(5).reduce((n,g)=>n+g[1],0)]] : subjects;
  return panel('Vault by subject',`<div class="ringBody">${donut(groups,books.length)}
    <div class="keys">${groups.map(([name,n],i)=>i===5 && subjects.length>6
      ? '<div class="quiet">'+dot(palette[5])+'Other subjects<b>'+n+'</b></div>' : action('subject',dot(palette[i])+`<span class="truncate">${esc(name)}</span><b>${n}</b>`,'quiet',`data-value="${esc(name)}"`)).join('')}</div></div>`,`<small>All time</small>`,'bySubject');
}
function readingRow(b,summary=false) {
  const tint=colorFor(b.subject);
  return action('read',`<span class="typeIcon" style="--t:${tint}">${icon(sourceIcon[b.source]||'file-text',19)}</span><div class="rowTitle"><b class="truncate">${esc(b.title)}</b><small class="truncate">${sources[b.source]} · ${plural(b.pageCount,'page')}${summary?' · '+plural(b.summaryCount,'summary').replace('summarys','summaries'):''}${b.tags.map(t=>' · #'+esc(t)).join('')}</small></div>
   ${badge(b.subject,tint)}<small class="when">${offset(b.updated)===0?'Today':offset(b.updated)===1?'Yesterday':dateLabel(dateOf(b.updated))}</small>${icon('chevron-right',15)}`,
    'readingRow',`data-id="${esc(b.id)}"`);
}
function latest() {
  const e=events.find(e=>isSummary(e)&&e.current&&byId(e.book)?.latestSummary);
  if (!e) return panel('Latest summary',blank('Review your first summary','Open a reading to pull out key passages or request a whole-reading summary with Qwen.',link('Open vault','vault'),'sparkles'));
  const b=byId(e.book);
  return panel('Latest summary',action('read',`<div class="row">${badge(b.subject,colorFor(b.subject))}<small>${e.task==='extract'?'Key passages':'Qwen4'}</small></div>
    <h3>${esc(b.title)}</h3><p>${esc(b.latestSummary)}</p><div class="row"><small>${number(e.words)} words</small><small>${e.rating?icon('star',13)+' '+e.rating+'/5':'Unrated'}</small></div>`,'summaryCard',`data-id="${b.id}" data-index="0"`),link('See all','summaries'));
}
function overview() {
  const title=heading('Study overview',daysAgo(0).toLocaleDateString('en-US',{weekday:'long',month:'long',day:'numeric',year:'numeric'}),books.length?range():'');
  if (!books.length) return title+`<section class="panel welcome"><div><span class="eyebrow">Your knowledge vault</span><h2>Start with one page.</h2><p>Scan a page, import a document or paste your notes. Keep the original beside every summary and practice what you read.</p>
    <div class="row">${captureButton('Add a reading')}${link('Connect glasses','devices')}</div></div><div class="orbit"><img src="/solvealoud.svg" alt=""></div></section>
    <div class="emptyGrid">${[['library','Build your vault','Organize readings by subject, add tags and choose which page photos to keep.','vault'],['chart-no-axes-combined','Measure recall','Practice without a model. Track your daily answers and quiz results over time.','progress'],['gauge','Review the model','Explore the published STEM tests and compare compatible local runs.','benchmarks']].map(([i,t,d,k])=>action('go',icon(i,24)+`<h3>${t}</h3><p>${d}</p>`+icon('arrow-right'),'panel intro',`data-to="${k}"`)).join('')}</div>`;
  return title+stats()+`<div class="split">${activity()}${breakdown()}
    ${panel('Recent readings',books.slice(0,4).map(b=>readingRow(b)).join(''),link('View vault','vault'),'recent')}${latest()}</div>`;
}

function option(value,label,current) {
  return `<option value="${esc(value)}" ${String(value)===String(current)?'selected':''}>${esc(label)}</option>`;
}
function filterBar() {
  return `<div class="row filters"><select id="subject" aria-label="Subject">${option('','All subjects',subject)}${subjects.map(([s])=>option(s,s,subject)).join('')}</select>
    <select id="source" aria-label="Source">${option('','All sources',source)}${Object.keys(sources).map(s=>option(s,sources[s],source)).join('')}</select>
    <select id="sort" aria-label="Sort">${option('newest','Recently updated',sort)}${option('title','Title A–Z',sort)}${option('pages','Most pages',sort)}</select>
    ${subject||search||source?action('clear','Clear filters','link'):''}</div>`;
}
const picture = (id,n) => `<img decoding="async" data-image="${id}/${n}" alt="Page ${n} scan">`;
function library() {
  const summary=view==='summaries', gallery=view==='images';
  let items=books.filter(b=>(!subject||subject===b.subject)&&(!source||source===b.source)&&(!summary||b.summaryCount)
    && (!search || [b.title,b.subject,...b.tags,b.latestSummary,sources[b.source]].join(' ').toLowerCase().includes(search.toLowerCase())));
  if (sort==='title') items.sort((a,b)=>a.title.localeCompare(b.title));
  if (sort==='pages') items.sort((a,b)=>b.pageCount-a.pageCount);
  if (gallery) items=items.flatMap(b=>b.images.map(n=>({b,n})));
  const displayed=items.slice(0,pagination);
  const info=gallery?'Only page photos you chose to keep appear here.':summary?'Compare saved versions, check the source and rate each summary.':
    `${plural(books.length,'reading')}  ·  ${plural(sum(books,'pageCount'),'page')}  ·  ${plural(subjects.length,'subject')}`;
  const mode=gallery?'grid gallery':summary?'grid':'panel list';
  let body=displayed.map(item=>{
    if (gallery) return action('read',picture(item.b.id,item.n)+`<b class="truncate">${esc(item.b.title)}</b><small>Page ${item.n} · ${esc(item.b.subject)}</small>`,'panel tile',`data-id="${item.b.id}" data-page="${item.n-1}"`);
    if (!summary) return readingRow(item,true);
    return action('read',`<div class="row">${badge(item.subject,colorFor(item.subject))}<small>${plural(item.summaryCount,'version')}</small></div>
      <h3>${esc(item.title)}</h3><p>${esc(item.latestSummary||'Earlier revision. Open to see saved versions.')}</p><small>Compare with original ${icon('arrow-right',14)}</small>`,
      'panel summaryCard',`data-id="${item.id}"`);
  }).join('');
  const filtered=search||subject||source;
  return heading(nav[view][1],info)+filterBar()+
    (body?`<div class="${mode}">${body}</div>`:blank(filtered?'No matches':gallery?'No page photos yet':summary?'No summaries yet':'Your vault is empty',
      filtered?'Search titles, tags, subjects or summary previews.':gallery?'In New capture, choose to keep the photo before saving.':summary?'Open a reading and choose Summarize.':'Add a photo, PDF, table or text to begin.',
      filtered?action('clear','Reset search','secondary'):summary&&books.length?link('Open vault','vault'):captureButton(),nav[view][0]))+
    (items.length>displayed.length?action('more','Show more','secondary more'):'');
}
function progress() {
  const recent=ranges(0), old=ranges(1), scores=recent.filter(e=>e.task==='score');
  const prior=old.filter(e=>e.task==='score');
  const quizzes=accuracy(scores), totals=sum(scores,'total');
  const ratings=recent.filter(e=>e.task==='summary'&&e.rating);
  const model=recent.filter(isModel), summaries=recent.filter(e=>e.task==='summary');
  const days=new Set(recent.map(e=>offset(e.at))).size;
  const activityBySubject = subjects.map(([name])=>{
    const ids=new Set(books.filter(b=>b.subject===name).map(b=>b.id));
    const a=scores.filter(e=>ids.has(e.book));
    return {name,accuracy:accuracy(a),correct:sum(a,'correct'),total:sum(a,'total')};
  }).filter(s=>s.total).sort((a,b)=>a.accuracy-b.accuracy);
  const mix = summaries.filter(e=>e.sourceWords>0);
  const checks=recent.filter(e=>e.check!=='none');
  return heading('Study progress','Practice scores are self-reported. Activity includes desktop and synced Quest sessions.',range())+
    `<div class="metrics">${metric('Active days','calendar-days',palette[0],days+' / '+period,'Recorded study activity')}
     ${metric('Questions scored','target',palette[1],number(totals),number(sum(scores,'correct'))+' correct')}
     ${metric('Quiz accuracy','badge-check',palette[2],pct(quizzes),delta(quizzes,accuracy(prior),' pts'))}
     ${metric('AI summary rating','star',palette[3],avg(mean(ratings.map(e=>e.rating)))+' / 5',plural(ratings.length,'rating'))}</div>
     <div class="split">
      ${panel('Daily quiz accuracy',scores.length?lines([['Correct',buckets(scores,period,accuracy),palette[1]]],{ceiling:100,unit:'%'}):blank('No scores in this period','Practice an open reading, then mark each answer.',link('Choose a reading','vault'),'target'),'<small>Days with scores</small>','graph')}
      ${panel('Practice by subject',activityBySubject.map(s=>action('subject',`<div class="between"><b>${esc(s.name)}</b><small>${s.correct}/${s.total} · ${s.accuracy}%</small></div>${bar(s.accuracy,colorFor(s.name))}`,'subjectLine',`data-value="${esc(s.name)}"`)).join('')||blank('Awaiting practice','The subjects with the lowest scores will appear first.','','graduation-cap'),'<small>Lowest first</small>')}
     </div>
     <div class="split">
      ${panel('Summary feedback',ratings.length?lines([['Your rating',buckets(ratings,period,l=>{const v=mean(l.map(e=>e.rating));return v==null?null:+v.toFixed(2);}),palette[3]]],{ceiling:5}):blank('Rate a Qwen summary','Your daily average reflects perceived usefulness. It does not measure factual accuracy.',link('Review summaries','summaries'),'star'),'<small>Daily mean · 1 to 5</small>','graph')}
      ${panel('Tutor performance',pairs([
        ['Median response time',timing(median(model.map(e=>e.latencyMs)))],
        ['Qwen summaries',summaries.length],['Median summary length',avg(median(summaries.map(e=>e.words)))+' words'],
        ['Output / source words',mix.length?Math.round(100*sum(mix,'words')/sum(mix,'sourceWords'))+'%':'—'],
        ['Offline extracts', recent.filter(e=>e.task==='extract').length],
        ['Exact or tool-verified',checks.filter(e=>['verified','exact'].includes(e.check)).length],
        ['Flagged by review',checks.filter(e=>e.check==='flagged').length]
      ]),link('Tests','benchmarks'))}
     </div>`+
    panel('Recent activity',recent.slice(0,25).map(e=>action('read',`<span class="typeIcon">${icon(isSummary(e)?'sparkles':e.task==='score'?'target':'message-circle')}</span>
      <div class="rowTitle"><b class="truncate">${esc(byId(e.book)?.title)}</b><small>${esc(tasks[e.task]||e.task)} · ${esc(e.origin)} ${e.topic?' · '+esc(e.topic):''}</small></div>
      <small>${e.task==='score'?e.correct+'/'+e.total:e.task==='extract'?'Extract':timing(e.latencyMs)}${e.check!=='none'?' · '+esc(e.check):''}</small><small class="when">${timestamp(e.at)}</small>`,'readingRow',`data-id="${e.book}"`)).join('')||'<p>No activity in this period.</p>','<small>Latest 25</small>','recent');
}
function pairs(items) {
  return `<dl>${items.map(([label,value])=>`<div><dt>${esc(label)}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>`;
}
const bar=(value,color)=>`<div class="track"><i style="width:${Math.min(100,Math.max(0,value))}%;--t:${color}"></i></div>`;
function runCard(r) {
  const score=a=>a.total?`${a.correct}/${a.total} · ${(a.correct*100/a.total).toFixed(1)}%`:'—';
  const counts=key=>r.candidate? r[key]+' / '+r.candidate[key]:String(r[key]);
  const metrics=[
    ['Attempted',r.attempted+'/'+r.total],
    [r.candidate?'Answered · original / adapter':'Answered',r.candidate?counts('answered'):r.answered+'/'+r.total],
    ...(r.first_pass_correct!=null?[[r.candidate?'First try correct · original / adapter':'First try correct',counts('first_pass_correct')],
      [r.candidate?'Retried · original / adapter':'Retried',counts('retried')]]:[]),
    ...(r.candidate?[['Missing · original / adapter',counts('invalid')]]:[['Partial · cut off · invalid',[r.partial,r.truncated,r.invalid].join(' · ')]]),
    ...(r.median_s!=null?[['Median time',timing(r.median_s*1000)]]:[]),
    ...(r.seconds!=null?[['Elapsed',timing(r.seconds*1000)]]:[])
  ];
  const missing=[r,r.candidate].map((result,i)=>result?.unresolved?.length?
    `<p>${r.candidate?(i?'Adapter':'Original')+' · ':''}Unanswered questions · ${esc(result.unresolved.join(', '))}</p>`:'').join('');
  const rows=(r.domains||[]).map(d=>{
    const other=r.candidate?.domains?.find(s=>s.name===d.name);
    return `<div class="between"><span>${esc(d.name)}</span><small>${d.correct}/${d.total} ${other?'→ '+other.correct+'/'+other.total:''}</small></div>${bar(100*d.correct/d.total,palette[0])}${other?bar(100*other.correct/other.total,palette[1]):''}`;
  }).join('');
  return panel(r.title,`<small>${esc(r.format)} · ${esc(r.source)} · ${esc(r.date||'Undated')}</small>
    <div class="runScores"><div>Original<strong>${score(r)}</strong></div>${r.candidate?`<div>Adapter<strong>${score(r.candidate)}</strong></div>`:''}</div>
    <p>${esc(r.note)}</p>${pairs(metrics)}${missing}
    ${rows?`<details><summary>Results by subject</summary>${rows}</details>`:''}
    <div class="between">${[['Published report',r.url],['Worked solutions',r.guide]]
      .filter(([,url])=>url?.startsWith('https://github.com/CBaranowski1/SolveAloud/'))
      .map(([label,url])=>`<a href="${esc(url)}" target="_blank" rel="noreferrer">${label} ${icon('arrow-up-right',15)}</a>`).join('')}</div>`,badge(r.complete?'Complete':'Incomplete',r.complete?palette[1]:palette[3]),'run');
}
function benchmarks(data) {
  const cards=rows=>`<div class="runGrid">${rows.map(runCard).join('')}</div>`;
  const trends=data.trends.filter(t=>t.points.length>1).map(t=>{
    const points=t.points.slice(-30);
    const gap=Number(t.delta_pp);
    return panel(t.label+' · '+t.variant,lines([['Score',points.map(p=>p.percent),palette[0]]],{ceiling:100,unit:'%',labels:points.map(p=>dateLabel(dateOf(p.at)))})+
      `<p>${t.points.length} comparable runs. Change from first to latest, in percentage points. The chart shows the last ${points.length} runs.</p>`,badge((gap>0?'+':'')+gap.toFixed(1)+' pts'),'graph');
  });
  return heading('Benchmarks','Model results are independent of your practice scores.')+
   data.warnings.map(w=>`<p class="warning">${esc(w)}</p>`).join('')+
   (trends.join('')||panel('Is the model improving?',`<p>Two comparable local runs are needed to show a change. Run Test-Math or Compare-STEM on your computer, then refresh this page. Keep the same test and settings. Your readings do not automatically retrain Qwen.</p>`,badge('Awaiting data',palette[3])))+
   (data.local.length?'<h2 class="sectionTitle">Your computer</h2>'+cards(data.local):'')+
   '<h2 class="sectionTitle">Published evaluations</h2><p>Scores use full credit over the entire test. Unfinished items stay in the denominator. Different tests measure different skills.</p>'+cards(data.published);
}

function devices() {
  const g=state.glasses;
  return heading('Devices & audio','Control what enters your vault and what leaves it.')+
    `<div class="runGrid">
    ${panel('Camera & imports',`<p>Choose a camera exposed to this computer, including USB glasses with webcam support. You can also import an image, PDF, table or text.</p>
      <p>Check the transcription before saving. Page photos are optional.</p>${captureButton()}`,icon('camera'))}
    ${panel('Read aloud','<div id="voice"></div>',icon('headphones'))}
    ${panel('Glasses adapter',`<p>For a companion app with access to a camera or transcript. Point the adapter to the local port, then pair with the temporary key. Each capture waits for your review.</p>
      ${g.enabled?`<code>http://127.0.0.1:${g.port}</code>
        ${pairToken?`<details><summary>Reveal temporary key</summary><code>${esc(pairToken)}</code>${action('copy',icon('copy',15)+'Copy key','link')}</details>`:'<p>Disable and pair again if you need a new key.</p>'}
        <div class="row">${action('disable','Revoke access','dangerBtn')}${action('incoming','Check inbox','secondary')}</div>`:
      action('enable',icon('link',16)+'Enable pairing','secondary')}
      <p>Only send a reply if you want the paired app to receive that text. See the glasses port guide included with SolveAloud.</p>`,badge(g.enabled?'Enabled':'Off',g.enabled?palette[1]:palette[3]))}
    ${panel('This computer',`<p>${state.tutor?'The desktop tutor is available for questions, explanations, summaries and translation.':'Start Desktop with Qwen for tutoring. You can still search, extract passages, practice and listen in local mode.'}</p>
       <p>For a Quest 3 and desktop together, start the USB tutor with the <code>--dashboard</code> option. Refresh the vault after a headset sync.</p><p>On macOS and Linux the database is stored as a private file. Use disk encryption for sensitive material.</p>`,icon('laptop'))}
    </div>`;
}
function photo() {
  return book.images.includes(page+1)?action('zoom',picture(book.id,page+1)+icon('expand',16),'pageImage','aria-label="Enlarge page photo"'):'';
}
function result() {
  if (pending) return blank('Preparing your answer','You can keep reading while the local tutor works.','','sparkles');
  const saved=book.summaries[selected];
  const response=reply||saved;
  if(!response) return blank('Study this reading',state.tutor?'Ask a question or summarize the reading with Qwen.':'Pull out key passages with page references. Start Desktop with Qwen for full explanations.','','sparkles');
  const versions=book.summaries.map((s,i)=>option(i,(s.task==='extract'?'Extract':'Qwen')+' · '+timestamp(s.at),selected)).join('');
  const stars = !reply?`<div class="stars"><small>Helpful?</small>${[1,2,3,4,5].map(n=>
    action('rate',icon('star',17),saved.rating>=n?'lit':'',`data-value="${n}" aria-label="${n} out of 5" aria-pressed="${saved.rating===n}"`)).join('')}</div>`:'';
  return `<div class="row answerTools">${!reply?`<select id="versions" aria-label="Summary version">${versions}</select>`:
    badge(reply.label)}${tool('listenAnswer','volume-2','Read answer aloud')}${reply&&saved?action('saved','Summaries','link'):''}</div>
    ${!reply?`<small>${plural(saved.words,'word')} · ${number(saved.sourceWords)} source words · ${saved.task==='extract'?'Offline':timing(saved.latencyMs)}${saved.current?'':' · Source has changed. Page links disabled.'}</small>`:''}
    ${book.summaryCount>book.summaries.length?'<p>Showing the latest 50 summaries.</p>':''}
    <div class="prose" id="answerText">${esc(response.text)}</div>
    ${reply?.partial?`<p>The response reached its limit.</p>${action('continue','Continue answer','secondary')}`:''}
    ${stars}${receipt?.book===book.id?action('reply',icon('glasses')+'Send this answer to glasses','secondary'):''}`;
}
function reading() {
  const content = book.pages[page]||'';
  const summaryAction=action('summarize',icon('sparkles',16)+'Summarize','primary');
  return link('Back to vault','vault')+
    heading(book.title,book.subject+' · '+plural(book.words,'word')+' · '+sources[book.source]+book.tags.map(t=>' · #'+t).join(''),
      `<div class="row">${action('edit',icon('pencil-line',15)+'Organize','secondary') }${tool('delete','trash-2','Delete computer copy')}</div>`)+
    `<div class="reader">
    ${panel('Original',`<div class="readerPage">${photo()}<div class="prose">${esc(content||'Photo only. Capture the page with text to use the tutor.')}</div></div>`,
      `<div class="row">${tool('listen','volume-2','Read page aloud')}${tool('prev','chevron-left','Previous page',page?'':'disabled')}<label><input class="pageNum" id="page" aria-label="Page number" type="number" min="1" max="${book.pageCount}" value="${page+1}"> / ${book.pageCount}</label>${tool('next','chevron-right','Next page',page+1>=book.pageCount?'disabled':'')}</div>`)}
    ${panel(state.tutor?'Qwen tutor':'Study tools',`<div class="row wrap toolRow">${book.words?summaryAction:''}
       ${content.trim()?action('practice',icon('target',15)+'Practice','secondary'):''}
       ${state.tutor&&book.words?action('explain','Explain','secondary')+action('guide','Study guide','secondary')+action('extract','Extract','secondary'):''}
       ${action('score','Log score','secondary')}</div>
       <div id="result">${result()}</div>
       ${book.words?`<form id="ask" autocomplete="off"><div class="row"><input id="question" required maxlength="12000" aria-label="Question" placeholder="${state.tutor?'Ask about this reading…':'Find a passage…'}">
        ${SolveAloudVoice.canListen?tool('mic','mic','Dictate a question'):''}<button class="primary" ${pending?'disabled':''} aria-label="Send">${icon('send',16)}</button></div>
        ${state.tutor?'<select id="task" aria-label="Tutor task"><option value="ask">Ask tutor</option><option value="verify">Check a solution</option><option value="translate">Translate page into…</option></select>':'<small>Offline mode uses quoted passages. Launch Start-Desktop for Qwen.</small>'}</form>`:''}`,
        badge(plural(book.summaryCount,'version')))}
    </div>`;
}
function typeset() {
  const target=$('#answerText');
  if (!target) return;
  const text=target.textContent;
  target.replaceChildren();
  let end=0;
  for (const match of text.matchAll(/\[p\.\s*(\d{1,4})\]|\$\$([^$]{1,1800})\$\$|\$([^$\n]{1,900})\$/g)) {
    target.append(text.slice(end,match.index));
    const node=document.createElement(match[1]?'button':'span');
    node.textContent=match[0];
    if(match[1]) {
      node.className='citation';
      node.dataset.action='cite';
      node.dataset.page=Number(match[1])-1;
      node.disabled=(!reply && !book.summaries[selected]?.current) || Number(match[1])<1||Number(match[1])>book.pageCount;
    } else if (window.katex) {
      try { katex.render(match[2]||match[3],node,{displayMode:!!match[2],trust:false,maxSize:10,maxExpand:150,strict:'error'}); }
      catch { node.textContent=match[0]; }
    }
    target.append(node);
    end=match.index+match[0].length;
  }
  target.append(text.slice(end));
}
async function fetchPhoto(img) {
  try {
    const blob=await api('image/'+img.dataset.image);
    if (!img.isConnected) return;
    img.src=URL.createObjectURL(blob);
    loadedImages.push(img.src);
  } catch { img.alt='Photo unavailable'; }
}
function loadImages(root) {
  imageObserver=new IntersectionObserver(entries=>{
    for(const entry of entries) {
      if(!entry.isIntersecting || !entry.target.isConnected) continue;
      imageObserver.unobserve(entry.target);
      fetchPhoto(entry.target);
    }
  },{rootMargin:'180px'});
  root.querySelectorAll('[data-image]').forEach(img=>imageObserver.observe(img));
}
function releaseImages() {
  imageObserver?.disconnect();
  loadedImages.forEach(url=>URL.revokeObjectURL(url));
  loadedImages=[];
}
async function render({keep=false,only=false}={}) {
  const id=++renderId;
  $('#tip').hidden=true;
  cleanupVoice?.();
  cleanupVoice=null;
  releaseImages();
  if(!only) shell();
  let html;
  if (view==='benchmarks') {
    main.innerHTML='<div class="blank">Reading benchmark reports…</div>';
    html=benchmarks(await api('benchmarks'));
  } else html=({overview,vault:library,images:library,summaries:library,reading,devices,progress})[view]();
  if(id!==renderId) return;
  if(['progress','overview'].includes(view)&&state.eventCount>events.length) html+=`<p>Activity uses the latest ${number(events.length)} of ${number(state.eventCount)} events.</p>`;
  main.innerHTML=html;
  document.title='SolveAloud · '+(nav[view]?.[1]||'Reading');
  if (view==='devices') cleanupVoice=SolveAloudVoice.mount($('#voice'));
  if (view==='reading') typeset();
  loadImages(main);
  if(!keep) { window.scrollTo(0,0); main.focus({preventScroll:true}); }
}
function menu(open) {
  $('#veil').hidden=!open;
  document.body.classList.toggle('menu',open);
  if(open) $('#sidebar .navItem').focus();
}
function reset() {search=subject=source='';sort='newest';pagination=60;}
function leave() {
  ++requestId;
  menu(false);
  SolveAloudVoice.stop();
  Engine.clear();
  book=null;
  reply=null;
  page=selected=0;
}
function go(to,filter='') {
  leave();
  reset();
  subject=filter;
  view=to;
  return render();
}
let requestId=0;
async function openBook(id,n=0) {
  const request=++requestId;
  const item=await api('book/'+id);
  if(request!==requestId) return;
  leave();
  book=item;
  page=Math.min(n,item.pages.length-1);
  view='reading';
  return render();
}
async function refresh() {
  updateData(await api('overview'));
  if(view==='reading') {
    if (pending) return toast("Please refresh after the tutor responds.");
    if (!byId(book.id)) return go('vault');
    const id=book.id;
    const item=await api('book/'+id);
    if(book?.id!==id) return;
    if(book.revision!==item.revision) {reply=null;page=0;}
    book=item;
    selected=0;
  }
  await render({keep:true});
}
function capture(initial) {
  cleanupCapture=SolveAloudCapture.mount(captureModal,{
    initial,
    onClose:()=>captureModal.close(),
    onSave:async data=>{
      const result=await api('create',data);
      if(initial) receipt={book:result.id,id:initial.id};
      reset();
      try {
        updateData(await api('overview'));
        await openBook(result.id);
      } catch {toast('Reading saved. Refresh to open it.');}
    }
  });
  captureModal.showModal();
}
captureModal.addEventListener('close',()=>{cleanupCapture?.();cleanupCapture=null;});
function dialog(title,body) {
  modal.innerHTML=`<div class="between"><h2>${esc(title)}</h2>${tool('close','x','Close')}</div>${body}<p role="alert" class="error"></p>`;
  modal.showModal();
}
function practice() {
  const item=Engine.quiz(book.pages,page);
  dialog('Practice recall',`<p class="prose">${esc(item.question)}</p>
    ${action('reveal','Reveal answer','primary')}
    <div id="key" hidden><p class="prose">${esc(item.answer)}</p><p>How did you do?</p><div class="row">${action('mark','Missed it','secondary','data-value="0"')}${action('mark','Got it','primary','data-value="1"')}</div></div>`);
}
function edit() {
  dialog('Organize reading',`<form id="edit" autocomplete="off"><label>Title<input name="title" required maxlength="256" value="${esc(book.title)}"></label>
    <label>Subject<input name="subject" list="topics" maxlength="80" value="${esc(book.subject)}"></label>
    <datalist id="topics">${subjects.map(([s])=>option(s,s,'')).join('')}</datalist>
    <label>Tags, separated by commas<input name="tags" value="${esc(book.tags.join(', '))}"></label>
    <small>Up to 12 tags, 40 characters each.</small><button class="primary">Save changes</button></form>`);
}
function score() {
  dialog('Log a practice score',`<form id="score"><label>Questions correct<input type="number" name="correct" min="0" max="10000" required></label>
    <label>Questions attempted<input type="number" name="total" min="1" max="10000" required></label>
    <button class="primary">Save score</button></form>`);
}
function showAnswer() {
  if(view!=='reading') return;
  $('#result').innerHTML=result();
  typeset();
  if ($('#ask button.primary')) $('#ask button.primary').disabled=pending;
}
async function tutor(task,question) {
  if(pending) return toast('One question is already in progress.');
  const current=book, previous=reply;
  let generated=null;
  const data={id:book.id,revision:book.revision,page:page+1,task,question};
  if(task==='continue'&&previous) data.prior='Original problem: '+previous.question.slice(0,2900)+'\nLast visible steps of the incomplete answer:\n'+previous.text.slice(-5800);
  else if(previous && task==='ask') data.prior='Previous exchange:\n'+previous.question.slice(0,2000)+'\n'+previous.text.slice(-6000);
  pending=true;
  showAnswer();
  try {
    if(task==='extract') {
      await api('extract',{id:current.id,revision:current.revision,text:Engine.summary(current.pages)});
      if(current.id===book?.id) reply=null;
    } else if(!state.tutor) {
      reply={text:Engine.answer(current.pages,page,question),label:'Passage search',question};
      return;
    } else {
      const answer=await api('chat',data);
      if(task==='summary' && !answer.partial) generated=answer;
      if(current.id===book?.id && current.revision===book.revision) {
        if(generated) reply={...answer,label:'Summary · save unconfirmed',question};
        else reply={...answer,label:tasks[task],question:task==='continue'?previous.question:question};
      } else toast('Tutor finished. Complete summaries appear in the vault.');
    }
    updateData(await api('overview'));
    if(book?.id===current.id) {
      const item=await api('book/'+current.id);
      if(book?.id===current.id) {
        book=item;
        page=Math.min(page,item.pages.length-1);
        selected=0;
        if(generated) {
          const saved=item.summaries.findIndex(v=>v.current&&v.text===generated.text);
          if(saved>=0) {selected=saved;reply=null;}
          else {
            reply={...generated,label:'Summary · save unconfirmed',question};
            toast('Could not confirm this summary was saved. Check the current reading.');
          }
        }
      }
    }
  } finally {
    pending=false;
    if(book===current || book?.id===current.id) await render({keep:true});
    else showAnswer();
  }
}

async function dispatch(b) {
  const {action:a,to,value,id}=b.dataset;
  const n=Number(value);
  switch(a) {
    case 'menu': return menu($('#veil').hidden);
    case 'close': return modal.close();
    case 'go': return go(to);
    case 'subject': return go('vault',value);
    case 'clear': return go(view);
    case 'more': pagination+=60; return render({keep:true});
    case 'refresh': await refresh(); return toast('Vault refreshed');
    case 'read': return openBook(id,Number(b.dataset.page)||0);
    case 'capture': return capture();
    case 'prev': case 'next': case 'cite':
      page=a==='cite'?Number(b.dataset.page):page+(a==='next'?1:-1);
      SolveAloudVoice.stop();
      await render({keep:true,only:true});
      if(a==='cite') $('.readerPage').scrollIntoView({block:'nearest'});
      return;
    case 'zoom':
      if(!$('.pageImage img').src) return;
      dialog('Page '+(page+1),picture(book.id,page+1));
      $('#modal img').src=$('.pageImage img').src;
      return;
    case 'listen': return SolveAloudVoice.speak(book.pages[page]);
    case 'listenAnswer': return SolveAloudVoice.speak((reply||book.summaries[selected]).text);
    case 'mic': return SolveAloudVoice.listen(t=>{if($('#question')) $('#question').value=t;});
    case 'stop': return SolveAloudVoice.stop();
    case 'saved': reply=null;return showAnswer();
    case 'edit': return edit();
    case 'delete':
      return dialog('Delete this computer copy?',`<p>${esc(book.title)} and its photos, summaries and activity will be removed from this computer. A copy on a headset can sync again.</p><div class="row">${action('close','Cancel','secondary')}${action('confirm','Delete reading','dangerBtn')}</div>`);
    case 'confirm':
      await api('delete',{id:book.id});
      modal.close();
      updateData(await api('overview'));
      return go('vault');
    case 'rate': {
      const target=book.summaries[selected];
      await api('rate',{id:target.id,rating:n});
      target.rating=n;
      showAnswer();
      updateData(await api('overview'));
      return;
    }
    case 'practice': return practice();
    case 'reveal': b.hidden=true;$('#key').hidden=false;return;
    case 'score': return score();
    case 'mark':
      await api('quiz',{id:book.id,correct:n,total:1});
      modal.close();
      updateData(await api('overview'));
      return toast('Practice result saved');
    case 'summarize': return tutor(state.tutor?'summary':'extract','Summarize this whole reading with page references.');
    case 'extract': return tutor('extract','');
    case 'explain': return tutor('explain','Explain this page step by step.');
    case 'guide': return tutor('guide','Prepare a study guide for the whole reading.');
    case 'continue': return tutor('continue','Complete the answer.');
    case 'enable':
      pairToken=(await api('enable',{})).token;
      return refresh();
    case 'disable':
      await api('disable',{});
      pairToken=''; receipt=null;
      return refresh();
    case 'copy':
      await navigator.clipboard.writeText(pairToken);
      return toast('Key copied. Keep it private.');
    case 'incoming': {
      const item=await api('take',{});
      state.glasses.pending=false;
      announceCapture(state.glasses);
      if(!item) return toast('No capture waiting.');
      receipt=null;
      return capture(item);
    }
    case 'reply': {
      const result=await api('reply',{id:receipt.id,text:(reply||book.summaries[selected]).text});
      receipt=null;
      showAnswer();
      return toast(result.ok?'Answer shared with the paired adapter.':'The capture expired. Send a new page.');
    }
  }
}
document.addEventListener('click',async event=>{
  const b=event.target.closest('[data-action]');
  if(!b||b.disabled||b.dataset.wait) return;
  b.dataset.wait='1';
  try { await dispatch(b); } catch(e) { fail(e); } finally { delete b.dataset.wait; }
});
document.addEventListener('submit',async event=>{
  event.preventDefault();
  const f=event.target;
  if(f.dataset.wait) return;
  const values=Object.fromEntries(new FormData(f));
  f.dataset.wait='1';
  try {
    if(f.id==='edit') {
      const payload={...values,id:book.id,tags:values.tags.split(',').map(s=>s.trim()).filter(Boolean)};
      if(payload.subject===book.subject) delete payload.subject;
      await api('edit',payload);
    } else if(f.id==='score') {
      if(+values.correct>+values.total) throw Error('Correct answers cannot exceed questions attempted.');
      await api('quiz',{id:book.id,correct:+values.correct,total:+values.total});
    } else if(f.id==='ask') {
      let q=$('#question').value.trim();
      const task=$('#task')?.value || 'ask';
      if(!q) return;
      if(task==='translate') q='Translate the current page into '+q;
      await tutor(task,q);
      return;
    } else return;
    modal.close();
    await refresh();
    toast('Saved');
  } catch(e) {fail(e);} finally {delete f.dataset.wait;}
});
document.addEventListener('change',e=>{
  const {id,value}=e.target;
  if(id==='period') period=Number(value);
  else if(id==='subject') subject=value;
  else if(id==='sort') sort=value;
  else if(id==='source') source=value;
  else if(id==='versions') {selected=Number(value);return showAnswer();}
  else if(id==='page') page=Math.min(book.pageCount,Math.max(1,Math.floor(Number(value))))-1;
  else return;
  pagination=60;
  render({keep:true,only:true}).catch(fail);
});
document.addEventListener('input',e=>{
  if(e.target.id!=='search') return;
  if(view!=='vault') {
    leave();
    view='vault';
    document.querySelectorAll('.navItem[aria-current]').forEach(n=>n.removeAttribute('aria-current'));
    $('.navItem[data-to="vault"]').setAttribute('aria-current','page');
  }
  search=e.target.value;
  pagination=60;
  render({keep:true,only:true}).catch(fail);
  window.scrollTo(0,0);
});
document.addEventListener('keydown',e=>{
  if($('dialog[open]')) return;
  if (e.target.matches('.point') && ['ArrowLeft','ArrowRight'].includes(e.key)) {
    e.preventDefault();
    const next=e.key==='ArrowLeft'?e.target.previousElementSibling:e.target.nextElementSibling;
    if(next?.matches('.point')) {
      e.preventDefault();
      e.target.tabIndex=-1;
      next.tabIndex=0;
      next.focus();
    }
    return;
  }
  if(e.key==='Escape') menu(false);
  if(e.key==='/'&&!/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)&&$('#search')){
    e.preventDefault();
    $('#search').focus();
  }
});
function tip(e) {
  const t=$('#tip'), b=e.target.closest?.('[data-tip]');
  t.hidden=!b;
  if(!b)return;
  t.textContent=b.dataset.tip;
  const box=b.getBoundingClientRect();
  t.style.left=Math.max(8,Math.min(window.innerWidth-t.offsetWidth-8,box.x+box.width/2-t.offsetWidth/2))+'px';
  t.style.top=Math.max(8,box.top-t.offsetHeight-9)+'px';
}
document.addEventListener('pointerover',tip);
document.addEventListener('focusin',tip);
window.addEventListener('scroll',()=>{$('#tip').hidden=true;});
window.addEventListener('solvealoudvoicechange',voiceButton);
window.addEventListener('pagehide',()=>{SolveAloudVoice.stop();releaseImages();});
async function boot() {
  updateData(await api('overview'));
  await render();
  let polling=false;
  setInterval(async()=>{
    if(polling||document.hidden||captureModal.open||modal.open) return;
    polling=true;
    try {
      const {stamp,glasses:g}=await api('updates');
      if(g.pending!==state.glasses.pending) announceCapture(g);
      if($('.deviceStatus')?.textContent==='Disconnected') shell();
      state.glasses=g;
      if(stamp!==state.stamp && !pending && !$('dialog[open]')) {
        // Pull in new Quest activity without replacing an active editor, answer or search.
        const idle=()=>['overview','progress','vault','summaries','images'].includes(view) &&
          !['INPUT','SELECT','TEXTAREA','BUTTON'].includes(document.activeElement.tagName) &&
          !document.body.classList.contains('menu') && !$('dialog[open]');
        if (idle()) {
          const current=renderId, data=await api('overview');
          if(current===renderId && idle()) {
            updateData(data);
            await render({keep:true});
          }
        } else {
          const button=$('#bar [data-action="refresh"]');
          if(button) {
            button.classList.add('changed');
            button.title='New activity available. Refresh the vault.';
          }
        }
      }
    } catch {
      announceCapture(null);
      const status=$('.deviceStatus');
      if(status) status.textContent='Disconnected';
    } finally { polling=false; }
  },3000);
}
boot().catch(e=>{main.innerHTML=blank('Could not open the vault',e.message,action('refresh','Try again','secondary'),'shield-check');});
})();
