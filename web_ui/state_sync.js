"use strict";
function mergeDesktopState(state, reply) {
  if(reply.unchanged)return state;
  if(!reply.delta)return reply;
  if(!state || reply.base!==state.revision)throw new Error('界面版本已变化，请重新同步');
  const {delta,base,group_changes,group_order,...fields}=reply;
  const result={...state,...fields};
  if(group_order){
    const groups=new Map(state.groups.map(g=>[g.id,g]));
    for(const g of group_changes)groups.set(g.id,g);
    result.groups=group_order.map(id=>groups.get(id));
  }
  return result;
}
if(typeof module!=='undefined')module.exports=mergeDesktopState;
