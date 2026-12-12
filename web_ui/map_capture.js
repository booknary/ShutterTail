"use strict";

function routeCaption(routes){
  if(!routes.length)return null;
  const ordered=routes.slice().sort((a,b)=>(a.date+a.start).localeCompare(b.date+b.start));
  const first=ordered[0],last=ordered.reduce((a,b)=>a.date+a.finish>b.date+b.finish?a:b);
  const sameDay=first.date===last.date;
  const measured=ordered.every(r=>Number.isFinite(r.length_m));
  return {
    date:sameDay?first.date.replaceAll('-',' / '):first.date+' — '+last.date,
    times:first.start.slice(0,5)+'  —  '+last.finish.slice(0,5),
    meters:measured?ordered.reduce((sum,r)=>sum+r.length_m,0):null,
    lengthLabel:(ordered.length>1?'合计':'')+(ordered.every(r=>r.length_recorded)?'记录里程':'轨迹估算'),
  };
}

function placeRouteGlass(w,h,cardW,cardH,edge,obstacles){
  // Attribution and scale take precedence over the preferred lower-right corner.
  const corners=[[w-edge-cardW,h-edge-cardH],[edge,h-edge-cardH],[w-edge-cardW,edge],[edge,edge]];
  let best=null,bestScore=Infinity;
  for(const [x,y] of corners){
    let score=0;
    for(const r of obstacles){
      const dx=Math.max(0,Math.min(x+cardW+4,r.right)-Math.max(x-4,r.left));
      const dy=Math.max(0,Math.min(y+cardH+4,r.bottom)-Math.max(y-4,r.top));
      score+=dx*dy*(r.credit?100:1);
    }
    if(score===0)return {x,y};
    if(score<bestScore){best={x,y};bestScore=score;}
  }
  return best;
}

function mintDateLayout(ctx,date,time,distance,face){
  const dates=date.split(' — ');
  const single=dates.length===1&&/^\d{4}\.\d{2}\.\d{2}$/.test(date);
  const title=single?date.slice(-2):dates[0];
  const subtitle=single?date.slice(0,7).replace('.',' / '):dates.slice(1).map(d=>'至 '+d).join(' ');
  const titleFont=(single?'400 22px ':'500 12px ')+face;
  const subFont=(single?'10px ':'11px ')+face;
  const timeFont='600 12px '+face,kmFont='12px '+face;
  const width=(font,text)=>{ctx.font=font;return ctx.measureText(text).width;};
  const divider=18+Math.max(width(titleFont,title),width(subFont,subtitle));
  const w=Math.ceil(divider+20+Math.max(width(timeFont,time),width(kmFont,distance)));
  const h=46,shape=new Path2D();
  shape.roundRect(.5,.5,w-1,h-1,8);
  return {w,h,shape,draw(g){
    const wash=g.createLinearGradient(0,0,w,h);
    wash.addColorStop(0,'rgba(212,241,226,.93)');wash.addColorStop(.58,'rgba(244,248,238,.87)');
    wash.addColorStop(1,'rgba(249,253,247,.78)');
    g.fillStyle=wash;g.fill(shape);
    g.lineWidth=1;g.strokeStyle='rgba(255,255,255,.72)';g.stroke(shape);
    g.fillStyle='rgba(62,128,103,.27)';g.fillRect(divider,10,1,h-20);
    g.textBaseline='alphabetic';g.textAlign='center';
    g.fillStyle='#194a3d';g.font=titleFont;g.fillText(title,divider/2,single?24:19);
    g.fillStyle='#375649';g.font=subFont;g.fillText(subtitle,divider/2,37);
    g.textAlign='left';g.fillStyle='#203e34';g.font=timeFont;
    g.fillText(time,divider+10,distance?20:27);
    if(distance){g.fillStyle='#355d4f';g.font=kmFont;g.fillText(distance,divider+10,37);}
  }};
}

function renderRouteProof(canvas,image,caption,theme,captureWidth=image.naturalWidth,obstacles=[],settings={}){
  const w=image.naturalWidth,h=image.naturalHeight;
  if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
  const ctx=canvas.getContext('2d');ctx.clearRect(0,0,w,h);ctx.drawImage(image,0,0);
  if(!caption||theme==='none')return null;

  const face='"Segoe UI","Microsoft YaHei UI",sans-serif';
  const date=caption.date.replaceAll(' / ','.').replaceAll('-','.');
  const time=caption.times.replace(/\s+—\s+/,'–');
  const dateFont='21px Georgia,Constantia,serif',detailFont='12px '+face;
  let distance='';
  if(Number.isFinite(caption.meters)){
    const km=caption.meters>=1000;
    const prefix=(caption.lengthLabel.startsWith('合计')?'合计 ':'')+(caption.lengthLabel.endsWith('估算')?'约 ':'');
    distance=prefix+(km?(caption.meters/1000).toFixed(2)+' km':Math.round(caption.meters)+' m');
  }
  const mint=theme==='mint'?mintDateLayout(ctx,date,time,distance,face):null;
  const inset=14,gap=17,cardH=mint?mint.h:54;
  ctx.font=detailFont;
  const timeWidth=ctx.measureText(time).width;
  const detailWidth=timeWidth+(distance?gap+ctx.measureText(distance).width:0);
  ctx.font=dateFont;
  const cardW=mint?mint.w:Math.ceil(inset+Math.max(detailWidth,ctx.measureText(date).width)+22);
  const ratio=w/captureWidth,scale=Math.min(ratio*(settings.size??1),(w-6)/cardW,(h-6)/cardH);
  const cw=cardW*scale,ch=cardH*scale,edge=Math.max(0,Math.min(14*ratio,(w-cw)/2,(h-ch)/2));
  const boxes=obstacles.map(r=>({left:r.left*ratio,right:r.right*ratio,top:r.top*ratio,bottom:r.bottom*ratio,credit:r.credit}));
  let pos;
  if(settings.center){
    const clamp=(v,max)=>Math.max(0,Math.min(v,max));
    const desired={x:clamp(settings.center.x-cw/2,w-cw),y:clamp(settings.center.y-ch/2,h-ch)};
    const credits=boxes.filter(r=>r.credit);
    const clear=p=>credits.every(r=>p.x+cw<=r.left-2||p.x>=r.right+2||p.y+ch<=r.top-2||p.y>=r.bottom+2);
    pos=desired;
    if(!clear(pos)){
      const alternatives=credits.flatMap(r=>[
        {x:desired.x,y:r.top-ch-2},{x:desired.x,y:r.bottom+2},
        {x:r.left-cw-2,y:desired.y},{x:r.right+2,y:desired.y}]);
      pos=alternatives.filter(p=>p.x>=0&&p.x+cw<=w&&p.y>=0&&p.y+ch<=h&&clear(p))
        .sort((a,b)=>Math.hypot(a.x-desired.x,a.y-desired.y)-Math.hypot(b.x-desired.x,b.y-desired.y))[0]||desired;
    }
  }else pos=placeRouteGlass(w,h,cw,ch,edge,boxes);

  const {x,y}=pos,bounds={x,y,w:cw,h:ch};
  const opacity=settings.opacity??1;
  if(opacity===0)return bounds;
  // Composite the whole glass signature once so transparency applies equally to type, tint and highlights.
  const glass=settings.surface||document.createElement('canvas');
  const gw=Math.ceil(cw),gh=Math.ceil(ch);
  if(glass.width!==gw||glass.height!==gh){glass.width=gw;glass.height=gh;}
  const g=glass.getContext('2d');g.clearRect(0,0,gw,gh);g.save();g.scale(scale,scale);
  if(mint)g.clip(mint.shape);
  const samplePad=6,zoom=1.07,sw=(cardW+2*samplePad)*scale/zoom,sh=(cardH+2*samplePad)*scale/zoom;
  g.filter='blur('+2.5*scale+'px)';g.drawImage(image,x+(cw-sw)/2,y+(ch-sh)/2,sw,sh,-samplePad,-samplePad,cardW+2*samplePad,cardH+2*samplePad);
  g.filter='none';
  if(mint){
    mint.draw(g);
  }else{
    const dark=theme==='ink';
    g.fillStyle=dark?'rgba(18,29,28,.60)':'rgba(253,249,237,.86)';
    g.fillRect(0,0,cardW,cardH);
    // Feather the glass into the aerial image while leaving the type crisp.
    g.save();
    g.globalCompositeOperation='destination-in';
    g.scale(cardW,cardH);
    const fade=g.createRadialGradient(.5,.5,0,.5,.5,.5);
    fade.addColorStop(0,'black');fade.addColorStop(.55,'rgba(0,0,0,.94)');
    fade.addColorStop(.82,'rgba(0,0,0,.51)');fade.addColorStop(1,'transparent');
    g.fillStyle=fade;g.fillRect(0,0,1,1);g.restore();
    g.shadowColor=dark?'rgba(13,22,20,.90)':'rgba(255,252,239,.95)';
    g.shadowBlur=2*scale;
    g.textBaseline='alphabetic';
    g.font=dateFont;g.fillStyle=dark?'#fff8e8':'#273831';g.fillText(date,inset,26);
    g.font=detailFont;g.fillStyle=dark?'#f1f0e7':'#34453e';g.fillText(time,inset,43);
    if(distance){
      const divider=inset+timeWidth+gap/2;
      g.fillText(distance,inset+timeWidth+gap,43);
      g.fillStyle=dark?'#bbad8d':'#8e836a';g.fillRect(divider,34,.8,9);
    }
  }
  g.restore();
  ctx.save();ctx.globalAlpha=opacity;ctx.drawImage(glass,Math.round(x),Math.round(y));ctx.restore();
  return bounds;
}

function captureCredits(element){
  const notes=[];
  for(const node of element.querySelectorAll('#terrainCredit,.leaflet-control-attribution')){
    const copy=node.cloneNode(true);
    copy.querySelectorAll('.terrain-hint').forEach(hint=>hint.remove());
    const note=copy.textContent.trim().replace(/[ ·|]+$/,'');
    if(note&&!notes.includes(note))notes.push(note);
  }
  return notes.join(' · ');
}

function routeCreditLayout(canvas,text,ratio){
  if(!text)return null;
  const ctx=canvas.getContext('2d'),font='500 '+11*ratio+'px "Segoe UI","Microsoft YaHei UI",sans-serif';
  ctx.font=font;
  const pad=6*ratio,lineH=14*ratio,lines=[];let line='';
  for(const token of text.match(/[A-Za-z0-9./:-]+|./gu)||[]){
    if(line&&ctx.measureText(line+token).width>canvas.width-2*pad){lines.push(line.trim());line='';}
    line+=token;
  }
  if(line.trim())lines.push(line.trim());
  return {lines,font,pad,lineH,width:Math.max(0,...lines.map(s=>ctx.measureText(s).width)),height:lines.length*lineH};
}

function drawRouteCredits(canvas,layout,ratio){
  const ctx=canvas.getContext('2d'),{lines,font,pad,lineH,height}=layout;
  ctx.save();ctx.font=font;ctx.textBaseline='middle';ctx.lineJoin='round';
  ctx.lineWidth=2.4*ratio;ctx.strokeStyle='rgba(18,29,26,.92)';ctx.fillStyle='#fff';
  lines.forEach((s,i)=>{
    const y=canvas.height-pad-height+(i+.5)*lineH;
    ctx.strokeText(s,pad,y);ctx.fillText(s,pad,y);
  });ctx.restore();
}

let capturingMap=false;
async function openMapCapture(owner,routes,element=owner.map.getContainer()){
  if(capturingMap||!owner.visible())return;
  capturingMap=true;
  const dialog=$('routePrint'),proof=$('routeProof');
  const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
  const caption=routeCaption(routes);
  try{
    document.body.classList.add('capturing-route');
    await frame();await frame();
    if(element.id==='terrainStage'){
      const images=Array.from(element.querySelectorAll('.terrain-photo'),pin=>pin.photoReady);
      if(images.length)await Promise.race([Promise.all(images),new Promise(resolve=>setTimeout(resolve,2400))]);
      await frame();
    }
    if(owner.labels?.canvas.isConnected)owner.labels.paint();
    const rect=element.getBoundingClientRect();
    const x=Math.max(0,Math.ceil(rect.left)),y=Math.max(0,Math.ceil(rect.top));
    const width=Math.min(innerWidth,Math.floor(rect.right))-x,height=Math.min(innerHeight,Math.floor(rect.bottom))-y;
    if(width<100||height<60)throw new Error('请先将地图滚动到可见位置');
    const credit=captureCredits(element);
    const obstacles=Array.from(element.querySelectorAll('.leaflet-control-scale,.map-marker,.terrain-photo'),node=>{
      const r=node.getBoundingClientRect();
      return {left:r.left-x,right:r.right-x,top:r.top-y,bottom:r.bottom-y};
    }).filter(r=>r.right>r.left&&r.bottom>r.top&&r.right>0&&r.left<width&&r.bottom>0&&r.top<height);
    const pending=element.id==='terrainStage'?(element.dataset.loading==='true'||Array.from(element.querySelectorAll('.terrain-photo img')).some(img=>!img.naturalWidth)):[owner.tiles,owner.labels?.tiles].some(layer=>layer&&owner.map.hasLayer(layer)&&layer.isLoading())||owner.tileFailed;
    const image=new Image();
    image.src=await owner.api.rpc('map_capture',{x:x+scrollX,y:y+scrollY,width,height});
    await image.decode();
    if(!owner.visible())return;
    const theme=$('routeInk'),save=$('routeSave'),copy=$('routeCopy'),info=$('routePrintInfo');
    const creditMode=$('routeCreditMode'),creditNote=$('routeCreditNote'),creditText=$('routeCreditText'),creditCopy=$('routeCreditCopy');
    const fullCredit=[credit,credit.includes('OpenStreetMap')?'openstreetmap.org/copyright':'',credit.includes('Mapzen')?'github.com/tilezen/joerd/blob/master/docs/attribution.md':''].filter(Boolean).join(' · ');
    creditMode.value='image';creditMode.parentElement.hidden=!credit;creditText.textContent=fullCredit;
    proof.width=image.naturalWidth;proof.height=image.naturalHeight;
    const ratio=proof.width/width,layout=routeCreditLayout(proof,credit,ratio);
    const withCredits=layout?[...obstacles,{left:0,right:(layout.width+2*layout.pad)/ratio,
      top:(proof.height-layout.height-2*layout.pad)/ratio,bottom:proof.height/ratio,credit:true}]:obstacles;
    const size=$('routeSize'),opacity=$('routeOpacity'),reset=$('routeReset');
    const settings={center:null,surface:document.createElement('canvas')};
    const events=new AbortController(),options={signal:events.signal};
    let bounds=null,drag=null,frameId=0;
    theme.disabled=!caption;
    const paint=()=>{
      cancelAnimationFrame(frameId);frameId=0;
      settings.size=Number(size.value)/100;settings.opacity=Number(opacity.value)/100;
      const inImage=creditMode.value==='image';
      bounds=renderRouteProof(proof,image,caption,theme.value,width,inImage?withCredits:obstacles,settings);
      if(inImage&&layout)drawRouteCredits(proof,layout,ratio);
      creditNote.hidden=inImage||!credit;
      size.nextElementSibling.value=size.value+'%';opacity.nextElementSibling.value=opacity.value+'%';
      size.disabled=opacity.disabled=reset.disabled=!bounds;
      proof.style.cursor=drag?'grabbing':'default';
      info.textContent=[proof.width+' × '+proof.height,bounds?'拖动水印可调整位置':!caption?'无已显示路线':'',pending?'部分图层可能尚未载入':''].filter(Boolean).join(' · ');
    };
    const schedule=()=>{if(!frameId)frameId=requestAnimationFrame(paint);};
    const point=e=>{
      const r=proof.getBoundingClientRect(),k=Math.min(r.width/proof.width,r.height/proof.height);
      return {x:(e.clientX-r.left-(r.width-proof.width*k)/2)/k,y:(e.clientY-r.top-(r.height-proof.height*k)/2)/k};
    };
    const hit=p=>bounds&&p.x>=bounds.x&&p.y>=bounds.y&&p.x<=bounds.x+bounds.w&&p.y<=bounds.y+bounds.h;
    proof.addEventListener('pointerdown',e=>{
      const p=point(e);if(e.button!==0||drag||!hit(p))return;
      e.preventDefault();proof.focus({preventScroll:true});proof.setPointerCapture(e.pointerId);
      drag={id:e.pointerId,dx:p.x-bounds.x-bounds.w/2,dy:p.y-bounds.y-bounds.h/2};
      proof.style.cursor='grabbing';
    },options);
    const move=e=>{const p=point(e);settings.center={x:p.x-drag.dx,y:p.y-drag.dy};};
    proof.addEventListener('pointermove',e=>{
      if(drag){if(e.pointerId===drag.id){move(e);schedule();}}
      else proof.style.cursor=hit(point(e))?'grab':'default';
    },options);
    const end=e=>{
      if(drag?.id!==e.pointerId)return;
      if(e.type==='pointerup')move(e);
      drag=null;paint();
      if(bounds&&settings.center)settings.center={x:bounds.x+bounds.w/2,y:bounds.y+bounds.h/2};
    };
    for(const name of ['pointerup','pointercancel','lostpointercapture'])proof.addEventListener(name,end,options);
    proof.addEventListener('keydown',e=>{
      const delta={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[e.key];
      if(!bounds||!delta)return;
      e.preventDefault();const n=e.shiftKey?10:1;
      settings.center={x:bounds.x+bounds.w/2+n*delta[0],y:bounds.y+bounds.h/2+n*delta[1]};paint();
    },options);
    creditMode.addEventListener('change',paint,options);
    creditCopy.addEventListener('click',guarded(async()=>{
      await owner.api.rpc('clipboard',{text:fullCredit});info.textContent='地图署名已复制';
    }),options);
    size.addEventListener('input',paint,options);opacity.addEventListener('input',paint,options);
    reset.addEventListener('click',()=>{settings.center=null;size.value=opacity.value='100';paint();},options);
    const publish=async destination=>{
      if(frameId)paint();
      save.disabled=copy.disabled=true;
      try{
        const result=await owner.api.rpc('map_capture_export',{destination,png:proof.toDataURL('image/png').split(',')[1]});
        if(!result.cancelled)info.textContent=destination==='file'?'已保存至 '+result.path:'地图图片已复制';
      }catch(error){info.textContent=error.message;}
      finally{save.disabled=copy.disabled=false;}
    };
    dialog.onclose=()=>{
      cancelAnimationFrame(frameId);events.abort();proof.style.cursor='';
      theme.onchange=save.onclick=copy.onclick=null;
      proof.width=proof.height=1;
    };
    $('routePrintClose').onclick=()=>dialog.close();
    theme.onchange=paint;save.onclick=()=>publish('file');copy.onclick=()=>publish('clipboard');
    paint();dialog.showModal();
  }finally{document.body.classList.remove('capturing-route');capturingMap=false;}
}
