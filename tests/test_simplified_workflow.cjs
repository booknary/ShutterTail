const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const code=fs.readFileSync('web_ui/app.js','utf8');
const nodes=new Map();
const get=id=>{
  if(!nodes.has(id))nodes.set(id,{open:false,showModal(){this.open=true;},close(){this.open=false;}});
  return nodes.get(id);
};
let calls=[],finish;
const state={groups:[{id:'a',checked:true},{id:'b',checked:false},{id:'hidden',checked:true}],
  has_key:true,job:{busy:false},quota:null,
  preflight:{ready:true,token:'review-1',groups:12,crops:0,new:12,cached:0,pending:0,uncertain:0}};
const context=vm.createContext({state,$:get,filtered:()=>state.groups.slice(0,2),preparingRequest:false,
  costToken:null,submittingRequest:false,command:async(action,payload)=>{calls.push({action,payload});if(action==='recognize')await new Promise(r=>finish=r);}});
vm.runInContext(code.slice(code.indexOf('async function changeSelection('),code.indexOf('async function selectPhoto(')),context);
vm.runInContext(code.slice(code.indexOf('function reviewCost('),code.indexOf('const viewer=')),context);
async function run(){
  await context.changeSelection('invert');
  assert.equal(JSON.stringify(calls[0]),JSON.stringify({action:'checked',payload:{ids:['a','b'],value:'invert'}}));
  await context.changeSelection('clear');
  assert.equal(JSON.stringify(calls[1].payload.ids),JSON.stringify(['a','b','hidden']));
  calls=[];
  await assert.rejects(()=>context.confirmUpload(),/重新核对/);
  context.reviewCost();
  assert.equal(calls.length,0,'Reviewing quota must not submit');
  assert.equal(get('costAmount').textContent,'12 次');
  get('costDialog').close();
  await assert.rejects(()=>context.confirmUpload(),/重新核对/);
  assert.equal(calls.length,0,'Cancelling either dialog must not submit');
  context.reviewCost();
  state.preflight.token='changed-review';
  await assert.rejects(()=>context.confirmUpload(),/重新核对/);
  assert.equal(calls.length,0,'Stale confirmation must not submit');
  context.reviewCost();
  const pending=context.confirmUpload();
  await context.confirmUpload();
  assert.equal(calls.length,1,'Repeated final clicks must submit only once');
  assert.equal(calls[0].action,'recognize');
  assert.equal(JSON.stringify(calls[0].payload),JSON.stringify({token:'changed-review'}));
  finish();await pending;
  assert.equal(get('costDialog').open,false);
  state.preflight={...state.preflight,new:0,cached:12};state.has_key=false;
  context.reviewCost();assert.equal(get('costAmount').textContent,'0 次');
  assert.match(get('confirmUploadButton').textContent,/复用/);
  state.preflight.new=1;assert.throws(()=>context.reviewCost(),/API key/);
  console.log('PASS: upload-only selection, two-step consent, cancellation, stale reviews, duplicate clicks and free cache');
}
run().catch(error=>{console.error(error);process.exitCode=1;});
