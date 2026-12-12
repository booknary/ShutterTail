"use strict";
class VirtualList {
  constructor(viewport, host, rowHeight, render, mounted=()=>{}) {
    Object.assign(this,{viewport,host,rowHeight,render,mounted,items:[],cache:new Map()});
    this.pending=false;
    viewport.addEventListener('scroll',()=>this.schedule(),{passive:true});
    this.observer=new ResizeObserver(()=>this.schedule());this.observer.observe(viewport);
  }
  schedule(){if(this.pending)return;this.pending=true;requestAnimationFrame(()=>{this.pending=false;this.draw();});}
  set(items){this.items=items;this.draw();}
  reveal(index){
    const y=index*this.rowHeight;
    if(y<this.viewport.scrollTop)this.viewport.scrollTop=y;
    else if(y+this.rowHeight>this.viewport.scrollTop+this.viewport.clientHeight)this.viewport.scrollTop=y+this.rowHeight-this.viewport.clientHeight;
    this.draw();
  }
  draw(){
    const height=this.rowHeight,total=this.items.length;
    const start=Math.max(0,Math.min(Math.floor(this.viewport.scrollTop/height)-4,Math.max(0,total-1)));
    const end=Math.min(total,start+Math.ceil((this.viewport.clientHeight||500)/height)+9);
    const table=this.host.tagName==='TBODY',nodes=[],next=new Map();
    const spacer=size=>{
      const node=document.createElement(table?'tr':'div');node.setAttribute('aria-hidden','true');
      if(table)node.innerHTML=`<td colspan="4" style="height:${size}px;padding:0;border:0"></td>`;
      else node.style.height=size+'px';
      return node;
    };
    nodes.push(spacer(start*height));
    for(let i=start;i<end;i++){
      const item=this.items[i],key=item.id??item.index,html=this.render(item,i);
      let entry=this.cache.get(key);
      if(!entry||entry.html!==html){
        const container=document.createElement(table?'tbody':'div');container.innerHTML=html;
        entry={html,node:container.firstElementChild};
      }
      next.set(key,entry);nodes.push(entry.node);
    }
    nodes.push(spacer((total-end)*height));
    this.host.replaceChildren(...nodes);this.cache=next;this.mounted(this.host);
  }
}
function burstGroups(groups,seconds=3){
  const sorted=groups.map(g=>({g,time:Date.parse(g.capture.replace(/^(\d{4}):(\d\d):(\d\d)/,'$1-$2-$3'))}))
    .filter(x=>Number.isFinite(x.time)).sort((a,b)=>a.time-b.time);
  const clusters=[];let previous=null,cluster=[];
  for(const item of sorted){
    if(previous&&(item.time-previous.time>seconds*1000||item.time-cluster[0].time>30000)){
      if(cluster.length>1)clusters.push(cluster.map(x=>x.g.id));cluster=[];
    }
    cluster.push(item);previous=item;
  }
  if(cluster.length>1)clusters.push(cluster.map(x=>x.g.id));
  return clusters;
}
if(typeof module!=='undefined')module.exports={burstGroups};
