const assert=require('node:assert/strict');
const map=require('../web_ui/map_utils.js');
const groups=[
  {id:'pair',name:'a.JPG',map_category:'candidate',map_info:{gps:[30,120],date:'2026-09-13',capture:'2026-09-13 06:50'},labels:[],targets:[]},
  {id:'burst',name:'b.JPG',map_category:'bird',map_info:{gps:[30,120],date:'2026-09-13',capture:'2026-09-13 06:51'},labels:['白鹭'],targets:[]},
  {id:'scene',name:'c.JPG',map_category:'nonbird',map_info:{gps:[31,121],date:'2026-09-14'},labels:[],targets:[]},
  {id:'missing',name:'d.JPG',map_category:'unknown',map_info:{},labels:[],targets:[]}
];
assert.equal(map.filtered(groups,'birds','','').length,2);
assert.equal(map.filtered(groups,'nonbird','','').length,1);
assert.equal(map.filtered(groups,'unknown','','').length,1);
assert.equal(map.filtered(groups,'all','2026-09-13','').length,2);
assert.equal(map.filtered(groups,'all','unknown','').length,1);
assert.equal(map.filtered(groups,'all','','白鹭')[0].id,'burst');
assert.equal(map.clusters(groups.slice(0,3),p=>({x:p[0]*1000,y:p[1]*1000})).length,2);
assert.equal(map.clusters(groups.slice(0,2),p=>({x:0,y:0}))[0].groups.length,2);
const projection=p=>({x:(p[0]-30)*40,y:0});
assert.equal(map.clusters(groups.slice(0,3),projection,0).length,2);
assert.equal(map.clusters(groups.slice(0,3),projection,24).length,2);
assert.equal(map.clusters(groups.slice(0,3),projection,48).length,1);
const bounds=map.bounds([{map_info:{gps:[10,179]}},{map_info:{gps:[11,-179]}}]);
assert.equal(bounds[1][1]-bounds[0][1],2);
assert.equal(map.exposure(.00125),'1/800 秒');assert.equal(map.exposure(2.5),'2.5 秒');
assert.equal(map.exposure(.8),'0.8 秒');assert.equal(map.exposure(.4),'0.4 秒');
assert.equal(map.exposure(null),'未记录');assert.equal(map.bounds([]),null);
assert.equal(map.label({...groups[3],detection:'未检出鸟'}),'未检出 · 待判断');
assert.equal(map.captureMinute('2026-09-13 06:50:40.778'),'2026-09-13 06:50');
assert.equal(map.captureMinute('2026:09:13 23:59:59'),'2026-09-13 23:59');
assert.equal(map.captureMinute(''),'未记录');
assert.equal(map.coordinate(-.0001),'0.00°');
assert.equal(map.coordinate(-33.865143),'-33.87°');
const detail={...groups[0],map_info:{...groups[0].map_info,capture:'2026-09-13 06:50:40.778',gps:[30.416224,114.573741],
  camera:'Sony ILCE-7CR',lens:'E 70-350mm',focal_length:350,aperture:6.7,exposure:1/640,iso:160,timezone:'+08:00'}};
const copy=map.detailText(detail);
assert.ok(copy.includes('机身：Sony ILCE-7CR')&&copy.includes('镜头：E 70-350mm')&&copy.includes('焦距：350 mm'));
assert.ok(copy.includes('06:50（UTC+08:00）')&&!copy.includes('40.778'));
assert.ok(copy.includes('纬度 30.42°，经度 114.57°'));
assert.ok(!copy.includes('地名'));
assert.deepEqual(detail.map_info.gps,[30.416224,114.573741]);
assert.ok(map.detailText(groups[3]).includes('经纬度：未记录'));
const named=[
  {...groups[0],id:'mixed',labels:['白鹭','翠鸟'],targets:[{manual:['白鹭'],suggestions:[]}]},
  {...groups[1],id:'great',labels:['大白鹭']},
  {...groups[2],id:'suggested',labels:[],targets:[{manual:[],suggestions:[{candidates:[{name:'白鹭|Little Egret'}]}]}]},
  {...groups[3],id:'without-gps',labels:[],targets:[{manual:['白鹭'],suggestions:[]}]}
];
assert.deepEqual(new Set(map.filtered(named,'all','',' 白鹭 ').map(g=>g.id)),new Set(['mixed','without-gps']));
assert.deepEqual(new Set(map.filtered(named,'all','','鹭').map(g=>g.id)),new Set(['mixed','great','without-gps']));
assert.deepEqual(new Set(map.filtered(named,'all','','白鹭',true).map(g=>g.id)),new Set(['mixed','suggested','without-gps']));
assert.equal(map.filtered(named,'all','','little egret',true)[0].id,'suggested');
assert.equal(map.filtered(named,'all','','little egret').length,0);
assert.equal(map.filtered(named,'all','2026-09-13','白鹭').length,1);
assert.equal(map.filtered(named,'all','','没有这个鸟种').length,0);
assert.equal(map.filtered(named,'all','','a.JPG')[0].id,'mixed');
assert.equal(map.filtered(named,'all','','').length,4);
assert.equal(map.speciesOptions(named).find(n=>n.name==='白鹭').count,2);
assert.equal(map.speciesOptions(named,true).find(n=>n.name==='白鹭').count,3);
console.log('Bird-name exact/partial search, manual/AI scope, multi-species groups and missing GPS passed.');
console.log('Photo map filters, clustering, dateline bounds and exposure formatting passed.');
