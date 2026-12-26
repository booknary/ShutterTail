'use strict';
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const code=fs.readFileSync(require.resolve('../web_ui/app.js'),'utf8');
const elements=new Map();
function get(id){
  if(!elements.has(id))elements.set(id,{
    value:'',textContent:'',dataset:{},checked:false,
    classList:{toggle(){}},querySelector:tag=>get(id+' '+tag),
  });
  return elements.get(id);
}
const sample={group:'siblings',status:'匹配成功',latitude:0,longitude:40,delta:0,review:[],capture:'2026-05-01 08:00'};
const state={
  rows:['a.jpg','a.arw','b.jpg'].map((name,index)=>({...sample,name,index})),
  config:{gpx:['walk.gpx'],timezone:'Asia/Shanghai',offset:-5,speed:5,stationary_m:20,delta:60,write_scope:'both'},
  folder:'test',preview_id:'current',can_write:true,speeds:{步行:5},cities:{北京时间:'Asia/Shanghai'},job:{busy:false}
};
let html,detail,confirm,sent;
const context=vm.createContext({
  $:get,esc:String,basename:String,icon:()=>'',state,
  page:'gps',gpsTab:'photos',lastRowsSignature:'',gpsIndex:0,gpsWindow:null,
  trackMap:{update(){}},
  VirtualList:class {
    constructor(view,host,height,render){this.render=render;}
    set(rows){html=rows.map(this.render).join('');}
    reveal(index){assert(index>=0);}
  },
  drawGpsDetail:row=>{detail=row;},
  askReview:(title,message,run)=>{confirm={title,message,run};},
  command:(action,payload)=>{assert.equal(action,'write');sent=JSON.parse(JSON.stringify(payload));}
});
vm.runInContext(code.slice(code.indexOf('function gpsThresholds('),code.indexOf('function drawGpsDetail(')),context);
vm.runInContext(code.slice(code.indexOf('function reviewWrite('),code.indexOf('async function detectLocally(')),context);
context.renderGps();
assert.equal(detail.name,'a.jpg');
get('gpsSearch').value='ARW';
context.renderGps();
assert.equal(detail.name,'a.arw');
assert.equal(get('matchCount').textContent,'1/3');
assert.equal(get('writeButton').disabled,false);
context.reviewWrite();
assert.match(confirm.title,/0 张 JPEG、1 张 RAW/);
assert.match(confirm.message,/排除隐藏的 2 个文件/);
assert.match(confirm.message,/相机慢 5 秒/);
get('gpsSearch').value='';
confirm.run();
assert.deepEqual(sent,{write_scope:'both',preview_id:'current',indices:[1]});
get('gpsReviewOnly').checked=true;
context.renderGps();
assert.equal(detail,null);
assert.equal(get('gpsDetail').hidden,true);
assert.equal(get('writeButton').disabled,true);
assert.match(get('gpsSummary').textContent,/无可写入/);
assert.throws(()=>context.reviewWrite(),/没有可写入/);
state.can_write=false;
state.rows=state.rows.map((row,i)=>i===2?{...row,status:'失败：照片已变化'}:row);
context.renderGps();
assert.equal(detail.name,'b.jpg');
assert.match(html,/class="error-text"/);
assert.match(get('gpsSummary').textContent,/失败 1 个/);
assert.equal(get('writeButton').disabled,true);
console.log('PASS: GPS selection, frozen confirmation, failed writes and empty review');
