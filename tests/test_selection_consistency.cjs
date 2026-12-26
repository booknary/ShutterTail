const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const PhotoSelection=require('../web_ui/ui_controls.js');
const MapUtils=require('../web_ui/map_utils.js');

const source=name=>fs.readFileSync('web_ui/'+name+'.js','utf8');
function section(file,start,end){
  const text=source(file),a=text.indexOf(start),b=text.indexOf(end,a+1);
  assert(a>=0&&b>a,file+': '+start);
  return text.slice(a,b);
}
const nodes=new Map(),events={},commands=[];
const $=id=>{
  if(!nodes.has(id))nodes.set(id,{value:'',dataset:{},querySelector:$,querySelectorAll:()=>[]});
  return nodes.get(id);
};
const document={addEventListener:(name,fn)=>events[name]=fn,querySelectorAll:()=>[]};
const state={job:{busy:false},folder:'lake',groups:['a','b','c'].map(id=>({
  id,name:id+'.jpg',files:[id+'.jpg'],labels:[],targets:[],checked:id==='b'
}))};
const viewer={
  clear(){this.image=null;},setTargets(){},
  async setImage(data,id){this.image=id;}
};
const command=async(action,payload)=>commands.push({action,...payload});
let review=null;
const context=vm.createContext({
  state,$,document,viewer,PhotoSelection,page:'birds',current:null,target:null,selected:new Set(),
  lastGroupSignature:'',lastDetailSignature:'',birdWindow:{set(){},reveal(){}},
  MapUtils,thumbnailObserver:{disconnect(){}},fillThumbnails(){},
  fetchImage:async id=>({id}),syncBirdControls(){},namePicker:{},basename:String,esc:String,
  icon:()=>'',helpButton:()=>'',showToast(){},guarded:fn=>fn,command,
  askReview:(title,message,run)=>{review={title,message,run};}
});
vm.runInContext(section('app','function groupById(','async function go(')
  +section('app','function birdEditIds(','function syncBirdControls(')
  +section('app','async function selectPhoto(','async function beginPrepare(')
  +'const actions={'+section('app',"'annotate':","'prepare':")+'};'
  +section('organizer',"document.addEventListener('click',guarded",'const detailWithHistory=')
  +source('photo_map'),context);

async function birds(){
  $('birdFilter').value='all';
  const click=context.selectPhoto,ctrl={ctrlKey:true};
  await click('a');await click('b',ctrl);await click('b',ctrl);
  assert.equal(context.current,'a');
  assert.equal(viewer.image,'a');
  assert.match($('annotationBody').innerHTML,/添加到 [^]*a\.jpg/);
  $('speciesInput').value='大白鹭';
  await vm.runInContext('actions.annotate()',context);
  const target={matches:()=>true,value:'4',closest:selector=>({
    '[data-organize-id]':{dataset:{organizeId:'a'}},'[data-favorite]':{dataset:{favorite:'true'}}
  })[selector]};
  await events.click({target});await events.change({target});
  assert.deepEqual(commands.map(c=>[c.action,...c.ids]),[['annotate','a'],['organize','a'],['organize','a']]);
  await click('c',{shiftKey:true});
  assert.deepEqual(context.birdEditIds(),['a','b','c']);
  await click('b',ctrl);
  assert.equal(context.current,'c');
  assert.deepEqual(context.birdEditIds(),['a','c']);
  $('birdSearch').value='a.jpg';
  assert.throws(()=>context.birdEditIds(),/重新选择/);
  context.renderBirds(true,true);
  assert.equal(context.current,'a');
  assert.deepEqual(context.birdEditIds(),['a']);
  await click('a',ctrl);
  assert.equal(context.current,null);
  assert.equal(viewer.image,null);
  assert.throws(()=>context.birdEditIds(),/重新选择/);
  $('birdSearch').value='none';
  context.renderBirds(true,true);
  assert.equal(context.current,null);
  $('birdSearch').value='b.jpg';
  context.renderBirds(true,true);
  assert.equal(context.current,'b');
  assert.deepEqual(state.groups.filter(g=>g.checked).map(g=>g.id),['b']);
  context.target='box-1';
  $('speciesInput').value='苍鹭';
  await vm.runInContext('actions.annotate()',context);
  assert.deepEqual([...commands.at(-1).ids],['b']);
  assert.equal(commands.at(-1).target,'box-1');
  $('birdSearch').value='';
  await click('c',ctrl);
  assert.equal(context.target,null);
  assert.deepEqual(context.birdEditIds(),['b','c']);
  state.groups[2].labels=['苍鹭'];
  $('birdFilter').value='unlabeled';
  context.renderBirds();
  assert.deepEqual(context.birdEditIds(),['b']);
  assert.throws(()=>context.birdEditIds('c'),/重新选择/);
}

async function map(){
  commands.length=0;
  let filtered=state.groups;
  const atlas=Object.assign(vm.runInContext('Object.create(PhotoAtlas.prototype)',context),{
    api:{command,notify(){}},state,filtered:()=>filtered,selection:new Set(['a','b']),
    observer:{disconnect(){},observe(){}},missing:true,updatePager(){},draw(){}
  });
  filtered=state.groups.slice(1);
  atlas.drawFilmstrip();
  assert.deepEqual([...atlas.selection],['b']);
  filtered=[];
  atlas.drawFilmstrip();
  assert.equal(atlas.selection.size,0);
  await assert.rejects(atlas.classifySelection('bird','确认有鸟'),/请先选择/);
  assert.equal(commands.length,0);
  filtered=state.groups;
  atlas.selection=new Set(['b','c']);
  atlas.listed=filtered.slice(1,2);
  assert.equal(atlas.outsideStrip(),1);
  await atlas.classifySelection('bird','确认有鸟');
  assert.equal(commands.length,0);
  assert.match(review.message,/1 组不在当前胶片条/);
  filtered=filtered.slice(0,2);
  await assert.rejects(review.run(),/重新核对/);
  assert.equal(commands.length,0);
  await atlas.classifySelection('nonbird','确认非鸟类');
  assert.deepEqual([...commands[0].ids],['b']);
  assert.equal(atlas.selection.size,0);
  filtered=state.groups;
  atlas.selection=new Set(['a','c']);
  await atlas.classifySelection('bird','确认有鸟');
  assert.equal(commands.length,1);
  await review.run();
  assert.deepEqual([...commands[1].ids],['a','c']);
}
birds().then(map).then(()=>console.log('PASS: bird and map selection consistency'))
  .catch(error=>{console.error(error);process.exitCode=1;});
