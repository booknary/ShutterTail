"use strict";
class SatelliteLabels {
  constructor(owner){
    this.map=owner.map;
    this.pane=this.map.createPane('satelliteNames');
    this.pane.style.zIndex='390';this.pane.style.pointerEvents='none';
    this.tiles=createMapTiles(owner,()=>'labels',true);
    this.canvas=document.createElement('canvas');
    this.canvas.className='satellite-place-labels';
    this.canvas.setAttribute('aria-hidden','true');
    this.schedule=()=>{
      if(this.frame||!this.canvas.isConnected)return;
      this.frame=requestAnimationFrame(()=>{this.frame=0;this.paint();});
    };
  }
  show(){
    this.tiles.addTo(this.map);
    this.pane.append(this.canvas);
    this.map.on('zoom move resize viewreset',this.schedule);
    this.tiles.on('tileunload',this.schedule);
    this.schedule();
  }
  hide(){
    this.map.off('zoom move resize viewreset',this.schedule);
    this.tiles.off('tileunload',this.schedule);
    this.map.removeLayer(this.tiles);
    this.canvas.remove();
    cancelAnimationFrame(this.frame);this.frame=0;
  }
  paint(){
    const dpr=window.devicePixelRatio||1;
    const {x:w,y:h}=this.map.getSize();
    if(!w||!h)return;
    L.DomUtil.setPosition(this.canvas,this.map.containerPointToLayerPoint([0,0]));
    this.canvas.style.width=w+'px';this.canvas.style.height=h+'px';
    this.canvas.width=Math.round(w*dpr);this.canvas.height=Math.round(h*dpr);
    const ctx=this.canvas.getContext('2d');ctx.scale(dpr,dpr);
    drawMapNames(ctx,this.anchors());
  }
  anchors(){
    const mapRect=this.map.getContainer().getBoundingClientRect(),{x:w,y:h}=this.map.getSize();
    const candidates=[];
    for(const entry of Object.values(this.tiles._tiles||{})){
      if(!entry.current||!entry.el.anchors?.length)continue;
      const rect=entry.el.getBoundingClientRect();
      for(const [rank,name,u,v] of entry.el.anchors){
        const x=rect.left-mapRect.left+u*rect.width,y=rect.top-mapRect.top+v*rect.height;
        if(x>=0&&x<=w&&y>=0&&y<=h)candidates.push({rank,name,x,y});
      }
    }
    return candidates.sort((a,b)=>a.rank-b.rank);
  }
}
function drawMapNames(ctx,candidates,spacing=null){
    ctx.textAlign='center';ctx.textBaseline='middle';ctx.lineJoin='round';ctx.lineWidth=3;ctx.setLineDash([]);
    const placed=spacing?.reserved?.slice()||[],names=new Set();
    for(const {rank,name,x,y} of candidates){
      if(names.has(name))continue;
      ctx.font=(rank===0?'600 14px':'500 12px')+' "Microsoft YaHei UI",sans-serif';
      const half=ctx.measureText(name).width/2+5;
      if(spacing&&(x-half<4||x+half>spacing.width-4||y<12||y>spacing.height-16))continue;
      if(placed.some(p=>Math.abs(p.y-y)<(p.height||spacing?.vertical||18)&&Math.abs(p.x-x)<p.half+half+(spacing?.horizontal||0)))continue;
      placed.push({x,y,half});names.add(name);
      ctx.strokeStyle='#182c33';ctx.fillStyle=rank===1?'#c5ecff':'#fff';
      ctx.strokeText(name,x,y);ctx.fillText(name,x,y);
    }
}
