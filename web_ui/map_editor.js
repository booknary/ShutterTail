"use strict";
class MapCropEditor {
  constructor(atlas){
    this.atlas=atlas;
    $('mapEditToggle').onclick=()=>this.setActive($('mapEditTools').hidden);
    $('mapCropClear').onclick=()=>this.setBox(null);
    this.preferences={};
    $('mapCropRatio').onchange=()=>{
      const v=$('mapCropRatio').value;
      this.viewer.cropRatio=v==='free'?null:v==='original'?this.viewer.meta.width/this.viewer.meta.height:Number(v);
      if(this.box&&this.viewer.cropRatio)this.setBox(this.viewer.constrainCrop(this.box));
      this.savePreferences();
    };
    $('mapMarkSpecies').onchange=()=>this.savePreferences();
    $('mapMarkLocation').onchange=()=>this.updateLocationNotice();
    $('mapHideLocation').onclick=()=>{
      $('mapExportProof').close();
      $('mapMarkLocation').checked=false;
      this.updateLocationNotice();
      this.output('preview');
    };
    for(const button of document.querySelectorAll('[data-export]'))
      button.onclick=()=>this.output(button.dataset.export);
    $('mapExportProof').addEventListener('close',()=>{
      if(!$('mapExportProof').open)$('mapProofImage').removeAttribute('src');
    });
    $('mapLightbox').addEventListener('cancel',e=>{
      if(!$('mapEditTools').hidden){e.preventDefault();this.setActive(false);}
    });
  }
  get viewer(){return this.atlas.largeViewer;}
  reset(){
    this.request=null;
    if($('mapExportProof').open)$('mapExportProof').close();
    $('mapEditToggle').disabled=true;
    this.setActive(false);
  }
  setActive(active){
    if(active&&!this.viewer?.image)return;
    $('mapEditTools').hidden=!active;
    $('mapLightbox').classList.toggle('editing',active);
    $('mapEditToggle').setAttribute('aria-expanded',String(active));
    $('mapEditToggle').textContent=active?'结束编辑':'裁切与导出';
    $('mapViewerHint').textContent=active?'拖动框选 · Alt 拖动平移':'滚轮缩放 · 拖动平移';
    if(this.viewer){this.viewer.drag=null;this.viewer.setMode(active?'crop':'pan');this.viewer.resize();}
    this.setBox(null);
    // Never carry permission to print precise coordinates into another edit.
    $('mapMarkLocation').checked=false;
    $('mapMarkSpecies').checked=false;
    this.updateLocationNotice();
    if(active){
      this.preferences=this.atlas.state.export_options||this.preferences;
      $('mapMarkSpecies').checked=!!this.preferences.mapMarkSpecies;
      const group=this.atlas.state.groups.find(g=>g.id===this.atlas.lightboxId);
      const edited=(this.atlas.displayId?.(this.atlas.lightboxId)||'').includes('::version::');
      $('mapMarkLocation').disabled=!group?.map_info?.gps;
      $('mapMarkSpecies').disabled=!group||!MapUtils.searchNames(edited?{labels:group.labels}:group).length;
      $('mapMarkLocation').parentElement.title=$('mapMarkLocation').disabled?'照片没有坐标':'本次编辑会把经纬度及已有海拔印到照片上。再次打开编辑时默认关闭。';
      $('mapMarkSpecies').parentElement.title=edited?'编辑版使用照片级鸟名，原片逐框标注不套用到裁切画面':$('mapMarkSpecies').disabled?'照片尚无已确认的鸟种':'使用人工标注或已确认的鸟名';
      if($('mapMarkSpecies').disabled)$('mapMarkSpecies').checked=false;
      $('mapCropRatio').value=this.preferences.ratio||'free';$('mapCropRatio').onchange();
    }
    this.request=null;this.busy(false);
  }
  updateLocationNotice(){
    $('mapLocationNotice').hidden=!$('mapMarkLocation').checked;
  }
  savePreferences(){
    const species=$('mapMarkSpecies');
    this.preferences={ratio:$('mapCropRatio').value,mapMarkLocation:false,mapMarkSpecies:species.disabled?!!this.preferences.mapMarkSpecies:species.checked};
    this.atlas.state.export_options=this.preferences;
    this.atlas.api.rpc('export_options',this.preferences).catch(error=>this.atlas.api.notify(error.message));
  }
  setBox(box){
    this.box=box;
    this.viewer?.setTargets(box?[{id:'crop',box}]:[],box?'crop':null);
    const m=this.viewer?.meta;
    $('mapCropSize').textContent=box&&m
      ?`选区 ${Math.round(box[2]*m.width)-Math.round(box[0]*m.width)} × ${Math.round(box[3]*m.height)-Math.round(box[1]*m.height)}`
      :'整张照片';
    $('mapCropClear').disabled=!box;
    $('mapExportStatus').textContent='';
  }
  busy(value){
    for(const button of document.querySelectorAll('[data-export]'))button.disabled=value;
    $('mapEditTools').setAttribute('aria-busy',String(value));
  }
  async output(destination){
    if(this.request||$('mapEditTools').hidden||!this.viewer?.image)return;
    const request={location:$('mapMarkLocation').checked};this.request=request;this.busy(true);
    const status=$('mapExportStatus');
    status.textContent=destination==='file'?'选择保存位置…':'正在生成图片…';
    try{
      const result=await this.atlas.api.rpc('map_export',{id:this.atlas.displayId?.(this.atlas.lightboxId)||this.atlas.lightboxId,folder:this.atlas.state.folder,
        box:this.box&&[...this.box],species:$('mapMarkSpecies').checked,location:request.location,destination});
      if(this.request!==request)return;
      if(result.cancelled){status.textContent='已取消保存';return;}
      if(destination==='preview'){
        $('mapProofImage').src=result.url;
        $('mapProofSize').textContent=`${result.width} × ${result.height} 像素`+(request.location?' · 含精确坐标':'');
        $('mapHideLocation').hidden=!request.location;
        $('mapExportProof').showModal();status.textContent='';
      }else{
        status.textContent=destination==='file'?'已保存 '+basename(result.path):'图片已复制，可直接粘贴';
        if(result.warning)status.textContent=result.warning;
        status.title=result.path||'';
      }
    }catch(error){if(this.request===request)status.textContent=error.message;}
    finally{if(this.request===request){this.request=null;this.busy(false);}}
  }
}
