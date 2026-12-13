'use strict';
let appendNext=false;
function destinations(){
  return doc.example||doc.blank?'':'<label><input type="checkbox" id="append">Append to the current reading</label>';
}
function addReading(){
  quiet();
  modal('Add reading','<div class="files"><button class="border" id="pick"><i data-i="file-up"></i>Open file</button><button class="border" id="take"><i data-i="scan-line"></i>Scan page</button></div>'+
    '<p>Open a PDF, image, CSV, TSV, TXT or Markdown file, or paste text below. Text extraction and storage happen on this headset.</p>'+
    '<label>Title<input id="name" maxlength="160" placeholder="Optional"></label><label>Reading<textarea id="paste" rows="5" maxlength="2000000" placeholder="Paste a chapter, article or theorem…"></textarea></label>'+
    destinations()+'<div class="row bottom"><button class="primary" id="savePaste">Save text</button></div>');
  $('pick').onclick=()=>{appendNext=!!$('append')?.checked;$('file').value='';$('file').click()};
  $('take').onclick=()=>scanNow(!!$('append')?.checked);
  $('savePaste').onclick=()=>{
    const s=$('paste').value.trim();
    if(!s)return warn('Paste some text first or choose Open file.');
    storePages(Engine.split(s),$('name').value.trim()||s.split('\n')[0].slice(0,65),'Pasted text',!!$('append')?.checked);
  };
}
async function storePages(pages,title,source,append){
  if(!pages.some(p=>p.trim()))return warn('No readable text found. Check the page or try another file.');
  if(pages.length+(append?doc.pages.length:0)>4000)return warn('Split this reading into files of at most 4,000 pages.');
  const count=ps=>ps.reduce((n,s)=>n+s.length,0);
  if(count(pages)+(append?count(doc.pages):0)>2000000)return warn('Keep each reading under 2 million characters.');
  const before=doc;
  const book=append?{...doc,index:doc.pages.length,pages:doc.pages.concat(pages)}:{id:crypto.randomUUID(),title:title||'Untitled reading',source,pages,chat:[],index:0};
  book.time=Date.now();
  try{await data('put',book)}catch(e){return warn('Not enough storage to save. Free some space and try again.')}
  if(before.blank)await data('delete',before.id);
  closeDialog();selectBook(book);
  notify('Saved '+pages.length+(pages.length===1?' page.':' pages.'));
}
function editPage(){
  quiet();modal('Edit page','<label>Reading title<input id="name" maxlength="160"></label><label>Page text<textarea id="content" rows="12"></textarea></label><p>Editing clears earlier replies, their ratings and any generated cards whose source text changed. Editing the sample creates a separate reading.</p><div class="row bottom"><button class="primary" id="saveEdit">Save changes</button></div>');
  $('name').value=doc.title;$('content').value=doc.pages[doc.index];
  $('saveEdit').onclick=async()=>{
    const t=$('content').value.trim();
    if(!t)return warn('Enter the page text first.');
    const pages=doc.pages.slice();pages[doc.index]=t;
    if(pages.join('').length>2000000)return warn('Keep this reading below 2 million characters.');
    const updated={...doc,pages,blank:false,chat:[],example:false,time:Date.now(),id:doc.example?crypto.randomUUID():doc.id,title:$('name').value.trim()||doc.title};
    if(doc.cards)updated.cards=doc.cards.filter(c=>!c.quote||pages[c.page-1]?.includes(c.quote));
    try{await data('put',updated)}catch(e){return warn('Could not save this edit. Check free space.')}
    closeDialog();selectBook(updated);notify('Saved changes.');
  };
}
function scanNow(append=false){
  quiet();appendNext=append;closeDialog();
  if(!quest('camera')){$('file').value='';$('file').click()}
}
async function working(title,func,done,onFail){
  const ctl=new AbortController();
  modal(title,'<p id="progress" role="status">Preparing…</p><progress></progress><div class="row bottom"><button id="abort" class="border">Cancel</button></div>');
  dismiss=()=>ctl.abort();$('abort').onclick=closeDialog;
  try{
    const res=await func(s=>{if(!ctl.signal.aborted)$('progress').textContent=s},ctl.signal);
    if(!ctl.signal.aborted){dismiss=null;done(res)}
  }catch(e){
    if(!ctl.signal.aborted){
      dismiss=null;if(onFail)onFail();else addReading();
      warn(e.message||'Could not read the selected material.');
    }
  }
}
async function receivePhoto(src){
  try{
    const blob=typeof src==='string'?await (await fetch(src)).blob():src;
    if(blob.size>25*1024*1024)throw new Error('Choose an image under 25 MB.');
    const image=await createImageBitmap(blob);
    const scale=Math.min(1,3000/Math.max(image.width,image.height));
    const source=node('canvas');source.width=Math.max(1,Math.round(image.width*scale));source.height=Math.max(1,Math.round(image.height*scale));
    const ctx=source.getContext('2d',{willReadFrequently:true});ctx.fillStyle='white';ctx.fillRect(0,0,source.width,source.height);
    ctx.drawImage(image,0,0,source.width,source.height);image.close();scanReview(source);
  }catch(e){warn('Could not decode the image. Try a smaller JPG or PNG.')}
}
function scanReview(src){
  modal('Straighten the page','<div id="scanbox"><canvas id="crop" aria-label="Move each handle to a corner of the printed area"></canvas>'+
    '<div><h3>Drag the four corners</h3><p>Line the handles up with the edges of the text. SolveAloud will straighten the page before transcription.</p><div class="row"><button id="rotate" class="border"><i data-i="rotate-cw"></i>Rotate</button><button class="border" id="resetCrop">Full page</button></div>'+
    '<label>Image filter<select id="filterType"><option value="paper">Even lighting</option><option value="ink">High contrast</option><option value="original">Original</option></select></label>'+
    '<canvas id="filter"></canvas><p id="quality" class="error"></p>'+
    '<div class="row"><button id="retake">Retake</button><button class="primary" id="recognize">Read text</button></div></div></div>',true);
  const c=$('crop'),f=$('filter'),ctx=c.getContext('2d');
  const max=Math.max(src.width,src.height);
  c.width=Math.round(src.width*1000/max);c.height=Math.round(src.height*1000/max);
  const points=[{x:.025,y:.025},{x:.975,y:.025},{x:.975,y:.975},{x:.025,y:.975}];
  let drag=-1;
  const advice=Scan.quality(src);
  function show(){
    ctx.drawImage(src,0,0,c.width,c.height);ctx.fillStyle='#09263877';
    ctx.beginPath();ctx.rect(0,0,c.width,c.height);
    points.forEach(({x,y},i)=>i?ctx.lineTo(x*c.width,y*c.height):ctx.moveTo(x*c.width,y*c.height));
    ctx.closePath();ctx.fill('evenodd');ctx.lineWidth=5;ctx.strokeStyle='#38cfb7';ctx.stroke();
    for(let p of points){ctx.beginPath();ctx.arc(p.x*c.width,p.y*c.height,22,0,Math.PI*2);ctx.fillStyle='#a1ffe0';ctx.fill();ctx.strokeStyle='#07584f';ctx.lineWidth=4;ctx.stroke()}
  }
  function preview(){
    show();
    try{
      const out=Scan.process(src,points,$('filterType').value,430);
      f.width=out.width;f.height=out.height;f.getContext('2d').drawImage(out,0,0);
      $('quality').textContent=advice;$('recognize').disabled=false;
    }catch(e){$('quality').textContent=e.message;$('recognize').disabled=true}
  }
  function pos(ev){
    const r=c.getBoundingClientRect(),clip=v=>Math.max(0,Math.min(1,v));
    return {x:clip((ev.clientX-r.left)/r.width),y:clip((ev.clientY-r.top)/r.height)};
  }
  c.onpointerdown=ev=>{
    const p=pos(ev),dist=points.map(a=>Math.hypot((a.x-p.x)*c.width,(a.y-p.y)*c.height));
    drag=dist.indexOf(Math.min(...dist));c.setPointerCapture(ev.pointerId);points[drag]=p;show();
  };
  c.onpointermove=ev=>{if(drag>=0){points[drag]=pos(ev);show()}};
  c.onlostpointercapture=c.onpointerup=c.onpointercancel=()=>{if(drag>=0){drag=-1;preview()}};
  $('rotate').onclick=()=>{
    const rotated=node('canvas');rotated.width=src.height;rotated.height=src.width;
    const context=rotated.getContext('2d',{willReadFrequently:true});context.translate(src.height,0);context.rotate(Math.PI/2);context.drawImage(src,0,0);scanReview(rotated);
  };
  $('retake').onclick=()=>scanNow(appendNext);
  $('filterType').onchange=preview;
  $('resetCrop').onclick=()=>{points.splice(0,4,{x:0,y:0},{x:1,y:0},{x:1,y:1},{x:0,y:1});preview()};
  preview();
  $('recognize').onclick=()=>{
    const cropped=Scan.process(src,points,$('filterType').value,2300);
    working('Reading the page',(report,signal)=>Ingest.ocr(cropped,report,signal),res=>{
      modal('Check the transcription','<p id="confidence"></p><label>Title<input id="scanTitle" maxlength="160"></label><label>Page text<textarea id="scanText" rows="10" maxlength="150000"></textarea></label>'+destinations()+'<div class="row bottom"><button id="retry">Adjust scan</button><button class="primary" id="keep">Save page</button></div>');
      $('confidence').textContent='English OCR confidence '+Math.round(res.confidence)+'%. Check symbols, fractions and exponents. Only the corrected text will be saved.';
      $('scanText').value=res.text;
      $('scanTitle').value=res.text.trim().split('\n')[0].slice(0,60)||'Scanned page';
      if($('append')){$('append').checked=appendNext;$('append').onchange=()=>{$('scanTitle').disabled=$('append').checked};$('append').onchange()}
      $('retry').onclick=()=>scanReview(src);
      $('keep').onclick=()=>storePages([$('scanText').value.trim()],$('scanTitle').value.trim(),'Page scan',!!$('append')?.checked);
    },()=>scanReview(src));
  };
}
$('file').onchange=()=>{
  const f=$('file').files[0];if(!f)return;
  $('file').value='';
  if(/^image\/(jpeg|png|webp)$/i.test(f.type)||/\.(jpe?g|png|webp)$/i.test(f.name))return receivePhoto(f);
  working('Import reading',(progress,sig)=>Ingest.read(f,progress,sig),res=>{
    const title=f.name.replace(/\.[^.]+$/,'').slice(0,160);
    const save=()=>storePages(res.pages,title,res.source||(/\.pdf$/i.test(f.name)?'PDF':'Text file'),appendNext);
    if(!res.warnings.length)return save();
    modal('Review the import','<p id="details"></p><div class="row bottom"><button class="primary" id="continue">Save reading</button></div>');
    $('details').textContent=res.warnings.join(' ');$('continue').onclick=save;
  });
};
$('scan').onclick=()=>scanNow(!doc.example&&!doc.blank&&doc.source==='Page scan');
$('add').onclick=addReading;$('edit').onclick=editPage;
$('scan').setAttribute('aria-label','Scan page');$('add').setAttribute('aria-label','Add reading');
