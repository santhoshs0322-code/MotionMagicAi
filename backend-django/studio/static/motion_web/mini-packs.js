'use strict';
(() => {
  const dialog=document.getElementById('mini-packs-dialog');if(!dialog)return;
  const grid=document.getElementById('mini-pack-grid'),panel=document.getElementById('mini-phone-panel'),input=document.getElementById('mini-phone'),error=document.getElementById('mini-error');
  let buy=null,catalog=[],pending=null;
  const label=(tag,value,cls)=>{const node=document.createElement(tag);node.textContent=value;if(cls)node.className=cls;return node;};
  function track(action,pack=''){
    if(window.MotionActivity){window.MotionActivity.track(action,pack);return;}
    const csrf=document.querySelector('meta[name=csrf-token]')?.content||'';
    fetch('/app/activity/',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-CSRFToken':csrf,'Accept':'application/json'},body:JSON.stringify({action,pack})}).catch(()=>{});
  }
  const price=p=>new Intl.NumberFormat(undefined,{style:'currency',currency:p.currency||'INR',minimumFractionDigits:0,maximumFractionDigits:2}).format(p.amount_paise/100);
  function select(pack){
    track('mini_pack_select',pack.id||'');
    if(!buy){location.assign('/app/?page=credits&mini=1');return;}
    dialog.close();buy(pack);
  }
  function render(packs,callback=null){
    buy=callback;catalog=packs.filter(p=>[80,200].includes(p.credits));grid.replaceChildren();
    for(const count of [80,200]){
      const pack=catalog.find(p=>p.credits===count)||{credits:count,amount_paise:0,available:false};
      const card=label('article','','mini-pack-card');
      const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('class','mini-pack-icon');svg.setAttribute('aria-hidden','true');
      const path=document.createElementNS(svg.namespaceURI,'path');path.setAttribute('d','M4 3h16v18H4z M4 16l5-5 4 4 3-3 4 4 M9 7h.01');svg.append(path);
      card.append(svg,label('h3',count===80?'Image Mini':'Image Plus'),label('strong',new Intl.NumberFormat().format(count)),label('p','credits'),label('p',count===80?'A small creative boost':'Room to explore more'));
      const button=label('button',pack.amount_paise>0?((window.MotionI18n?.t(buy?'Get credits':'Sign in to buy')||(buy?'Get credits':'Sign in to buy'))+' · '+price(pack)):'Coming soon');button.type='button';button.disabled=!pack.available;button.onclick=()=>select(pack);card.append(button);grid.append(card);
    }
    window.MotionI18n?.refresh();
  }
  function open(){track('mini_pack_open');pending=null;input.value=document.getElementById('phone')?.value||'';panel.classList.add('hidden');error.textContent='';if(!dialog.open)dialog.showModal();}
  document.getElementById('close-mini-packs').onclick=()=>dialog.close();
  document.querySelectorAll('[data-explore-mini]').forEach(button=>button.onclick=open);
  document.querySelectorAll('[data-pricing-pack]').forEach(link=>link.addEventListener('click',()=>track('pricing_pack_select',link.dataset.pricingPack||'')));
  dialog.addEventListener('click',event=>{if(event.target===dialog){const r=dialog.getBoundingClientRect();if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)dialog.close();}});
  input.addEventListener('keydown',event=>{if(event.key==='Enter'&&pending)select(pending);});
  window.MotionMiniPacks={render,clear(){dialog.close();buy=null;catalog=[];input.value='';pending=null;grid.replaceChildren();}};
  window.addEventListener('motion-language-change',()=>render(catalog,buy));
  const publicData=document.getElementById('mini-public-data');if(publicData)render(JSON.parse(publicData.textContent));
  else render([]);
})();
