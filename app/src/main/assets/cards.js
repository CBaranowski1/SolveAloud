'use strict';
// The deck belongs to one IndexedDB reading. No microphone, network or global timers.
(() => {
  const MINUTE=60000, DAY=1440*MINUTE, LIMIT=500;
  const waiting=c=>c.due<=Date.now();
  const order=(a,b)=>(a.due||Infinity)-(b.due||Infinity)||0; // Stable ties keep the source page first.
  function deckFor(book){
    if(!book||!Array.isArray(book.cards))return [];
    return book.cards.filter(c=>c&&Number.isInteger(c.page)&&c.page>=1&&c.page<=book.pages.length&&
      typeof c.q==='string'&&typeof c.a==='string'&&c.q.trim()&&c.a.trim()&&
      Number.isFinite(c.due)&&Number.isInteger(c.level)&&c.level>=0&&c.level<=6&&
      (!c.quote||book.pages[c.page-1].includes(c.quote)));
  }
  window.cardStats=function(){
    const deck=deckFor(doc),due=deck.filter(waiting).sort(order),mastered=deck.filter(c=>c.level>=3).length;
    return {due:due.length,learning:deck.length-mastered,total:deck.length,mastered,page:due[0]?.page};
  };

  // Use exact fragments. Prefer equations, definitions and quantities over arbitrary words.
  function fragment(quote,page){
    if(quote.length>360||quote.length<3||!/[\p{L}\p{N}]/u.test(quote))return;
    const raw=quote.replace(/^\$\$?([\s\S]*?)\$\$?$/,'$1').trim();
    const eq=raw.match(/^([^=<>]{1,76}?)\s*([=≈≡→])\s*([^=]{1,140})$/u);
    if(eq&&!/[<>!]=/.test(raw)&&eq[1].trim()&&eq[3].trim()&&eq[1].split(/\s+/).length<=6){
      let left=eq[1].trim(),right=eq[3].trim();
      if(quote.startsWith('$')&&quote.endsWith('$')){
        left='$'+left+'$';right='$'+right+'$';
      }
      return {q:left+' '+eq[2]+' ____',a:right,quote,page,rank:4};
    }
    if(/[=≈≡→]/u.test(quote))return;
    const term=quote.match(/^(.{2,55}?)\s+(?:is defined as|refers to|represents|denotes|measures|equals|means|is|are)\s+(.{8,})$/iu);
    let hidden,rank=1;
    if(term&&!/^(?:it|this|they|these|there|that|which|what|we|he|she|how|why|when|where)\b/i.test(term[1])){
      hidden=term[1];rank=3;
    }else{
      const quantity=quote.match(/[-+−]?\d+(?:,\d{3})*(?:\.\d+)?(?:[eE][+-]?\d+)?(?:%|°[CF])?/);
      if(quantity&&quote.length>18){hidden=quantity[0];rank=2}
      else{
        const words=quote.match(/[\p{L}\p{M}][\p{L}\p{M}’-]*/gu)||[];
        if(words.length<3)return;
        hidden=words.filter(w=>w.length>=3).sort((a,b)=>b.length-a.length)[0];
      }
    }
    if(!hidden||quote.includes('____')||quote.includes('$')||quote.includes('\\'))return;
    const q=quote.replace(hidden,'____');
    if(q.toLowerCase().includes(hidden.toLowerCase()))return;
    return {q,a:hidden,quote,page,rank};
  }
  function generate(book,deck){
    const seen=new Set(deck.map(c=>c.q.toLowerCase()));
    const start=deck.length,count=book.pages.length,capacity=Math.min(12,LIMIT-start);
    const options=[];
    for(let i=0;i<count&&options.length<capacity;i++){
      const n=(book.index+i)%count;
      const candidates=[];
      const text=book.pages[n],lines=text.slice(0,16000).split(/\n+|(?<=[.!?])\s+/u);
      if(text.length>16000)lines.pop(); // Never teach a fragment cut off by the scan window.
      for(const line of lines){
        const c=fragment(line.trim(),n+1);
        if(c&&!seen.has(c.q.toLowerCase()))candidates.push(c);
        if(candidates.length===16)break;
      }
      if(candidates.length)options.push(candidates.sort((a,b)=>b.rank-a.rank));
    }
    for(let i=0;i<16&&deck.length<start+capacity;i++){
      for(const list of options){
        const c=list[i];
        if(!c||seen.has(c.q.toLowerCase()))continue;
        seen.add(c.q.toLowerCase());
        deck.push({q:c.q,a:c.a,page:c.page,quote:c.quote,due:0,level:0});
        if(deck.length===start+capacity)break;
      }
    }
    return deck.length-start;
  }
  function interval(ms){
    if(ms<=0)return 'now';
    if(ms<60*MINUTE)return Math.ceil(ms/MINUTE)+' min';
    if(ms<DAY)return Math.ceil(ms/(60*MINUTE))+' hr';
    return Math.ceil(ms/DAY)+(ms===DAY?' day':' days');
  }
  window.openCards=function(){
    const book=doc;
    if(!book)return;
    quiet();
    modal('Flashcards');
    const host=$('body'),root=node('div','fc');
    host.append(root);
    const first=!Array.isArray(book.cards);
    const deck=book.cards=deckFor(book);
    let undo=null,notice='',timer;
    dismiss=()=>{clearTimeout(timer);quiet()};
    function save(){
      if(doc!==book)return;
      persist().then(ok=>{
        if(ok===false&&root.isConnected){
          const error=node('div','error','Could not save cards. Free some storage before closing.');
          error.setAttribute('role','alert');root.prepend(error);
        }
      });
    }
    function control(id,label,cb,cls='border',svg=''){
      const b=button(label,cls,cb,svg);b.id='fc-'+id;return b;
    }
    function clear(){
      clearTimeout(timer);quiet();root.replaceChildren();host.scrollTop=0;
    }
    function label(text){return node('div','fc-label',text)}
    function edit(c){
      clear();
      const inputs=[];
      for(const [title,value,id] of [['Question',c?.q||'','front'],['Answer',c?.a||'','back']]){
        const l=node('label','',title),t=node('textarea');
        t.id='fc-'+id;t.rows=3;t.maxLength=1200;t.value=value;
        l.append(t);inputs.push(t);root.append(l);
      }
      const page=node('input'),l=node('label','','Source page');
      page.type='number';page.value=c?.page||book.index+1;page.min=1;page.max=book.pages.length;
      page.id='fc-page';l.append(page);root.append(l);
      const error=node('div','error');error.setAttribute('role','alert');
      const row=node('div','row bottom');
      if(c)row.append(control('delete','Delete card',()=>{
        clear();root.append(node('h3','','Delete this card?'),node('p','',c.q));
        const actions=node('div','row');
        actions.append(control('keep','Cancel',()=>edit(c)),control('confirm','Delete',()=>{
          deck.splice(deck.indexOf(c),1);undo=null;save();show();
        },'danger border'));root.append(actions);
      },'danger'));
      row.append(control('cancel','Cancel',()=>show(c)),control('save','Save card',()=>{
        const [q,a]=inputs.map(t=>t.value.trim()),n=page.valueAsNumber;
        if(!q||!a){error.textContent='Enter both a question and an answer.';return}
        if(!Number.isInteger(n)||n<1||n>book.pages.length){error.textContent='Choose an existing page.';return}
        if(deck.some(x=>x!==c&&x.q.toLowerCase()===q.toLowerCase())){error.textContent='That question is already in the deck.';return}
        const item={q,a,page:n,due:0,level:0};
        if(c)deck.splice(deck.indexOf(c),1,item);else deck.push(item);
        undo=null;save();show(item);
      },'primary'));
      root.append(error,row);inputs[0].focus();
    }
    function show(preferred,flipped=false){
      clear();
      const stats=cardStats(),pending=deck.filter(waiting).sort(order);
      const c=preferred||pending[0];
      const head=node('div','row fc-top');
      head.append(label(stats.due+' due  ·  '+stats.total+(stats.total===1?' card':' cards')),node('div','grow'),node('span','fc-light',stats.mastered+' mastered'));
      root.append(head);
      if(notice){root.append(node('p','',notice));notice=''}
      if(c){
        const panel=node('div','fc-card'),bar=node('div','row'),front=node('div','fc-content');
        panel.setAttribute('aria-live','polite');
        bar.append(control('source','Page '+c.page,()=>{closeDialog();go(c.page-1)},'','book-open'),
          node('div','grow'),control('listen','Listen',()=>voice?quiet():speak(flipped?c.a:c.q.replace('____',' blank ')),'','volume-2'),
          control('edit','Edit',()=>edit(c),''));
        panel.append(bar,label(c.quote?'Fill in the blank':'Question'));
        format(front,c.q);panel.append(front);
        if(flipped){
          const back=node('div','fc-content fc-answer');
          format(back,c.a);panel.append(label('Answer'),back);
          if(c.quote){const quote=node('div','fc-quote');format(quote,c.quote);panel.append(quote)}
        }
        root.append(panel);
        if(!flipped)root.append(control('reveal','Show answer',()=>show(c,true),'primary fc-wide'));
        else{
          const rate=node('div','fc-rate'),next=Math.min(c.level+1,6);
          for(const [id,title,level,delay] of [
            ['again','Again',0,5*MINUTE],
            ['hard','Hard',Math.max(0,c.level-1),c.level>1?DAY:30*MINUTE],
            ['good','Got it',next,[1,3,7,14,30,60][next-1]*DAY]
          ]){
            const b=control(id,title,()=>{
              undo={c,level:c.level,due:c.due};c.level=level;c.due=Date.now()+delay;save();show();
            },id==='good'?'primary':'border');
            b.append(node('small','','in '+interval(delay)));rate.append(b);
          }
          root.append(rate);
        }
      }else{
        root.append(node('h3','',deck.length?'All caught up':'Make a flashcard'));
        if(deck.length){
          const next=deck.slice().sort(order)[0],ms=next.due-Date.now();
          root.append(node('p','','Next review in '+interval(ms)+'. A card reaches mastery at a seven-day interval.'));
          timer=setTimeout(()=>{if(root.isConnected)show()},Math.max(100,Math.min(ms+1,60000)));
          root.append(control('practice','Practice early',()=>show(next),'primary fc-wide'));
        }else root.append(node('p','','Write your own question or generate blanks from the reading. Short passages may need a custom card.'));
      }
      const actions=node('div','row fc-actions');
      if(c&&deck.length>1)actions.append(control('next','Next card',()=>show(deck[(deck.indexOf(c)+1)%deck.length])));
      if(undo)actions.append(control('undo','Undo rating',()=>{
        const {c,level,due}=undo;undo=null;c.level=level;c.due=due;save();show(c,true);
      }));
      if(deck.length<LIMIT){
        actions.append(control('add','New card',()=>edit(),'border','plus'),control('generate','Generate cards',()=>{
          const n=generate(book,deck);
          if(n)save();
          notice=n?'Added '+n+(n===1?' card.':' cards.'):'No new passages found. Try a custom card.';
          show(n?deck[deck.length-n]:c,flipped&&!n);
        }));
      }
      root.append(actions);
    }
    if(first){generate(book,deck);save()}
    show();
  };
})();
