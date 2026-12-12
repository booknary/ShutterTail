"use strict";

const terrainClamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
function terrainTile(provider,z,x,y){
  const n=2**z;
  x=((x%n)+n)%n;
  return {provider,z,x,y,key:[provider,z,x,y].join('/')};
}
function terrainParent(t,levels,provider=t.provider){
  const z=Math.max(0,t.z-levels),d=2**(t.z-z);
  return terrainTile(provider,z,Math.floor(t.x/d),Math.floor(t.y/d));
}

// The camera is in normalized Web Mercator coordinates. Tile LOD can change
// without changing the geographic position under the mouse.
class TerrainCamera {
  constructor(x,y,z){this.initial={x,y,z,yaw:0,pitch:.62};this.reset();}
  reset(){Object.assign(this,this.initial);this.ground=0;this.gain=1;}
  update(w,h){
    this.w=w;this.h=h;this.scale=256*2**this.z;
    this.metres=40075016.686/Math.cosh(Math.PI*(1-2*this.y));
    this.c=Math.cos(this.yaw);this.s=Math.sin(this.yaw);this.cp=Math.cos(this.pitch);this.sp=Math.sin(this.pitch);
  }
  project(x,y,alt){
    const dx=(x-this.x)*this.scale,dy=(y-this.y)*this.scale;
    const f=this.s*dx+this.c*dy,up=(alt-this.ground)*this.gain*this.scale/this.metres;
    return [this.w/2+this.c*dx-this.s*dy,this.h/2+this.cp*f-this.sp*up,this.sp*f+this.cp*up];
  }
  at(px,py,alt=this.ground){
    const right=(px-this.w/2)/this.scale;
    const forward=((py-this.h/2)/this.scale+this.sp*(alt-this.ground)*this.gain/this.metres)/this.cp;
    return {x:this.x+this.c*right+this.s*forward,y:this.y-this.s*right+this.c*forward,z:alt};
  }
  pin(anchor,px,py){
    // Elevation in pixels changes with latitude; refine the anchor after moving north or south.
    for(let i=0;i<(anchor.z===this.ground?1:2);i++){
      const under=this.at(px,py,anchor.z);
      this.x+=anchor.x-under.x;this.y=terrainClamp(this.y+anchor.y-under.y,0,1);
      this.metres=40075016.686/Math.cosh(Math.PI*(1-2*this.y));
    }
  }
  tiles(margin){
    const z=terrainClamp(Math.round(this.z),2,19),n=2**z;
    const corners=[this.at(0,-margin),this.at(this.w,-margin),this.at(0,this.h+margin),this.at(this.w,this.h+margin)];
    const xs=corners.map(p=>Math.floor(p.x*n)),ys=corners.map(p=>Math.floor(p.y*n)),tiles=[];
    const half=0.5*this.scale/n,rx=half*(Math.abs(this.c)+Math.abs(this.s)),ry=rx*this.cp;
    for(let y=Math.max(0,Math.min(...ys));y<=Math.min(n-1,Math.max(...ys));y++){
      for(let x=Math.min(...xs);x<=Math.max(...xs);x++){
        const [u,v]=this.project((x+.5)/n,(y+.5)/n,this.ground);
        if(u+rx<0||u-rx>this.w||v+ry < -margin||v-ry>this.h+margin)continue;
        tiles.push({...terrainTile('satellite',z,x,y),worldX:x,distance:Math.hypot(u-this.w/2,v-this.h/2)});
      }
    }
    return tiles.sort((a,b)=>a.distance-b.distance);
  }
}

class TerrainTileStore {
  constructor(owner,online,changed,evict){
    this.owner=owner;this.online=online;this.changed=changed;this.evict=evict;
    this.cache=new Map();this.busy=new Set();this.failed=new Map();this.wanted=new Map();this.active=true;
    if(online){
      for(const [layer,provider] of [[owner.tiles,'satellite'],[owner.labels.tiles,'labels']]){
        for(const entry of Object.values(layer._tiles||{})){
          const {x,y,z}=entry.coords,t=terrainTile(provider,z,x,y);
          const value=provider==='labels'?entry.el.anchors:entry.el.naturalWidth?entry.el:null;
          if(value)this.cache.set(t.key,value);
        }
      }
    }
  }
  want(list){
    if(!this.online)return;
    this.wanted=new Map(list.map(t=>[t.key,t]));
    for(const key of this.failed.keys())if(!this.wanted.has(key))this.failed.delete(key);
    this.pump();
  }
  get(t){return this.cache.get(t.key);}
  fallback(t){
    for(let up=0;up<=Math.min(5,t.z);up++){
      const ancestor=terrainParent(t,up),image=this.get(ancestor);
      if(image){
        const d=2**up;
        return {image,u:(t.x%d)/d,v:(t.y%d)/d,size:1/d};
      }
    }
    return null;
  }
  pump(){
    if(!this.active)return;
    for(const t of this.wanted.values()){
      if(this.busy.size>=5)break;
      if(this.cache.has(t.key)||this.busy.has(t.key)||Date.now()<(this.failed.get(t.key)||0))continue;
      this.busy.add(t.key);this.load(t);
    }
  }
  async load(t){
    try{
      const {provider,z,x,y}=t;
      const data=await this.owner.api.rpc('map_tile',{provider,z,x,y});
      if(!this.active)return;
      let value;
      if(provider==='labels'&&Array.isArray(data.labels))value=data.labels;
      else{
        if(!data.url)throw new Error(data.error||'地图瓦片不可用');
        const image=new Image();image.src=data.url;await image.decode();
        if(!this.active)return;
        if(provider==='terrain'){
          if(image.width!==256||image.height!==256)throw new Error('高程瓦片尺寸异常');
          const c=document.createElement('canvas');c.width=c.height=256;
          const ctx=c.getContext('2d');ctx.drawImage(image,0,0);
          value=ctx.getImageData(0,0,256,256).data;
        }else value=image;
      }
      this.cache.set(t.key,value);
      if(this.cache.size>192){
        for(const [key,item] of this.cache){
          if(this.wanted.has(key))continue;
          this.evict(item);this.cache.delete(key);
          if(this.cache.size<=160)break;
        }
      }
    }catch(error){this.failed.set(t.key,Date.now()+30000);this.lastError=error.message;}
    finally{this.busy.delete(t.key);if(this.active){this.changed(t);this.pump();}}
  }
  close(){this.active=false;this.wanted.clear();this.cache.clear();this.failed.clear();}
}

function terrainHeight(pixels,u,v){
  if(!pixels)return null;
  const x=terrainClamp(u*256-.5,0,255),y=terrainClamp(v*256-.5,0,255);
  const i=Math.floor(x),j=Math.floor(y),fx=x-i,fy=y-j;
  const read=(a,b)=>{const k=4*(b*256+a);return pixels[k+3]?pixels[k]*256+pixels[k+1]+pixels[k+2]/256-32768:null;};
  const a=read(i,j);if(a===null)return null;
  const b=read(Math.min(255,i+1),j)??a,c=read(i,Math.min(255,j+1))??a,d=read(Math.min(255,i+1),Math.min(255,j+1))??a;
  return (1-fy)*(a+(b-a)*fx)+fy*(c+(d-c)*fx);
}
