"use strict";
class PhotoViewer {
  constructor(canvas, handlers) {
    this.canvas = canvas; this.ctx = canvas.getContext('2d'); this.handlers = handlers;
    this.image = null; this.meta = null; this.targets = []; this.selected = null;
    this.mode = 'select'; this.scale = 1; this.x = 0; this.y = 0; this.drag = null;
    this.fitOnResize = true; this.editable = true;
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(canvas,{box:'device-pixel-content-box'});
    canvas.addEventListener('pointerdown', e => this.down(e));
    canvas.addEventListener('pointermove', e => this.move(e));
    canvas.addEventListener('pointerup', e => this.up(e));
    canvas.addEventListener('pointercancel', () => { this.drag = null; this.updateCursor(); this.draw(); });
    canvas.addEventListener('pointerleave', () => { if(!this.drag){this.pointer=null;this.updateCursor();} });
    canvas.addEventListener('wheel', e => {
      if(!this.image||!e.deltaY)return;
      e.preventDefault();
      const delta=e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?this.h:1);
      let next=this.scale*Math.exp(-delta*.0015);
      const actual=1/(window.devicePixelRatio||1);
      if(this.handlers.snapActual&&(this.scale-actual)*(next-actual)<0)next=actual;
      this.zoomTo(next,e.offsetX,e.offsetY);
    }, {passive:false});
    canvas.addEventListener('keydown', e => {
      if (e.key === 'Delete' && this.selected && this.editable) { e.preventDefault(); this.handlers.remove(this.selected); }
      if (e.key === 'Escape') { this.drag = null; this.selected = null; this.handlers.select?.(null); this.updateCursor(); this.draw(); }
    });
  }
  resize() {
    const rect = this.canvas.getBoundingClientRect();
    const ratio = window.devicePixelRatio || 1;
    const factor = this.pixelRatio && this.pixelRatio / ratio;
    if (this.image && !this.fitOnResize && factor && factor !== 1 && rect.width && rect.height) {
      // Keep the same source pixel at the centre and the same physical zoom across monitors.
      this.x = rect.width / 2 - (this.w / 2 - this.x) * factor;
      this.y = rect.height / 2 - (this.h / 2 - this.y) * factor;
      this.scale *= factor;
    }
    this.w = rect.width; this.h = rect.height; this.pixelRatio = ratio;
    const width = Math.round(this.w * ratio), height = Math.round(this.h * ratio);
    if (this.canvas.width !== width) this.canvas.width = width;
    if (this.canvas.height !== height) this.canvas.height = height;
    if (!this.w || !this.h) return;
    this.ctx.setTransform(width / this.w, 0, 0, height / this.h, 0, 0);
    if (this.image && this.fitOnResize) this.fit();
    else { this.draw(); this.checkDetail(); }
  }
  async setImage(data, identity, preserve=false) {
    this.identity = identity;
    const token={};this.loadToken=token;
    const image = new Image(); image.src = data.url; await image.decode();
    if (this.identity !== identity || this.loadToken !== token) return;
    this.image = image; this.meta = data;
    if(preserve)this.draw();else{this.drag=null;this.fit();}
    const label=this.canvas.id==='photoCanvas'&&document.getElementById('previewQuality');if(label)label.textContent=data.detail||'';
    this.checkDetail();
  }
  clear() { this.loadToken=null;this.identity = null; this.image = null; this.meta = null; this.targets = []; this.selected = null; this.drag = null; this.pointer = null; this.updateCursor(); this.draw(); }
  fit() {
    if (!this.meta || !this.w || !this.h) return;
    const padding=this.handlers.padding??30;
    this.scale = Math.min((this.w - padding) / this.meta.width, (this.h - padding) / this.meta.height);
    this.x = (this.w - this.meta.width * this.scale) / 2; this.y = (this.h - this.meta.height * this.scale) / 2;
    this.fitOnResize = true; this.draw(); this.checkDetail();
  }
  zoom(factor, cx = this.w / 2, cy = this.h / 2) {
    this.zoomTo(this.scale*factor,cx,cy);
  }
  zoomTo(value, cx = this.w / 2, cy = this.h / 2) {
    const scale = Math.max(.01, Math.min(8, value));
    this.x = cx - (cx - this.x) * scale / this.scale; this.y = cy - (cy - this.y) * scale / this.scale;
    this.scale = scale; this.fitOnResize = false; this.draw();
    this.checkDetail();
  }
  checkDetail() {
    if(this.meta?.kind==='view'&&this.scale*(window.devicePixelRatio||1)>this.meta.encoded_width/this.meta.width)this.handlers.full?.();
  }
  normalized(x, y) { return [(x-this.x)/(this.meta.width*this.scale), (y-this.y)/(this.meta.height*this.scale)]; }
  screen(box) { return [this.x+box[0]*this.meta.width*this.scale, this.y+box[1]*this.meta.height*this.scale, this.x+box[2]*this.meta.width*this.scale, this.y+box[3]*this.meta.height*this.scale]; }
  setTargets(targets, selected) { this.targets = targets; this.selected = selected; this.updateCursor(); this.draw(); }
  setMode(mode) { this.mode = mode; this.updateCursor(); }
  deleteCenter(b) { return [Math.min(this.w-10,b[2]+12),Math.max(10,b[1]-12)]; }
  hit(x,y) {
    for(const t of [...this.targets].reverse()){
      const b=this.screen(t.box),[cx,cy]=this.deleteCenter(b),pad=7;
      if(this.mode!=='crop'&&Math.hypot(x-cx,y-cy)<9)return {type:'delete',id:t.id,cursor:'pointer'};
      if(x<b[0]-pad||x>b[2]+pad||y<b[1]-pad||y>b[3]+pad)continue;
      const ix=Math.abs(x-b[0])<pad?0:Math.abs(x-b[2])<pad?2:null;
      const iy=Math.abs(y-b[1])<pad?1:Math.abs(y-b[3])<pad?3:null;
      if(ix!==null||iy!==null){
        const cursor=ix===null?'ns-resize':iy===null?'ew-resize':(ix===0)===(iy===1)?'nwse-resize':'nesw-resize';
        return {type:'resize',id:t.id,box:t.box,ix,iy,cursor};
      }
      return {type:'move',id:t.id,box:t.box,cursor:'grab'};
    }
    return null;
  }
  updateCursor(e) {
    if(e)this.pointer=[e.offsetX,e.offsetY];
    let cursor='default',hint='';
    if(this.image){
      if(this.drag){cursor=['move','pan'].includes(this.drag.type)?'grabbing':this.drag.cursor||'crosshair';}
      else if(this.mode==='pan'||e?.altKey){cursor='grab';hint='按住拖动画面';}
      else if(this.mode==='crop'){cursor=this.pointer&&this.hit(...this.pointer)?.cursor||'crosshair';hint='拖动框选裁切区域，拖动边缘调整';}
      else if(this.editable&&this.mode==='draw'){cursor='crosshair';hint='拖动添加鸟框';}
      else if(this.editable&&this.pointer){const hit=this.hit(...this.pointer);cursor=hit?.cursor||'grab';hint=hit?.type==='resize'?'拖动边缘调整大小':hit?.type==='move'?'按住拖动鸟框':hit?.type==='delete'?'删除这个鸟框':'按住拖动画面';}
    }
    this.canvas.style.cursor=cursor;this.canvas.title=hint;
  }
  down(e) {
    if (!this.image) return;
    this.canvas.focus(); this.canvas.setPointerCapture(e.pointerId);
    const x=e.offsetX, y=e.offsetY, point=this.normalized(x,y);
    this.pointer=[x,y];
    if (this.mode === 'pan' || e.button === 1 || e.altKey) { this.drag={type:'pan', x, y, origin:[this.x,this.y]}; this.updateCursor(); return; }
    if(this.mode==='crop'){
      if(e.button!==0)return;
      const hit=this.hit(x,y);
      if(hit)this.drag={...hit,box:[...hit.box],original:[...hit.box],start:point};
      else if(point.every(v=>v>=0&&v<=1))this.drag={type:'draw',start:point,box:[...point,...point]};
      this.updateCursor();return;
    }
    if (!this.editable) return;
    if (this.mode === 'draw') {
      if (point.some(v => v<0 || v>1)) return;
      this.drag={type:'draw', start:point, box:[...point,...point]}; return;
    }
    const hit=this.hit(x,y);
    if(hit?.type==='delete'){this.handlers.remove(hit.id);this.updateCursor();return;}
    if(hit){
      this.selected=hit.id;this.handlers.select(hit.id);
      this.drag={...hit,box:[...hit.box],original:[...hit.box],start:point};
    }else{
      this.selected=null;this.handlers.select(null);this.drag={type:'pan',x,y,origin:[this.x,this.y]};
    }
    this.updateCursor();this.draw();
  }
  move(e) {
    this.updateCursor(e);
    const d=this.drag; if (!d) return;
    if (d.type==='pan') { this.x=d.origin[0]+e.offsetX-d.x; this.y=d.origin[1]+e.offsetY-d.y; this.fitOnResize=false; }
    else {
      const p=this.normalized(e.offsetX,e.offsetY).map(v=>Math.max(0,Math.min(1,v)));
      if (d.type==='draw') d.box=[Math.min(d.start[0],p[0]),Math.min(d.start[1],p[1]),Math.max(d.start[0],p[0]),Math.max(d.start[1],p[1])];
      if (d.type==='move') {
        const dx=Math.max(-d.original[0],Math.min(1-d.original[2],p[0]-d.start[0]));
        const dy=Math.max(-d.original[1],Math.min(1-d.original[3],p[1]-d.start[1]));
        d.box=d.original.map((v,i)=>v+(i%2?dy:dx));
      }
      if (d.type==='resize') { if(d.ix!==null)d.box[d.ix]=p[0]; if(d.iy!==null)d.box[d.iy]=p[1]; }
    }
    this.draw();
  }
  up() {
    const d=this.drag; this.drag=null;
    if (d && d.type!=='pan') {
      let b=[Math.min(d.box[0],d.box[2]),Math.min(d.box[1],d.box[3]),Math.max(d.box[0],d.box[2]),Math.max(d.box[1],d.box[3])];
      if(this.mode==='crop'&&this.cropRatio&&d.type!=='move')b=this.constrainCrop(b);
      const changed=d.type==='draw' || b.some((v,i)=>Math.abs(v-d.original[i])>.00001);
      if (changed && (b[2]-b[0])*this.meta.width>=5 && (b[3]-b[1])*this.meta.height>=5) {
        if(this.mode==='crop')this.handlers.crop(b);
        else this.handlers.save(b,d.id || null);
      }
    }
    this.updateCursor();this.draw();
  }
  constrainCrop(box){
    const ratio=this.cropRatio*this.meta.height/this.meta.width;
    let width=box[2]-box[0],height=box[3]-box[1];
    if(width/height>ratio)width=height*ratio;else height=width/ratio;
    const x=(box[0]+box[2])/2,y=(box[1]+box[3])/2;
    return [x-width/2,y-height/2,x+width/2,y+height/2];
  }
  draw() {
    const c=this.ctx; c.clearRect(0,0,this.w||0,this.h||0);
    if (!this.image || !this.meta) return;
    c.imageSmoothingEnabled=this.scale*(window.devicePixelRatio||1)<1;
    c.imageSmoothingQuality='high';
    c.drawImage(this.image,this.x,this.y,this.meta.width*this.scale,this.meta.height*this.scale);
    const targets=this.mode==='crop'?[]:this.targets.map(t=>({...t,box:this.drag?.id===t.id ? this.drag.box : t.box}));
    if(this.mode==='crop'){
      let box=this.drag?.box||this.targets[0]?.box;
      if(box&&this.drag&&this.cropRatio&&this.drag.type!=='move'){
        box=this.constrainCrop([Math.min(box[0],box[2]),Math.min(box[1],box[3]),Math.max(box[0],box[2]),Math.max(box[1],box[3])]);
      }
      this.drawCrop(box);
    }
    if (this.mode!=='crop'&&this.drag?.type==='draw') targets.push({id:'new',box:this.drag.box});
    for (let i=0;i<targets.length;i++) {
      const t=targets[i], b=this.screen(t.box), active=t.id===this.selected;
      c.strokeStyle=active?'#f2cb78':'#c3ea7c'; c.lineWidth=active?2:1.4;
      c.fillStyle=active?'#f2cb7812':'#c3ea7c08';c.fillRect(b[0],b[1],b[2]-b[0],b[3]-b[1]);c.strokeRect(b[0],b[1],b[2]-b[0],b[3]-b[1]);
      c.fillStyle=active?'#f2cb78':'#c3ea7c';c.fillRect(b[0],b[1]-21,27,21);
      c.fillStyle='#18200f';c.font='11px Segoe UI';c.fillText(String(i+1).padStart(2,'0'),b[0]+6,b[1]-6);
      const [cx,cy]=this.deleteCenter(b);
      c.fillStyle='#19231be8';c.beginPath();c.arc(cx,cy,8,0,Math.PI*2);c.fill();
      c.strokeStyle='#daeac7';c.lineWidth=1.2;c.beginPath();c.moveTo(cx-3,cy-3);c.lineTo(cx+3,cy+3);c.moveTo(cx+3,cy-3);c.lineTo(cx-3,cy+3);c.stroke();
      if(active){c.fillStyle='#f2cb78';for(const [x,y] of [[b[0],b[1]],[b[0],b[3]],[b[2],b[1]],[b[2],b[3]],[(b[0]+b[2])/2,b[1]],[(b[0]+b[2])/2,b[3]],[b[0],(b[1]+b[3])/2],[b[2],(b[1]+b[3])/2]])c.fillRect(x-3,y-3,6,6);}
    }
    const label=document.getElementById(this.handlers.zoomLabel??'zoomLabel');
    if(label)label.textContent=Math.round(this.scale*(window.devicePixelRatio||1)*100)+'%';
  }
  drawCrop(box){
    if(!box)return;
    const c=this.ctx,[x1,y1,x2,y2]=this.screen(box),x=Math.min(x1,x2),y=Math.min(y1,y2),w=Math.abs(x2-x1),h=Math.abs(y2-y1);
    c.save();c.fillStyle='#10201b66';c.beginPath();c.rect(0,0,this.w,this.h);c.rect(x,y,w,h);c.fill('evenodd');
    c.strokeStyle='#ffffff';c.lineWidth=1.5;c.strokeRect(x,y,w,h);
    c.strokeStyle='#ffffff70';c.lineWidth=1;c.beginPath();
    for(const part of [1/3,2/3]){
      c.moveTo(x+w*part,y);c.lineTo(x+w*part,y+h);c.moveTo(x,y+h*part);c.lineTo(x+w,y+h*part);
    }
    c.stroke();c.fillStyle='#fff';for(const px of [x,x+w])for(const py of [y,y+h])c.fillRect(px-3,py-3,6,6);
    c.restore();
  }
}
