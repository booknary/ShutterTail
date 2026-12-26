"use strict";
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const basename = path => String(path).split(/[\\/]/).pop();
let state=null, page='home', combined=false, current=null, target=null, selected=new Set(), pendingPage=null;
let lastFolder='', lastGroupSignature='', lastDetailSignature='', lastRowsSignature='', lastError='', gpsTab='photos', gpsIndex=null;
let refreshing=false, refreshRequested=false, refreshTimer, notifyTimer, toastTimer, preflightToken=null;
let birdWindow=null,gpsWindow=null;
let preparingRequest=false, fullRequest=null, costToken=null, submittingRequest=false;
function logUiError(message){
  window.pywebview?.api?.call('ui_error',{message:String(message).slice(0,1000)})
    .catch(()=>console.warn('无法连接桌面诊断日志'));
}
window.addEventListener('error',event=>logUiError(`${event.message} · 行 ${event.lineno}`));
window.addEventListener('unhandledrejection',event=>logUiError(event.reason?.message||event.reason));
installHelp();
const namePicker=new NamePicker({
  mapSearch:()=>atlas.species.map(o=>({name:o.name,note:`${o.count} 组照片`})),
  birdSearch:()=>birdNameOptions(state?.groups,state?.history,false),
  speciesInput:()=>birdNameOptions(state?.groups,state?.history)
});
const images=new PhotoImageQueue((id,kind)=>rpc('image',{id,kind}));
window.showToast = message => { (document.activeElement?.closest('dialog')||document.body).append($('toast')); $('toast').textContent=message; $('toast').hidden=false; clearTimeout(toastTimer); toastTimer=setTimeout(()=>$('toast').hidden=true,6500); };
async function rpc(action, payload={}) {
  if (!window.pywebview?.api) throw new Error('桌面服务尚未连接，请稍候');
  const reply=await window.pywebview.api.call(action,payload);
  if(!reply.ok) throw new Error(reply.error);
  return reply.data;
}
async function command(action,payload={}) { const data=await rpc(action,payload); await refresh(); return data; }
function guarded(fn) { return (...args)=>Promise.resolve().then(()=>fn(...args)).catch(e=>showToast(e.message)); }
function fetchImage(id,kind='thumb',needed=()=>true) { return images.request(id,kind,needed); }
const thumbnailObserver=new IntersectionObserver(entries=>entries.forEach(entry=>{
  if(!entry.isIntersecting)return;
  const img=entry.target;thumbnailObserver.unobserve(img);
  fetchImage(img.dataset.photo,'thumb',()=>img.isConnected&&!!img.getClientRects().length)
    .then(data=>{if(data&&img.isConnected){img.classList.remove('preview-failed');img.src=data.url;}})
    .catch(e=>{if(img.isConnected){img.title=img.alt+' · '+e.message;img.alt='预览不可用';img.classList.add('preview-failed');
      img.src='data:image/svg+xml,'+encodeURIComponent(icon('photo',32).replace('<svg ','<svg xmlns="http://www.w3.org/2000/svg" ').replace('currentColor','#748b96'));}});
}),{rootMargin:'150px'});
function fillThumbnails(root) {
  root.querySelectorAll('img[data-photo]:not([src])').forEach(img=>thumbnailObserver.observe(img));
}
function groupById(id) { return state?.groups.find(g=>g.id===id); }
function namesOf(g) { return [...new Set(g.labels.concat(g.targets.flatMap(t=>t.manual)))]; }
function filtered() {
  if(!state)return [];
  const query=$('birdSearch').value.trim().toLowerCase(), filter=$('birdFilter').value;
  return state.groups.filter(g=>(!query || (g.name+' '+namesOf(g).join(' ')).toLowerCase().includes(query)) &&
    (filter==='all' || filter==='checked'&&g.checked || filter==='detected'&&g.targets.length || filter==='unlabeled'&&!namesOf(g).length || filter==='labeled'&&namesOf(g).length));
}
async function go(next, mode=null) {
  if(mode!==null)combined=mode==='combined';
  if(next!=='home'&&!state?.folder){
    if(await command('choose',{kind:'photos'})){pendingPage=next;await refresh();}
    return;
  }
  if(next==='birds'&&!state.birds_ready){
    if(state.job.busy){pendingPage=next;showToast('导入结束后将打开鸟种工作台');return;}
    await command('open_birds');
  }
  if(next==='map'&&state.job.busy){pendingPage=next;showToast('当前任务结束后打开照片地图');return;}
  if(page==='map'&&next!=='map')atlas.hide();
  if(next!=='gps')trackMap.hide();
  if(page==='birds'&&next!=='birds')viewer.clear();
  namePicker.close();
  page=next;
  ['home','gps','birds','map'].forEach(id=>$(id+'Page').hidden=id!==next);
  document.querySelectorAll('.sidebar nav [data-page]').forEach((button,index)=>{
    const active=button.dataset.page===next;
    button.classList.toggle('active',active);
    if(active)button.parentElement.style.setProperty('--selected-row',index);
  });
  $('pageTitle').textContent={home:'概览',gps:'轨迹定位',birds:'鸟种识别',map:'照片地图'}[next];
  $('flowSteps').hidden=!combined;$('nextBirds').hidden=!combined;
  if(next==='birds'){renderBirds(true);if(current||filtered().length)await selectPhoto(current||filtered()[0].id,{preserveSelection:!!current});viewer.resize();}
  if(next==='home'){
    $('homeFilmstrip').querySelectorAll('img[data-photo]').forEach(img=>img.removeAttribute('src'));
    fillThumbnails($('homeFilmstrip'));
  }
  if(next==='map')await atlas.show(state);
  if(next==='gps')renderGps();
  syncTrackData();
}
async function refresh() {
  if(started)syncDisplayScale();
  if(refreshing){refreshRequested=true;return;}
  refreshing=true;
  try {
    do{
      refreshRequested=false;
      const reply=await rpc('state',state?{since:state.revision}:{});
      const next=mergeDesktopState(state,reply);
      if(next!==state){state=next;render();}
    }while(refreshRequested);
  } finally {refreshing=false;scheduleRefresh();}
  if(pendingPage && !state.job.busy){const next=pendingPage;pendingPage=null;if(!state.job.error&&state.folder)await go(next);}
}
function scheduleRefresh(){clearTimeout(refreshTimer);if(!document.hidden)refreshTimer=setTimeout(()=>refresh().catch(e=>showToast(e.message)),state?.job.busy?1000:15000);}
window.backendChanged=()=>{if(document.hidden)return;clearTimeout(notifyTimer);notifyTimer=setTimeout(()=>refresh().catch(e=>showToast(e.message)),25);};
document.addEventListener('visibilitychange',()=>{if(document.hidden){clearTimeout(refreshTimer);clearTimeout(notifyTimer);}else window.backendChanged();});
const appearance=$('appearance');
appearance.onchange=guarded(async()=>{
  const previous=document.documentElement.dataset.theme;
  document.documentElement.dataset.theme=appearance.value;
  appearance.disabled=true;
  try{await rpc('appearance',{value:appearance.value});}
  catch(error){
    appearance.value=previous;
    document.documentElement.dataset.theme=previous;
    throw error;
  }finally{appearance.disabled=false;}
});
function render() {
  if(!document.documentElement.dataset.theme){
    appearance.value=state.appearance||'lake';
    if(appearance.selectedIndex<0)appearance.value='lake';
    document.documentElement.dataset.theme=appearance.value;
  }
  const folderChanged=state.folder!==lastFolder;
  if(folderChanged){lastFolder=state.folder;current=null;target=null;selected.clear();viewer.clear();images.clear();lastGroupSignature='';lastDetailSignature='';lastRowsSignature='';gpsIndex=null;trackRequest=null;
    $('gpsSearch').value='';$('gpsReviewOnly').checked=false;
    $('calibrationTime').value='';
    if($('calibrationDialog').open)$('calibrationDialog').close();
    if(page==='birds')pendingPage='birds';
    if($('mapLightbox').open)$('mapLightbox').close();
  }
  $('folderTitle').textContent=state.folder?basename(state.folder):'选择你的照片文件夹';
  $('folderPath').textContent=state.folder||'拖入照片文件夹，支持 JPEG 与多品牌 RAW，可包含子文件夹';$('folderPath').title=state.folder;
  $('folderButton').textContent=state.folder?'更换文件夹':'选择文件夹';
  $('projectName').textContent=state.folder?basename(state.folder):'尚未选择';$('projectShortcut').title=state.folder||'打开照片库';
  $('projectShortcut').classList.toggle('current-library',!!state.folder);
  $('recentShortcuts').innerHTML=(state.recent_folders||[]).map((p,i)=>({p,i})).filter(x=>x.p!==state.folder).slice(0,2)
    .map(({p,i})=>`<button data-recent="${i}" title="${esc(p)}" ${state.job.busy?'disabled':''}>${icon('clock')}<span>${esc(basename(p)||p)}</span></button>`).join('')+
    (state.recent_folders?.length?'<button class="library-history-link" data-action="libraries">全部照片库</button>':'');
  if($('librariesDialog').open)renderLibraryList();
  const fileCount=state.groups.reduce((n,g)=>n+g.files.length,0);
  $('projectCount').textContent=state.folder?`${state.groups.length} 组照片 · ${fileCount} 个文件`:'在首页导入照片开始';
  $('libraryState').textContent=state.folder?`${state.groups.length} 组照片`:'等待导入';
  $('gpsCount').textContent=state.rows.length||'';$('birdCount').textContent=state.birds_ready?state.groups.length:'';
  const stripSignature=JSON.stringify([state.groups.length,...state.groups.slice(0,7).map(g=>g.id)]);
  if($('homeFilmstrip').dataset.signature!==stripSignature){
    $('homeFilmstrip').dataset.signature=stripSignature;
    $('homeFilmstrip').innerHTML=state.groups.slice(0,7).map(g=>`<img data-photo="${esc(g.id)}" alt="${esc(g.name)}">`).join('')+(state.groups.length?`<span>共 ${state.groups.length} 组照片</span>`:'');fillThumbnails($('homeFilmstrip'));
  }
  if(!$('city').options.length){$('city').innerHTML=Object.entries(state.cities).map(([label,value])=>`<option value="${esc(value)}">${esc(label)}</option>`).join('');$('speed').innerHTML=Object.entries(state.speeds).map(([label,value])=>`<option value="${value}">${esc(label)} · ${value} m/s</option>`).join('')+'<option value="mixed">步行＋乘车</option>';}
  for(const [id,key] of [['city','timezone'],['speed','speed'],['offset','offset'],['delta','delta'],['stationary','stationary_m']])if(folderChanged||document.activeElement!==$(id))$(id).value=id==='speed'&&state.config.mixed_travel?'mixed':state.config[key];
  $('gpsThresholds').textContent=gpsThresholds(state.config);
  $('writeScope').value=state.config.write_scope;
  $('scopeWarning').hidden=state.config.write_scope==='jpeg';
  $('recordStatus').textContent=state.records_file?'记录已载入':'自动保存';
  $('recordStatus').title=state.records_file||'ShutterTrail.birds.sqlite3';
  $('trackChips').innerHTML=state.config.gpx.map((path,i)=>`<div class="track-chip" title="${esc(path)}">${icon('route')}<span>${esc(basename(path))}</span><button data-remove-track="${i}" aria-label="移除轨迹 ${esc(basename(path))}">${icon('close')}</button></div>`).join('');
  $('statusMessage').textContent=state.job.error||state.job.message;
  $('statusLed').className='status-led'+(state.job.busy?' busy':state.job.error?' error':'');
  $('pauseButton').hidden=!state.job.busy||!['本地识别','懂鸟识别'].includes(state.job.kind);
  $('statusRight').textContent=state.job.busy?state.job.kind:'';
  $('keyState').textContent=state.key_error||(state.key_saved?'已保存到 Windows 凭据管理器，下次自动载入':state.has_key?'密钥已就绪':'尚未设置密钥');
  $('keyState').classList.toggle('error-text',!!state.key_error);
  $('apiKey').placeholder=state.has_key?'已设置密钥；输入新密钥可替换':'输入懂鸟 API key';
  $('quotaText').textContent=state.job.busy&&state.job.kind==='查询额度'?'正在查询平台额度…':state.quota?(state.quota.total===-1?'平台额度不限量':`剩余 ${state.quota.remaining} 次 · 已用 ${state.quota.used} / 总计 ${state.quota.total}`):'剩余额度尚未查询';
  $('logsText').textContent=state.logs.join('\n')||'暂无任务记录';
  $('logFileName').textContent=basename(state.log_file||'');$('logFileName').title=state.log_file||'';
  if(state.job.error && state.job.error!==lastError){lastError=state.job.error;showToast(lastError);}
  if(!state.job.error)lastError='';
  if(state.preflight){const opened=preflightToken===state.preflight.token;preflightToken=state.preflight.token;if(!opened||$('uploadDialog').open)showUpload();}
  if(!state.preflight&&!preparingRequest){preflightToken=null;costToken=null;$('costDialog').close();if($('uploadDialog').open)$('uploadDialog').close();}
  renderRecognition();
  renderGps(); if(page==='birds')renderBirds();
  if(page==='map')atlas.update(state);
  const busy=state.job.busy;
  document.querySelectorAll('[data-action]').forEach(button=>{
    const allowed=['logs','settings','upload-settings','pause','fit','actual','reveal','focus','previous','next'];
    if(state.job.kind==='懂鸟识别')allowed.push('uncheck');
    if(button.id!=='writeButton'&&!allowed.includes(button.dataset.action))button.disabled=busy;
  });
  viewer.editable=!busy;
  const undoLabel=state.undo&&state.undo_label?'撤销「'+state.undo_label+'」':'撤销上次记录修改';
  document.querySelectorAll('[data-action="undo"]').forEach(button=>{
    button.disabled=busy||!state.undo;
    button.title=state.undo?undoLabel+'（Ctrl+Z）':'没有可撤销的记录修改';
    button.setAttribute('aria-label',undoLabel);
    if(button.id==='undoRecord')button.textContent=undoLabel;
  });
  $('identifyText').textContent=`核对上传清单 · ${state.groups.filter(g=>g.checked).length}`;
  $('detectText').textContent=`本地找鸟框 · ${state.groups.length} 组`;
  syncSettingsControls();
  if($('costDialog').open)updateCostConfirmation();
  if(page==='birds')syncBirdControls();
  if($('uploadDialog').open)updateUploadControls();
  document.querySelectorAll('#city,#speed,#offset,#delta,#stationary,#writeScope,[data-remove-track]').forEach(el=>el.disabled=busy);
  syncTrackData();
}
function renderLibraryList(){
  $('libraryList').innerHTML=(state.recent_folders||[]).map((path,i)=>
    `<button class="library-choice" data-recent="${i}" aria-current="${path===state.folder}" ${state.job.busy||path===state.folder?'disabled':''}>
      <span>${icon('folder')}</span><span><strong>${esc(basename(path)||path)}</strong><small>${esc(path)}</small></span>
      ${path===state.folder?'<b>当前</b>':''}</button>`).join('')||'<p>导入后的文件夹会出现在这里。</p>';
}
let trackRequest=null;
function syncTrackData(){
  if(!state)return;
  if(!state.config.gpx.length||state.tracks.length){trackRequest=null;return;}
  if(state.job.busy||!(page==='map'||page==='gps'&&gpsTab==='tracks'))return;
  const key=JSON.stringify([state.folder,state.config.gpx,state.config.speed,state.config.mixed_travel,state.config.timezone]);
  if(trackRequest===key)return;
  trackRequest=key;
  command('map_tracks').catch(e=>showToast(e.message));
}
function gpsThresholds(config){
  const offset=config.offset;
  const clock=offset===0?'偏移 0 秒':`相机${offset>0?'快':'慢'} ${Math.abs(offset)} 秒`;
  return `${clock} · 时差 ${config.delta} 秒 · ${config.stationary_m?'停留 '+config.stationary_m+' 米':'停留关闭'}`;
}
function gpsFailed(row){return row.status.startsWith('失败');}
function gpsNeedsReview(row){
  return gpsFailed(row)||row.review?.length||(row.latitude===null&&!row.status.includes('未选择写入'));
}
function gpsSelection(){
  const query=$('gpsSearch').value.trim().toLowerCase(),review=$('gpsReviewOnly').checked;
  const filtered=!!query||review;
  const rows=filtered?state.rows.filter(r=>(!query||(r.name+' '+r.status).toLowerCase().includes(query))&&(!review||gpsNeedsReview(r))):state.rows;
  const planned=state.can_write?rows.filter(r=>r.latitude!==null&&!gpsFailed(r)&&!r.status.startsWith('完成')):[];
  return {rows,planned,filtered,query,review};
}
let gpsSource=null;
function renderGps() {
  const {rows,planned,filtered,query,review}=gpsSelection();
  const showing=rows.length,total=state.rows.length;
  const prior=gpsIndex;
  if(!showing)gpsIndex=null;
  else if((prior!==null||filtered)&&!rows.some(r=>r.index===prior))gpsIndex=rows[0].index;
  $('matchCount').textContent=filtered?`${showing}/${total}`:total;
  const empty=$('gpsEmpty');
  empty.hidden=!!showing||gpsTab==='tracks';
  if(!empty.hidden){
    empty.querySelector('h3').textContent=total?'没有符合筛选条件的照片':state.config.gpx.length?'轨迹已添加':'尚未添加轨迹';
    empty.querySelector('p').textContent=total?'清空搜索或取消“待核对”以查看其他文件。':'添加 GPX 轨迹后，点“预览匹配结果”核对每张照片的位置。';
  }
  $('gpsTableWrap').hidden=!showing||gpsTab!=='photos';$('tracksView').hidden=gpsTab!=='tracks';
  const signature=JSON.stringify([query,review,gpsIndex]);
  if(signature!==lastRowsSignature||gpsSource!==state.rows){
    lastRowsSignature=signature;gpsSource=state.rows;
    if(!gpsWindow)gpsWindow=new VirtualList($('gpsTableWrap'),$('gpsRows'),44,r=>`<tr data-row="${r.index}" class="${r.index===gpsIndex?'selected':''}"><td title="${esc(r.name)}">${esc(basename(r.name))}</td><td>${esc(r.capture.length>5?r.capture.slice(5):r.capture)}</td><td>${r.delta===null?'—':r.delta.toFixed(1)+' s'}</td><td class="${gpsFailed(r)?'error-text':r.latitude!==null?'status-ok':'status-skip'}" title="${esc(r.status)}">${esc(r.status)}</td></tr>`);
    gpsWindow.set(rows);
    if(gpsIndex!==null&&gpsTab==='photos'&&page==='gps')gpsWindow.reveal(rows.findIndex(r=>r.index===gpsIndex));
  }
  const done=rows.filter(r=>r.status.startsWith('完成')).length,failed=state.rows.filter(gpsFailed).length;
  const counts=filtered?`显示 ${showing} / ${total}`:`共 ${total} 个文件`;
  const result=state.can_write?(planned.length?`可写入 ${planned.length} 个`:'无可写入文件')
    :state.job.busy?'处理中':`已写入 ${done} 个 · 需重新预览`;
  $('gpsSummary').textContent=total?`${state.rows_history?'历史 · ':''}${counts} · ${result}${failed?' · 全库失败 '+failed+' 个':''}`:'尚未预览';
  $('gpsSummary').classList.toggle('error-text',!!failed);
  const write=$('writeButton');
  write.disabled=state.job.busy||!planned.length;
  const caption=filtered?'写入筛选结果':'写入原照片';
  if(write.textContent!==caption)write.innerHTML=icon('download')+caption;
  write.title=planned.length?`只写入${filtered?'筛选结果':'当前库'}中 ${planned.length} 个匹配文件`:state.can_write?'当前结果中没有可写入的文件':'请先预览匹配结果';
  trackMap.update(state,page==='gps'&&gpsTab==='tracks');
  const detail=$('gpsDetail');
  detail.hidden=gpsIndex===null||gpsTab!=='photos'||!state.rows[gpsIndex];
  if(detail.hidden){
    if(detail.dataset.rowKey){delete detail.dataset.rowKey;drawGpsDetail(null);}
  }else if(page==='gps'){
    const row=state.rows[gpsIndex],key=JSON.stringify([state.folder,row]);
    if(detail.dataset.rowKey!==key){
      detail.dataset.rowKey=key;
      drawGpsDetail(row);
    }
  }
}
function selectGps(index) { gpsIndex=index;renderGps(); }
function drawGpsDetail(r) {
  if(!r){$('gpsDetail').replaceChildren();return;}
  $('gpsDetail').innerHTML=`${r.group?`<img data-photo="${esc(r.group)}" alt="匹配照片预览">`:''}<div><strong>${esc(r.name)}</strong><br>${r.latitude===null?esc(r.status):`${r.latitude.toFixed(7)}, ${r.longitude.toFixed(7)} · 海拔 ${r.altitude??'—'} m<br>轨迹点 ${esc(r.time)}${r.midpoint?' · 等距中点':''}<br>${esc(basename(r.source))}`}</div>`;
  if(gpsFailed(r)&&r.latitude!==null){
    const warning=document.createElement('p');
    warning.className='error-text';warning.textContent=r.status+'（下方仅为预览位置）';
    $('gpsDetail').querySelector('strong').after(warning);
  }
  fillThumbnails($('gpsDetail'));
}
function birdEditIds(id=current) {
  const ids=PhotoSelection.scope(filtered(),selected,current,'selected');
  if(!id||id!==current||!ids.includes(current)||ids.length!==selected.size)
    throw new Error('所选照片已变化，请重新选择照片');
  return target?[current]:ids;
}
function renderBirds(force=false,pickFirst=false) {
  const list=filtered();
  if(selected.size){
    const visible=new Set(list.map(g=>g.id));
    for(const id of selected)if(!visible.has(id))selected.delete(id);
  }
  if(!selected.has(current)){
    const next=[...selected].at(-1)||(pickFirst&&list[0]?.id);
    if(next){
      selectPhoto(next,{preserveSelection:true}).catch(e=>showToast(e.message));
      return;
    }
    current=null;target=null;lastDetailSignature='';
    viewer.clear();
    $('currentName').textContent='选择一张照片';$('currentName').title='';
    for(const id of ['currentCapture','fileKinds','frameCount','previewQuality'])$(id).textContent='';
    $('canvasEmpty').hidden=false;
    $('canvasEmpty').querySelector('p').textContent=list.length?'选择照片查看预览':'没有符合条件的照片';
    $('canvasEmpty').querySelector('small').textContent=list.length?'可添加、调整鸟框并记录鸟种。':'请修改搜索词或筛选条件';
  }
  const sig=JSON.stringify(list.map(g=>[g.id,g.checked,g.detection,g.targets.length,namesOf(g)]))+current+[...selected].join();
  if(force||sig!==lastGroupSignature){
    thumbnailObserver.disconnect();
    lastGroupSignature=sig;
    if(!birdWindow)birdWindow=new VirtualList($('birdList'),$('birdList'),78,g=>`<div class="photo-row upload-mode ${selected.size>1&&selected.has(g.id)?'selected':''} ${current===g.id?'browse':''}" data-group="${g.id}" role="button" tabindex="0" aria-label="浏览 ${esc(g.name)}"><input type="checkbox" data-check="${g.id}" ${g.checked?'checked':''} aria-label="将 ${esc(g.name)} 用于上传识别"><img data-photo="${g.id}" alt=""><div><strong title="${esc(g.name)}">${esc(basename(g.name))}</strong><small>${esc(namesOf(g).join('、')|| (g.targets.length?g.targets.length+' 个鸟框':g.detection==='未筛查'?'尚未找鸟框':g.detection))}</small></div></div>`,fillThumbnails);
    birdWindow.set(list);
    fillThumbnails($('birdList'));
  }
  $('visibleCount').textContent=`显示 ${list.length} / ${state.groups.length} · 已勾选 ${state.groups.filter(g=>g.checked).length}`;
  const g=groupById(current);
  if(g){
    if(target&&!g.targets.some(t=>t.id===target))target=null;
    $('currentName').textContent=basename(g.name);$('currentName').title=g.name;$('currentCapture').textContent=MapUtils.captureMinute(g.capture);
    $('fileKinds').textContent=[...new Set(g.files.map(f=>f.split('.').pop().toUpperCase()))].join(' + ');
    $('frameCount').textContent=g.targets.length?`${g.targets.length} 个鸟框`:(g.detection==='未检出鸟'?'未检出鸟，可人工补框':'尚未在本地找鸟框');
    $('canvasCaption').hidden=true;
    viewer.setTargets(g.targets,target);
  }
  renderAnnotations(force);
  syncBirdControls();
}
function syncBirdControls() {
  const busy=state.job.busy,list=filtered();
  document.querySelector('[data-action="detect"]').disabled=busy||!state.groups.length;
  document.querySelector('[data-action="prepare"]').disabled=busy||!state.groups.some(g=>g.checked);
  $('checkDetected').disabled=busy||!list.some(g=>g.targets.length);
  for(const operation of ['all','invert','clear']){
    const button=document.querySelector(`[data-action="select-${operation}"]`);
    button.disabled=busy&&!(operation==='clear'&&state.job.kind==='懂鸟识别');
    if(operation!=='clear'&&!list.length)button.disabled=true;
    button.setAttribute('aria-label',`上传勾选：${{all:'勾选当前列表待上传',invert:'反选当前列表',clear:'清空全部'}[operation]}`);
  }
  document.querySelectorAll('[data-check]').forEach(el=>el.disabled=busy&&!(state.job.kind==='懂鸟识别'&&groupById(el.dataset.check).checked));
}
async function changeSelection(mode) {
  const ids=(mode==='clear'?state.groups:filtered()).map(g=>g.id);
  await command('checked',{ids,value:mode==='invert'?'invert':mode==='all'});
}
async function selectPhoto(id,event=null) {
  const ids=filtered().map(g=>g.id);
  if(!ids.includes(id))return;
  if(event?.preserveSelection)selected.add(id);
  else if(event?.ctrlKey||event?.metaKey){
    if(selected.delete(id))id=selected.has(current)?current:[...selected].at(-1)??null;
    else selected.add(id);
  }
  else if(event?.shiftKey&&ids.includes(current)){const a=ids.indexOf(current),b=ids.indexOf(id);ids.slice(Math.min(a,b),Math.max(a,b)+1).forEach(i=>selected.add(i));}
  else selected=new Set([id]);
  const changed=current!==id;current=id;target=null;
  if(changed&&$('speciesInput'))$('speciesInput').value='';
  renderBirds(true);
  if(!id)return;
  birdWindow?.reveal(ids.indexOf(id));
  if(!changed&&viewer.image)return;
  viewer.clear();$('canvasEmpty').hidden=false;$('canvasEmpty').querySelector('p').textContent='正在加载照片…';$('canvasEmpty').querySelector('small').textContent='读取原始图像，校正显示方向';
  try{const data=await fetchImage(id,'view',()=>current===id&&page==='birds');if(data&&current===id&&page==='birds'){await viewer.setImage(data,id);if(current!==id||page!=='birds')return;$('canvasEmpty').hidden=true;const g=groupById(id);if(g)viewer.setTargets(g.targets,target);}}
  catch(e){if(current===id){$('canvasEmpty').hidden=false;showToast(e.message);}}
}
function sourceName(t) { const sources=new Set(t.sources||[t.origin]);if(t.score!==null&&t.score!==undefined)sources.add('local');if(t.suggestions.length)sources.add('api');return ['local','manual','api'].filter(s=>sources.has(s)).map(s=>({local:'本地',manual:'手动',api:'懂鸟'}[s])).join(' + '); }
function tags(names,frame=null) { return `<div class="tags">${names.map(n=>`<span class="tag"><span>${esc(n)}</span><button data-remove-name="${esc(n)}" ${frame?`data-target="${frame}"`:''} title="移除人工标注" aria-label="移除 ${esc(n)}">×</button></span>`).join('')}</div>`; }
function renderAnnotations(force=false) {
  const g=groupById(current);
  if(!g){
    if(namePicker.owner?.id==='speciesInput')namePicker.close();
    $('annotationBody').innerHTML='<div class="empty-small">选中照片后，在这里记录鸟种。</div>';
    return;
  }
  const sig=JSON.stringify(g)+target+[...selected].join()+state.job.busy;if(!force&&sig===lastDetailSignature)return;lastDetailSignature=sig;
  const previous=$('speciesInput')?.value||'', wasFocused=document.activeElement?.id==='speciesInput';
  const expanded=new Set([...document.querySelectorAll('[data-candidates][open]')].map(el=>el.dataset.candidates));
  const scope=target?`鸟框 ${g.targets.findIndex(t=>t.id===target)+1}`:selected.size>1?`已选 ${selected.size} 组照片`:'当前照片';
  if(namePicker.owner?.id==='speciesInput')namePicker.close();
  $('annotationBody').innerHTML=`<div class="label-heading"><span>人工标注 ${helpButton(target?"逐鸟标注保留照片的上传勾选。已有记录保留，人工确认优先。":"照片级或批量标注保留已有记录，并取消对应照片的上传勾选；需要 AI 复核时可重新勾选。","人工标注说明")}</span><small>${esc(scope)}</small></div><div class="manual-form"><div class="name-input"><input id="speciesInput" autocomplete="off" placeholder="输入或选择鸟种" aria-label="鸟种名称"><button type="button" class="name-toggle" data-name-toggle="speciesInput" aria-label="选择已有鸟种">${icon('chevron',15)}</button></div><button class="primary full" data-action="annotate">${icon('plus')}添加到 <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="${esc(target||selected.size>1?scope:g.name)}">${esc(target||selected.size>1?scope:basename(g.name))}</span></button></div>${g.labels.length?tags(g.labels):''}<div class="annotation-section"><div class="label-heading"><span>鸟框与候选 ${helpButton("本地找鸟框只标出可能有鸟的位置，不识别鸟种。懂鸟候选需要人工确认；也可直接填写名称。选择某个框后可单独补识别该裁剪，仍需先勾选当前照片用于上传。","鸟框与候选说明")}</span><small>${g.targets.length} 个目标</small></div>${target?'<button class="text-button" data-action="clear-target">返回照片级标注</button>':''}${g.targets.map((t,i)=>`<div class="frame-card ${t.id===target?'active':''}" data-frame="${t.id}"><div class="frame-card-header"><strong>${String(i+1).padStart(2,'0')} · ${t.manual.length?esc(t.manual[0]):'待确认'}</strong><small>${esc(sourceName(t))}</small><button class="icon-button" data-delete-frame="${t.id}" title="删除这个框" aria-label="删除鸟框 ${i+1}">${icon('close')}</button></div>${tags(t.manual,t.id)}${RecognitionUI.candidates(t,esc,expanded.has(t.id))}${!t.suggestions.length?`<p class="frame-empty">${t.manual.length?'已标注 · ':''}暂无懂鸟候选</p>`:''}${target===t.id?`<button class="secondary crop-button" data-action="crop">${icon('cloud',13)}仅补识别这个框</button>`:''}</div>`).join('')||'<p class="frame-empty">暂无鸟框</p>'}</div>${g.location?`<p class="location-note">${esc(g.location)}</p>`:''}`;
  $('speciesInput').value=previous;if(wasFocused)$('speciesInput').focus();
  $('annotationBody').querySelectorAll('button').forEach(el=>el.disabled=state.job.busy&&el.dataset.action!=='clear-target'&&!el.dataset.help);
}
async function beginPrepare(payload={}) {
  const groups=state.groups.filter(g=>g.checked&&(!payload.target||g.id===payload.id));
  if(!groups.length)throw new Error('请先勾选需要上传识别的照片');
  preparingRequest=true;
  showUpload({ready:false,total:groups.length,items:groups.map(g=>({name:g.name,crop:!!payload.target,status:'preparing',size:[]}))});
  try {await command('prepare',payload);}
  catch(error){$('uploadDialog').close();throw error;}
  finally {preparingRequest=false;updateUploadControls();}
}
function renderRecognition() {
  const panel=$('recognitionPanel'), batch=state.recognition;
  panel.hidden=!batch;if(!batch)return;
  const ids=new Set(batch.ids),jobs=state.jobs.filter(j=>ids.has(j.id)).map(j=>j.status==='submitting'&&batch.phase!=='running'?{...j,status:'uncertain'}:j);
  const counts=RecognitionUI.counts(jobs),running=batch.phase==='running';
  const signature=batch.ids.join();
  if(panel.dataset.batch!==signature){panel.dataset.batch=signature;panel.open=false;}
  if(panel.dataset.phase!==batch.phase&&batch.phase==='finished'&&!counts.failed&&!counts.pending)panel.open=false;
  if(panel.dataset.phase!==batch.phase&&['finished','paused','error'].includes(batch.phase)&&(counts.failed||counts.pending||batch.error))panel.open=true;
  panel.dataset.phase=batch.phase;
  $('recognitionTitle').textContent=running?state.job.message:batch.phase==='error'?'本批未完成':batch.phase==='paused'?'已停止新增提交':'本批识别已结束';
  $('recognitionCounts').textContent=`完成 ${counts.done}/${counts.total}${counts.pending?' · 待查询 '+counts.pending:''}${counts.failed?' · 失败或待核查 '+counts.failed:''}${counts.waiting?' · 待提交 '+counts.waiting:''}`;
  $('recognitionMessage').textContent=batch.error||(running?state.job.message:counts.pending?'已保留任务 ID，可继续查询，无需再次上传。':counts.failed?'请查看各项原因。提交失败或结果不确定的任务不会自动重传。':counts.waiting?(batch.result?.stop_reason==='quota'?'平台额度不足，剩余照片尚未提交；补充额度后可继续。':'尚未提交的图片仍保留在清单，可在下一批继续。'):'结果已保存，可在照片右侧查看并确认鸟种。');
  $('recognitionProgress').max=Math.max(1,counts.total);$('recognitionProgress').value=counts.settled;
  $('recognitionItems').innerHTML=jobs.map(j=>`<div class="upload-item"><span>${esc(j.name)}${j.crop?' · 裁剪':''}</span><small class="${['error','uncertain'].includes(j.status)?'status-skip':''}">${esc(RecognitionUI.status[j.status]||j.status)}</small>${j.error?`<p>${esc(j.error)}</p>`:''}</div>`).join('');
  $('recognitionResume').hidden=!counts.pending||running;
}
async function upgradePreview(actual=false) {
  const id=current;if(!id||viewer.identity!==id||!viewer.meta)return;
  if(viewer.meta.kind!=='full') {
    if(!fullRequest||fullRequest.id!==id) {
      const request={id};fullRequest=request;$('previewQuality').textContent='高清载入中…';
      request.promise=(async()=>{
        const data=await fetchImage(id,'full',()=>current===id&&page==='birds');
        if(data&&current===id&&page==='birds')await viewer.setImage(data,id,true);
      })().finally(()=>{if(fullRequest===request){fullRequest=null;if(current===id)$('previewQuality').textContent=viewer.meta?.detail||'';}});
    }
    await fullRequest.promise;
  }
  if(actual&&current===id&&page==='birds')viewer.zoom(1/((window.devicePixelRatio||1)*viewer.scale));
}
function showUpload(p=state.preflight) {
  if(!p)return;
  $('uploadPreparation').hidden=!!p.ready;
  $('uploadPreparation').innerHTML=p.ready?'':`<strong><span class="work-spinner" aria-hidden="true"></span>正在准备 ${p.prepared||0} / ${p.total}</strong><progress max="${p.total}" value="${p.prepared||0}"></progress><p>${esc(state.job.kind==='准备识别清单'?state.job.message:'准备照片用于上传，尚未调用懂鸟…')}</p>`;
  $('uploadSummary').hidden=!p.ready;
  $('uploadSummary').innerHTML=`<div class="upload-stats"><div><strong>${p.groups}</strong><span>照片组</span></div><div><strong>${p.crops}</strong><span>裁剪图</span></div><div><strong>${p.cached}</strong><span>缓存命中</span></div><div><strong>${p.new}</strong><span>预计最多新增提交</span></div></div>${p.pending||p.uncertain?`<p class="micro">已有任务待查询 ${p.pending} · 提交结果不确定或错误 ${p.uncertain}（不会自动重传）</p>`:''}`;
  $('uploadList').innerHTML=p.items.map(item=>`<div class="upload-item"><span>${esc(item.name)}</span><small>${item.crop?'裁剪':'整图'} · ${item.cached?'复用缓存':item.status==='queued'?'新提交':esc(RecognitionUI.status[item.status]||item.status)}${item.size.length?' · '+item.size.join(' × '):''}</small></div>`).join('');
  updateUploadControls();
  if(!$('uploadDialog').open)$('uploadDialog').showModal();
}
function updateUploadControls() {
  const needsKey=state.preflight&&(state.preflight.new||state.preflight.pending)&&!state.has_key;
  $('uploadKeyStatus').textContent=needsKey?'尚未设置 API key，请先打开 API 设置':state.has_key?'API key 已就绪':!state.preflight?.ready?'清单准备完毕后可确认提交':'本次可复用本地记录';
  $('recognizeButton').disabled=preparingRequest||state.job.busy||!state.preflight?.ready||!!needsKey;
}
function openSettings(fromUpload=false) {
  $('returnUpload').hidden=!fromUpload;
  if(!$('settingsDialog').open)$('settingsDialog').showModal();
}
$('settingsDialog').addEventListener('close',()=>{if($('uploadDialog').open&&state.preflight)showUpload();});
$('settingsDialog').addEventListener('close',()=>{$('apiKey').value='';syncSettingsControls();});
$('uploadDialog').addEventListener('cancel',guarded(async()=>{if(state.job.busy&&state.job.kind==='准备识别清单')await command('pause');}));
$('apiKey').addEventListener('input',syncSettingsControls);
function syncSettingsControls(){
  if(!state)return;
  const busy=state.job.busy;
  document.querySelector('[data-action="save-key"]').disabled=busy||!$('apiKey').value.trim();
  document.querySelector('[data-action="clear-key"]').disabled=busy||!(state.has_key||state.key_saved||state.key_error);
  document.querySelectorAll('[data-action="quota"]').forEach(b=>b.disabled=busy||!state.has_key);
  const pending=state.jobs.some(j=>['pending','timeout'].includes(j.status)&&j.result_id);
  document.querySelectorAll('[data-action="resume"]').forEach(b=>{b.disabled=busy||!state.has_key||!pending;b.title=pending?'仅查询已提交的任务，不重新上传':'没有待查询的已提交任务';});
}
function reviewCost(){
  if(preparingRequest||state.job.busy||!state.preflight?.ready)throw new Error('请等待清单准备完成');
  if((state.preflight.new||state.preflight.pending)&&!state.has_key)throw new Error('请先设置 API key');
  costToken=state.preflight.token;
  updateCostConfirmation();
  if(!$('costDialog').open)$('costDialog').showModal();
}
function updateCostConfirmation(){
  const p=state.preflight;
  if(!p?.ready||p.token!==costToken){costToken=null;$('costDialog').close();return;}
  $('costAmount').textContent=`${p.new} 次`;
  $('costBreakdown').textContent=`${p.groups} 组照片${p.crops?' · '+p.crops+' 张裁剪':' · 整图识别'}`;
  $('costExplanation').textContent=`缓存复用 ${p.cached} 项、查询已有任务 ${p.pending} 项，不新增提交额度。${p.uncertain?'另有 '+p.uncertain+' 项错误或不确定任务，不会自动重传。':''}`;
  $('costQuota').textContent=state.job.busy&&state.job.kind==='查询额度'?'正在查询…':state.quota?(state.quota.total===-1?'平台额度不限量':`最近查询剩余 ${state.quota.remaining} 次${state.quota.remaining<p.new?'；预计不足以完成全部照片':''}`):'平台剩余额度尚未查询';
  $('confirmUploadButton').textContent=p.new?`确认上传 · 最多 ${p.new} 次`:'确认复用／查询';
  $('confirmUploadButton').disabled=submittingRequest||state.job.busy||((p.new||p.pending)&&!state.has_key);
}
async function confirmUpload(){
  if(submittingRequest)return;
  if(!$('costDialog').open||!costToken||costToken!==state.preflight?.token||!state.preflight.ready)throw new Error('请重新核对清单和额度');
  submittingRequest=true;updateCostConfirmation();
  try{await command('recognize',{token:costToken});$('costDialog').close();$('uploadDialog').close();}
  finally{submittingRequest=false;if($('costDialog').open)updateCostConfirmation();}
}
const viewer=new PhotoViewer($('photoCanvas'),{
  full:guarded(()=>upgradePreview()),
  select:id=>{target=id;if(id)selected=new Set([current]);renderBirds(true);},
  save:guarded(async(box,id)=>{if(!current)return;const photo=current;const alias=await command('box',{id:photo,box,target:id});if(current===photo){target=alias;selected=new Set([current]);renderBirds(true);}}),
  remove:guarded(async id=>{await command('remove',{id:current,target:id});target=null;renderBirds(true);}),
});
const trackMap=new TrackDetailMap({rpc});
const atlas=new PhotoAtlas({rpc,command,image:fetchImage,notify:showToast,
  birds:async id=>{
    if(!filtered().some(g=>g.id===id)){$('birdSearch').value='';$('birdFilter').value='all';}
    await go('birds');await selectPhoto(id);
  },gps:()=>go('gps')});
async function adjacentPhoto(direction) {
  const ids=filtered().map(g=>g.id), index=ids.indexOf(current), next=index+direction;
  if(next>=0&&next<ids.length)await selectPhoto(ids[next]);
}
const focusButton=document.createElement('button');
focusButton.className='icon-button';focusButton.dataset.action='focus';focusButton.title='专注看图';focusButton.setAttribute('aria-label','专注看图');focusButton.setAttribute('aria-pressed','false');focusButton.innerHTML=icon('expand');
document.querySelector('.viewer-tools .tool-group:last-child').append(focusButton);
const photoNavigation=document.createElement('div');photoNavigation.className='photo-navigation';
photoNavigation.innerHTML=`<button class="icon-button" data-action="previous" title="上一张（←）" aria-label="上一张照片"><span class="previous-arrow">${icon('chevron')}</span></button><button class="icon-button" data-action="next" title="下一张（→）" aria-label="下一张照片">${icon('chevron')}</button>`;
document.querySelector('.viewer-heading').append(photoNavigation);
const resizeGrip=document.createElement('button');
resizeGrip.className='resize-grip';resizeGrip.title='拖动调整窗口大小';resizeGrip.setAttribute('aria-label','调整窗口大小，可拖动或用方向键');
resizeGrip.innerHTML='<svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><path d="m5 13 8-8m-3 8 3-3" stroke="currentColor" stroke-width="1.3" stroke-linecap="round"/></svg>';
document.body.append(resizeGrip);
let windowDrag=null;
resizeGrip.addEventListener('pointerdown',e=>{resizeGrip.setPointerCapture(e.pointerId);windowDrag={x:e.screenX,y:e.screenY,width:window.innerWidth,height:window.innerHeight};});
resizeGrip.addEventListener('pointerup',guarded(async e=>{if(!windowDrag)return;const start=windowDrag;windowDrag=null;await rpc('resize',{width:start.width+e.screenX-start.x,height:start.height+e.screenY-start.y});}));
resizeGrip.addEventListener('pointercancel',()=>windowDrag=null);
resizeGrip.addEventListener('keydown',guarded(async e=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown'].includes(e.key))return;e.preventDefault();await rpc('resize',{width:window.innerWidth+(e.key==='ArrowLeft'?-20:e.key==='ArrowRight'?20:0),height:window.innerHeight+(e.key==='ArrowUp'?-20:e.key==='ArrowDown'?20:0)});}));
function reviewWrite(){
  const {rows,planned,filtered}=gpsSelection();
  if(!planned.length)throw new Error('没有可写入的匹配文件，请核对筛选条件和预览结果。');
  const c=state.config;
  const payload={write_scope:c.write_scope,preview_id:state.preview_id,indices:planned.map(r=>r.index)};
  const jpeg=planned.filter(row=>/\.jpe?g$/i.test(row.name)).length;
  const raw=planned.length-jpeg;
  const cautions=raw?'将修改 RAW 原片。请先备份，并用少量副本在常用修图软件中验证。':'只修改 JPEG 原片，RAW 保持不变。请先备份。';
  const zone=Object.keys(state.cities).find(key=>state.cities[key]===c.timezone)||c.timezone;
  const mode=c.mixed_travel?'步行＋乘车':(Object.keys(state.speeds).find(key=>state.speeds[key]===c.speed)||c.speed+' m/s');
  const excluded=state.rows.length-rows.length;
  const scope=filtered?`仅处理筛选结果中的匹配文件，排除隐藏的 ${excluded} 个文件。`:'处理当前库及子文件夹中所有匹配文件。';
  const sample=planned.length===1?'\n'+planned[0].name:'';
  askReview(`写入 ${jpeg} 张 JPEG、${raw} 张 RAW？`,
    `${basename(state.folder)} · ${scope}${sample}\n${zone} · ${mode}\n${gpsThresholds(c)}\n${cautions}已有定位会跳过。撤销定位无法替代原片备份。`,
    ()=>command('write',payload));
}
async function detectLocally(){
  if(await rpc('model_available'))return command('detect');
  askReview('下载本地找鸟模型？','将从 YOLOX 官方 GitHub 下载约 36 MB 的模型并校验。照片留在本机，之后可离线使用。\n请确认适用的模型使用条款。也可将官方 yolox_s.onnx 放到程序旁的 models 文件夹。',
    ()=>command('detect',{download:true}));
}
async function configure() { await command('configure',{write_scope:$('writeScope').value,timezone:$('city').value,speed:$('speed').value==='mixed'?5:Number($('speed').value),mixed_travel:$('speed').value==='mixed',stationary_m:Number($('stationary').value),offset:Number($('offset').value),delta:Number($('delta').value)}); }
const actions={
 'choose-photos':()=>command('choose',{kind:'photos'}),'choose-gpx':()=>command('choose',{kind:'gpx'}),
 'libraries':()=>{renderLibraryList();$('librariesDialog').showModal();},
 'new-library':async()=>{if(await command('choose',{kind:'photos'}))$('librariesDialog').close();},
 'log-folder':()=>rpc('log_folder'),
 'retry-tracks':()=>{trackRequest=null;syncTrackData();},
 'preview':async()=>{await configure();await command('preview');},'write':reviewWrite,'reveal':()=>command('reveal'),
 'next-birds':()=>go('birds'),'settings':()=>openSettings(),'upload-settings':()=>openSettings(true),'logs':()=>{$('logsText').textContent=state.logs.join('\n')||'暂无任务记录';$('logsDialog').showModal();},
 'export':()=>command('choose',{kind:'export'}),'pause':()=>command('pause'),
 'check-visible':()=>command('checked',{ids:filtered().map(g=>g.id),value:true}),
 'check-detected':()=>command('checked',{ids:filtered().filter(g=>g.targets.length).map(g=>g.id),value:true}),
 'uncheck':()=>command('checked',{ids:state.groups.filter(g=>g.checked).map(g=>g.id),value:false}),
 'select-all':()=>changeSelection('all'),'select-invert':()=>changeSelection('invert'),'select-clear':()=>changeSelection('clear'),
 'detect':detectLocally,
 'fit':()=>viewer.fit(),'actual':()=>upgradePreview(true),
 'previous':()=>adjacentPhoto(-1),'next':()=>adjacentPhoto(1),
 'focus':()=>{const active=document.querySelector('.bird-layout').classList.toggle('focused');focusButton.classList.toggle('active',active);focusButton.title=active?'恢复侧栏':'专注看图';focusButton.setAttribute('aria-label',focusButton.title);focusButton.setAttribute('aria-pressed',String(active));focusButton.innerHTML=icon(active?'collapse':'expand');},
 'undo':()=>command('undo'),'clear-target':()=>{target=null;renderBirds(true);},
 'annotate':async()=>{
   const ids=birdEditIds(),photo=current,value=$('speciesInput').value;
   const names=value.split(/[,，;；、\n]/).map(n=>n.trim()).filter(Boolean);
   await command('annotate',{ids,names,target});
   if(photo===current&&$('speciesInput')?.value===value)$('speciesInput').value='';
   showToast(`已保存 ${ids.length} 组照片的人工标注`);
 },
 'prepare':()=>beginPrepare(),'crop':()=>beginPrepare({id:current,target}),
 'review-cost':reviewCost,'recognize':confirmUpload,
 'save-key':async()=>{const value=$('apiKey').value.trim();if(!value)throw new Error('请输入 API key');await command('key',{value});$('apiKey').value='';syncSettingsControls();showToast(state.key_saved?'密钥已保存，下次启动自动载入':'密钥已就绪');},
 'clear-key':async()=>{await command('key',{value:''});$('apiKey').value='';syncSettingsControls();showToast('已清除保存的密钥');},
 'quota':()=>command('quota'),'resume':async()=>{await command('resume');$('settingsDialog').close();},
};
document.addEventListener('click',guarded(async e=>{
  const el=e.target.closest('button,[data-group],[data-frame],[data-row]');if(!el||el.disabled)return;
  if(e.target.closest('[data-check]'))return;
  if(el.dataset.window)return rpc('window',{command:el.dataset.window});
  if(el.dataset.dismiss){if(el.dataset.dismiss==='uploadDialog'&&state.job.busy&&state.job.kind==='准备识别清单')await command('pause');$(el.dataset.dismiss).close();return;}
  if(el.dataset.page)return go(el.dataset.page);
  if(el.dataset.start)return go(el.dataset.start==='combined'?'gps':el.dataset.start,el.dataset.start);
  if(el.dataset.action){const action=actions[el.dataset.action];if(action)return action();}
  if(el.dataset.removeTrack!==undefined)return command('configure',{gpx:state.config.gpx.filter((_,i)=>i!==Number(el.dataset.removeTrack))});
  if(el.dataset.recent!==undefined){await command('open_recent',{folder:state.recent_folders[Number(el.dataset.recent)]});$('librariesDialog').close();return;}
  if(el.dataset.gpsTab){gpsTab=el.dataset.gpsTab;document.querySelectorAll('[data-gps-tab]').forEach(b=>b.classList.toggle('active',b===el));renderGps();syncTrackData();return;}
  if(el.dataset.row!==undefined)return selectGps(Number(el.dataset.row));
  if(el.dataset.tool){viewer.setMode(el.dataset.tool);document.querySelectorAll('[data-tool]').forEach(b=>b.classList.toggle('active',b===el));return;}
  if(el.dataset.deleteFrame)return actionsForFrameRemove(el.dataset.deleteFrame);
  if(el.dataset.removeName!==undefined)return command('remove',{id:current,name:el.dataset.removeName,target:el.dataset.target||null});
  if(el.dataset.confirmName){el.closest('details')?.removeAttribute('open');return command('annotate',{ids:[current],names:[el.dataset.confirmName],target:el.dataset.target});}
  if(e.target.closest('.candidate-details'))return;
  if(el.dataset.frame){target=el.dataset.frame;selected=new Set([current]);renderBirds(true);return;}
  if(el.dataset.group)return selectPhoto(el.dataset.group,e);
}));
async function actionsForFrameRemove(id){await command('remove',{id:current,target:id});if(target===id)target=null;renderBirds(true);}
document.addEventListener('change',guarded(async e=>{
  if(e.target.dataset.check){const el=e.target;try{await command('checked',{ids:[el.dataset.check],value:el.checked});}catch(error){el.checked=!el.checked;throw error;}return;}
  if(['city','speed','offset','delta','stationary','writeScope'].includes(e.target.id))return configure();
  if(e.target.id==='birdFilter')renderBirds(true,true);
}));
$('birdSearch').addEventListener('input',()=>renderBirds(true,true));$('gpsSearch').addEventListener('input',renderGps);
document.addEventListener('keydown',guarded(async e=>{
  if(e.target.id==='photoCanvas'&&['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();return adjacentPhoto(e.key==='ArrowLeft'?-1:1);}
  if(e.target.id==='apiKey'&&e.key==='Enter'){e.preventDefault();return actions['save-key']();}
  if(e.target.id==='speciesInput'&&e.key==='Enter'&&!e.isComposing){e.preventDefault();return actions.annotate();}
  if(e.target.matches('[data-group]')&&(e.key==='Enter'||e.key===' ')){e.preventDefault();return selectPhoto(e.target.dataset.group,e);}
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'&&!e.target.matches('input,textarea')&&page==='birds'){e.preventDefault();return actions.undo();}
}));
let started=false;
let displayRatio=0,displayQuery=null;
function syncDisplayScale(){
  const ratio=window.devicePixelRatio||1;
  if(ratio===displayRatio)return;
  displayRatio=ratio;
  displayQuery?.removeEventListener('change',syncDisplayScale);
  displayQuery=window.matchMedia(`(resolution: ${ratio}dppx)`);
  displayQuery.addEventListener('change',syncDisplayScale);
  viewer.resize();
  atlas.largeViewer?.resize();
  atlas.detailViewer?.resize();
  rpc('display_scale',{ratio}).catch(e=>logUiError(e.message));
}
window.addEventListener('resize',()=>{if(started)syncDisplayScale();});
let dragDepth=0;
function canDrop(){return state&&!state.job.busy&&!document.querySelector('dialog[open]');}
document.addEventListener('dragenter',event=>{
  if(!event.dataTransfer.types.includes('Files'))return;
  event.preventDefault();dragDepth++;$('dropHint').hidden=!canDrop();
});
document.addEventListener('dragover',event=>{
  if(!event.dataTransfer.types.includes('Files'))return;
  event.preventDefault();event.dataTransfer.dropEffect=canDrop()?'copy':'none';
});
document.addEventListener('dragleave',()=>{dragDepth=Math.max(0,dragDepth-1);if(!dragDepth)$('dropHint').hidden=true;});
document.addEventListener('drop',event=>{
  if(!event.dataTransfer.types.includes('Files'))return;
  event.preventDefault();dragDepth=0;$('dropHint').hidden=true;
  if(!canDrop())return;
  const files=Array.from(event.dataTransfer.files);
  if(!files.length){showToast('未收到本地文件，请从资源管理器拖入');return;}
  try{window.chrome.webview.postMessageWithAdditionalObjects('FilesDropped',files);}
  catch(error){showToast('拖入失败 · '+error.message);}
});
function renderWindowButton(maximized){
  const button=document.querySelector('[data-window="maximize"]');
  button.dataset.icon=maximized?'restore':'maximize';
  button.title=maximized?'还原窗口':'最大化窗口';
  button.setAttribute('aria-label',button.title);
  button.innerHTML=icon(button.dataset.icon);
}
let windowStateReceived=false;
window.chrome?.webview?.addEventListener('message',event=>{
  if(typeof event.data?.maximized==='boolean'){
    windowStateReceived=true;
    renderWindowButton(event.data.maximized);
  }
});
async function initialize(){if(started)return;started=true;await rpc('ready');await refresh();await new Promise(requestAnimationFrame);await new Promise(requestAnimationFrame);const maximized=await rpc('frontend_ready');if(!windowStateReceived)renderWindowButton(maximized);}
window.addEventListener('pywebviewready',guarded(initialize));
if(window.pywebview?.api)guarded(initialize)();
window.addEventListener('error',e=>showToast('界面错误：'+e.message));
window.addEventListener('unhandledrejection',e=>showToast('操作失败：'+(e.reason?.message||e.reason)));
