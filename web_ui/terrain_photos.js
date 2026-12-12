"use strict";

// Use the three-dimensional camera for placement while keeping thumbnails upright.
function terrainPhotos(owner,cam,heightAt,schedule,signal){
  const layer=$('terrainPhotos'),buttons=new Map();
  const dots=$('terrainDots'),ink=dots.getContext('2d');
  const indexed=libraryMap.enabled,radius=Number($('mapClusterRadius').value);
  let points=[],queryKey='',timer=0,lastPose='',revision=0,sourceSignature=null;
  function point(gps){
    const p=owner.map.project(gps,0);
    return {x:p.x/256,y:p.y/256};
  }
  function updateIndex(margin){
    // Quantized bounds keep queries stable while tiles load or the camera moves a few pixels.
    const z=Math.round(cam.z),n=2**Math.max(0,z-2);
    const corners=[-40,cam.w+40].flatMap(x=>[-margin-80,cam.h+margin+80].map(y=>cam.at(x,y)));
    const west=Math.floor(Math.min(...corners.map(p=>p.x))*n),east=Math.ceil(Math.max(...corners.map(p=>p.x))*n);
    const north=Math.max(0,Math.floor(Math.min(...corners.map(p=>p.y))*n)),south=Math.min(n,Math.ceil(Math.max(...corners.map(p=>p.y))*n));
    const key=[z,west,north,east,south].join('/');
    if(key===queryKey)return;
    queryKey=key;clearTimeout(timer);
    const lat=y=>Math.atan(Math.sinh(Math.PI*(1-2*y/n)))*180/Math.PI;
    const bounds=[lat(south),west/n*360-180,lat(north),east/n*360-180];
    timer=setTimeout(async()=>{
      try{
        const data=await owner.api.rpc('library_query',{...libraryMap.options(),bounds,zoom:z,cluster_radius:radius,map:true,missing:owner.missing,mapped_only:true,limit:1});
        if(signal.aborted||key!==queryKey)return;
        points=data.markers.map(cell=>({...point(cell.gps),cell}));revision++;schedule();
      }catch(error){if(!signal.aborted&&key===queryKey)owner.api.notify(error.message);}
    },140);
  }
  let occupied=[];
  function draw(margin,terrainVersion){
    if(indexed)updateIndex(margin);
    else if(sourceSignature!==owner.signature){
      sourceSignature=owner.signature;
      points=owner.filtered().filter(g=>g.map_info?.mappable).map(group=>({...point(group.map_info.gps),group}));
      revision++;
    }
    const pose=[cam.x,cam.y,cam.w,cam.h,cam.z,cam.yaw,cam.pitch,cam.gain,cam.ground,terrainVersion,revision,owner.current].join('/');
    if(pose===lastPose)return occupied;
    lastPose=pose;
    const visible=[],positions=new Map(),anchors=[];
    for(const p of points){
      const wx=p.x+Math.round(cam.x-p.x);
      const [x,y]=cam.project(wx,p.y,heightAt(wx,p.y)??p.group?.map_info.altitude??cam.ground);
      if(x < -40||x>cam.w+40||y<0||y>cam.h+72)continue;
      anchors.push({x,y});
      if(indexed)visible.push({...p.cell,x,y});
      else{visible.push(p.group);positions.set(p.group.map_info.gps,{x,y});}
    }
    const pins=indexed?visible:MapUtils.clusters(visible,gps=>positions.get(gps),radius).map(({groups})=>{
      const g=groups.find(g=>g.id===owner.current)||groups[0];
      return {...positions.get(g.map_info.gps),id:g.id,name:g.name,count:groups.length,category:g.map_category,groups};
    });
    const dpr=Math.min(devicePixelRatio||1,2);
    if(dots.width!==Math.round(cam.w*dpr)||dots.height!==Math.round(cam.h*dpr)){
      dots.width=Math.round(cam.w*dpr);dots.height=Math.round(cam.h*dpr);
    }
    ink.setTransform(dpr,0,0,dpr,0,0);ink.clearRect(0,0,cam.w,cam.h);
    const used=new Set();occupied=[];

    for(const pin of pins){
      used.add(pin.id);
      let button=buttons.get(pin.id);
      if(!button){
        button=document.createElement('button');button.type='button';button.dataset.photoId=pin.id;
        const img=document.createElement('img');img.alt='';img.draggable=false;
        button.innerHTML=icon('photo');
        button.append(img,document.createElement('b'));layer.append(button);buttons.set(pin.id,button);
        button.photoReady=owner.fillImage(img,pin.id).then(async()=>{
          if(img.hasAttribute('src')){
            try{await img.decode();}catch(error){img.title=error.message;}
          }
        });
      }
      button.pin=pin;
      button.className='terrain-photo map-marker category-'+pin.category+(pin.id===owner.current?' chosen':'');
      // Keep the thumbnail clear of its coordinate. Prefer the first free side.
      const size=44, gap=12;
      const places=[[gap,-size-gap],[-gap-size,-size-gap],[gap,gap],[-gap-size,gap]].map(([dx,dy])=>({
        x:terrainClamp(Math.round(pin.x+dx),2,cam.w-size-10),y:terrainClamp(Math.round(pin.y+dy),9,cam.h-size-2)
      }));
      const card=places.find(p=>occupied.every(q=>Math.abs(p.x-q.x)>size+4||Math.abs(p.y-q.y)>size+4))||places[0];
      occupied.push(card);button.style.transform='translate('+card.x+'px,'+card.y+'px)';
      ink.beginPath();ink.moveTo(pin.x,pin.y);ink.lineTo(terrainClamp(pin.x,card.x,card.x+size),terrainClamp(pin.y,card.y,card.y+size));
      ink.lineWidth=2.5;ink.strokeStyle='#16483c';ink.stroke();ink.lineWidth=1;ink.strokeStyle='#e9fff4';ink.stroke();
      const badge=button.lastElementChild;badge.hidden=pin.count<2;badge.textContent=String(pin.count);
      button.title=pin.count>1?pin.name+' · '+pin.count+' 组照片':pin.name;
      button.setAttribute('aria-label','查看 '+button.title);
    }
    ink.fillStyle='#127e65';ink.strokeStyle='#fff';ink.lineWidth=1.6;
    for(const {x,y} of anchors){ink.beginPath();ink.arc(x,y,3.5,0,2*Math.PI);ink.fill();ink.stroke();}
    for(const [id,button] of buttons)if(!used.has(id)){button.remove();buttons.delete(id);}
    return occupied;
  }
  let pressed=null;
  layer.addEventListener('pointerdown',e=>{pressed={x:e.clientX,y:e.clientY};},{signal});
  layer.addEventListener('click',guarded(async e=>{
    if(e.detail&&pressed&&Math.hypot(pressed.x-e.clientX,pressed.y-e.clientY)>5)return;
    const pin=e.target.closest('.terrain-photo')?.pin;if(!pin)return;
    if(indexed)await libraryMap.openCell(pin,true,()=>!signal.aborted);
    else{
      owner.focusIds=new Set(pin.groups.map(g=>g.id));owner.missing=false;
      owner.select(pin.id);await owner.openPhoto(pin.id);
    }
  }),{signal});
  signal.addEventListener('abort',()=>{clearTimeout(timer);layer.replaceChildren();buttons.clear();},{once:true});
  return draw;
}
