"use strict";
function routeSource(layer){return layer.id.slice(0,layer.id.lastIndexOf('|'));}
const motionStyles={
  walk:{label:'步行／低速',color:'#17a680'}, cycle:{label:'骑行速度',color:'#ea9b21'},
  fast:{label:'短时高速',color:'#ab66c6'},
  drive:{label:'乘车速度',color:'#627ee7'}, suspect:{label:'可疑位移',color:'#ed5377'},
};
function motionLegend(routes){
  const modes=new Set(routes.flatMap(r=>r.modes||['walk']));
  return Object.entries(motionStyles).filter(([key])=>modes.has(key)).map(([key,s])=>
    `<span><i style="border-color:${s.color};border-top-style:${key==='suspect'?'dashed':'solid'}"></i>${s.label}</span>`).join('');
}
function prepareRouteMap(map){
  map.createPane('trackRoutes').style.zIndex=420; // Above both tile providers, below photo markers.
  map.getPane('trackRoutes').style.pointerEvents='none';
  L.control.zoom({zoomInTitle:'放大地图',zoomOutTitle:'缩小地图'}).addTo(map);
  L.control.scale({imperial:false,position:'bottomleft'}).addTo(map);
  const legend=L.control({position:'topright'});
  legend.onAdd=()=>L.DomUtil.create('div','motion-legend');
  legend.addTo(map);map.motionLegend=legend.getContainer();
}
function addMapRoute(group,layer){
  const common={pane:'trackRoutes',interactive:false,smoothFactor:.6};
  for(const [mode,style] of Object.entries(motionStyles)){
    const lines=layer.segments.filter((line,i)=>line.length>1&&(layer.modes?.[i]||'walk')===mode);
    if(!lines.length)continue;
    const dashArray=mode==='suspect'?'6 6':null;
    L.polyline(lines,{...common,className:'route-casing',color:'var(--route-edge)',weight:7,dashArray}).addTo(group);
    L.polyline(lines,{...common,className:'route-line',color:style.color,weight:3.5,dashArray}).addTo(group);
  }
  for(const part of layer.segments){
    if(part.length===1)L.circleMarker(part[0],{...common,radius:3,weight:1.5,color:'var(--route-edge)',
      fillColor:motionStyles.walk.color,fillOpacity:1}).addTo(group);
  }
}
class TrackDetailMap {
  constructor(api) {
    this.api=api;this.map=null;this.tileQueue=[];this.tileWorkers=0;this.tileEpoch=0;
    this.active=false;this.key=null;this.folder=null;
    $('trackMapFilter').onchange=()=>this.draw();
    $('trackMapOnline').onchange=()=>this.toggleTiles();
    $('trackCapture').onclick=guarded(()=>openMapCapture(this,this.shownRoutes||[]));
  }
  visible(){return this.active&&!$('gpsPage').hidden&&!$('tracksView').hidden;}
  notice(message){$('trackMapNotice').textContent=message;}
  initialize(){
    if(this.map)return;
    this.map=L.map('trackDetailMap',{zoomControl:false,zoomSnap:.25,maxZoom:19,minZoom:1}).setView([30,105],4);
    this.map.attributionControl.setPrefix(false);
    prepareRouteMap(this.map);
    this.routes=L.layerGroup().addTo(this.map);
    this.tiles=createMapTiles(this,()=>'street');
    new ResizeObserver(()=>{if(this.visible())this.map.invalidateSize({pan:false});}).observe($('trackDetailMap'));
  }
  toggleTiles(){
    this.tileEpoch++;this.tileQueue=[];this.tileFailed=false;this.notice('');
    if(!this.map)return;
    this.map.removeLayer(this.tiles);
    if(this.visible()&&$('trackMapOnline').checked)this.tiles.addTo(this.map);
  }
  hide(){
    if(this.active){this.active=false;this.toggleTiles();}
  }
  update(state,visible){
    this.state=state;
    if(!visible){this.hide();return;}
    const hasData=!!state.map_tracks.length;
    $('trackDetailMap').hidden=!hasData;$('trackMapTools').hidden=!hasData;
    if(!hasData){
      this.hide();this.key=null;
      $('trackStats').innerHTML=state.job.error&&state.config.gpx.length?
        `<p>${esc(state.job.error)} <button class="secondary" data-action="retry-tracks">重新读取</button></p>`:
        `<p class="empty-small">${state.config.gpx.length?'正在读取轨迹…':'添加 GPX 即可查看路线。'}</p>`;
      return;
    }
    this.initialize();
    const reopened=!this.active;this.active=true;
    const key=JSON.stringify([state.folder,state.tracks,state.map_tracks]);
    if(this.key!==key||reopened){
      const filter=$('trackMapFilter'),previous=this.folder===state.folder?filter.value:'';
      this.folder=state.folder;this.key=key;
      filter.innerHTML='<option value="">全部轨迹</option>'+state.tracks.map(t=>`<option value="${esc(t.path)}">${esc(t.name)}</option>`).join('');
      filter.value=state.tracks.some(t=>t.path===previous)?previous:'';
      this.map.invalidateSize({pan:false});this.draw();
      if(reopened)this.toggleTiles();
    }
  }
  draw(){
    const filter=$('trackMapFilter').value,tracks=this.state.tracks.filter(t=>!filter||t.path===filter);
    this.routes.clearLayers();
    const bounds=L.latLngBounds([]);
    this.shownRoutes=this.state.map_tracks.filter(layer=>!filter||routeSource(layer)===filter);
    this.map.motionLegend.innerHTML=motionLegend(this.shownRoutes);
    for(const layer of this.shownRoutes){
      addMapRoute(this.routes,layer);
      for(const part of layer.segments)for(const point of part)bounds.extend(point);
    }
    if(bounds.isValid())this.map.fitBounds(bounds,{padding:[24,24],maxZoom:17,animate:false});
    $('trackStats').innerHTML=tracks.map(t=>`<div class="track-detail"><h3>${esc(t.name)}</h3>
      <p>${t.points} 个正常点 · ${esc(t.begin)} → ${esc(t.end)}<br>孤立跳点 ${t.summary.spike_count} · 可疑点 ${t.summary.suspect_count} · 午夜修正 ${t.summary.midnight_fixed_count}</p></div>`).join('');
  }
}
function createMapTiles(owner,provider,labels=false){
    
    const LocalTiles=L.GridLayer.extend({createTile(coords,done){
      const tile=document.createElement(labels?'div':'img');tile.setAttribute('role','presentation');
      if(!labels)tile.alt='';
      owner.tileQueue.push({tile,coords,done,provider:provider(),epoch:owner.tileEpoch});setTimeout(()=>pumpTiles(owner),0);return tile;
    }});
    return new LocalTiles({pane:'tilePane',maxZoom:19,maxNativeZoom:labels?14:19,minZoom:1,tileSize:256,keepBuffer:0,updateWhenIdle:true,
      attribution:'© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors'});
}
function pumpTiles(owner) {
    while(owner.tileWorkers<3&&owner.tileQueue.length){
      const item=owner.tileQueue.shift();
      if(item.epoch!==owner.tileEpoch||!owner.visible()||!item.tile.isConnected)continue;
      owner.tileWorkers++;
      owner.api.rpc('map_tile',{z:item.coords.z,x:item.coords.x,y:item.coords.y,provider:item.provider}).then(data=>{
        if(item.epoch!==owner.tileEpoch||!item.tile.isConnected)return;
        if(item.provider==='labels'){item.tile.anchors=data.labels||[];item.done(null,item.tile);owner.labels.schedule();}
        else if(data.url){item.tile.onload=()=>item.done(null,item.tile);item.tile.onerror=()=>item.done(new Error('底图图像加载失败'),item.tile);item.tile.src=data.url;}
        else item.done(null,item.tile);
        if(data.error){owner.tileFailed=true;owner.notice((item.provider==='labels'?'地名标注：':'')+data.error+'；可关闭后重新开启在线底图重试');}
        else if(!owner.tileFailed)owner.notice('');
      }).catch(error=>{if(item.epoch===owner.tileEpoch){owner.tileFailed=true;owner.notice(error.message);item.done(error,item.tile);}})
        .finally(()=>{owner.tileWorkers--;pumpTiles(owner);});
    }
  }
