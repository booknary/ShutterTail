// Exercise normalized editing independently of WebView2 and cloud services.
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const context = {
  ResizeObserver: class { observe() {} },
  window: {devicePixelRatio: 1}, document: {getElementById: () => ({textContent: ''})},
};
vm.createContext(context);
vm.runInContext(fs.readFileSync('web_ui/viewer.js', 'utf8')+'\nthis.PhotoViewer = PhotoViewer;', context);
const events = {}, saved = [], deleted = [];
const drawing = new Proxy({}, {get: () => () => {}, set: () => true});
const canvas = {getContext: () => drawing, parentElement: {}, getBoundingClientRect: () => ({width:500,height:500}),
  addEventListener: (name, fn) => events[name] = fn, focus() {}, setPointerCapture() {}, style: {}};
const viewer = new context.PhotoViewer(canvas, {save: (box,id) => saved.push({box:Array.from(box),id}),
  remove: id => deleted.push(id), select: id => viewer.setTargets(viewer.targets,id)});
viewer.w=500;viewer.h=500;viewer.image={};viewer.meta={width:1000,height:1000};viewer.scale=.5;viewer.x=0;viewer.y=0;
viewer.setTargets([{id:'first',box:[.2,.2,.5,.5]},{id:'second',box:[.6,.6,.9,.9]}],null);
const point = (x,y) => ({offsetX:x,offsetY:y,pointerId:1,button:0});
viewer.down(point(150,150));viewer.move(point(200,200));viewer.up();
assert.equal(saved[0].id,'first');
saved[0].box.forEach((v,i)=>assert.ok(Math.abs(v-[.3,.3,.6,.6][i])<1e-9));
viewer.selected='second';viewer.down(point(450,450));viewer.move(point(480,470));viewer.up();
assert.deepEqual(saved[1],{id:'second',box:[.6,.6,.96,.94]});
viewer.down(point(262,88));assert.deepEqual(deleted,['first']);
viewer.setMode('draw');viewer.down(point(10,20));viewer.move(point(50,90));viewer.up();
assert.deepEqual(saved[2],{id:null,box:[.02,.04,.1,.18]});
viewer.editable=false;viewer.down(point(20,20));viewer.move(point(90,90));viewer.up();assert.equal(saved.length,3);
viewer.fit();assert.ok(viewer.fitOnResize);viewer.zoom(2);assert.equal(viewer.fitOnResize,false);
const before=viewer.scale;viewer.resize();assert.equal(viewer.scale,before);
viewer.editable=true;viewer.setMode('select');viewer.scale=.5;viewer.x=0;viewer.y=0;
viewer.selected=null;
for(const [x,y,cursor] of [[100,170,'ew-resize'],[170,100,'ns-resize'],[100,100,'nwse-resize'],[250,100,'nesw-resize'],[150,150,'grab'],[262,88,'pointer']]){
  viewer.move(point(x,y));assert.equal(canvas.style.cursor,cursor);
}
viewer.down(point(250,100));assert.equal(viewer.drag.type,'resize');assert.equal(deleted.length,1);
viewer.move(point(270,90));viewer.up();assert.deepEqual(saved.at(-1).box,[.2,.18,.54,.5]);
viewer.down(point(100,170));viewer.move(point(90,190));viewer.up();assert.deepEqual(saved.at(-1).box,[.18,.2,.5,.5]);
viewer.down(point(150,150));assert.equal(canvas.style.cursor,'grabbing');viewer.up();assert.equal(canvas.style.cursor,'grab');
viewer.setMode('pan');viewer.down(point(20,20));assert.equal(canvas.style.cursor,'grabbing');events.pointercancel();assert.equal(canvas.style.cursor,'grab');
viewer.setMode('select');viewer.editable=false;viewer.move(point(100,170));assert.equal(canvas.style.cursor,'default');
viewer.handlers.snapActual=true;context.window.devicePixelRatio=2;
for(const [initial,delta] of [[.45,-120],[.53,120]]){
  viewer.scale=initial;const anchor=viewer.normalized(130,145);
  events.wheel({deltaY:delta,offsetX:130,offsetY:145,preventDefault(){}});
  assert.equal(viewer.scale,.5);
  viewer.normalized(130,145).forEach((v,i)=>assert.ok(Math.abs(v-anchor[i])<1e-8));
  events.wheel({deltaY:delta,offsetX:130,offsetY:145,preventDefault(){}});
  assert.notEqual(viewer.scale,.5);
}
const crops=[];
viewer.handlers.crop=box=>{crops.push(Array.from(box));viewer.setTargets([{id:'crop',box}],'crop');};
viewer.x=viewer.y=0;viewer.scale=.5;viewer.setTargets([],null);viewer.setMode('crop');
viewer.down(point(50,50));viewer.move(point(200,200));viewer.up();
assert.deepEqual(crops.at(-1),[.1,.1,.4,.4]);
viewer.down(point(200,125));viewer.move(point(250,125));viewer.up();
assert.deepEqual(crops.at(-1),[.1,.1,.5,.4]);
viewer.down(point(125,125));viewer.move(point(150,150));viewer.up();
crops.at(-1).forEach((v,i)=>assert.ok(Math.abs(v-[.15,.15,.55,.45][i])<1e-8));
assert.equal(saved.length,5,'Photo crops must not save any bird boxes');
viewer.meta={width:1200,height:800};viewer.cropRatio=1;
viewer.setTargets([],null);viewer.down(point(10,10));viewer.move(point(180,120));viewer.up();
const square=crops.at(-1);
assert.ok(Math.abs((square[2]-square[0])*1200-(square[3]-square[1])*800)<1e-8);
assert.equal(saved.length,5);
console.log('PASS: move, eight resize handles, separate delete, hover and drag cursors, cancellation, busy guard and zoom retention');
