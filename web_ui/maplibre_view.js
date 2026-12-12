"use strict";

const mapEngineHost='https://shuttertail-map.invalid/';
let engineModule=null,openingTerrain=false;

async function openTerrainView(owner){
  if(openingTerrain||$('terrainView').open)return;
  openingTerrain=true;
  try{
    if(!engineModule){
      engineModule=await import(mapEngineHost+'maplibre.js');
      engineModule.setWorkerUrl(mapEngineHost+'worker.js');
      engineModule.setWorkerCount(2);engineModule.setMaxParallelImageRequests(6);
    }
    if(owner.visible())showLibreTerrain(owner,engineModule);
  }catch(error){
    if(owner.visible()&&!$('terrainView').open)openTerrainFallback(owner,error.message);
    else throw error;
  }finally{openingTerrain=false;}
}

function routeStyleLayers(){
  const source='trail',rounded={'line-cap':'round','line-join':'round'};
  return [
    {id:'trail-edge',type:'line',source,layout:rounded,paint:{'line-color':'#233e38','line-width':5.5}},
    {id:'trail-line',type:'line',source,filter:['!=',['get','mode'],'suspect'],layout:rounded,
      paint:{'line-color':['get','color'],'line-width':3}},
    {id:'trail-suspect',type:'line',source,filter:['==',['get','mode'],'suspect'],layout:rounded,
      paint:{'line-color':['get','color'],'line-width':3,'line-dasharray':[2,2]}},
    {id:'trail-single',type:'circle',source,filter:['==',['geometry-type'],'Point'],
      paint:{'circle-radius':3,'circle-color':['get','color'],'circle-stroke-color':'#fff','circle-stroke-width':1}}
  ];
}

function showLibreTerrain(owner,lib){
  const dialog=$('terrainView'),stage=$('terrainStage'),host=$('terrainNative'),mode=$('terrainMode'),gain=$('terrainGain');
  const online=$('mapOnline').checked,events=new AbortController(),{signal}=events;
  const center=owner.map.getCenter(),home={center:[center.lng,center.lat],zoom:Math.max(1,owner.map.getZoom()-1),pitch:38,bearing:0};
  const routes=[],features=[];
  let low=Infinity,high=-Infinity;
  for(const route of owner.shownRoutes||[])route.segments.forEach((line,i)=>{
    if(!line.length)return;
    const kind=route.modes?.[i]||'walk',color=(motionStyles[kind]||motionStyles.walk).color;
    const points=line.map(([lat,lon,height])=>{
      const ll=[lon,lat],measured=Number.isFinite(height);
      if(measured){low=Math.min(low,height);high=Math.max(high,height);}
      return {ll,height:measured?height:null,world:lib.MercatorCoordinate.fromLngLat(ll,height??0)};
    });
    const coords=points.map(p=>p.ll);
    features.push({type:'Feature',properties:{mode:kind,color},geometry:coords.length===1?
      {type:'Point',coordinates:coords[0]}:{type:'LineString',coordinates:coords}});
    routes.push({points,kind,color});
  });
  const measuredText=low===Infinity?'无 GPX 海拔':'GPX 海拔 '+Math.round(low)+'–'+Math.round(high)+' m';
  mode.value='ground';mode.options[1].disabled=low===Infinity;gain.value='1';
  const layers=[{id:'base',type:'background',paint:{'background-color':'#ccd4ca'}}];
  const sources={trail:{type:'geojson',data:{type:'FeatureCollection',features}}};
  const dem={type:'raster-dem',tiles:['shuttertile://terrain/{z}/{x}/{y}'],tileSize:256,maxzoom:15,encoding:'terrarium'};
  if(online){
    sources.imagery={type:'raster',tiles:['shuttertile://satellite/{z}/{x}/{y}'],maxzoom:19,tileSize:256};
    sources.dem=dem;
    layers.push({id:'imagery',type:'raster',source:'imagery',paint:{'raster-fade-duration':140}});
  }
  layers.push(...routeStyleLayers());
  const style={version:8,sources,layers,projection:{type:'mercator'}};
  if(online)style.terrain={source:'dem',exaggeration:1};
  let dead=false,terrainOK=false,terrainFailed=false,imageryFailed=false,matrix=null,revision=0;
  const flat=document.createElement('canvas');flat.width=flat.height=256;
  const flatCtx=flat.getContext('2d');flatCtx.fillStyle='rgb(128,0,0)';flatCtx.fillRect(0,0,256,256);
  const flatDem=flat.toDataURL();
  lib.addProtocol('shuttertile',async({url},control)=>{
    const [,provider,z,x,y]=/^shuttertile:\/\/(satellite|terrain)\/(\d+)\/(\d+)\/(\d+)$/.exec(url)||[];
    if(!provider)throw Error('无效的三维瓦片');
    control.signal.throwIfAborted();
    const data=await owner.api.rpc('map_tile',{provider,z:+z,x:+x,y:+y});
    control.signal.throwIfAborted();if(dead)throw new DOMException('地图已关闭','AbortError');
    let image=data.url;
    if(provider==='terrain'){
      if(image)terrainOK=true;else{terrainFailed=true;image=flatDem;}
    }else if(!image)imageryFailed=true;
    if(!image)throw Error(data.error||'卫星影像不可用');
    const raw=atob(image.slice(image.indexOf(',')+1)),bytes=new Uint8Array(raw.length);
    for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
    return {data:bytes.buffer};
  });
  host.hidden=false;$('terrainSurface').hidden=true;
  dialog.showModal();
  let map;
  try{
    map=new lib.Map({container:host,style,...home,minZoom:1,maxZoom:18,maxPitch:75,
      attributionControl:false,boxZoom:false,canvasContextAttributes:{antialias:true,preserveDrawingBuffer:true}});
  }catch(error){
    lib.removeProtocol('shuttertile');dialog.close();host.replaceChildren();host.hidden=true;$('terrainSurface').hidden=false;
    // The close event is queued. Start the compatibility dialog after it has been delivered.
    dialog.addEventListener('close',()=>openTerrainFallback(owner,error.message),{once:true});return;
  }
  host.terrainMap=map;
  // Preserve the desktop app's Shift-drag shortcut alongside MapLibre's Ctrl-drag.
  host.addEventListener('mousedown',e=>{
    if(e.shiftKey&&e.button===0&&!e.ctrlKey)Object.defineProperty(e,'ctrlKey',{value:true});
  },{capture:true,signal});
  const coordsMap=lib.MercatorCoordinate;
  const overlay=$('terrainRoute'),ctx=overlay.getContext('2d'),photoLayer=$('terrainPhotos'),dots=$('terrainDots');
  const overlayNodes=[overlay,dots,photoLayer];
  map.getCanvasContainer().append(...overlayNodes);
  const repaint=()=>{if(!dead)map.triggerRepaint();};
  const names=new TerrainTileStore(owner,online,repaint,()=>{});
  const camera={
    project(x,y){const p=map.project(new coordsMap(x,y,0).toLngLat());return [p.x,p.y];},
    at(x,y){return coordsMap.fromLngLat(map.unproject([x,y]));}
  };
  const photos=terrainPhotos(owner,camera,()=>null,repaint,signal);
  map.on('sourcedata',e=>{if(e.sourceId==='dem')revision++;});
  map.on('error',e=>{if(!dead)$('terrainStatus').title=e.error?.message||'地图图层读取失败';});
  map.on('load',()=>{
    map.addLayer({id:'gpx-camera',type:'custom',renderingMode:'3d',
      render(_gl,args){matrix=args.defaultProjectionData.mainMatrix;}});
    applyMode();map.getCanvas().focus({preventScroll:true});
  });
  function applyMode(){
    if(!map.getLayer('trail-line'))return;
    for(const {id} of routeStyleLayers())map.setLayoutProperty(id,'visibility',mode.value==='ground'?'visible':'none');
    repaint();
  }
  function drawMeasured(w,h){
    if(!matrix||mode.value!=='gpx')return;
    const m=matrix,worldCenter=(map.getCenter().lng+180)/360;
    ctx.lineJoin=ctx.lineCap='round';
    for(const {points,kind,color} of routes){
      ctx.beginPath();let lastX=null;
      for(const {ll,height,world} of points){
        let px,py;
        const x=world.x+Math.round(worldCenter-world.x);
        if(height===null){
          const ground=map.project([x*360-180,ll[1]]);px=ground.x;py=ground.y;
        }else{
          const y=world.y,z=world.z*Number(gain.value);
          const clipW=m[3]*x+m[7]*y+m[11]*z+m[15];
          if(clipW<=0){lastX=null;continue;}
          px=(1+(m[0]*x+m[4]*y+m[8]*z+m[12])/clipW)*w/2;
          py=(1-(m[1]*x+m[5]*y+m[9]*z+m[13])/clipW)*h/2;
        }
        if(lastX===null||Math.abs(lastX-x)>.5)ctx.moveTo(px,py);else ctx.lineTo(px,py);
        if(points.length===1)ctx.lineTo(px+.1,py);
        lastX=x;
      }
      ctx.setLineDash(kind==='suspect'?[6,5]:[]);ctx.lineWidth=5.5;ctx.strokeStyle='#233e38';ctx.stroke();
      ctx.lineWidth=3;ctx.strokeStyle=color;ctx.stroke();
    }
    ctx.setLineDash([]);
  }
  map.on('render',()=>{
    if(dead)return;
    const w=stage.clientWidth,h=stage.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
    if(!w||!h)return;
    if(overlay.width!==Math.round(w*dpr)||overlay.height!==Math.round(h*dpr)){overlay.width=Math.round(w*dpr);overlay.height=Math.round(h*dpr);}
    ctx.setTransform(dpr,0,0,dpr,0,0);ctx.clearRect(0,0,w,h);
    const c=map.getCenter();
    Object.assign(camera,{x:(c.lng+180)/360,y:c.lat,w,h,z:map.getZoom()+1,yaw:map.getBearing(),pitch:map.getPitch(),gain:gain.value});
    const cards=photos(64,revision);
    if(online){
      const tiles=map.coveringTiles({tileSize:256,maxzoom:14}),list=[],labels=[];
      for(const {canonical:{x,y,z},wrap} of tiles){
        const t=terrainTile('labels',z,x,y);list.push(t);
        for(const [rank,name,u,v] of names.get(t)||[]){
          const ll=new coordsMap((x+u)/2**z+wrap,(y+v)/2**z,0).toLngLat(),p=map.project(ll);
          if(p.x>=0&&p.x<=w&&p.y>=0&&p.y<=h)labels.push({rank,name,x:p.x,y:p.y});
        }
      }
      names.want(list);
      drawMapNames(ctx,labels.sort((a,b)=>a.rank-b.rank),{width:w,height:h,horizontal:30,vertical:40,
        reserved:cards.map(p=>({x:p.x+22,y:p.y+22,half:26,height:33}))});
    }
    drawMeasured(w,h);
    const pending=online&&!map.areTilesLoaded();
    stage.dataset.loading=String(pending);
    const status=['MapLibre',!online?'离线平面':terrainFailed?(terrainOK?'部分地形不可用':'地形不可用，平面贴图'):terrainOK?'实景地形':'地形载入中',
      imageryFailed?'部分卫星影像不可用':pending?'影像载入中':'',measuredText].filter(Boolean).join(' · ');
    if($('terrainStatus').textContent!==status)$('terrainStatus').textContent=status;
  });
  $('terrainCredit').textContent=online?'高程 © Mapzen 及数据提供方 · 影像 © Esri、Vantor、Earthstar Geographics 及 GIS 用户社区 · 地名 © OpenStreetMap':'';
  $('terrainLegend').innerHTML=motionLegend(owner.shownRoutes||[]);
  const listen=(id,type,fn)=>$(id).addEventListener(type,fn,{signal});
  listen('terrainMode','change',applyMode);
  listen('terrainGain','change',()=>{if(online&&map.getSource('dem'))map.setTerrain({source:'dem',exaggeration:Number(gain.value)});repaint();});
  listen('terrainReset','click',()=>{map.jumpTo(home);gain.value='1';gain.dispatchEvent(new Event('change'));});
  listen('terrainClose','click',()=>dialog.close());
  listen('terrainCapture','click',guarded(()=>openMapCapture(owner,owner.shownRoutes||[],stage)));
  const observer=new ResizeObserver(()=>{if(!dead)map.resize();});observer.observe(stage);
  dialog.addEventListener('close',()=>{
    dead=true;events.abort();names.close();observer.disconnect();
    for(const el of overlayNodes)stage.insertBefore(el,$('terrainLegend'));
    map.remove();delete host.terrainMap;lib.removeProtocol('shuttertile');
    host.hidden=true;$('terrainSurface').hidden=false;mode.options[1].disabled=false;
  },{once:true});
}
