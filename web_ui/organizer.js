"use strict";
let albumFolder='',savedAlbums=[],lrPolling=false;
function organizationFilters(){return {favorite:$('filterFavorite').checked,rating:Number($('filterRating').value),review:$('filterReview').value,...(albumFolder?{folder:albumFolder}:{})};}
function mapSearchOptions(){return {query:$('mapSearch').value,category:$('mapCategory').value,date:$('mapDate').value,include_ai:$('mapSearchAi').checked,...organizationFilters(),...($('mapLibraryScope').value==='current'?{folder:state.folder}:{})};}
function matchesOrganization(g){const o=organizationFilters();return (!o.favorite||g.favorite)&&(g.rating||0)>=o.rating&&(!o.review||(o.review==='any'?g.review_flags?.length:g.review_flags?.includes(o.review)));}
const filterPanel=document.createElement('details');filterPanel.className='compact-options';
filterPanel.innerHTML='<summary>高级筛选与相册</summary><div class="organizer-options"><label><input id="filterFavorite" type="checkbox">只看收藏</label><label>最低评级<select id="filterRating"><option value="0">不限</option>'+[1,2,3,4,5].map(n=>`<option value="${n}">${n} 星及以上</option>`).join('')+'</select></label><label>复核状态<select id="filterReview"><option value="">不限</option><option value="any">全部待复核</option><option value="unlabeled">检出鸟，未标注</option><option value="pending">AI 候选待确认</option><option value="disagreement">人工与 AI 有差异</option></select></label><label>智能相册<select id="smartAlbum"><option value="">选择已保存筛选…</option></select></label><div class="button-row"><button class="text-button" id="saveAlbum">保存筛选</button><button class="text-button" id="deleteAlbum" disabled>删除相册</button></div><button class="secondary" id="observationsButton">观察记录汇总</button></div>';
$('mapFilterReset').before(filterPanel);
$('mapFilterReset').onclick=()=>{
  albumFolder='';
  $('smartAlbum').value='';$('deleteAlbum').disabled=true;
  $('filterFavorite').checked=false;$('filterRating').value='0';$('filterReview').value='';
  $('mapCategory').value='all';$('mapDate').value='';$('mapSearchAi').checked=false;
  atlas.updateSpecies();
  $('mapCategory').dispatchEvent(new Event('change'));
};
for(const id of ['filterFavorite','filterRating','filterReview'])$(id).onchange=()=>{atlas.filterCache=null;atlas.draw(true);};
const baseFiltered=atlas.filtered.bind(atlas);
atlas.filtered=()=>libraryMap.enabled?baseFiltered():baseFiltered().filter(matchesOrganization);

const dialogs=document.createElement('div');dialogs.innerHTML=`
<dialog id="albumDialog"><div class="dialog-heading"><h2>保存为智能相册</h2><button class="icon-button" data-dismiss="albumDialog" aria-label="关闭">${icon('close')}</button></div><label class="field">相册名称<input id="albumName" maxlength="60" placeholder="例如：收藏的白鹭"></label><p class="micro">保存当前鸟名、日期、类型、评级及照片库范围；下次打开会显示符合条件的最新照片。</p><div class="dialog-footer"><button class="primary" id="confirmAlbum">保存</button></div></dialog>
<dialog id="observationsDialog" class="wide-dialog"><div class="dialog-heading"><h2>观察记录汇总</h2><button class="icon-button" data-dismiss="observationsDialog" aria-label="关闭">${icon('close')}</button></div><p id="observationsSummary"></p><div class="observations-table"><table><thead><tr><th>日期</th><th>已确认鸟种</th><th>关联轨迹</th><th>照片组</th><th>有位置</th></tr></thead><tbody id="observationsRows"></tbody></table></div><p class="micro">同一照片组可出现多个鸟种。照片组数不能作为鸟只数；未确认 AI 候选不计入。</p><div class="dialog-footer"><button class="secondary" data-observation-format="json">导出 JSON</button><button class="primary" data-observation-format="csv">导出 CSV</button></div></dialog>`;
document.body.append(...dialogs.children);
let observationOptions={};
async function loadAlbums(){
  savedAlbums=await rpc('albums');const selected=$('smartAlbum').value;
  $('smartAlbum').innerHTML='<option value="">选择已保存筛选…</option>'+savedAlbums.map(a=>`<option value="${a.id}">${esc(a.name)}</option>`).join('');
  $('smartAlbum').value=savedAlbums.some(a=>a.id===selected)?selected:'';
  $('deleteAlbum').disabled=!$('smartAlbum').value;
}
$('mapFilters').addEventListener('toggle',guarded(async()=>{if($('mapFilters').open)await loadAlbums();}));
$('saveAlbum').onclick=()=>{$('albumName').value='';$('albumDialog').showModal();$('albumName').focus();};
$('confirmAlbum').onclick=guarded(async()=>{await rpc('albums',{operation:'save',name:$('albumName').value,filters:mapSearchOptions()});await loadAlbums();$('albumDialog').close();showToast('筛选已保存为智能相册');});
$('deleteAlbum').onclick=()=>askReview('删除智能相册','仅删除保存的筛选条件，照片及其记录保留。',async()=>{await rpc('albums',{operation:'delete',id:$('smartAlbum').value});await loadAlbums();});
$('smartAlbum').onchange=guarded(async()=>{
  const album=savedAlbums.find(a=>a.id===$('smartAlbum').value);$('deleteAlbum').disabled=!album;
  if(!album){albumFolder='';atlas.draw(true);return;}
  const f=album.filters;albumFolder=f.folder||'';
  $('mapLibraryScope').value='all';$('mapSearch').value=f.query||'';$('mapCategory').value=f.category||'all';
  if(f.date&&!Array.from($('mapDate').options).some(o=>o.value===f.date))$('mapDate').add(new Option(f.date,f.date));
  $('mapDate').value=f.date||'';$('mapSearchAi').checked=!!f.include_ai;
  $('filterFavorite').checked=!!f.favorite;$('filterRating').value=f.rating||0;$('filterReview').value=f.review||'';
  atlas.update(state,true);$('mapFilters').open=false;
  showToast(album.name+(albumFolder?' · '+basename(albumFolder):' · 全部照片库'));
});
$('mapLibraryScope').addEventListener('change',()=>{albumFolder='';$('smartAlbum').value='';});
$('observationsButton').onclick=guarded(async()=>{
  observationOptions=mapSearchOptions();const data=await rpc('observations',observationOptions);
  $('observationsSummary').textContent=`${data.species} 个已确认鸟种 · ${data.rows.length} 个日期 / 轨迹 / 鸟种条目${data.rows.length>200?' · 预览前 200 条，导出包含全部':''}`;
  $('observationsRows').innerHTML=data.rows.slice(0,200).map(r=>`<tr><td>${esc(r.date)}</td><td>${esc(r.species)}</td><td>${esc(r.route)}</td><td>${r.photos}</td><td>${r.located}</td></tr>`).join('')||'<tr><td colspan="5">当前筛选没有已确认鸟种记录</td></tr>';
  $('observationsDialog').showModal();
});
$('observationsDialog').addEventListener('click',guarded(async e=>{const format=e.target.closest('[data-observation-format]')?.dataset.observationFormat;if(format){const r=await rpc('observations_export',{...observationOptions,format});if(r)showToast(`已导出 ${r.rows} 条汇总`);}}));

const birdExtra=[['review','全部待复核'],['review-unlabeled','检出鸟，未标注'],['review-pending','AI 候选待确认'],['review-disagreement','人工与 AI 有差异'],['favorite','已收藏'],['rated','4 星及以上']];
birdExtra.forEach(([value,label])=>$('birdFilter').add(new Option(label,value)));
const baseBirdFilter=filtered;
filtered=()=>{
  const value=$('birdFilter').value;if(!birdExtra.some(v=>v[0]===value))return baseBirdFilter();
  const query=$('birdSearch').value.trim().toLowerCase();
  return (state?.groups||[]).filter(g=>(!query||(g.name+' '+namesOf(g).join(' ')).toLowerCase().includes(query))&&
    (value==='favorite'?g.favorite:value==='rated'?(g.rating||0)>=4:value==='review'?g.review_flags?.length:g.review_flags?.includes(value.slice(7))));
};
const reviewControls=document.createElement('div');reviewControls.className='review-controls';
reviewControls.innerHTML='<label title="在复核筛选中，当前照片完成复核后自动切换"><input id="reviewAutoNext" type="checkbox" checked>确认后下一张</label><button class="text-button" id="reviewNext">下一张待复核</button>';
$('birdFilter').after(reviewControls);
function nextReview(id=current,previous=[]){
  const queue=filtered().filter(g=>g.review_flags?.length),after=previous.slice(previous.indexOf(id)+1).find(i=>queue.some(g=>g.id===i)&&i!==id);
  const next=after||queue.find(g=>g.id!==id)?.id;
  if(next)return selectPhoto(next);showToast('当前筛选中没有下一张照片');
}
$('reviewNext').onclick=guarded(()=>nextReview());
function organizationMarkup(g,scope){return `<div class="photo-organize" data-organize-id="${esc(g.id)}"><button class="text-button ${g.favorite?'is-favorite':''}" data-favorite="${!g.favorite}" aria-pressed="${!!g.favorite}">${icon('heart',16)}${g.favorite?'已收藏':'收藏'}</button><label>${scope}<select data-rating aria-label="照片评级"><option value="0">未评级</option>${[1,2,3,4,5].map(n=>`<option value="${n}" ${g.rating===n?'selected':''}>${'★'.repeat(n)}</option>`).join('')}</select></label></div>`;}
const baseAnnotations=renderAnnotations;
renderAnnotations=(force=false)=>{
  baseAnnotations(force);const g=groupById(current);if(!g)return;
  const old=$('birdOrganization');old?.remove();
  const node=document.createElement('div');node.id='birdOrganization';node.innerHTML=organizationMarkup(g,selected.size>1?'所选照片':'');
  const flags=g.review_flags||[],labels={unlabeled:'检出鸟，尚未标注',pending:'AI 候选待确认',disagreement:'人工与 AI 有差异'};
  if(flags.length)node.innerHTML+=`<div class="review-state">${flags.map(f=>esc(labels[f])).join(' · ')}<div>${flags.includes('disagreement')?'<button class="text-button" data-keep-manual>保留人工判断</button>':''}<button class="text-button" data-no-bird>确认非鸟类</button></div></div>`;
  $('annotationBody').prepend(node);node.querySelectorAll('button,select').forEach(b=>b.disabled=state.job.busy);
};
const baseCommand=command;
command=async(action,payload={})=>{
  const before=current,queue=filtered().map(g=>g.id),review=$('birdFilter').value.startsWith('review');
  const result=await baseCommand(action,payload);
  if(page==='birds'&&review&&$('reviewAutoNext').checked&&['annotate','review_ack','presence'].includes(action)&&current===before&&!filtered().some(g=>g.id===before))await nextReview(before,queue);
  return result;
};
document.addEventListener('click',guarded(async e=>{
  const organize=e.target.closest('[data-organize-id]'),fav=e.target.closest('[data-favorite]');
  if(organize&&fav){const id=organize.dataset.organizeId;await command('organize',{ids:page==='birds'&&selected.size>1?[...selected]:[id],favorite:fav.dataset.favorite==='true'});}
  if(e.target.closest('[data-keep-manual]'))await command('review_ack',{id:current});
  if(e.target.closest('[data-no-bird]'))await command('presence',{ids:[current],value:'nonbird'});
}));
document.addEventListener('change',guarded(async e=>{if(e.target.matches('[data-rating]')){const id=e.target.closest('[data-organize-id]').dataset.organizeId;await command('organize',{ids:page==='birds'&&selected.size>1?[...selected]:[id],rating:Number(e.target.value)});}}));
const detailWithHistory=atlas.drawDetail.bind(atlas);
atlas.drawDetail=()=>{
  detailWithHistory();const g=atlas.state?.groups.find(g=>g.id===atlas.current);if(!g)return;
  $('mapOrganization')?.remove();
  const node=document.createElement('div');node.id='mapOrganization';
  node.innerHTML=g.library_folder?`<p class="micro favorite-indicator ${g.favorite?'is-favorite':''}">${g.favorite?icon('heart',14)+'收藏 · ':''}${g.rating?'★'.repeat(g.rating):'未评级'}</p>`:organizationMarkup(g,'');
  $('mapDetail').querySelector('.map-copy').after(node);node.querySelectorAll('button,select').forEach(b=>b.disabled=state.job.busy);
};

const libraryTools=document.createElement('div');libraryTools.className='tool-section';
libraryTools.innerHTML='<h3>更新照片库</h3><div class="button-row"><button class="secondary" id="refreshLibrary">增量刷新</button><button class="text-button" id="rescanLibrary">完整重读元数据</button></div><p class="micro">增量刷新只重读新增或大小、修改时间变化的文件；外部软件保持这两项不变时，可完整重读。</p>';
$('workspaceTools').querySelector('.tool-section').before(libraryTools);
for(const [id,full] of [['refreshLibrary',false],['rescanLibrary',true]])$(id).onclick=guarded(async()=>{await command('refresh_library',{full});images.clear();$('workspaceTools').close();});
const libraryRefresh=document.createElement('button');libraryRefresh.className='secondary';libraryRefresh.textContent='刷新当前库';
libraryRefresh.onclick=guarded(async()=>{await command('refresh_library');images.clear();$('librariesDialog').close();});$('librariesDialog').querySelector('.dialog-footer').prepend(libraryRefresh);
const listLibraries=renderLibraryList;
renderLibraryList=()=>{
  listLibraries();
  $('libraryList').querySelectorAll('[data-recent]').forEach(button=>{
    const path=state.recent_folders[Number(button.dataset.recent)];if(path===state.folder)return;
    const row=document.createElement('div');row.className='library-choice-row';button.before(row);row.append(button);
    const relink=document.createElement('button');relink.className='text-button';relink.textContent='重新关联…';relink.title='原文件夹移动或盘符变化后，关联包含原记录文件的新位置';relink.disabled=state.job.busy;
    relink.onclick=guarded(async()=>{const result=await rpc('relink_choose',{old:path});if(result)askReview('重新关联照片库',`已核对 ${result.groups} 组照片与原记录。新位置：${result.folder}。保留标注和评级，更新照片库入口。`,async()=>{await command('relink_library',result);$('librariesDialog').close();});});row.append(relink);
  });
};
const lrSection=$('syncLightroom').closest('.tool-section'),lrRow=document.createElement('div');lrRow.className='lr-state';
lrRow.innerHTML='<label><input id="lightroomAuto" type="checkbox" checked>自动接收插件导出的更新</label><p id="lightroomState" class="micro"></p>';lrSection.append(lrRow);
async function showLightroomStatus(){const r=await rpc('lightroom_status');$('lightroomAuto').checked=r.automatic;$('lightroomState').textContent=`${r.versions} 个已接收版本${r.last?' · 最近接收 '+new Date(r.last).toLocaleString():' · 等待插件导出'}。未导出的 Lightroom 调整不会同步。`;}
$('workspaceTools').addEventListener('toggle',guarded(async()=>{if($('workspaceTools').open)await showLightroomStatus();}));
$('lightroomAuto').onchange=guarded(async()=>{await rpc('lightroom_status',{automatic:$('lightroomAuto').checked});});
setInterval(async()=>{
  if(lrPolling||document.hidden||!state?.folder||state.job.busy||document.querySelector('dialog[open]'))return;lrPolling=true;
  try{const r=await rpc('poll_lightroom');if(r.changed){await refresh();showToast('检测到 Lightroom 导出更新，正在接收');}}
  catch(e){logUiError('Lightroom 自动接收 · '+e.message);}finally{lrPolling=false;}
},15000);

// Keep only the visible large canvas decoded. The detail view is reloaded on return.
const openLarge=atlas.openPhoto.bind(atlas),loadSmall=atlas.loadDetailPhoto.bind(atlas);
atlas.loadDetailPhoto=id=>$('mapLightbox').open?Promise.resolve():loadSmall(id);
atlas.openPhoto=async id=>{atlas.releaseDetailViewer();await openLarge(id);};
$('mapLightbox').addEventListener('close',()=>{if(atlas.current&&atlas.visible())atlas.loadDetailPhoto(atlas.current);});
$('compareDialog').addEventListener('close',()=>{if(page==='birds'&&current)selectPhoto(current,{preserveSelection:true}).catch(e=>showToast(e.message));});
$('comparePhotos').addEventListener('click',()=>{if(filtered().length>=2)viewer.clear();});
