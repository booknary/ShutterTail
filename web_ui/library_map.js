"use strict";
// The index returns bounded pages and aggregate cells; full records are fetched on selection.
class LibraryMap {
  constructor(atlas){
    this.atlas=atlas;this.result=null;this.offset=0;this.focus=null;this.ticket=0;this.revision=-1;
    const draw=atlas.draw.bind(atlas),markers=atlas.drawMarkers.bind(atlas),strip=atlas.drawFilmstrip.bind(atlas),select=atlas.select.bind(atlas),filtered=atlas.filtered.bind(atlas),initialize=atlas.initialize.bind(atlas);
    atlas.draw=(fit=false)=>this.enabled?this.schedule(fit,true):draw(fit);
    atlas.drawMarkers=()=>this.enabled?this.renderMarkers():markers();
    atlas.drawFilmstrip=()=>this.enabled?this.renderStrip():strip();
    atlas.filtered=()=>this.enabled?(this.result?.groups||[]):filtered();
    atlas.select=id=>this.enabled?this.select(id):select(id);
    atlas.initialize=()=>{
      const exists=!!atlas.map;initialize();if(exists)return;
      atlas.map.on('moveend',()=>{if(this.enabled&&!this.fitting)this.schedule(false,true);});
      atlas.map.on('dragstart zoomstart',()=>{if(!this.fitting)this.focus=null;});
      atlas.map.on('click',()=>{if(this.enabled){this.focus=null;this.schedule(false,true);}});
    };
    const pager=document.createElement('div');pager.id='libraryPager';pager.className='library-pager';pager.hidden=true;
    pager.innerHTML='<button class="text-button" data-library-page="-1">上一页</button><span></span><button class="text-button" data-library-page="1">下一页</button>';
    $('mapFilmstrip').after(pager);
    pager.addEventListener('click',e=>{const button=e.target.closest('[data-library-page]');if(button&&this.result){this.offset+=Number(button.dataset.libraryPage)*this.result.limit;this.schedule(false);}});
  }
  get enabled(){return $('mapLibraryScope').value==='all';}
  options(){return {query:$('mapSearch').value,category:$('mapCategory').value,date:$('mapDate').value,include_ai:$('mapSearchAi').checked,...organizationFilters()};}
  update(next,force){
    const a=this.atlas,changed=a.state?.folder!=='all-libraries';
    if(changed){a.current=null;a.detailSignature='';a.selection.clear();a.markers?.clearLayers();a.markerIndex=null;this.result=null;this.focus=null;}
    a.state={...next,folder:'all-libraries',groups:changed?[]:a.state.groups,map_tracks:[],tracks:[]};
    if(force||changed||this.revision!==next.revision){this.revision=next.revision;this.schedule(force||changed,true);}
    a.drawTracks();
  }
  schedule(fit=false,reset=false){
    clearTimeout(this.timer);if(!this.enabled||!this.atlas.visible())return;
    if(reset)this.offset=0;
    if(this.clusterRadius!==$('mapClusterRadius').value){this.focus=null;this.clusterRadius=$('mapClusterRadius').value;}
    if(fit){this.focus=null;this.atlas.current=null;this.atlas.drawDetail();}
    const ticket=++this.ticket;
    this.timer=setTimeout(()=>this.load(fit,ticket).catch(e=>{if(ticket===this.ticket)showToast(e.message);}),180);
  }
  async load(fit,ticket){
    const a=this.atlas,b=a.map.getBounds();
    $('mapListCaption').textContent='正在读取照片索引…';
    const options={...this.options(),limit:80,offset:this.offset,map:true,missing:a.missing,mapped_only:true,zoom:a.map.getZoom(),cluster_radius:Number($('mapClusterRadius').value)};
    if(!fit)options.bounds=[b.getSouth(),b.getWest(),b.getNorth(),b.getEast()];
    if(this.focus)options.focus=this.focus;
    const result=await rpc('library_query',options);
    if(ticket!==this.ticket||!this.enabled||!a.visible())return;
    if(fit&&result.bounds){
      this.fitting=true;
      const [s,w,n,e]=result.bounds;a.map.fitBounds([[s,w],[n,e]],{padding:[50,50],maxZoom:17,animate:false});
      this.fitting=false;this.schedule(false,true);return;
    }
    this.result=result;this.offset=result.offset;
    const current=a.state.groups.find(g=>g.id===a.current);
    a.state.groups=result.groups.slice();
    if(current&&!a.state.groups.some(g=>g.id===current.id))a.state.groups.push(current);
    a.species=result.species;
    if(!$('mapDate').value){$('mapDate').innerHTML='<option value="">全部日期</option>'+result.dates.map(d=>`<option value="${esc(d)}">${d==='unknown'?'拍摄日期未记录':esc(d)}</option>`).join('');$('mapDate').dataset.signature='indexed';}
    const source=options.folder?'相册限定 '+basename(options.folder):'全部照片库';
    $('mapSummary').textContent=`${source} · ${result.total} 组照片 · ${result.located} 组有位置`;
    if(result.cluster_limited)$('mapSummary').textContent+=' · 当前视野点位密集，放大可进一步展开';
    $('mapMissing').textContent=`未上图 · ${result.missing}`;$('mapMissing').classList.toggle('active',a.missing);
    $('mapSearchHint').hidden=true;$('mapClearSearch').hidden=!$('mapSearch').value;
    a.updateFilterLabel();this.renderMarkers();this.renderStrip();a.drawDetail();
  }
  async openCell(cell,large,active=()=>true){
    this.focus=cell.bounds;this.offset=0;
    const ticket=++this.ticket;clearTimeout(this.timer);await this.load(false,ticket);
    if(ticket!==this.ticket||!this.enabled||!active())return;
    await this.select(cell.id);
    if(large&&active())await this.atlas.openPhoto(cell.id);
  }
  renderMarkers(){
    const a=this.atlas;if(!this.result||!a.markers||!a.visible())return;
    a.markers.clearLayers();a.markerIndex=null;
    for(const cell of this.result.markers){
      const chosen=a.current===cell.id;
      const marker=L.marker(a.wrapped(cell.gps),{icon:L.divIcon({className:'map-thumb-icon',iconSize:[58,66],iconAnchor:[29,66],
        html:`<div class="map-marker category-${esc(cell.category)} ${chosen?'chosen':''}"><img data-map-thumb="${cell.id}" alt="">${cell.count>1?`<b>${cell.count}</b>`:''}</div>`})}).addTo(a.markers);
      const open=large=>this.openCell(cell,large);
      marker.on('click',guarded(e=>open(!!e.originalEvent?.target?.closest('b'))));
      marker.on('dblclick',guarded(e=>{L.DomEvent.stop(e.originalEvent);return open(true);}));
      marker.bindTooltip(`<strong>此区域 · ${cell.count} 组</strong><dl><dt>单击</dt><dd>查看详情与照片列表</dd><dt>点数字或长按</dt><dd>浏览本页大图</dd></dl>`,{className:'map-cluster-hint',direction:'auto',offset:[38,0]});
      marker.getElement().addEventListener('pointerdown',e=>a.holdCluster(e,marker,()=>open(true).catch(err=>showToast(err.message))));
      a.fillImage(marker.getElement().querySelector('img'),cell.id);
    }
  }
  renderStrip(){
    if(!this.result)return;
    const a=this.atlas,r=this.result,list=r.groups;a.listed=list;
    a.updatePager($('mapDetail'),list.map(g=>g.id),a.current);
    $('mapListCaption').textContent=`${a.missing?'未上图':this.focus?'此区域':'地图范围内'} ${r.page_total} 组 · 本页 ${list.length} 组`;
    const signature=list.map(g=>g.id).join('|');
    if($('mapFilmstrip').dataset.signature!==signature){
      a.observer.disconnect();$('mapFilmstrip').dataset.signature=signature;
      $('mapFilmstrip').innerHTML=list.map(g=>`<div class="map-film-item"><button data-map-photo="${esc(g.id)}" title="${esc(g.name)}${g.offline?' · 离线':''}"><img data-map-thumb="${esc(g.id)}" alt=""><span>${esc(basename(g.name))}</span></button></div>`).join('')||'<p class="map-search-empty">此范围没有符合条件的照片</p>';
      $('mapFilmstrip').querySelectorAll('img').forEach(img=>a.observer.observe(img));
    }
    $('mapFilmstrip').querySelectorAll('[data-map-photo]').forEach(b=>b.parentElement.classList.toggle('active',b.dataset.mapPhoto===a.current));
    $('libraryPager').hidden=false;$('libraryPager').querySelector('span').textContent=`${r.page_total?Math.floor(r.offset/r.limit)+1:0} / ${Math.ceil(r.page_total/r.limit)} 页`;
    $('libraryPager').querySelector('[data-library-page="-1"]').disabled=r.offset===0;
    $('libraryPager').querySelector('[data-library-page="1"]').disabled=r.offset+r.limit>=r.page_total;
  }
  async select(id){
    const a=this.atlas,scope=a.state.folder;
    let group=a.state.groups.find(g=>g.id===id);
    if(!group)group=await rpc('photo_detail',{id});
    if(!this.enabled||scope!==a.state.folder)return;
    a.current=id;a.state.groups=this.result.groups.slice();
    if(!a.state.groups.some(g=>g.id===id))a.state.groups.push(group);
    this.renderStrip();a.drawDetail();
  }
}
const libraryMap=new LibraryMap(atlas);
