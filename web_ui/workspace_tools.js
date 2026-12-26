"use strict";
const askReview=(title,message,run)=>{
  $('reviewActionTitle').textContent=title;$('reviewActionText').textContent=message;
  $('reviewActionConfirm').onclick=guarded(async()=>{await run();$('reviewAction').close();});
  $('reviewAction').showModal();
};
async function loadRecordTools(){
  const data=await rpc('record_tools');
  $('recordSnapshots').innerHTML=data.snapshots.map(s=>`<option value="${esc(s.id)}">${esc(s.id.replace('.sqlite3',''))} · ${(s.bytes/1024).toFixed(0)} KB</option>`).join('')||'<option value="">尚无快照</option>';
  $('gpsUndoBatch').innerHTML=data.gps.map(b=>`<option value="${b.id}">${esc(new Date(b.time).toLocaleString())} · ${b.files} 个文件</option>`).join('')||'<option value="">尚无可撤销批次</option>';
  $('restoreRecords').disabled=!data.snapshots.length;$('undoGpsBatch').disabled=!data.gps.length;
  const usage=await rpc('cache_tools');$('cacheUsage').textContent=`${usage.files} 项 · ${(usage.bytes/1048576).toFixed(1)} MB`;
}
$('workspaceToolsButton').onclick=guarded(async()=>{
  if(!state?.folder)throw new Error('请先选择照片库');
  await loadRecordTools();$('workspaceTools').showModal();
});
$('backupRecords').onclick=guarded(async()=>{await rpc('record_tools',{operation:'backup'});await loadRecordTools();showToast('记录快照已保存');});
$('restoreRecords').onclick=()=>{
  const snapshot=$('recordSnapshots').selectedOptions[0];
  askReview('恢复人工标注',`从快照「${snapshot.text}」恢复仍能关联的鸟名和分类。保留当前识别任务、勾选和鸟框位置。恢复前会自动备份，不改原片。`,async()=>{
    await command('record_tools',{operation:'restore',name:snapshot.value});await loadRecordTools();showToast('人工标注已恢复，可撤销');
  });
};
$('undoGpsBatch').onclick=()=>{
  const batch=$('gpsUndoBatch').selectedOptions[0];
  askReview('撤销这批定位',`即将修改原片（${batch.text}）。仅移除这批由羽迹写入的 GPS，保留鸟名。发现文件已被修改时停止整批操作。`,async()=>{
    await command('undo_gps',{batch:batch.value});$('workspaceTools').close();
  });
};
$('clearPreviewCache').onclick=guarded(async()=>{
  clearTimeout(prefetchTimer);$('clearPreviewCache').disabled=true;$('cacheUsage').textContent='正在释放预览…';
  try{await images.suspend();await command('cache_tools',{clear:true});await loadRecordTools();showToast('预览缓存已清理；标注、识别结果及照片保留');}
  finally{images.resume();$('clearPreviewCache').disabled=false;if(page==='birds')fillThumbnails($('birdList'));}
});
$('syncLightroom').onclick=guarded(async()=>{await command('sync_lightroom');images.clear();$('workspaceTools').close();});
$('getLightroomPlugin').onclick=guarded(async()=>{const result=await rpc('plugin_export');if(result?.path)showToast('插件已导出到 '+result.path);});

// Cross-library browsing is read-only. Opening a library returns to its normal editing workflow.
let sourceMapState=null,lastVersionKey='';
const updateAtlas=atlas.update.bind(atlas);
atlas.update=(next,force=false)=>{
  sourceMapState=next;
  const versionKey=JSON.stringify(next.groups.map(g=>[g.id,g.versions,g.preferred_version]));
  if(versionKey!==lastVersionKey){images.clear();lastVersionKey=versionKey;}
  const all=$('mapLibraryScope').value==='all';
  if(all)libraryMap.update(next,force);else updateAtlas(next,force);
  $('libraryPager').hidden=!all;
  ['mapBatchPresence','mapSelectVisible','mapClearSelection','mapAddTracks','mapShowTracks'].forEach(id=>$(id).disabled=!!all||next.job.busy);
  if($('mapPresence'))$('mapPresence').disabled=!!all||next.job.busy;
};
$('mapLibraryScope').onchange=guarded(async()=>{
  const query=$('mapSearch').value;
  libraryMap.ticket++;libraryMap.focus=null;
  atlas.signature='';atlas.update(state,true);
  $('mapSearch').value=query;atlas.draw(true);
});
const originalDetail=atlas.drawDetail.bind(atlas);
atlas.drawDetail=()=>{
  originalDetail();
  const group=atlas.state?.groups.find(g=>g.id===atlas.current);
  if(!group)return;
  if(!$('photoExportHistory')){
    const history=document.createElement('details');history.id='photoExportHistory';
    history.innerHTML='<summary>导出记录</summary><div class="export-history-content"></div>';
    $('mapDetail').append(history);
    history.addEventListener('toggle',guarded(async()=>{
      if(!history.open)return;
      const entries=await rpc('export_history',{id:group.id});
      history.lastElementChild.innerHTML=entries.map(r=>`<p><strong>${esc(basename(r.path))}</strong><br>${esc(new Date(r.time).toLocaleString())} · ${esc(r.version)} · ${r.size.join(' × ')}<br><span>${esc(r.path)}</span></p>`).join('')||'<p>尚无文件导出记录</p>';
    }));
  }
  if(group.library_folder&&!$('detailLibrary')){
    const node=document.createElement('p');node.id='detailLibrary';node.className='micro';
    node.textContent=`${group.offline?'离线记录 · ':''}${group.library_folder}`;
    $('mapDetail').querySelector('.map-detail-header').after(node);
    const button=$('mapDetail').querySelector('.map-actions .primary');
    button.dataset.mapAction='open-library';button.textContent='打开所在照片库';button.disabled=group.offline;
    $('mapPresence').disabled=true;
  }
  if(group.versions?.length&&!$('mapVersion')){
    const select=document.createElement('select');select.id='mapVersion';select.setAttribute('aria-label','照片画面版本');
    select.innerHTML='<option value="">原始照片</option>'+group.versions.map(v=>`<option value="${esc(v.id)}">${esc(v.label)}</option>`).join('');
    select.value=atlas.versionChoice?.[group.id]??group.preferred_version??'';
    select.title='切换显示画面；拍摄信息与鸟种记录来自原片，原片鸟框不会套用到编辑版';
    $('mapDetail').querySelector('.map-copy').after(select);
    select.onchange=()=>{atlas.versionChoice??={};atlas.versionChoice[group.id]=select.value;atlas.releaseDetailViewer();atlas.loadDetailPhoto(group.id);};
  }
};
$('mapDetail').addEventListener('click',guarded(async e=>{
  if(e.target.closest('[data-map-action="open-library"]')){
    const group=atlas.state.groups.find(g=>g.id===atlas.current);
    $('mapLibraryScope').value='current';await command('open_recent',{folder:group.library_folder});
  }
}));
atlas.displayId=id=>{
  const group=atlas.state.groups.find(g=>g.id===id),version=atlas.versionChoice?.[id]??group?.preferred_version;
  return version?id+'::version::'+version:id;
};
const atlasImage=atlas.api.image;
atlas.api.image=(id,kind,needed)=>atlasImage(atlas.displayId(id),kind,needed);

$('selectBurst').onclick=()=>{
  const cluster=burstGroups(filtered()).find(ids=>ids.includes(current));
  if(!cluster){showToast('当前照片附近没有检测到连拍组（相邻不超过 3 秒、整组不超过 30 秒）');return;}
  selected=new Set(cluster);target=null;renderBirds(true);showToast(`已选择 ${cluster.length} 张用于批量标注，上传勾选不变`);
};
const compareViewers=[];let linking=false,compareTicket=0;
function syncCompare(index){
  if(linking||!$('compareLinked').checked)return;
  const a=compareViewers[index],b=compareViewers[1-index];if(!a?.meta||!b?.meta)return;
  linking=true;
  const center=a.normalized(a.w/2,a.h/2);
  b.scale=a.scale;b.x=b.w/2-center[0]*b.meta.width*b.scale;b.y=b.h/2-center[1]*b.meta.height*b.scale;
  b.fitOnResize=false;b.draw();linking=false;
}
async function compareLoad(index){
  const select=$(index?'compareRightPhoto':'compareLeftPhoto'),id=select.value;
  const viewer=compareViewers[index],ticket=compareTicket;viewer.clear();
  const data=await fetchImage(id,'full',()=>$('compareDialog').open&&ticket===compareTicket&&select.value===id);
  if(data&&ticket===compareTicket){await viewer.setImage(data,id);syncCompare(index);}
}
$('comparePhotos').onclick=guarded(async()=>{
  const list=filtered();if(list.length<2)throw new Error('至少需要两张照片');
  const options=list.map(g=>`<option value="${g.id}">${esc(basename(g.name))}</option>`).join('');
  $('compareLeftPhoto').innerHTML=options;$('compareRightPhoto').innerHTML=options;
  const picked=list.filter(g=>selected.has(g.id));
  $('compareLeftPhoto').value=current||list[0].id;
  $('compareRightPhoto').value=picked.find(g=>g.id!==$('compareLeftPhoto').value)?.id||list.find(g=>g.id!==$('compareLeftPhoto').value).id;
  $('compareDialog').showModal();compareTicket++;
  for(let i=0;i<2;i++)if(!compareViewers[i]){
    const v=new PhotoViewer($(i?'compareRight':'compareLeft'),{snapActual:true,zoomLabel:i?'compareRightScale':'compareLeftScale'});
    compareViewers[i]=v;v.editable=false;v.setMode('pan');
    const draw=v.draw.bind(v);v.draw=()=>{draw();syncCompare(i);};
  }
  compareViewers.forEach(v=>v.resize());await Promise.all([compareLoad(0),compareLoad(1)]);
});
for(const [index,id] of ['compareLeftPhoto','compareRightPhoto'].entries())$(id).onchange=guarded(()=>compareLoad(index));
$('compareDialog').addEventListener('close',()=>{compareTicket++;compareViewers.forEach(v=>v.clear());});
$('compareFit').onclick=()=>{linking=true;compareViewers.forEach(v=>v.fit());linking=false;};
$('compareActual').onclick=()=>compareViewers.forEach(v=>v.zoomTo(1/(window.devicePixelRatio||1)));

let calibratedOffset=null;
$('calibrationButton').onclick=()=>{
  $('calibrationPhoto').innerHTML=state.groups.map(g=>`<option value="${g.id}">${esc(g.name)} · ${esc(g.capture)}</option>`).join('');
  $('calibrationResult').textContent='';$('applyOffset').disabled=true;$('calibrationDialog').showModal();
};
for(const id of ['calibrationPhoto','calibrationTime'])$(id).addEventListener('input',()=>{$('applyOffset').disabled=true;calibratedOffset=null;});
$('calculateOffset').onclick=guarded(async()=>{
  const result=await rpc('calibrate',{id:$('calibrationPhoto').value,reference:$('calibrationTime').value});
  calibratedOffset=result.offset;$('calibrationResult').textContent=`相机时间${result.offset<0?'偏慢':'偏快'} ${Math.abs(result.offset)} 秒`;$('applyOffset').disabled=false;
});
$('applyOffset').onclick=guarded(async()=>{if(calibratedOffset===null)return;await command('configure',{offset:calibratedOffset});$('calibrationDialog').close();showToast('已应用偏移，请重新预览匹配');});
$('gpsReviewOnly').onchange=renderGps;

let gpsContext=null;
const originalGpsDetail=drawGpsDetail;
drawGpsDetail=row=>{
  if(gpsContext){gpsContext.remove();gpsContext=null;}
  if(!row){$('gpsDetail').replaceChildren();return;}
  originalGpsDetail(row);
  const notes=(row.review||[]).filter(text=>text!==row.status);
  if(notes.length){const note=document.createElement('p');note.className='gps-review-note';note.textContent=notes.join(' · ');$('gpsDetail').append(note);}
  if(row.latitude===null)return;
  const container=document.createElement('div');container.id='gpsContext';container.setAttribute('aria-label','照片位置与附近轨迹');$('gpsDetail').append(container);
  gpsContext=L.map(container,{zoomControl:false,attributionControl:false}).setView([row.latitude,row.longitude],16);prepareRouteMap(gpsContext);
  const routes=L.layerGroup().addTo(gpsContext),bounds=L.latLngBounds([[row.latitude,row.longitude]]);
  let nearest=null,best=Infinity;
  for(const layer of state.map_tracks||[])for(const segment of layer.segments){
    if(row.source&&routeSource(layer)!==row.source)continue;
    for(let i=0;i<segment.length;i++){
      const distance=(segment[i][0]-row.latitude)**2+(segment[i][1]-row.longitude)**2;
      if(distance<best){best=distance;nearest=segment.slice(Math.max(0,i-10),i+11);}
    }
  }
  if(nearest){addMapRoute(routes,{segments:[nearest]},0);nearest.forEach(p=>bounds.extend(p));}
  L.circleMarker([row.latitude,row.longitude],{radius:6,color:'#fff',fillColor:'#347e71',fillOpacity:1,weight:2}).addTo(gpsContext);
  gpsContext.fitBounds(bounds,{maxZoom:17,padding:[18,18],animate:false});
};

const pageScroll=new Map(),originalGo=go;
go=async(next,mode=null)=>{
  pageScroll.set(page,{bird:$('birdList').scrollTop,gps:$('gpsTableWrap').scrollTop});
  await originalGo(next,mode);
  const saved=pageScroll.get(next);if(saved){$('birdList').scrollTop=saved.bird;$('gpsTableWrap').scrollTop=saved.gps;}
};
const originalSelectPhoto=selectPhoto;let prefetchTimer;
selectPhoto=async(id,event=null)=>{
  clearTimeout(prefetchTimer);
  await originalSelectPhoto(id,event);
  const list=filtered(),next=list[list.findIndex(g=>g.id===id)+1];
  if(next)prefetchTimer=setTimeout(()=>{
    fetchImage(next.id,'view',()=>page==='birds'&&current===id&&!state.job.busy).catch(error=>logUiError('预读下一张 · '+error.message));
  },200);
};
document.addEventListener('keydown',guarded(async e=>{
  if(e.target.matches('input,textarea,select')||document.querySelector('dialog[open]'))return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'){
    e.preventDefault();$(page==='map'?'mapSearch':page==='gps'?'gpsSearch':'birdSearch').focus();
  }
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'&&page!=='birds'&&state.undo){e.preventDefault();await command('undo');}
}));
