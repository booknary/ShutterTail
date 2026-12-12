"use strict";
const RecognitionUI = {
  status: {preparing:'准备中',queued:'等待提交',submitting:'提交中',pending:'已受理 · 识别中',timeout:'待继续查询',done:'识别完成',error:'提交失败',uncertain:'提交结果待核查',cancelled:'已取消'},
  counts(jobs) {
    const count=(...states)=>jobs.filter(j=>states.includes(j.status)).length;
    return {done:count('done'),pending:count('pending','timeout'),failed:count('error','uncertain'),waiting:count('queued'),settled:count('done','error','uncertain','cancelled'),total:jobs.length};
  },
  candidates(target, escape, expanded=false) {
    const candidates=target.suggestions.flatMap(s=>s.candidates||[]).slice(0,5);
    const rows=candidates.map(c=>`<div class="candidate"><span>${escape(c.name)} <small>${typeof c.confidence==='number'?c.confidence.toFixed(1)+'%':''}</small></span><button data-confirm-name="${escape(c.name.split('|')[0].trim())}" data-target="${target.id}">确认</button></div>`).join('');
    if(!target.manual.length||!candidates.length)return rows;
    return `<details class="candidate-details" data-candidates="${target.id}" ${expanded?'open':''}><summary>查看 AI 候选 · ${candidates.length}</summary>${rows}</details>`;
  }
};
if(typeof module!=='undefined')module.exports=RecognitionUI;
