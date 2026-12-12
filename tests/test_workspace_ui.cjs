const assert=require('node:assert/strict');
const {burstGroups}=require('../web_ui/virtual_list.js');
const make=(id,seconds)=>({id,capture:`2026:11:11 08:00:${String(seconds).padStart(2,'0')}`});
assert.deepEqual(burstGroups([make('a',0),make('b',2),make('c',6),make('d',9)]),[['a','b'],['c','d']]);
assert.deepEqual(burstGroups([{id:'bad',capture:'未记录'},make('a',0)]),[]);
assert.equal(burstGroups(Array.from({length:20},(_,i)=>make(String(i),i*2)))[0].length,16);
console.log('PASS: burst grouping preserves independent photos and limits group duration');
