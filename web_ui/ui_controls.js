"use strict";

const PhotoSelection = {
  changed(selected, visible, mode) {
    const next = new Set(selected);
    if (mode === 'clear') return new Set();
    for (const id of visible) {
      if (mode === 'invert' && next.has(id)) next.delete(id);
      else next.add(id);
    }
    return next;
  },
  scope(groups, selected, current, scope) {
    if (scope === 'current') return current ? [current] : [];
    if (scope === 'visible') return groups.map(g => g.id);
    return groups.filter(g => selected.has(g.id)).map(g => g.id);
  }
};

function helpButton(text, label='使用说明') {
  return `<button type="button" class="help-button" data-help="${esc(text)}" aria-label="${esc(label)}" aria-expanded="false">?</button>`;
}

function installHelp() {
  const popup=document.createElement('div');
  popup.id='inlineHelp';popup.className='help-popup';popup.role='tooltip';popup.hidden=true;
  const topLayer=typeof popup.showPopover==='function';
  if(topLayer)popup.popover='manual';
  let owner=null,pinned=false,timer;
  const close=()=>{
    clearTimeout(timer);
    if(owner){owner.setAttribute('aria-expanded','false');owner.removeAttribute('aria-describedby');}
    if(topLayer&&popup.matches(':popover-open'))popup.hidePopover();
    owner=null;pinned=false;popup.hidden=true;
  };
  const open=button=>{
    clearTimeout(timer);
    if(owner!==button)close();
    owner=button;
    const dialog=button.closest('dialog'),parent=dialog||document.body;
    if(popup.parentNode!==parent)parent.append(popup);
    popup.classList.toggle('help-inline',!!dialog&&!topLayer);
    popup.textContent=button.dataset.help;popup.hidden=false;
    if(topLayer&&!popup.matches(':popover-open'))popup.showPopover();
    button.setAttribute('aria-expanded','true');button.setAttribute('aria-describedby',popup.id);
    const r=button.getBoundingClientRect(),height=popup.offsetHeight;
    const left=r.left+r.width/2-popup.offsetWidth/2;
    popup.style.left=Math.max(10,Math.min(left,innerWidth-popup.offsetWidth-10))+'px';
    const above=!!dialog&&r.top>=height+12 || r.bottom+height+12>innerHeight;
    popup.style.top=Math.max(10,above?r.top-height-8:r.bottom+8)+'px';
  };
  const leave=()=>{if(!pinned)timer=setTimeout(close,160);};
  document.addEventListener('mouseover',e=>{const button=e.target.closest('[data-help]');if(button&&!pinned)open(button);});
  document.addEventListener('mouseout',e=>{if(e.target.closest('[data-help]'))leave();});
  document.addEventListener('focusin',e=>{if(e.target.matches('[data-help]'))open(e.target);});
  document.addEventListener('focusout',e=>{if(e.target.matches('[data-help]'))leave();});
  document.addEventListener('click',e=>{
    const button=e.target.closest('[data-help]');
    if(button){const wasPinned=owner===button&&pinned;open(button);pinned=!wasPinned;if(wasPinned)close();}
    else if(!popup.contains(e.target))close();
  });
  popup.addEventListener('mouseenter',()=>clearTimeout(timer));popup.addEventListener('mouseleave',leave);
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&owner){close();e.preventDefault();e.stopImmediatePropagation();}},true);
  document.addEventListener('close',close,true);
  window.addEventListener('resize',close);
  document.addEventListener('scroll',e=>{if(!popup.contains(e.target))close();},true);
}

if(typeof module!=='undefined')module.exports=PhotoSelection;
