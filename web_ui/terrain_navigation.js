"use strict";

function terrainNavigation(stage,cam,heightAt,schedule,signal){
  const pointers=new Map();
  let drag=null,wheel=null,suppressPhotoClick=false;
  let press=null;
  const listen=(name,fn,opts={})=>stage.addEventListener(name,fn,{...opts,signal});
  const local=e=>{const r=stage.getBoundingClientRect();return {x:e.clientX-r.left,y:e.clientY-r.top};};
  const sync=()=>cam.update(stage.clientWidth,stage.clientHeight);
  function pick(p){
    let hit=cam.at(p.x,p.y);
    for(let i=0;i<5;i++){
      const z=heightAt(hit.x,hit.y)??cam.ground;
      const next=cam.at(p.x,p.y,z);
      if(Math.abs(next.z-hit.z)<.1)return next;
      hit=next;
    }
    return hit;
  }
  function pair(){
    const [a,b]=pointers.values(),dx=b.x-a.x,dy=b.y-a.y;
    return {x:(a.x+b.x)/2,y:(a.y+b.y)/2,distance:Math.max(1,Math.hypot(dx,dy)),angle:Math.atan2(dy,dx)};
  }
  function begin(){
    sync();wheel=null;
    if(pointers.size>=2){
      const p=pair();drag={mode:'pinch',start:p,anchor:pick(p),z:cam.z,yaw:cam.yaw};
    }else if(pointers.size){
      const [p]=pointers.values();
      drag={mode:p.orbit?'orbit':'pan',start:p,anchor:pick(p),yaw:cam.yaw,pitch:cam.pitch};
    }else drag=null;
    stage.classList.toggle('terrain-dragging',!!drag);
  }
  listen('contextmenu',e=>e.preventDefault());
  listen('pointerdown',e=>{
    if(e.button!==0&&e.button!==2||e.target.closest('a'))return;
    const photo=e.target.closest('.terrain-photo'),p=local(e);
    e.preventDefault();(photo||stage).focus({preventScroll:true});
    suppressPhotoClick=pointers.size>0||e.shiftKey;press=p;
    pointers.set(e.pointerId,{...p,orbit:e.button===2||e.shiftKey});
    (photo||stage).setPointerCapture(e.pointerId);begin();
  });
  listen('pointermove',e=>{
    const prev=pointers.get(e.pointerId);if(!prev||!drag)return;
    const p={...local(e),orbit:prev.orbit};pointers.set(e.pointerId,p);
    if(press&&Math.hypot(p.x-press.x,p.y-press.y)>5)suppressPhotoClick=true;
    if(drag.mode==='pinch'){
      const both=pair();
      cam.z=terrainClamp(drag.z+Math.log2(both.distance/drag.start.distance),2,19);
      cam.yaw=drag.yaw+both.angle-drag.start.angle;sync();cam.pin(drag.anchor,both.x,both.y);
    }else if(drag.mode==='pan'){
      sync();cam.pin(drag.anchor,p.x,p.y);
    }else{
      cam.yaw=drag.yaw+(p.x-drag.start.x)*Math.PI/Math.max(320,stage.clientWidth*.65);
      cam.pitch=terrainClamp(drag.pitch+(p.y-drag.start.y)*.004,0,Math.PI/3);
    }
    sync();schedule();
  });
  const end=e=>{if(pointers.delete(e.pointerId)){begin();schedule();}};
  for(const name of ['pointerup','pointercancel','lostpointercapture'])listen(name,end);
  listen('click',e=>{
    if(suppressPhotoClick&&e.detail&&e.target.closest('.terrain-photo')){e.preventDefault();e.stopPropagation();}
  },{capture:true});
  listen('wheel',e=>{
    e.preventDefault();if(drag)return;
    const p=local(e);sync();
    const delta=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?stage.clientHeight:1);
    wheel={anchor:pick(p),p,target:terrainClamp((wheel?.target??cam.z)-terrainClamp(delta/400,-1,1),2,19),last:wheel?.last??performance.now()};
    schedule();
  },{passive:false});
  listen('keydown',e=>{
    const d={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
    if(!d)return;e.preventDefault();wheel=null;sync();
    if(e.shiftKey){cam.yaw+=d[0]*.12;cam.pitch=terrainClamp(cam.pitch+d[1]*.08,0,Math.PI/3);}
    else{const p=cam.at(cam.w/2+d[0]*80,cam.h/2+d[1]*80);cam.x=p.x;cam.y=terrainClamp(p.y,0,1);}
    schedule();
  });
  return {
    tick(now){
      if(!wheel)return;
      const t=1-Math.exp(-Math.max(1,now-wheel.last)/50);wheel.last=now;
      cam.z+=(wheel.target-cam.z)*t;
      const done=Math.abs(cam.z-wheel.target)<.002;
      if(done)cam.z=wheel.target;
      sync();cam.pin(wheel.anchor,wheel.p.x,wheel.p.y);if(done)wheel=null;else schedule();
    },
    moving:()=>!!(drag||wheel),
    reset(){wheel=null;drag=null;pointers.clear();stage.classList.remove('terrain-dragging');},
  };
}
