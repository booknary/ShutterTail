"use strict";
class PhotoAtlas {
  constructor(api) {
    this.api=api;this.map=null;this.state=null;this.current=null;this.selection=new Set();
    this.focusIds=null;this.missing=false;this.hiddenTracks=new Set();this.signature='';this.detailSignature='';
    this.tileQueue=[];this.tileWorkers=0;this.tileEpoch=0;this.active=false;
    this.species=[];this.album=[];
    this.editor=new MapCropEditor(this);
    const navigation=document.createElement('button');
    navigation.className='nav-item';navigation.dataset.page='map';navigation.title='照片地图';navigation.setAttribute('aria-label','照片地图');
    navigation.innerHTML=`<span>${icon('route')}</span><span>照片地图</span>`;
    document.querySelector('.sidebar nav').append(navigation);
    ['mapCategory','mapDate'].forEach(id=>$(id).addEventListener('change',()=>{this.selection.clear();this.focusIds=null;this.draw(true);}));
    $('mapSearch').addEventListener('input',()=>{this.selection.clear();this.focusIds=null;this.missing=false;this.draw(true);});
    $('mapClearSearch').onclick=()=>{$('mapSearch').value='';$('mapSearch').dispatchEvent(new Event('input'));$('mapSearch').focus();};
    $('mapSearchAi').onchange=()=>{this.updateSpecies();$('mapSearch').dispatchEvent(new Event('input'));};
    $('mapClusterRadius').onchange=()=>{this.focusIds=null;this.draw();};
    $('mapFit').onclick=()=>{this.focusIds=null;this.missing=false;this.draw(true);};
    $('mapExpand').onclick=()=>this.expand(!document.body.classList.contains('map-expanded'));
    $('mapTerrain').onclick=guarded(()=>openTerrainView(this));
    $('mapCapture').onclick=guarded(()=>openMapCapture(this,this.shownRoutes||[]));
    document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!document.querySelector('dialog[open]')){const menu=document.querySelector('.map-options[open]');if(menu){menu.open=false;menu.querySelector('summary').focus();e.preventDefault();}else if(document.body.classList.contains('map-expanded')){this.expand(false);e.preventDefault();}}});
    document.addEventListener('click',e=>{for(const menu of document.querySelectorAll('.map-options[open]'))if(!menu.contains(e.target))menu.open=false;});
    $('mapMissing').onclick=()=>{this.missing=!this.missing;this.focusIds=null;this.draw();};
    $('mapOnline').onchange=()=>this.toggleTiles();
    $('mapBasemap').onchange=()=>this.toggleTiles();
    const saveTracks=()=>api.command('track_view',{folder:this.state.folder,show:$('mapShowTracks').checked,hidden:[...this.hiddenTracks]});
    $('mapShowTracks').onchange=guarded(saveTracks);
    $('mapAddTracks').onclick=guarded(()=>api.command('choose',{kind:'gpx'}));
    $('mapTrackChoices').addEventListener('change',guarded(async e=>{
      if(e.target.dataset.track){e.target.checked?this.hiddenTracks.delete(e.target.dataset.track):this.hiddenTracks.add(e.target.dataset.track);await saveTracks();}
    }));
    $('mapSelectVisible').onclick=()=>{this.listed.forEach(g=>this.selection.add(g.id));this.drawFilmstrip();};
    $('mapClearSelection').onclick=()=>{this.selection.clear();this.drawFilmstrip();};
    $('mapBatchPresence').onchange=guarded(async()=>{
      const choice=$('mapBatchPresence'),value=choice.value,label=choice.selectedOptions[0]?.text;
      choice.value='';
      if(value)await this.classifySelection(value,label);
    });
    $('mapFilmstrip').addEventListener('click',guarded(async e=>{
      const checkbox=e.target.closest('[data-map-check]');
      if(checkbox){checkbox.checked?this.selection.add(checkbox.dataset.mapCheck):this.selection.delete(checkbox.dataset.mapCheck);this.drawFilmstrip();return;}
      const button=e.target.closest('[data-map-photo]');
      if(button)await this.select(button.dataset.mapPhoto);
    }));
    $('mapFilmstrip').addEventListener('dblclick',guarded(e=>{
      const button=e.target.closest('[data-map-photo]');
      if(button)return this.openPhoto(button.dataset.mapPhoto);
    }));
    $('mapDetail').addEventListener('click',guarded(async e=>{
      const action=e.target.closest('[data-map-action]')?.dataset.mapAction;
      if(action==='close'){this.current=null;this.drawDetail();this.drawMarkers();return;}
      if(action==='birds')await api.birds(this.current);
      if(action==='gps')await api.gps();
      if(action==='copy'){
        const g=this.state.groups.find(g=>g.id===this.current);if(!g)return;
        await api.rpc('clipboard',{text:MapUtils.detailText(g)});
        api.notify('照片详情已复制');
      }
      if(action==='large')await this.openPhoto(this.current);
      const step=e.target.closest('[data-map-step]');
      if(step)await this.stepPhoto(Number(step.dataset.mapStep));
    }));
    $('mapDetail').addEventListener('dblclick',guarded(e=>{
      if(e.target.closest('.map-detail-photo'))return this.openPhoto(this.current);
    }));
    $('mapDetail').addEventListener('change',guarded(async e=>{
      if(e.target.id==='mapPresence'){const value=e.target.value;if(value)await api.command('presence',{ids:[this.current],value});}
    }));
    const observeStrip=root=>new IntersectionObserver((entries,observer)=>entries.forEach(entry=>{
      if(entry.isIntersecting){observer.unobserve(entry.target);this.fillImage(entry.target);}
    }),{root,rootMargin:'50px'});
    this.observer=observeStrip($('mapFilmstrip'));
    this.groupObserver=observeStrip($('mapGroupStrip'));
    $('mapLightboxPager').innerHTML=this.pager();
    $('mapLightbox').addEventListener('click',guarded(e=>{
      const step=e.target.closest('[data-map-step]'),thumb=e.target.closest('[data-group-photo]');
      if(step)return this.stepPhoto(Number(step.dataset.mapStep));
      if(thumb)return this.openPhoto(thumb.dataset.groupPhoto);
    }));
    $('mapLightbox').addEventListener('keydown',e=>{
      if(e.target.matches('input,select,textarea'))return;
      if(!['ArrowLeft','ArrowRight'].includes(e.key)||this.album.length<2)return;
      e.preventDefault();this.stepPhoto(e.key==='ArrowLeft'?-1:1).catch(error=>this.api.notify(error.message));
    });
    $('mapGroupStrip').addEventListener('wheel',e=>{
      if(e.ctrlKey||e.deltaX||!e.deltaY)return;
      const strip=e.currentTarget;
      if(strip.scrollWidth>strip.clientWidth){e.preventDefault();strip.scrollLeft+=e.deltaY;}
    },{passive:false});
    $('mapLightbox').addEventListener('close',()=>{
      if($('mapLightbox').open)return;
      this.editor.reset();
      this.lightboxId=null;this.album=[];this.imageTicket=null;this.largeViewer?.clear();
      this.groupObserver.disconnect();$('mapGroupStrip').replaceChildren();
    });
    $('mapImageFit').onclick=()=>this.largeViewer?.fit();
    $('mapImageActual').onclick=()=>{if(this.largeViewer?.image)this.largeViewer.zoomTo(1/(window.devicePixelRatio||1));};
  }
  pager(openGroup=false) {
    return `<div class="map-pager" data-photo-pager hidden><button class="icon-button prev" data-map-step="-1" title="上一张" aria-label="上一张">${icon('chevron')}</button>
      <span data-page-count aria-live="polite"></span><button class="icon-button" data-map-step="1" title="下一张" aria-label="下一张">${icon('chevron')}</button>
      ${openGroup?'<button class="text-button" data-map-action="large">浏览照片组</button>':''}</div>`;
  }
  updatePager(root,ids,id){
    const pager=root.querySelector('[data-photo-pager]');
    if(!pager)return;
    const index=ids.indexOf(id);
    pager.hidden=ids.length<2||index<0;
    if(pager.hidden)return;
    pager.querySelector('[data-page-count]').textContent=`${index+1} / ${ids.length}`;
    pager.querySelector('[data-map-step="-1"]').disabled=index===0;
    pager.querySelector('[data-map-step="1"]').disabled=index===ids.length-1;
  }
  async stepPhoto(delta){
    const large=$('mapLightbox').open;
    const ids=large?this.album:this.listed.map(g=>g.id);
    const index=ids.indexOf(large?this.lightboxId:this.current);
    if(index<0||!ids[index+delta])return;
    const changed=large?this.openPhoto(ids[index+delta]):this.select(ids[index+delta]);
    const count=$(large?'mapLightboxPager':'mapDetail').querySelector('[data-page-count]');
    if(count&&!document.hidden&&window.matchMedia('(prefers-reduced-motion: no-preference)').matches){
      for(const animation of count.getAnimations())animation.cancel();
      count.animate([{transform:`translateX(${Math.sign(delta)*4}px)`,opacity:.65},
                     {transform:'translateX(0)',opacity:1}],{duration:130,easing:'ease-out'});
    }
    await changed;
  }
  async openPhoto(id) {
    const group=this.state.groups.find(g=>g.id===id),dialog=$('mapLightbox');
    if(!group||dialog.open&&this.lightboxId===id)return;
    const strip=$('mapGroupStrip');
    if(!dialog.open){
      const list=this.listed?.some(g=>g.id===id)?this.listed:[group];
      this.album=list.map(g=>g.id);strip.hidden=list.length<2;
      if(!strip.hidden){
        strip.innerHTML=list.map(g=>`<button data-group-photo="${esc(g.id)}" aria-label="${esc(g.name)}" title="${esc(g.name)}"><img data-map-thumb="${esc(g.id)}" alt=""></button>`).join('');
        strip.querySelectorAll('img').forEach(img=>this.groupObserver.observe(img));
      }
      dialog.showModal();
    }
    this.lightboxId=id;
    const ticket={};this.imageTicket=ticket;
    this.select(id);
    this.updatePager(dialog,this.album,id);
    for(const b of strip.children){
      const active=b.dataset.groupPhoto===id;
      b.setAttribute('aria-current',String(active));
      if(active)b.scrollIntoView({block:'nearest',inline:'nearest'});
    }
    $('mapLightboxTitle').textContent=group.name;
    this.editor.reset();
    $('mapZoomLabel').textContent='正在读取原图…';
    if(!this.largeViewer){
      this.largeViewer=new PhotoViewer($('mapLargeCanvas'),{zoomLabel:'mapZoomLabel',snapActual:true,crop:box=>this.editor.setBox(box)});
      this.largeViewer.editable=false;this.largeViewer.setMode('pan');
    }
    this.largeViewer.clear();
    const folder=this.state.folder,active=()=>dialog.open&&this.imageTicket===ticket&&this.state.folder===folder;
    this.largeViewer.resize();
    try {
      const data=await this.api.image(id,'full',active);
      if(data&&active()){
        await this.largeViewer.setImage(data,id);
        if(active())$('mapEditToggle').disabled=false;
      }
    }catch(error){if(active()){$('mapZoomLabel').textContent='原图读取失败';throw error;}}
  }
  visible() { return this.active && !$('mapPage').hidden; }
  expand(active) {
    document.body.classList.toggle('map-expanded',active);
    $('mapExpand').setAttribute('aria-pressed',String(active));
    const label=active?'退出地图展开':'展开地图';
    $('mapExpand').setAttribute('aria-label',label);$('mapExpand').title=label;
    $('mapExpand').innerHTML=icon(active?'collapse':'expand')+`<span>${label}</span>`;
    requestAnimationFrame(()=>{if(this.visible())this.map.invalidateSize({pan:false});});
  }
  initialize() {
    if(this.map)return;
    this.map=L.map('photoMap',{zoomControl:false,minZoom:1,maxZoom:19,worldCopyJump:true,attributionControl:true});
    prepareRouteMap(this.map);
    this.map.attributionControl.setPrefix(false);
    this.markers=L.layerGroup().addTo(this.map);this.routes=L.layerGroup().addTo(this.map);
    this.map.setView([30,105],4);
    this.map.on('moveend',()=>{if(this.visible())this.drawMarkers();});
    this.map.on('click',()=>{this.focusIds=null;this.drawFilmstrip();});
    new ResizeObserver(()=>{if(this.visible())this.map.invalidateSize({pan:false});}).observe($('photoMap'));
    this.tiles=createMapTiles(this,()=>$('mapBasemap').value);
    this.labels=new SatelliteLabels(this);
  }
  async show(state) {
    if(!this.state)this.state={folder:null,groups:[],map_tracks:[],config:state.config};
    this.active=true;this.initialize();this.map.invalidateSize({pan:false});this.update(state,true);this.toggleTiles();
  }
  hide() {
    this.cancelHold?.();
    this.expand(false);
    this.active=false;this.tileEpoch++;this.tileQueue=[];
    if(this.map&&this.tiles)this.map.removeLayer(this.tiles);
    this.labels?.hide();
    this.observer.disconnect();
    this.markers?.clearLayers();
    this.releaseDetailViewer();
    $('mapFilmstrip').replaceChildren();delete $('mapFilmstrip').dataset.signature;
    $('mapDetail').replaceChildren();this.detailSignature='';
  }
  toggleTiles() {
    this.tileEpoch++;this.tileQueue=[];this.tileFailed=false;
    $('mapPage').dataset.basemap=$('mapOnline').checked?$('mapBasemap').value:'offline';
    if(this.map.hasLayer(this.tiles))this.map.removeLayer(this.tiles);
    this.labels.hide();$('mapTerrain').hidden=$('mapBasemap').value!=='satellite';
    this.tiles.options.attribution=$('mapBasemap').value==='satellite'?'Tiles © <a href="https://www.arcgis.com/home/item.html?id=10df2279f9684e4a9f6a7f08febac2a9" target="_blank" rel="noopener noreferrer">Esri</a> — Esri, Vantor, Earthstar Geographics, and the GIS User Community':'© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors';
    if($('mapOnline').checked&&this.visible()){
      this.notice('底图按需联网加载；照片与拍摄信息保留在本地');this.tiles.addTo(this.map);
      if($('mapBasemap').value==='satellite')this.labels.show();
    } else this.notice('未启用在线底图');
  }
  notice(message) { $('mapNotice').textContent=message;$('mapNotice').hidden=!message; }
  update(state,force=false) {
    const changedFolder=this.state?.folder!==state.folder;this.state=state;
    if(!this.map||!this.visible())return;
    if(changedFolder){this.current=null;this.selection.clear();this.focusIds=null;this.missing=false;this.hiddenTracks.clear();$('mapCategory').value='all';$('mapDate').value='';$('mapSearch').value='';$('mapSearchAi').checked=false;}
    if(this.current&&!state.groups.some(g=>g.id===this.current))this.current=null;
    const dates=[...new Set(state.groups.map(g=>g.map_info?.date).filter(Boolean))].sort();
    const dateKey=dates.join('|')+'|'+state.groups.some(g=>!g.map_info?.date);
    if($('mapDate').dataset.signature!==dateKey){
      const value=$('mapDate').value;$('mapDate').dataset.signature=dateKey;
      $('mapDate').innerHTML='<option value="">全部日期</option>'+dates.map(d=>`<option>${esc(d)}</option>`).join('')+
        (state.groups.some(g=>!g.map_info?.date)?'<option value="unknown">拍摄日期未记录</option>':'');
      $('mapDate').value=[...$('mapDate').options].some(o=>o.value===value)?value:'';
    }
    ['mapAddTracks','mapBatchPresence'].forEach(id=>$(id).disabled=state.job.busy);
    const signature=JSON.stringify([state.groups.map(g=>[g.id,g.map_info,g.map_category,g.versions,g.preferred_version,g.bird_presence,g.gps_provenance,g.rating,g.favorite,g.review_flags,MapUtils.names(g),MapUtils.searchNames(g)]),state.map_tracks,state.config.timezone]);
    const view=state.track_view||{show:true,hidden:[]};
    const viewKey=JSON.stringify(view),viewChanged=this.viewKey!==viewKey;this.viewKey=viewKey;
    $('mapShowTracks').checked=view.show;this.hiddenTracks=new Set(view.hidden);
    if(force||changedFolder||signature!==this.signature){this.signature=signature;this.filterCache=null;this.updateSpecies();this.draw(changedFolder||force);this.drawDetail();}
    else if(viewChanged)this.drawTracks();
    const presence=$('mapPresence');if(presence)presence.disabled=state.job.busy;
  }
  updateSpecies() {
    this.species=MapUtils.speciesOptions(this.state.groups,$('mapSearchAi').checked);
  }
  filtered() {
    const options=[$('mapCategory').value,$('mapDate').value,$('mapSearch').value,$('mapSearchAi').checked],key=JSON.stringify(options);
    if(this.filterCache?.key!==key)this.filterCache={key,groups:MapUtils.filtered(this.state.groups,...options)};
    return this.filterCache.groups;
  }
  wrapped(gps) {
    let lng=gps[1];const center=this.map.getCenter().lng;
    lng+=360*Math.round((center-lng)/360);return [gps[0],lng];
  }
  updateFilterLabel(){
    const labels=[];
    for(const id of ['mapCategory','mapDate','filterRating','filterReview','smartAlbum']){
      const select=$(id);
      if(select.selectedIndex>0)labels.push(select.selectedOptions[0].text);
    }
    if($('filterFavorite').checked)labels.push('只看收藏');
    if($('mapSearchAi').checked)labels.push('包含 AI 候选');
    $('mapFilterLabel').textContent=labels.length?'筛选 · '+labels.length:'筛选';
    $('mapFilters').querySelector('summary').title=labels.join(' · ')||'筛选照片与选择智能相册';
    $('mapFilters').classList.toggle('filtered',!!labels.length);
  }
  draw(fit=false) {
    if(!this.visible()||!this.map)return;
    this.updateFilterLabel();
    const groups=this.filtered(),located=groups.filter(g=>g.map_info?.mappable),missing=groups.length-located.length;
    if(this.current&&!groups.some(g=>g.id===this.current)){this.current=null;this.drawDetail();}
    $('mapSummary').textContent=`${groups.length} 组照片 · ${located.length} 组有位置 · ${missing} 组未上图`;
    const query=$('mapSearch').value.trim(),exact=this.species.some(item=>item.name.toLowerCase()===query.toLowerCase());
    $('mapClearSearch').hidden=!query;
    $('mapSearchHint').hidden=!query;
    $('mapSearchHint').textContent=query?`${exact?'鸟名':'搜索'}“${query}” · ${groups.length} 组，${located.length} 组可上图${missing?'；无 GPS 的结果见“未上图”':''}${$('mapSearchAi').checked?' · 含 AI 候选':''}`:'';
    $('mapMissing').textContent=`未上图 · ${missing}`;$('mapMissing').classList.toggle('active',this.missing);
    if(fit&&located.length){const bounds=MapUtils.bounds(located);this.map.fitBounds(bounds,{padding:[50,50],maxZoom:17,animate:false});}
    this.drawMarkers();this.drawTracks();
  }
  drawMarkers() {
    if(!this.map||!this.visible())return;
    const bounds=this.map.getBounds().pad(.08),located=this.filtered().filter(g=>g.map_info?.mappable && bounds.contains(this.wrapped(g.map_info.gps)));
    const previous=this.markerIndex||new Map(),next=new Map();
    const clusters=MapUtils.clusters(located,gps=>this.map.latLngToContainerPoint(this.wrapped(gps)),Number($('mapClusterRadius').value));
    for(const cluster of clusters){
      const groups=cluster.groups,g=groups.find(g=>g.id===this.current)||groups[0];
      const key=JSON.stringify(groups.map(item=>item.id));
      let marker=previous.get(key);
      if(marker&&this.markers.hasLayer(marker)&&marker.photoId===g.id){
        const el=marker.getElement().querySelector('.map-marker');
        el.className='map-marker category-'+g.map_category+(g.id===this.current?' chosen':'');
        marker.setLatLng(this.wrapped(groups[0].map_info.gps));next.set(key,marker);continue;
      }
      if(marker)this.markers.removeLayer(marker);
      const hint=groups.length>1?`此处有 ${groups.length} 组照片 · 单击看详情，点数字或长按展开照片组，双击看大图`:g.name;
      marker=L.marker(this.wrapped(groups[0].map_info.gps),{icon:L.divIcon({className:'map-thumb-icon',iconSize:[58,66],iconAnchor:[29,66],tooltipAnchor:[0,-35],
        html:`<div class="map-marker category-${esc(g.map_category)} ${g.id===this.current?'chosen':''}"><img data-map-thumb="${g.id}" alt="${esc(g.name)}">${groups.length>1?`<b>${groups.length}</b>`:''}</div>`}),
        title:groups.length>1?'':g.name,alt:hint,keyboard:true}).addTo(this.markers);
      const focusCluster=()=>{
        this.missing=false;this.focusIds=new Set(groups.map(item=>item.id));
        this.select(g.id);
      };
      marker.on('click',e=>{
        if($('mapLightbox').open)return;
        focusCluster();
        if(e.originalEvent?.target?.closest('.map-marker b'))this.openPhoto(g.id).catch(error=>this.api.notify(error.message));
      });
      if(groups.length>1){
        marker.getElement().setAttribute('aria-label',hint);
        marker.bindTooltip(`<strong>此处 · ${groups.length} 组照片</strong><dl><dt>单击</dt><dd>查看详情</dd><dt>点数字或长按</dt><dd>展开照片组</dd><dt>双击</dt><dd>查看大图</dd></dl>`,
          {direction:'auto',offset:[38,0],opacity:1,className:'map-cluster-hint'});
        marker.getElement().addEventListener('pointerdown',e=>this.holdCluster(e,marker,()=>{
          marker.closeTooltip();focusCluster();this.openPhoto(g.id).catch(error=>this.api.notify(error.message));
        }));
      }
      marker.on('dblclick',e=>{L.DomEvent.stop(e.originalEvent);this.openPhoto(g.id).catch(error=>this.api.notify(error.message));});
      marker.photoId=g.id;next.set(key,marker);
      const img=marker.getElement()?.querySelector('img');if(img)this.fillImage(img,g.id);
    }
    for(const [key,marker] of previous)if(!next.has(key))this.markers.removeLayer(marker);
    this.markerIndex=next;
    this.drawFilmstrip();
  }
  holdCluster(e,marker,open){
    this.cancelHold?.();
    if(e.button!==0||!e.isPrimary)return;
    const events=new AbortController(),options={signal:events.signal,capture:true};
    const cancel=()=>{clearTimeout(timer);events.abort();this.cancelHold=null;};
    const timer=setTimeout(()=>{
      cancel();
      if(this.visible()&&this.markers.hasLayer(marker)&&!document.querySelector('dialog[open]'))open();
    },500);
    this.cancelHold=cancel;
    window.addEventListener('pointermove',move=>{
      if(move.pointerId===e.pointerId&&Math.hypot(move.clientX-e.clientX,move.clientY-e.clientY)>6)cancel();
    },options);
    for(const type of ['pointerup','pointercancel'])window.addEventListener(type,cancel,options);
    window.addEventListener('blur',cancel,{signal:events.signal});
  }
  reconcileSelection(groups) {
    if(!this.selection.size)return;
    // A changed filter drops excluded groups. Panning only changes the filmstrip.
    const allowed=new Set(groups.map(g=>g.id)),before=this.selection.size;
    for(const id of this.selection)if(!allowed.has(id))this.selection.delete(id);
    if(before!==this.selection.size)this.api.notify(`已移除 ${before-this.selection.size} 组不符合筛选的选择，仍选中 ${this.selection.size} 组`);
  }
  outsideStrip() {
    return this.selection.size-(this.listed||[]).filter(g=>this.selection.has(g.id)).length;
  }
  async classifySelection(value,label) {
    this.reconcileSelection(this.filtered());
    const ids=[...this.selection],folder=this.state.folder;
    if(!ids.length)throw new Error('请先选择胶片条中的照片。这里的选择不会用于上传识别。');
    const save=async()=>{
      this.reconcileSelection(this.filtered());
      if(folder!==this.state.folder||ids.length!==this.selection.size||!ids.every(id=>this.selection.has(id)))
        throw new Error('所选照片已变化，请重新核对');
      await this.api.command('presence',{ids,value});
      if(folder===this.state.folder){
        for(const id of ids)this.selection.delete(id);
        this.draw();
      }
      this.api.notify(`已保存 ${ids.length} 组照片的分类`);
    };
    const outside=this.outsideStrip();
    if(outside)return askReview(`${label} · ${ids.length} 组照片`,`其中 ${outside} 组不在当前胶片条。继续将修改全部 ${ids.length} 组。只想处理本栏时，请取消并清空选择后重新勾选。`,save);
    await save();
  }
  drawFilmstrip() {
    const groups=this.filtered();
    this.reconcileSelection(groups);
    let list=this.missing?groups.filter(g=>!g.map_info?.mappable):groups.filter(g=>g.map_info?.mappable && this.map.getBounds().contains(this.wrapped(g.map_info.gps)));
    if(!this.missing&&this.focusIds)list=groups.filter(g=>this.focusIds.has(g.id));
    this.listed=list;
    this.updatePager($('mapDetail'),list.map(g=>g.id),this.current);
    const outside=this.outsideStrip();
    $('mapListCaption').textContent=`${this.missing?'未上图':this.focusIds?'此处照片':'地图内照片'} ${list.length} 组 · 已选 ${this.selection.size}`+(outside?`（栏外 ${outside}）`:'');
    const signature=list.map(g=>g.id+':'+this.selection.has(g.id)).join('|');
    if($('mapFilmstrip').dataset.signature===signature){
      $('mapFilmstrip').querySelectorAll('[data-map-photo]').forEach(b=>b.parentElement.classList.toggle('active',b.dataset.mapPhoto===this.current));
      return;
    }
    $('mapFilmstrip').dataset.signature=signature;this.observer.disconnect();
    $('mapFilmstrip').innerHTML=list.map(g=>`<div class="map-film-item ${g.id===this.current?'active':''} ${this.selection.has(g.id)?'selected':''}"><input type="checkbox" data-map-check="${g.id}" aria-label="选择 ${esc(g.name)} 用于手动分类" ${this.selection.has(g.id)?'checked':''}><button data-map-photo="${g.id}" title="${esc(g.name)} · ${esc(MapUtils.label(g))}"><img data-map-thumb="${g.id}" alt=""><span>${esc(basename(g.name))}</span></button></div>`).join('');
    if(!list.length)$('mapFilmstrip').innerHTML=`<p class="map-search-empty">${groups.length?'当前视野没有照片，可点击“显示全部结果”或查看“未上图”。':'没有符合条件的照片。请检查鸟名、日期和类型筛选；本地鸟框不等于已有鸟名。'}</p>`;
    $('mapFilmstrip').querySelectorAll('img').forEach(img=>this.observer.observe(img));
  }
  async fillImage(img,id=img.dataset.mapThumb,kind='thumb') {
    try{const data=await this.api.image(id,kind,()=>this.visible()&&img.isConnected);if(data&&this.visible()&&img.isConnected)img.src=data.url;}
    catch(error){if(img.isConnected){img.alt='预览不可用';img.title=error.message;}}
  }
  select(id) {
    this.current=id;this.drawMarkers();this.drawDetail();
    $('mapFilmstrip').querySelector('.map-film-item.active')?.scrollIntoView({block:'nearest',inline:'nearest'});
  }
  releaseDetailViewer(){
    if(!this.detailViewer)return;
    this.detailViewer.observer.disconnect();this.detailViewer.clear();this.detailViewer=null;
  }
  async loadDetailPhoto(id){
    const canvas=$('mapDetailCanvas'),hint=$('mapDetailScale');
    let upgrading=false;
    const active=()=>this.visible()&&this.detailViewer===viewer&&this.current===id;
    const load=async(kind,preserve)=>{
      try{
        const data=await this.api.image(id,kind,active);
        if(data&&active())await viewer.setImage(data,id,preserve);
      }catch(error){if(active()){hint.textContent='读取失败';canvas.title=error.message;}}
    };
    const viewer=new PhotoViewer(canvas,{zoomLabel:'mapDetailScale',padding:0,snapActual:true,full:async()=>{
      if(upgrading||!active())return;
      upgrading=true;try{await load('full',true);}finally{upgrading=false;}
    }});
    this.detailViewer=viewer;viewer.editable=false;viewer.setMode('pan');viewer.resize();
    await load('view',false);
  }
  drawDetail() {
    const g=this.state.groups.find(g=>g.id===this.current);
    $('mapDetail').hidden=!g;$('mapWorkspace').classList.toggle('has-detail',!!g);
    if(!g){this.releaseDetailViewer();this.detailSignature='';return;}
    const sig=JSON.stringify([g.id,g.map_info,g.versions,g.preferred_version,g.map_category,g.bird_presence,g.gps_provenance,g.rating,g.favorite,MapUtils.names(g),MapUtils.searchNames(g)]);
    if(sig===this.detailSignature)return;this.detailSignature=sig;
    this.releaseDetailViewer();
    const info=g.map_info||{},match=g.gps_provenance,names=MapUtils.names(g),manual=[...new Set([...g.labels,...g.targets.flatMap(t=>t.manual)])];
    const known=v=>v===null||v===undefined||v===''?'未记录':esc(v);
    $('mapDetail').innerHTML=`<div class="map-detail-header"><div><strong>${esc(basename(g.name))}</strong><small>${esc([...new Set(g.files.map(f=>f.split('.').pop().toUpperCase()))].join(' + '))}</small></div><button class="icon-button" data-map-action="close" aria-label="关闭照片详情">${icon('close')}</button></div>
      <button class="secondary map-copy" data-map-action="copy">复制照片详情</button>
      <div class="map-detail-photo" title="滚轮缩放 · 拖动平移 · 双击看大图"><canvas id="mapDetailCanvas" tabindex="0" aria-label="照片小图，滚轮缩放，拖动平移，双击查看大图"></canvas><span id="mapDetailScale"></span></div>
      ${this.pager(true)}
      <div class="map-classification"><span class="map-category-tag ${esc(g.map_category)}">${esc(MapUtils.label(g))}</span><select id="mapPresence" aria-label="确认当前照片分类"><option value="">人工确认分类…</option><option value="bird">确认有鸟</option><option value="nonbird">确认非鸟类</option><option value="unknown">恢复自动判断</option></select></div>
      <div class="map-exposure"><div><strong>${info.aperture>0?'f/'+info.aperture:'—'}</strong><small>光圈</small></div><div><strong>${info.exposure>0?esc(MapUtils.exposure(info.exposure)):'—'}</strong><small>快门</small></div><div><strong>${info.iso>0?info.iso:'—'}</strong><small>ISO</small></div></div>
      <dl class="map-equipment"><dt>机身</dt><dd>${known(info.camera)}</dd><dt>镜头</dt><dd>${known(info.lens)}</dd><dt>焦距</dt><dd>${info.focal_length>0?info.focal_length+' mm':'未记录'}</dd></dl>
      <dl><dt>拍摄时间</dt><dd>${esc(MapUtils.captureMinute(info.capture))}<small>${info.timezone?' · UTC'+esc(info.timezone):' · 相机时间，未记录时区'}</small></dd><dt>经纬度</dt><dd>${info.gps?`纬度 ${MapUtils.coordinate(info.gps[0])}<br>经度 ${MapUtils.coordinate(info.gps[1])}`:'未记录'}</dd><dt>海拔</dt><dd>${info.altitude===null||info.altitude===undefined?'未记录':info.altitude.toFixed(1)+' m'}</dd><dt>位置来源</dt><dd>${info.gps?(match?'GPX 匹配':'照片 GPS'):'未定位'}</dd></dl>
      ${info.reason?`<p class="map-warning">${esc(info.reason)}</p>`:''}
      ${info.coordinate_conflict?`<p class="map-warning">同组照片坐标不一致，地图使用 ${esc(info.gps_file)} 的坐标。</p>`:''}
      ${match?`<dl><dt>匹配轨迹</dt><dd>${esc(match.track)}</dd>${Number.isFinite(match.stationary_distance_m)?`<dt>停留匹配</dt><dd>两端相距 ${match.stationary_distance_m.toFixed(1)} 米</dd>`:''}<dt>轨迹点时间</dt><dd>${esc(new Date(match.time).toLocaleString('zh-CN',{timeZone:this.state.config.timezone,hour12:false}))}<small> · ${esc(this.state.config.timezone)}</small></dd><dt>时间差</dt><dd>${match.delta.toFixed(3)} 秒${match.midpoint?' · 等距中点':''}</dd></dl>${match.delta>30?'<p class="map-warning">与最近轨迹点相差超过 30 秒；时间差不等于空间误差。</p>':''}`:info.gps?helpButton('该照片已有 GPS，但没有保存在本软件中的匹配过程，无法推断轨迹时间差。','位置来源说明'):''}
      <div><div class="label-heading">鸟种记录</div><div class="map-species">${names.map(n=>`<span>${esc(n)} · ${manual.includes(n)?'人工':'AI 建议'}</span>`).join('')||`<small>${g.targets.length?'本地候选框 '+g.targets.length+' 个，尚无鸟种标注':'尚无鸟种标注'}</small>`}</div></div>
      <details><summary>更多拍摄信息</summary><dl><dt>尺寸</dt><dd>${info.width&&info.height?info.width+' × '+info.height:'未记录'}</dd><dt>坐标系</dt><dd>${info.gps?known(info.datum):'未记录'}</dd><dt>文件</dt><dd>${g.files.map(esc).join('<br>')}</dd></dl></details>
      <div class="map-actions"><button class="secondary" data-map-action="large">查看大图</button><button class="primary" data-map-action="${info.gps?'birds':'gps'}">${info.gps?'前往鸟种标注':'去补充定位'}</button></div>`;
    $('mapPresence').disabled=this.state.job.busy;this.loadDetailPhoto(g.id);
    this.updatePager($('mapDetail'),(this.listed||[]).map(item=>item.id),this.current);
  }
  drawTracks() {
    if(!this.map)return;this.routes.clearLayers();
    const tracks=(this.state.map_tracks||[]).filter(t=>!$('mapDate').value||t.date===$('mapDate').value);
    $('mapTrackControl').hidden=!tracks.length||!$('mapShowTracks').checked;
    $('mapTrackChoices').innerHTML=tracks.map(t=>`<label><input type="checkbox" data-track="${esc(t.id)}" ${this.hiddenTracks.has(t.id)?'':'checked'}><span>${esc(t.date)} · ${esc(t.name)}</span></label>`).join('');
    this.shownRoutes=$('mapShowTracks').checked?tracks.filter(t=>!this.hiddenTracks.has(t.id)):[];
    this.map.motionLegend.innerHTML=motionLegend(this.shownRoutes);
    for(const t of this.shownRoutes)addMapRoute(this.routes,t);
  }
}
