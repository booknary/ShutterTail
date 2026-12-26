"use strict";

function birdNameOptions(groups=[], history=[], includeAi=true) {
  const names=new Map();
  const add=(name,confirmed)=>{
    name=String(name||'').split('|')[0].trim();
    if(!name)return;
    const old=names.get(name);
    names.set(name,{name,note:confirmed||old?.note==='已有标注'?'已有标注':'AI 建议 · 未确认'});
  };
  history.forEach(n=>add(n,true));
  for(const g of groups){
    (g.labels||[]).forEach(n=>add(n,true));
    for(const t of g.targets||[]){
      (t.manual||[]).forEach(n=>add(n,true));
      if(includeAi)for(const s of t.suggestions||[])for(const c of s.candidates||[])add(c.name,false);
    }
  }
  return [...names.values()].sort((a,b)=>(a.note===b.note?0:a.note==='已有标注'?-1:1)||a.name.localeCompare(b.name,'zh-CN'));
}

const NameChoices={
  filter(options,value,multiple=false){
    const query=(multiple?value.split(/[,，;；、\n]/).pop():value).trim().toLocaleLowerCase();
    return options.filter(o=>!query||o.name.toLocaleLowerCase().includes(query));
  },
  append(value,name){
    const parts=value.split(/[,，;；、\n]/).map(n=>n.trim());parts.pop();
    return [...new Set([...parts.filter(Boolean),name])].join('，');
  }
};

class NamePicker {
  constructor(providers){
    this.providers=providers;this.owner=null;this.items=[];this.active=-1;
    this.popup=document.createElement('div');this.popup.id='birdNameChoices';
    this.popup.className='name-choices';this.popup.role='listbox';this.popup.hidden=true;
    document.body.append(this.popup);
    document.addEventListener('focusin',e=>{if(this.providers[e.target.id])this.open(e.target);});
    document.addEventListener('input',e=>{if(this.providers[e.target.id])this.open(e.target);});
    document.addEventListener('pointerdown',e=>{
      if(e.target.closest('[data-name-index]'))e.preventDefault();
      else if(!e.target.closest('[data-name-toggle]')&&e.target!==this.owner)this.close();
    });
    document.addEventListener('click',e=>{
      const choice=e.target.closest('[data-name-index]');
      if(choice&&this.popup.contains(choice)){this.choose(Number(choice.dataset.nameIndex));return;}
      const toggle=e.target.closest('[data-name-toggle]');
      if(toggle){const input=document.getElementById(toggle.dataset.nameToggle),wasOpen=this.owner===input;
        if(wasOpen)this.close();else{input.focus();this.open(input,true);}}
    });
    document.addEventListener('keydown',e=>{
      if(e.isComposing||e.keyCode===229)return;
      if(!this.owner&&this.providers[e.target.id]&&['ArrowDown','ArrowUp'].includes(e.key))this.open(e.target);
      if(!this.owner||e.target!==this.owner)return;
      if(e.key==='Escape'){this.close();e.preventDefault();e.stopImmediatePropagation();}
      else if(e.key==='Tab')this.close();
      else if(['ArrowDown','ArrowUp'].includes(e.key)){
        if(this.items.length){this.active=this.active<0?(e.key==='ArrowDown'?0:this.items.length-1):(this.active+(e.key==='ArrowDown'?1:-1)+this.items.length)%this.items.length;this.highlight();}
        e.preventDefault();e.stopImmediatePropagation();
      }else if(e.key==='Enter'&&this.active>=0){this.choose(this.active);e.preventDefault();e.stopImmediatePropagation();}
    },true);
    document.addEventListener('focusout',()=>setTimeout(()=>{if(this.owner&&document.activeElement!==this.owner&&!document.activeElement?.matches('[data-name-toggle]'))this.close();},0));
    document.addEventListener('scroll',e=>{if(!this.popup.contains(e.target))this.close();},true);
    document.addEventListener('close',()=>this.close(),true);
    window.addEventListener('resize',()=>this.close());
  }
  close(){
    if(this.owner){this.owner.setAttribute('aria-expanded','false');this.owner.removeAttribute('aria-activedescendant');}
    this.owner=null;this.active=-1;this.popup.hidden=true;
  }
  open(input,all=false){
    if(input.disabled)return;
    if(this.owner!==input)this.close();
    this.owner=input;this.active=-1;
    input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');
    input.setAttribute('aria-controls',this.popup.id);input.setAttribute('aria-expanded','true');
    input.removeAttribute('aria-activedescendant');
    const annotating=input.id==='speciesInput';
    this.items=NameChoices.filter(this.providers[input.id](),all?'':input.value,annotating).slice(0,100);
    if(annotating&&!all&&!this.items.length){this.close();return;}
    this.popup.replaceChildren();
    if(!this.items.length){const empty=document.createElement('div');empty.className='name-choices-empty';empty.textContent='暂无匹配鸟名，可直接输入';this.popup.append(empty);}
    this.items.forEach((item,i)=>{
      const row=document.createElement('div');row.role='option';row.dataset.nameIndex=i;row.id='birdNameChoice'+i;row.setAttribute('aria-selected','false');
      const name=document.createElement('span'),note=document.createElement('small');name.textContent=item.name;note.textContent=item.note||'';
      row.append(name,note);this.popup.append(row);
    });
    (input.closest('dialog')||document.body).append(this.popup);
    const r=input.parentElement.getBoundingClientRect();
    // Keep the button immediately below the manual name field accessible.
    const above=annotating&&r.top>=80;
    const available=above?r.top-18:Math.max(innerHeight-r.bottom-18,r.top-18,100);
    this.popup.style.width=Math.min(Math.max(r.width,245),innerWidth-24)+'px';
    this.popup.style.maxHeight=Math.min(260,available)+'px';
    this.popup.hidden=false;
    this.popup.style.left=Math.max(12,Math.min(r.left,innerWidth-this.popup.offsetWidth-12))+'px';
    this.popup.style.top=Math.max(12,above||r.bottom+this.popup.offsetHeight+8>innerHeight?r.top-this.popup.offsetHeight-6:r.bottom+6)+'px';
  }
  highlight(){
    [...this.popup.children].forEach((row,i)=>row.setAttribute('aria-selected',String(i===this.active)));
    const row=this.popup.children[this.active];
    if(row){this.owner.setAttribute('aria-activedescendant',row.id);row.scrollIntoView({block:'nearest'});}
  }
  choose(index){
    const item=this.items[index],input=this.owner;if(!item||!input)return;
    input.value=input.id==='speciesInput'?NameChoices.append(input.value,item.name):item.name;
    input.dispatchEvent(new Event('input',{bubbles:true}));this.close();input.focus();
  }
}

if(typeof module!=='undefined')module.exports={birdNameOptions,NameChoices};
