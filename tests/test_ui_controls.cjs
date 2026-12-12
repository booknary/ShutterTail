const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const Selection=require('../web_ui/ui_controls.js');

const original=new Set(['a','hidden']);
assert.deepEqual([...Selection.changed(original,['a','b'],'all')],['a','hidden','b']);
assert.deepEqual([...Selection.changed(original,['a','b'],'invert')],['hidden','b']);
assert.deepEqual([...Selection.changed(original,['a','b'],'clear')],[]);
assert.deepEqual([...original],['a','hidden']);
assert.deepEqual([...Selection.changed(original,[],'invert')],['a','hidden']);
const groups=[{id:'a',checked:false},{id:'b',checked:true}];
const before=JSON.stringify(groups);
assert.deepEqual(Selection.scope(groups,new Set(['a','hidden']),'b','selected'),['a']);
assert.deepEqual(Selection.scope(groups,new Set(),'b','current'),['b']);
assert.deepEqual(Selection.scope(groups,new Set(),null,'current'),[]);
assert.deepEqual(Selection.scope(groups,new Set(),null,'visible'),['a','b']);
assert.equal(JSON.stringify(groups),before,'Local selection must not change cloud checks');

// Leaving/reopening the map must not treat an emptied filmstrip as already rendered.
const nodes={mapFilmstrip:{dataset:{signature:'old'},replaceChildren(){this.empty=true;}},
  mapDetail:{replaceChildren(){this.empty=true;}}};
const context=vm.createContext({$:id=>nodes[id]});
vm.runInContext(fs.readFileSync('web_ui/photo_map.js','utf8')+'\nthis.Atlas=PhotoAtlas;',context);
const atlas={expand(value){this.expanded=value;},active:true,tileEpoch:0,tileQueue:[1],
  map:{removeLayer(){}},tiles:{},observer:{disconnect(){}},markers:{clearLayers(){}},detailSignature:'old'};
Object.setPrototypeOf(atlas,context.Atlas.prototype);
const detail={observer:{disconnect(){this.done=true;}},clear(){this.empty=true;}};
atlas.detailViewer=detail;
context.Atlas.prototype.hide.call(atlas);
assert.ok(detail.observer.done&&detail.empty&&atlas.detailViewer===null);
assert.equal(nodes.mapFilmstrip.dataset.signature,undefined);
assert.equal(atlas.expanded,false);assert.equal(atlas.active,false);assert.equal(atlas.tileQueue.length,0);
console.log('PASS: local selection/inversion, scope isolation, hidden selections and map re-entry');
