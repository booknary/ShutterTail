"use strict";
class PhotoImageQueue {
  constructor(load) { this.load=load;this.cache=new Map();this.pending=new Map();this.queue=[];this.workers=0;this.epoch=0;this.suspended=false;this.waiters=[]; }
  request(id,kind='thumb',needed=()=>true) {
    if(this.suspended)return Promise.resolve(null);
    const key=id+':'+kind;
    if(this.cache.has(key)){
      const item=this.cache.get(key);this.cache.delete(key);this.cache.set(key,item);
      return Promise.resolve(item);
    }
    const consumer={needed};
    const promise=new Promise((resolve,reject)=>Object.assign(consumer,{resolve,reject}));
    let item=this.pending.get(key);
    if(item)item.consumers.push(consumer);
    else{
      item={id,kind,key,epoch:this.epoch,consumers:[consumer]};this.pending.set(key,item);
      this.queue[kind==='thumb'?'push':'unshift'](item);this.pump();
    }
    return promise;
  }
  pump() {
    while(this.workers<2&&this.queue.length){
      const item=this.queue.shift();
      if(item.epoch!==this.epoch || !item.consumers.some(c=>c.needed())){
        if(this.pending.get(item.key)===item)this.pending.delete(item.key);
        item.consumers.forEach(c=>c.resolve(null));continue;
      }
      this.workers++;
      this.load(item.id,item.kind).then(data=>{
        const live=item.epoch===this.epoch;
        // Local files are validated by the backend on each new request. Never retain stale URLs.
        if(live&&data.transport!=='local'){
          this.cache.set(item.key,data);this.trim(item.kind);
        }
        item.consumers.forEach(c=>c.resolve(live&&c.needed()?data:null));
      }).catch(error=>item.consumers.forEach(c=>item.epoch===this.epoch&&c.needed()?c.reject(error):c.resolve(null)))
        .finally(()=>{if(this.pending.get(item.key)===item)this.pending.delete(item.key);this.workers--;this.pump();if(!this.workers)this.waiters.splice(0).forEach(done=>done());});
    }
  }
  trim(kind) {
    const limits={thumb:[160,16*1024*1024],view:[3,32*1024*1024],full:[1,64*1024*1024]};
    const keys=[...this.cache.keys()].filter(k=>k.endsWith(':'+kind));
    let bytes=keys.reduce((n,k)=>n+this.cache.get(k).url.length*2,0);
    while(keys.length>1&&(keys.length>limits[kind][0]||bytes>limits[kind][1])){
      const key=keys.shift();bytes-=this.cache.get(key).url.length*2;this.cache.delete(key);
    }
  }
  clear() { this.epoch++;this.cache.clear();this.pending.clear();this.pump(); }
  async suspend() { this.suspended=true;this.clear();if(this.workers)await new Promise(resolve=>this.waiters.push(resolve)); }
  resume() { this.suspended=false; }
}
if(typeof module!=='undefined')module.exports=PhotoImageQueue;
