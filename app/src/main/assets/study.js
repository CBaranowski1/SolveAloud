'use strict';
// Each reading owns its plan. Only fixed teaching instructions enter the PC prompt.
(() => {
  const levels={
    standard:'Explain at a typical college level. Check assumptions before using a formula.',
    basics:'Define unfamiliar terms and show every step. Start with the prerequisites.',
    advanced:'Use precise notation. Include a derivation and a challenging follow-up when appropriate.'
  };
  const styles={
    example:'Start with a worked example and relate it to the general rule.',
    plain:'Use plain language and short sentences before introducing the notation.',
    proof:'State all hypotheses, explain the key idea and justify each implication.'
  };
  function ratings(){
    const latest=new Map();
    for(const m of doc.chat){
      if(m.page>=1&&m.page<=doc.pages.length&&['got','stuck'].includes(m.rating))latest.set(m.page,m.rating);
    }
    return latest;
  }
  function resolved(level){
    if(level!=='auto')return Object.hasOwn(levels,level)?level:'standard';
    const recent=doc.chat.filter(m=>m.rating==='got'||m.rating==='stuck').slice(-3);
    if(recent.at(-1)?.rating==='stuck')return 'basics';
    if(recent.length===3&&recent.every(m=>m.rating==='got'))return 'advanced';
    return 'standard';
  }
  window.studyHint=function(){
    if(!doc.plan)return '';
    const style=doc.plan.style;
    return 'Teaching preference: '+levels[resolved(doc.plan.level)]+
      (Object.hasOwn(styles,style)?' '+styles[style]:'')+'\n';
  };
  window.studyFeedback=function(m){
    const box=node('div','feedback');
    if(!m.page)return box;
    function paint(){
      box.replaceChildren();
      for(const [value,title] of [['stuck','Still stuck'],['got','Got it']]){
        const b=button(title,value,()=>{
          if(m.rating===value)delete m.rating;else m.rating=value;
          persist();paint();
          notify(!m.rating?'Rating cleared.':doc.plan?.level==='auto'?'Updated your study plan. The next reply will use your recent feedback.':'Saved for this reading. Open My study plan to review.');
        });
        b.setAttribute('aria-pressed',String(m.rating===value));box.append(b);
      }
      box.append(button('Study plan','',openStudy));
    }
    paint();return box;
  };
  window.openStudy=function(){
    quiet();
    modal('My study plan',
      '<div class="hint"><h3 id="planTitle"></h3><p id="planStats"></p></div>'+
      '<div id="planGrid"><div><div class="planFields"><label>Study time<select id="planTime"><option value="10">10 minutes</option><option value="20">20 minutes</option><option value="30">30 minutes</option></select></label>'+
      '<label>Teaching level<select id="planLevel"><option value="standard">College</option><option value="basics">Foundations</option><option value="advanced">Advanced</option><option value="auto">Adapt to ratings</option></select></label></div>'+
      '<label>Explanation style<select id="planStyle"><option value="example">Worked example</option><option value="plain">Plain language</option><option value="proof">Proof and reasoning</option></select></label>'+
      '<p id="planInfo"></p></div><div><h3>Today’s practice</h3><div id="planSteps"></div></div></div>'+
      '<p>Starting a step saves the plan. Ratings and cards stay on this headset. Qwen gets your teaching preferences with each question.</p>'+
      '<div class="row bottom"><button id="planReset" class="danger">Reset plan</button><button id="planSave" class="primary">Save plan</button></div>',true);
    const stats=cardStats(),marks=ratings(),needs=[...marks.keys()].filter(p=>marks.get(p)==='stuck');
    const page=needs[0]||stats.page||doc.index+1;
    $('planTitle').textContent=doc.title;
    $('planStats').textContent=needs.length+(needs.length===1?' page':' pages')+' to revisit · '+(marks.size-needs.length)+' understood · '+stats.due+(stats.due===1?' card due':' cards due');
    $('planTime').value=doc.plan?.minutes||20;
    $('planLevel').value=doc.plan?.level||'standard';
    $('planStyle').value=doc.plan?.style||'example';
    const save=()=>{
      doc.plan={level:$('planLevel').value,style:$('planStyle').value,minutes:Number($('planTime').value)};
      persist();closeDialog();
    };
    function draw(){
      const level=$('planLevel').value,minutes=Number($('planTime').value);
      $('planInfo').textContent=(level==='auto'?'Choose “Still stuck” for a simpler explanation. Rate three replies in a row “Got it” for a challenge. ':'')+({basics:'Next reply at Foundations level.',standard:'Next reply at College level.',advanced:'Next reply at Advanced level.'})[resolved(level)];
      const list=$('planSteps');list.replaceChildren();
      function step(time,title,label,handler){
        const row=node('div','planStep');
        row.append(node('strong','',time+' min'),node('span','grow',title),button(label,'border',()=>{
          if(job)return warn('Finish or stop the current answer first.');
          save();go(page-1);handler();
        }));list.append(row);
      }
      step(minutes*.4,(needs.length?'Revisit':'Read')+' page '+page,'Listen',readPage);
      step(minutes*.3,stats.due?'Review due cards':stats.total?'Practice your cards':'Build your first cards','Cards',openCards);
      step(minutes*.3,'Test yourself on page '+page,'Quiz me',()=>$('quiz').click());
      const show=button('Open page '+page,'',()=>{save();go(page-1)});
      const explain=button('Explain page '+page,'',()=>{
        if(job)return warn('Finish or stop the current answer first.');
        save();go(page-1);$('explain').click();
      });
      list.append(show,explain);
    }
    $('planTime').onchange=$('planLevel').onchange=draw;draw();
    $('planSave').onclick=()=>{save();notify('Study plan saved for this reading.')};
    $('planReset').onclick=()=>confirmBox('Reset this plan?','This clears the study settings and ratings for this reading. Your cards and chat will stay.','Reset',()=>{
      delete doc.plan;for(const m of doc.chat)delete m.rating;
      persist();if(!job)drawChat();notify('Study plan and ratings cleared.');
    });
  };
})();

// The paired PC sends only curated references. Always render remote fields as text.
function validMathPlan(p){
  return p&&Number.isInteger(p.limit)&&p.limit>0&&p.limit<=16384&&
    typeof p.level==='string'&&p.level.length<=30&&Array.isArray(p.topics)&&
    Array.isArray(p.formulas)&&p.topics.length<=3&&p.formulas.length===p.topics.length&&
    p.topics.every(t=>typeof t==='string'&&t.length<120)&&
    p.formulas.every(t=>typeof t==='string'&&t.length<1800);
}
function showMathPlan(bubble,plan){
  if(!validMathPlan(plan))return;
  const details=node('details','mathPlan'),title=node('summary');
  title.textContent=(plan.topics[0]||plan.level)+' · up to '+plan.limit.toLocaleString('en-US')+' tokens';
  details.append(title);
  const info=node('div','mathNotes');
  info.append(node('strong','',plan.level+' reply'),node('p','','The PC estimates difficulty from your question and reading. This limit includes any reasoning tokens. Ask for a shorter answer or a full proof to change the depth.'));
  if(plan.topics.length){
    info.append(node('p','','These formulas are available to the tutor. Check that the assumptions fit your problem.'));
    plan.topics.forEach((topic,i)=>info.append(node('strong','',topic),node('p','',plan.formulas[i])));
  }
  details.append(info);
  bubble.querySelector('.reply').before(details);
}
