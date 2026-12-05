'use strict';
(() => {
  const address=document.currentScript.dataset.catalog;
  const codes=['en','hi','ta','te'],names={auto:'Automatic',en:'English',hi:'हिन्दी',ta:'தமிழ்',te:'తెలుగు'};
  let catalog=null,frame=0,geo=null;
  const saved=()=>{try{return localStorage.getItem('motion-ui-language')||'auto';}catch(_){return 'auto';}};
  let choice=saved();if(![...codes,'auto'].includes(choice))choice='auto';
  const device=()=>(navigator.languages||[navigator.language]).map(tag=>tag.split('-')[0]).find(code=>codes.includes(code));
  let current=choice==='auto'?(device()||document.documentElement.lang||'en'):choice;
  if(!codes.includes(current))current='en';
  const excluded='script,style,textarea,input,option,code,pre,[data-user-content],#projects,#home-templates,#templates,#preview-media,#preview-title,#account-name,#settings-name,#settings-email,#prompt,#quote-details,#quote-title,#google-button,#toast,#login-error,#payment-error,#orders-error,#projects-error,.language-picker';
  const translate=key=>catalog?.[current]?.[key]||key;
  function refresh(){
    if(!catalog)return;
    const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT),nodes=[];
    while(walker.nextNode())nodes.push(walker.currentNode);
    for(const node of nodes){
      const parent=node.parentElement;if(!parent||parent.closest(excluded)||parent.closest('[data-i18n]'))continue;
      const key=node.textContent.trim();
      if(!Object.prototype.hasOwnProperty.call(catalog.en,key))continue;
      const span=document.createElement('span');span.dataset.i18n=key;span.textContent=translate(key);node.replaceWith(span);
    }
    document.querySelectorAll('[data-i18n]').forEach(node=>{const text=translate(node.dataset.i18n);if(node.textContent!==text)node.textContent=text;});
    document.querySelectorAll('input[placeholder],textarea[placeholder]').forEach(input=>{
      const key=input.dataset.i18nPlaceholder||input.placeholder;
      if(Object.prototype.hasOwnProperty.call(catalog.en,key)){input.dataset.i18nPlaceholder=key;input.placeholder=translate(key);}
    });
    document.querySelectorAll('.language-picker select').forEach(select=>{select.value=choice;select.setAttribute('aria-label',translate('Language'));});
  }
  function picker(){
    const label=document.createElement('label');label.className='language-picker';
    const title=document.createElement('span');title.dataset.i18n='Language';title.textContent=translate('Language');label.append(title);
    const select=document.createElement('select');
    for(const code of ['auto',...codes]){const option=document.createElement('option');option.value=code;option.textContent=names[code];select.append(option);}
    select.value=choice;select.onchange=()=>set(select.value);label.append(select);return label;
  }
  function mount(){
    for(const target of [document.querySelector('.public-header nav'),document.getElementById('page-settings')]){
      if(target&&!target.querySelector('.language-picker'))target.append(picker());
    }
    // Older deployed layouts have no Settings destination yet. Keep the language
    // preference reachable without replacing their navigation or account UI.
    const actions=document.querySelector('#studio .top-actions');
    if(actions&&!document.getElementById('page-settings')&&!document.getElementById('language-settings')){
      actions.closest('.topbar')?.classList.add('language-legacy-topbar');
      const dialog=document.createElement('dialog');dialog.id='language-settings';dialog.className='language-settings';
      const heading=document.createElement('h2');heading.dataset.i18n='Settings';heading.textContent=translate('Settings');
      const close=document.createElement('button');close.type='button';close.dataset.i18n='Close';close.textContent=translate('Close');close.onclick=()=>dialog.close();
      dialog.append(heading,picker(),close);document.body.append(dialog);
      const button=document.createElement('button');button.type='button';button.className='quiet';button.dataset.i18n='Settings';button.textContent=translate('Settings');button.onclick=()=>dialog.showModal();actions.append(button);
    }
  }
  function apply(){document.documentElement.lang=current;mount();refresh();window.dispatchEvent(new CustomEvent('motion-language-change',{detail:{language:current}}));}
  function set(value){
    if(!['auto',...codes].includes(value))return;choice=value;
    try{localStorage.setItem('motion-ui-language',choice);}catch(_){}
    const secure=location.protocol==='https:'?'; Secure':'';
    document.cookie='motion_language='+(choice==='auto'?'':choice)+'; Path=/; Max-Age='+(choice==='auto'?0:31536000)+'; SameSite=Lax'+secure;
    current=choice==='auto'?(device()||geo?.language||'en'):choice;apply();
  }
  window.MotionI18n={refresh,t:translate,get language(){return current;},set};
  fetch(address,{credentials:'same-origin',cache:'force-cache'}).then(r=>{if(!r.ok)throw Error();return r.json();}).then(data=>{catalog=data;apply();new MutationObserver(()=>{if(!frame)frame=requestAnimationFrame(()=>{frame=0;mount();refresh();});}).observe(document.body,{childList:true,subtree:true});}).catch(()=>{mount();});
  fetch('/api/v1/experience',{credentials:'same-origin',cache:'no-store'}).then(r=>r.ok?r.json():null).then(data=>{geo=data;if(choice==='auto'&&!device()&&codes.includes(data?.language)){current=data.language;apply();}}).catch(()=>{});
})();
