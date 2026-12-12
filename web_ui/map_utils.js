"use strict";
const MapUtils = {
  category(g) { return g.map_category || 'unknown'; },
  names(g) {
    return [...new Set([...(g.labels||[]), ...(g.targets||[]).flatMap(t=>[
      ...(t.manual||[]), ...(t.suggestions||[]).flatMap(s=>(s.candidates||[]).map(c=>c.name))])])];
  },
  searchNames(g, includeSuggestions=false) {
    const names=includeSuggestions?this.names(g):[...(g.labels||[]),...(g.targets||[]).flatMap(t=>t.manual||[])];
    return [...new Set(names.filter(n=>typeof n==='string').flatMap(n=>n.split('|')).map(n=>n.trim()).filter(Boolean))];
  },
  speciesOptions(groups, includeSuggestions=false) {
    const entries=new Map();
    for(const g of groups){
      const seen=new Set();
      for(const name of this.searchNames(g,includeSuggestions)){
        const key=name.toLowerCase();if(seen.has(key))continue;seen.add(key);
        if(!entries.has(key))entries.set(key,{name,count:0});entries.get(key).count++;
      }
    }
    return [...entries.values()].sort((a,b)=>a.name.localeCompare(b.name,'zh-CN'));
  },
  filtered(groups, category, date, query, includeSuggestions=false) {
    query=query.trim().toLowerCase();
    const exactSpecies=!!query&&groups.some(g=>this.searchNames(g,includeSuggestions).some(n=>n.toLowerCase()===query));
    return groups.filter(g=>(category==='all' || category==='birds'&&['bird','candidate'].includes(this.category(g)) || category===this.category(g)) &&
      (!date || (date==='unknown'?!g.map_info?.date:g.map_info?.date===date)) &&
      (!query || (exactSpecies?this.searchNames(g,includeSuggestions).some(n=>n.toLowerCase()===query):
        g.name.toLowerCase().includes(query)||this.searchNames(g,includeSuggestions).some(n=>n.toLowerCase().includes(query)))))
      .sort((a,b)=>(a.map_info?.capture||'~').localeCompare(b.map_info?.capture||'~')||a.name.localeCompare(b.name));
  },
  bounds(groups) {
    const points=groups.map(g=>g.map_info?.gps).filter(Boolean);
    if(!points.length)return null;
    const longitudes=points.map(p=>(p[1]+360)%360).sort((a,b)=>a-b);
    let gap=-1,start=0;
    for(let i=0;i<longitudes.length;i++){
      const next=i+1===longitudes.length?longitudes[0]+360:longitudes[i+1];
      if(next-longitudes[i]>gap){gap=next-longitudes[i];start=next%360;}
    }
    const shifted=longitudes.map(l=>l<start?l+360:l);
    const correction=(Math.min(...shifted)+Math.max(...shifted))/2>180?360:0;
    return [[Math.min(...points.map(p=>p[0])),Math.min(...shifted)-correction],
      [Math.max(...points.map(p=>p[0])),Math.max(...shifted)-correction]];
  },
  clusters(groups, project, radius=48) {
    const cells=new Map(), result=[];
    if(radius===0){
      for(const g of groups){
        const key=g.map_info.gps.join(',');
        if(!cells.has(key))cells.set(key,{...project(g.map_info.gps),groups:[]});
        cells.get(key).groups.push(g);
      }
      return [...cells.values()];
    }
    for(const g of groups){
      const p=project(g.map_info.gps), cx=Math.floor(p.x/radius),cy=Math.floor(p.y/radius);
      let cluster=null;
      let closest=radius;
      for(let x=cx-1;x<=cx+1;x++)for(let y=cy-1;y<=cy+1;y++){
        for(const c of cells.get(x+','+y)||[]){
          const distance=Math.hypot(c.x-p.x,c.y-p.y);
          if(distance<closest){cluster=c;closest=distance;}
        }
      }
      if(!cluster){cluster={x:p.x,y:p.y,groups:[]};result.push(cluster);const key=cx+','+cy;cells.set(key,[...(cells.get(key)||[]),cluster]);}
      cluster.groups.push(g);
    }
    return result;
  },
  exposure(value) {
    if(!(value>0))return '未记录';
    const denominator=Math.round(1/value);
    return value<1&&Math.abs(value*denominator-1)<.0001
      ?'1/'+denominator+' 秒':Number(value.toPrecision(4))+' 秒';
  },
  captureMinute(value) {
    if(!value)return '未记录';
    const match=String(value).match(/^(\d{4})[-:](\d{2})[-:](\d{2})[ T](\d{2}):(\d{2})/);
    return match?`${match[1]}-${match[2]}-${match[3]} ${match[4]}:${match[5]}`:String(value);
  },
  coordinate(value) {
    if(!Number.isFinite(value))return '未记录';
    const rounded=Number(value.toFixed(2));
    return (Object.is(rounded,-0)?0:rounded).toFixed(2)+'°';
  },
  detailText(g) {
    const info=g.map_info||{},known=v=>v===null||v===undefined||v===''?'未记录':String(v);
    const names=this.searchNames(g),suggested=this.searchNames(g,true).filter(n=>!names.includes(n)),match=g.gps_provenance;
    const lines=[`照片：${g.name}`,`拍摄时间：${this.captureMinute(info.capture)}${info.timezone?'（UTC'+info.timezone+'）':''}`,
      `机身：${known(info.camera)}`,`镜头：${known(info.lens)}`,`焦距：${info.focal_length>0?info.focal_length+' mm':'未记录'}`,
      `光圈：${info.aperture>0?'f/'+info.aperture:'未记录'}`,`快门：${this.exposure(info.exposure)}`,`ISO：${known(info.iso)}`,
      `经纬度：${info.gps?'纬度 '+this.coordinate(info.gps[0])+'，经度 '+this.coordinate(info.gps[1]):'未记录'}`,
      `海拔：${Number.isFinite(info.altitude)?info.altitude.toFixed(1)+' m':'未记录'}`,
      `位置来源：${info.gps?(match?'GPX 匹配':'照片 GPS'):'未定位'}`,
      `照片分类：${this.label(g)}`,`鸟种（人工/已确认）：${names.join('、')||'尚无鸟种标注'}`];
    if(suggested.length)lines.push(`AI 候选（未确认）：${suggested.join('、')}`);
    if(info.width&&info.height)lines.push(`尺寸：${info.width} × ${info.height}`);
    if(match)lines.push(`匹配轨迹：${match.track}`,`时间差：${match.delta.toFixed(3)} 秒${match.midpoint?'（等距中点）':''}`);
    if(Number.isFinite(match?.stationary_distance_m))lines.push(`停留匹配：前后点相距 ${match.stationary_distance_m.toFixed(1)} 米`);
    return lines.join('\n');
  },
  label(g) { return {bird:'已确认有鸟',candidate:'疑似有鸟',nonbird:'已确认非鸟类',unknown:g.detection==='未检出鸟'?'未检出 · 待判断':'待判断'}[this.category(g)]; },
};
if(typeof module!=='undefined')module.exports=MapUtils;
