'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const planTier=$('video-studio-dialog')?.dataset.plan || '';
  const planLabel=$('video-studio-dialog')?.dataset.planName || '';
  const memoryStore=new Map();
  const savedStore={getItem(key){try{return sessionStorage.getItem(key)||memoryStore.get(key)||null;}catch(_){return memoryStore.get(key)||null;}},setItem(key,value){memoryStore.set(key,value);try{sessionStorage.setItem(key,value);}catch(_){}},removeItem(key){memoryStore.delete(key);try{sessionStorage.removeItem(key);}catch(_){}}};
  const state = {user:null, csrf:document.querySelector('meta[name=csrf-token]').content, page:'home', mode:'photo',
    rates:[], templates:[], banners:[], homeCategory:'All', photos:[], video:null, videoChoice:0, videoChecking:false, urls:[], jobs:new Map(), filter:'all', next:null,
    startedJob:null, quote:null, recovery:null, accountDeleting:false, busy:false, createRun:0, epoch:0, requests:new Set(), submission:null, packs:[], paymentBusy:false};
  const labels = {photo:'Image to Video',text:'Text to Video',image:'Create Image',story:'Continue Story',long:'Long Story'};
  const isImageMode=()=>state.mode==='image'||state.mode==='photo-tool';
  let pollTimer, toastTimer, uploadRequest, bannerTimer, packsRun=0, bannerRun=0, bannerView=null;
  const templateCardCache=new Map();
  const activeStates = new Set(['queued','submitting','running','uncertain']);
  const text = (tag,value,cls) => {const node=document.createElement(tag);node.textContent=value;if(cls)node.className=cls;return node;};
  const button = (value,action,cls='quiet') => {const node=text('button',value,cls);node.type='button';node.onclick=action;return node;};
  const money = (amount,currency="INR") => new Intl.NumberFormat(undefined,{style:'currency',currency,maximumFractionDigits:2}).format(amount/100);
  function toast(message){$('toast').textContent=message;$('toast').classList.remove('hidden');clearTimeout(toastTimer);toastTimer=setTimeout(()=>$('toast').classList.add('hidden'),6500);}
  async function api(path,options={}) {
    const address=new URL(path,location.origin);
    if(address.origin!==location.origin)throw Error('Invalid application address.');
    const controller=new AbortController(), epoch=state.epoch;
    const abortFromCaller=()=>controller.abort();
    if(options.signal){if(options.signal.aborted)controller.abort();else options.signal.addEventListener('abort',abortFromCaller,{once:true});}
    state.requests.add(controller);
    const timer=setTimeout(()=>controller.abort(),path==='/api/v2/video-studio/templates/analyze'?35000:25000);
    try {
      const response=await fetch(address,{...options,credentials:'same-origin',signal:controller.signal,
        headers:{'Accept':'application/json',...(options.body?{'Content-Type':'application/json'}:{}),'X-CSRFToken':state.csrf,...(state.user?{'X-Motion-Account':state.user.id}:{}),...options.headers}});
      const data=await response.json().catch(()=>({message:'The server could not complete this request.'}));
      if(epoch!==state.epoch)throw new DOMException('Account changed','AbortError');
      if(!response.ok||data.ok===false){if(response.status===401&&state.user){forgetAccount();queueMicrotask(initialize);throw new DOMException('Session changed','AbortError');}if(response.status===402&&data.code==='plan_limit'&&planTier){
        document.dispatchEvent(new CustomEvent('motion-plan-limit',{detail:data.message}));
      }
      const error=Error(data.message||'Please try again.');error.status=response.status;error.code=data.code;error.recovery=data;throw error;}
      return data;
    } finally {clearTimeout(timer);state.requests.delete(controller);options.signal?.removeEventListener('abort',abortFromCaller);}
  }
  window.MotionActivity={track(action,pack=''){return api('/app/activity/',{method:'POST',body:JSON.stringify({action,pack})}).catch(()=>{});}};
  function forgetAccount(){document.querySelector('.plan-upgrade')?.close();clearCheckoutPhone();window.MotionMiniPacks?.clear();
    $('video-studio-content')?.replaceChildren();
    clearJobNotices();
    delete document.body.dataset.authenticated;
    if(state.user)savedStore.removeItem('motion-web-purchase:'+state.user.id);clearTimeout(toastTimer);$('toast').textContent='';$('toast').classList.add('hidden');
    $('settings-name').textContent='';$('settings-email').textContent='';
    state.mode='photo';state.photoToolRateId=null;state.photoToolPrompt='';state.filter='all';state.templateReferenceRequired=false;for(const select of ['model','quality','ratio','duration'])$(select).replaceChildren();$('sound').checked=false;$('credit-count').textContent='?';
    templateCardCache.clear();$('templates').replaceChildren();$('home-templates').replaceChildren();
    state.rates=[];$('page-photo-tools').replaceChildren();
    state.epoch++;state.createRun++;for(const request of state.requests)request.abort();state.requests.clear();
    clearSharing();
    uploadRequest?.abort();uploadRequest=null;clearTimeout(pollTimer);stopHomeBanners(true);
    for(const url of state.urls)URL.revokeObjectURL(url);state.urls=[];
    state.user=null;state.startedJob=null;state.recovery=null;state.accountDeleting=false;state.photos=[];state.video=null;state.videoChoice++;state.videoChecking=false;state.jobs.clear();state.submission=null;state.quote=null;
    setBusy(false);state.paymentBusy=false;state.packs=[];state.miniOpened=false;state.next=null;
    $('prompt').value='';promptCount();$('photos').value='';$('video').value='';$('phone').value='';
    $('projects').replaceChildren();$('home-active-generations')?.replaceChildren();$('home-active-generations')?.classList.add('hidden');state.homeCategory='All';$('orders').replaceChildren();$('media-previews').replaceChildren();
    $('preview-media').replaceChildren();$('create-error').textContent='';$('payment-error').textContent='';
    $('recover-create').classList.add('hidden');$('generation-progress').classList.add('hidden');
    for(const dialog of document.querySelectorAll('dialog'))if(dialog.open)dialog.close();
    $('studio').classList.add('hidden');
  }
  async function initialize(){
    try {
      const config=await api('/app/session/');state.csrf=config.csrf;
      $('startup').classList.add('hidden');
      if(config.user){state.user=config.user;await enterStudio();return;}
      $('login').classList.remove('hidden');
      if(!config.google_client_id){$('login-error').textContent='Google sign-in is not enabled on this server yet.';return;}
      const started=Date.now();
      const show=()=>{
        if(!window.google?.accounts?.id){if(Date.now()-started<12000)setTimeout(show,200);else $('login-error').textContent='Google sign-in could not load. Check your connection and reload.';return;}
        google.accounts.id.initialize({client_id:config.google_client_id,nonce:config.nonce,ux_mode:'popup',auto_select:false,
          callback:async result=>{
            $('login-error').textContent='';
            try {const data=await api('/app/login/',{method:'POST',body:JSON.stringify({credential:result.credential})});
              state.user=data.user;state.csrf=data.csrf;await enterStudio();}
            catch(error){handleLoginError(error);}
          }});
        $('google-button').replaceChildren();
        google.accounts.id.renderButton($('google-button'),{theme:'outline',size:'large',shape:'pill',width:Math.max(200,Math.min(400,Math.floor($('google-button').clientWidth||320))),text:'continue_with',locale:document.documentElement.lang||'en'});
      };show();
    } catch(error){$('startup').classList.add('hidden');$('login').classList.remove('hidden');$('login-error').textContent=error.message;}
  }
  function handleLoginError(error){
    $('deleted-account-support').classList.toggle('hidden',error.code!=='account_deleted');
    if(error.code==='account_restore_required'&&typeof error.recovery.restore_token==='string'&&error.recovery.restore_token.length<=4096){
      state.recovery=error.recovery.restore_token;
      $('restore-account-detail').textContent=error.recovery.late_restore_allowed?'Support has allowed recovery of this deleted account.':'This account was marked for deletion within the last 30 days.';
      $('restore-account-error').textContent='';$('restore-account-dialog').showModal();
    } else $('login-error').textContent=error.message;
  }
  $('confirm-restore-account').onclick=async()=>{
    if(!state.recovery)return;
    $('confirm-restore-account').disabled=true;$('cancel-restore-account').disabled=true;
    try {
      const data=await api('/app/account/restore/',{method:'POST',body:JSON.stringify({restore_token:state.recovery,confirm:true})});
      state.recovery=null;$('restore-account-dialog').close();state.user=data.user;state.csrf=data.csrf;await enterStudio();toast('Your account has been restored.');
    }catch(error){
      if(error.status===401||error.status===403){state.recovery=null;$('restore-account-dialog').close();$('login-error').textContent=error.message;$('deleted-account-support').classList.remove('hidden');}
      else $('restore-account-error').textContent=error.message;
    }finally{$('confirm-restore-account').disabled=false;$('cancel-restore-account').disabled=false;}
  };
  $('cancel-restore-account').onclick=()=>{$('restore-account-dialog').close();state.recovery=null;};
  $('restore-account-dialog').addEventListener('cancel',event=>{if($('confirm-restore-account').disabled)event.preventDefault();else state.recovery=null;});
  function showDeleteAccount(){
    if(!state.user||state.page!=='settings')return;
    $('delete-account-confirmation').value='';$('delete-account-error').textContent='';$('confirm-delete-account').disabled=true;
    $('delete-account-dialog').showModal();
  }
  $('delete-account').onclick=showDeleteAccount;
  $('delete-account-confirmation').oninput=()=>{$('confirm-delete-account').disabled=state.accountDeleting||$('delete-account-confirmation').value!=='DELETE';};
  $('keep-account').onclick=()=>$('delete-account-dialog').close();
  $('confirm-delete-account').onclick=async()=>{
    if(state.accountDeleting||$('delete-account-confirmation').value!=='DELETE')return;
    state.accountDeleting=true;$('delete-account-confirmation').disabled=true;
    $('confirm-delete-account').disabled=true;$('keep-account').disabled=true;
    try{
      await api('/api/v1/account/delete',{method:'POST',body:JSON.stringify({confirm:'DELETE'})});
      window.google?.accounts?.id?.disableAutoSelect();forgetAccount();await initialize();
      toast('Account marked for deletion. Sign in within 30 days and choose Restore to recover it.');
    }catch(error){$('delete-account-error').textContent=error.message;}
    finally{state.accountDeleting=false;$('delete-account-confirmation').disabled=false;$('confirm-delete-account').disabled=$('delete-account-confirmation').value!=='DELETE';$('keep-account').disabled=false;}
  };
  $('delete-account-dialog').addEventListener('cancel',event=>{if($('keep-account').disabled)event.preventDefault();});
  async function enterStudio(){
    document.body.dataset.authenticated="true";
    $('login').classList.add('hidden');$('studio').classList.remove('hidden');
    const params=new URLSearchParams(location.search);
    const payment=params.get('payment');
    $('account-name').textContent=state.user.name;try{localStorage.setItem('motion-web-account',state.user.id);}catch(_){}
    if(!openLinkedInvitation()){
      const page=params.get('page');
      const mode=params.get('mode');
      if(payment||page==='credits')showPage('credits',Boolean(payment)||params.get('mini')==='1');
      else if(page==='photo-tools')showPage('photo-tools');
      else if(page==='create'&&['photo','text','long'].includes(mode))setMode(mode);
      else showPage('home');
    }
    try{state.submission=JSON.parse(savedStore.getItem('motion-submit:'+state.user.id)||'null');}catch(_){state.submission=null;}
    $('recover-create').classList.toggle('hidden',!state.submission);
    const results=await Promise.allSettled([refreshWallet(),loadCatalog(),loadTemplates()]);
    if(results.some(result=>result.status==='rejected'))toast('Some studio information could not load. Reconnect and retry.');
    await Promise.allSettled([refreshProjects(false,true),api('/api/v1/jobs?scope=active').then(data=>{updateJobs(data.results);renderProjects();schedulePoll();})]);
    if(payment){history.replaceState(null,'','/app/');await checkOrder(payment);}
  }
  async function refreshWallet(){const data=await api('/api/v1/wallet');$('credit-count').textContent=planLabel||new Intl.NumberFormat().format(data.available_credits);state.available=data.available_credits;state.balance=data.balance_credits??data.available_credits;}
  const photoTools=[
    {effect:'upscale',title:'Upscale',description:'Increase resolution and bring out detail.'},
    {effect:'portrait',title:'Restore Portrait',description:'Repair and clarify old portraits.'},
    {effect:'background',title:'Remove Background',description:'Separate your subject from its background.'},
    {effect:'filter',title:'AI Filters',description:'Apply a film-inspired look to your photo.'},
    {effect:'object-remove',title:'Remove Object',description:'Erase a distraction from your photo.'},
    {effect:'background-change',title:'Change Background',description:'Give your photo a new setting.'},
  ];
  const photoToolsWelcome=$('photo-tools-welcome');
  const mobileNav=document.querySelector('.mobile-nav');
  if(mobileNav&&typeof ResizeObserver==='function'){
    const resizePhotoToolsDock=new ResizeObserver(()=>{
      const height=mobileNav.getBoundingClientRect().height;
      if(height>0)$('page-create').style.setProperty('--photo-tools-nav-height',`${height}px`);
    });
    resizePhotoToolsDock.observe(mobileNav);
  }
  const seenPhotoToolsWelcome=new Set();
  function photoToolsWelcomeKey(){
    return state.user?'motion-photo-tools-welcome:'+state.user.id:null;
  }
  function showPhotoToolsWelcome(){
    const key=photoToolsWelcomeKey();
    if(!key||photoToolsWelcome.open||seenPhotoToolsWelcome.has(key))return;
    try{if(localStorage.getItem(key)==='seen')return;}catch(_){}
    photoToolsWelcome.showModal();
  }
  function rememberPhotoToolsWelcome(){
    const key=photoToolsWelcomeKey();
    if(!key)return;
    seenPhotoToolsWelcome.add(key);
    try{localStorage.setItem(key,'seen');}catch(_){}
  }
  photoToolsWelcome.querySelector('form').addEventListener('submit',event=>{
    rememberPhotoToolsWelcome();
    if(event.submitter?.value==='explore'){
      event.preventDefault();
      photoToolsWelcome.close();
      showPage('photo-tools');
    }
  });
  photoToolsWelcome.addEventListener('cancel',rememberPhotoToolsWelcome);
  const photoBackgrounds=[
    ['Softly lit photo studio with a neutral backdrop','Studio'],
    ['Tropical beach at sunset with warm light','Beach'],
    ['Modern city street with soft evening lights','City'],
  ];
  async function loadCatalog(){
    const data=await api('/api/v1/capabilities');
    state.rates=data.cloud||[];
    renderModels();
    if(state.page==='photo-tools')renderPhotoTools(photoTools.find(tool=>tool.effect===$('page-photo-tools').dataset.selected));
  }
  function renderPhotoTools(tool){
    const host=$('page-photo-tools');
    host.dataset.selected=tool?.effect||'';
    const heading=text('header','','photo-tools-heading');
    const headingTitle=text('h1',tool?.title||'Photo Tools');
    if(!tool){
      heading.classList.add('photo-tools-showcase');
      const artwork=document.createElement('img');
      artwork.src=host.dataset.hero;
      artwork.alt='';
      artwork.className='photo-tools-showcase-art';
      heading.append(artwork);
      headingTitle.append(text('span','NEW','photo-tools-new'));
    }
    heading.append(button(tool?'← Photo Tools':'← Home',()=>tool?renderPhotoTools():showPage('home'),'quiet'),
      headingTitle);
    const example=(item,labeled)=>{
      const figure=text('div','','photo-tool-example');
      const photo=document.createElement('img');
      photo.src=host.getAttribute('data-'+item.effect);
      photo.alt=labeled?`${item.title} before and after example`:'';
      photo.width=600;photo.height=600;
      figure.append(photo);
      if(labeled)figure.append(text('span','Before','before'),text('span','After','after'));
      return figure;
    };
    if(!tool){
      const cards=text('div','','photo-tool-grid');
      for(const item of photoTools){
        const card=button('',()=>renderPhotoTools(item),'photo-tool-card');
        const copy=text('span','','photo-tool-summary');
        copy.append(text('strong',item.title));
        card.append(example(item,false),copy);
        cards.append(card);
      }
      host.replaceChildren(heading,cards);
    }else{
      const rates=state.rates.filter(rate=>rate.kind==='image'&&rate.config.photo_tool===tool.effect);
      const detail=text('div','','panel photo-tool-detail');
      detail.append(text('p',tool.description),example(tool,true),text('p','Example','muted'));
      const variants=document.createElement('select');
      const backgrounds=document.createElement('select');
      if(tool.effect==='background-change'&&rates.length){
        const label=text('label','Choose a background');
        options(backgrounds,photoBackgrounds,'');
        label.append(backgrounds);
        detail.append(label);
      }
      if(rates.length>1){
        const label=text('label',tool.effect==='upscale'?'Upscale amount':'Choose a filter');
        options(variants,rates.map(rate=>[rate.id,rate.title]),rates[0].id);
        label.append(variants);detail.append(label);
      }
      const choose=button('Choose your photo',()=>{
        if(state.busy){toast('Finish or cancel your upload first.');return;}
        const rate=rates.find(item=>item.id===variants.value)||rates[0];
        if(!rate)return;
        state.photoToolRateId=rate.id;
        state.photoToolPrompt=backgrounds.value;
        setMode('photo-tool');
        $('photos').click();
      },'primary');
      choose.disabled=!rates.length;
      if(choose.disabled)detail.append(text('p','This tool is currently unavailable.','muted'));
      detail.append(choose);
      host.replaceChildren(heading,detail);
    }
    if(!host.classList.contains('hidden')&&!photoToolsWelcome.open){
      window.scrollTo({top:0,behavior:'instant'});
      const title=heading.querySelector('h1');title.tabIndex=-1;title.focus({preventScroll:true});
    }
  }
  async function loadTemplates(){const data=await api('/api/v1/templates');state.templates=data.templates||[];templateCardCache.clear();state.banners=(data.banners||[]).filter(b=>b.image_url&&!b.bundled_image);renderTemplates();renderHomeBanners();}
  function showPage(page,topUp=false){
    if(page==='credits'&&(!topUp||planTier)&&$('video-studio-dialog')){
      const plans=document.querySelector('[data-video-studio="plans"]');
      if(plans){plans.click();return;}
    }
    const changed=state.page!==page;
    state.page=page;
    for(const name of ['home','create','templates','projects','credits','settings','photo-tools'])$('page-'+name).classList.toggle('hidden',name!==page);
    for(const node of document.querySelectorAll('[data-page]'))node.classList.toggle('active',node.dataset.page===page);
    $('page-title').textContent={home:'Your creative studio',create:labels[state.mode]||'Photo Tools',templates:'Your next inspiration.',projects:'Made by you.',credits:'Fuel your creativity.',settings:'Settings','photo-tools':'Photo Tools'}[page];
    if(page==='photo-tools')renderPhotoTools();
    if(page==='projects')refreshProjects(false).catch(error=>$('projects-error').textContent=error.message);
    if(page==='credits')loadPacks().catch(error=>$('payment-error').textContent=error.message);
    if(page==='create')renderModels();
    if(page==='settings'){$('settings-name').textContent=state.user?.name||'';$('settings-email').textContent=state.user?.email||'';updateSettingsTheme();}
    document.querySelectorAll('.mobile-account[open]').forEach(menu=>menu.open=false);
    if(page==='home'){
      renderHomeBanners();
      showPhotoToolsWelcome();
    }else stopHomeBanners();
    if(changed)window.scrollTo({top:0,behavior:'instant'});
  }
  function visibleRates(){return state.rates.filter(rate=>{
    const c=rate.config||{};
    if(state.mode==='image')return rate.kind==='image'&&!c.photo_tool;
    if(state.mode==='photo-tool')return rate.kind==='image'&&!!c.photo_tool&&rate.id===state.photoToolRateId;
    if(rate.kind!=='video')return false;
    if(state.mode==='long')return c.workflow==='long_story';
    if(c.workflow==='long_story')return false;
    if(state.mode==='story')return !!c.reference_video;
    if(c.reference_video)return false;
    return (c.input_modes||[]).includes(state.mode==='photo'?'image_and_text':'text');
  });}
  function options(node,values,current){node.replaceChildren();for(const [value,label] of values){const option=text('option',label);option.value=value;node.append(option);}if(values.some(x=>String(x[0])===String(current)))node.value=current;}
  const modelId=rate=>rate.config.app_model_id||rate.title;
  function selectedRate(){
    const candidates=visibleRates().filter(r=>modelId(r)===$('model').value && (r.config.resolution||r.config.image_size||'Default')===$('quality').value);
    return candidates.find(r=>r.config.generated_audio===$('sound').checked)||candidates[0]||null;
  }
  function renderModels(){
    const rows=visibleRates(), model=$('model'), previous=model.value;
    const unique=entries=>[...new Map(entries.map(rate=>[modelId(rate),rate])).values()];
    const modelOptions=entries=>unique(entries).map(rate=>[modelId(rate),rate.title.replace(/\s*[·|].*$/,'')]);
    options(model,modelOptions(rows),previous);
    renderQualities();
  }
  function renderQualities(){
    const sizes=[...new Set(visibleRates().filter(r=>modelId(r)===$('model').value).map(r=>r.config.resolution||r.config.image_size||'Default'))];
    options($('quality'),sizes.map(value=>[value,value]),$('quality').value);renderSettings();
  }
  function renderImageModelPicker(){
    const rows=visibleRates();
    const preferredSize=$('quality').value;
    const current=$('model').value;
    const modelIds=[...new Set(rows.map(modelId))];
    const models=modelIds.map(id=>{
      const variants=rows.filter(rate=>modelId(rate)===id);
      return variants.find(rate=>rate.config.image_size===preferredSize)||variants[0];
    });
    const host=$('image-model-options');
    host.replaceChildren();
    const appendRow=(title,rate)=>{
      const price=rate.credit_prices?.[1];
      const selected=modelId(rate)===current;
      const row=button('',()=>{
        $('model').value=modelId(rate);
        renderQualities();
        $('image-model-dialog').close();
      },'priced-model-row');
      row.dataset.tier=price==null?'neutral':price<=15?'jade':price<=40?'blue':'bronze';
      row.setAttribute('aria-pressed',String(selected));
      const icon=text('span',selected?'✓':'','priced-model-icon');
      icon.setAttribute('aria-hidden','true');
      if(!selected){
        const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
        const use=document.createElementNS('http://www.w3.org/2000/svg','use');
        svg.setAttribute('class','ui-icon');
        use.setAttribute('href','#icon-image');
        svg.append(use);icon.append(svg);
      }
      const copy=text('span','','priced-model-copy');
      copy.append(text('strong',title));
      if(rate.config.image_size)copy.append(text('small',rate.config.image_size));
      const badge=planTier?'':price==null?'Estimate unavailable':`${new Intl.NumberFormat().format(price)} credits`;
      row.append(icon,copy,text('span',badge,'priced-model-credit'));
      host.append(row);
    };
    for(const rate of models.filter(rate=>!rate.config.photo_tool)){
      appendRow(rate.title.replace(/\s*[·|].*$/,''),rate);
    }
    if(!models.length)host.append(text('p','No image models are currently available.','muted'));
  }
  $('open-image-model').onclick=()=>{
    renderImageModelPicker();
    $('image-model-dialog').showModal();
  };
  function renderSettings(){
    $('page-create').dataset.mode=state.mode;
    const toolRate=state.mode==='photo-tool'?visibleRates()[0]:null;
    const tool=photoTools.find(item=>item.effect===toolRate?.config.photo_tool);
    $('create-title').textContent=tool?.title||labels[state.mode]||'Photo Tools';
    $('create-description').textContent={photo:'Give your photo a little motion. Make the moment unforgettable.',text:'Set the scene with a few words. Let your imagination take the lead.',image:'From a spark of inspiration to an image only you could imagine.',story:'Keep your characters close. Take their story somewhere new.',long:'One idea, multiple scenes. Build a longer story with speaking characters.'}[state.mode];
    if(state.mode==='photo-tool')$('create-description').textContent=toolRate?toolRate.title:'This tool is currently unavailable.';
    const cover=$('create-cover'),source=cover.dataset[state.mode==='photo-tool'?'image':state.mode];
    if(cover.getAttribute('src')!==source)cover.src=source;
    const rate=selectedRate();state.rate=rate;
    const removesObject=rate?.config.photo_tool==='object-remove';
    document.querySelector('#page-create .prompt-panel').classList.toggle('hidden',!!rate?.config.photo_tool&&!removesObject);
    $('prompt-heading').textContent=removesObject?'What should we remove?':'Describe your idea';
    $('prompt').placeholder=removesObject?'For example, the orange traffic cone':'Describe the scene, movement, style and light…';
    options($('ratio'),(rate?.config.aspect_ratios||[]).map(value=>[value,value]),$('ratio').value||'9:16');
    options($('duration'),(rate?.config.durations||[]).map(seconds=>[seconds,state.mode==='long'?`${seconds/60} min`:`${seconds}s`]),$('duration').value);
    $('duration-label').classList.toggle('hidden',isImageMode());
    $('sound-label').classList.toggle('hidden',isImageMode());
    $('sound').checked=rate?.config.generated_audio===true;
    const variants=visibleRates().filter(r=>modelId(r)===$('model').value && (r.config.resolution||r.config.image_size)===$('quality').value);
    $('sound').disabled=new Set(variants.map(r=>r.config.generated_audio)).size<2||state.mode==='long';
    $('sound-copy').textContent=state.mode==='long'?'Character dialogue included':state.mode==='story'&&rate?.config.workflow==='new_scene'?'Keep reference audio':'Generate audio';
    $('audio-help').textContent=state.mode==='story'&&rate?.config.workflow==='new_scene'?'Silent reference videos remain silent. This option keeps existing reference audio.':state.mode==='long'?'Faces, voices and lip sync can vary between scenes.':'';
    $('references').classList.toggle('hidden',state.mode==='text');
    $('video-zone').classList.toggle('hidden',!['story','long'].includes(state.mode));
    $('photo-label').textContent=state.mode==='long'?'Character photos':'Add a photo';
    $('reference-help').textContent=rate?.config.photo_tool?'Upload one photo to use this tool.':state.mode==='long'?'Optional: one or two photos, a reference video, both, or your prompt alone. Photos are @Element1 and @Element2; a video takes the next number.':state.mode==='story'?`Add a reference MP4 and up to ${rate?.config.max_reference_images||0} optional photos. Use @Video1 and @Image1 in your prompt.`:state.mode==='image'?'Add a photo if you want to recreate a look or guide your image.':'Upload the photo you want to bring into motion.';
    $('mode-help').textContent=state.mode==='long'?'Include the dialogue language and character voice descriptions.':'Describe what you want to see. Your settings stay in this draft.';
    $('create-label').textContent=state.mode==='photo-tool'?'Generate':'Create';
    $('create').disabled=!rate||state.busy||state.videoChecking||(state.mode==='photo-tool'&&!state.photos.length);estimate();
    for(const node of document.querySelectorAll('[data-mode]'))node.classList.toggle('active',node.dataset.mode===state.mode);
  }
  function estimate(){
    const rate=selectedRate();state.rate=rate;
    const image=isImageMode();
    const units=image?1:Number($('duration').value);
    const price=rate?.credit_prices?.[units];
    $('estimate').textContent=planTier?'Review usage':price==null?'Unavailable':`${price} credits`;
    $('create-price').textContent=planTier?'':price==null?'':`${price} credits`;
    $('native-model-control').classList.toggle('hidden',image);
    $('image-model-control').classList.toggle('hidden',state.mode!=='image');
    if(state.mode==='image'){
      const selected=$('model').selectedOptions[0];
      const title=selected&&!selected.disabled?selected.textContent:'Choose AI model';
      $('selected-image-model').textContent=planTier||price==null?title:`${title} · ${new Intl.NumberFormat().format(price)} credits`;
    }
  }
  function setMode(mode){if(state.busy){toast('Finish or cancel your upload first.');return;}state.mode=mode;state.templateReferenceRequired=false;clearMedia();$('prompt').value='';$('create-error').textContent='';renderModels();showPage('create');promptCount();}
  function clearMedia(){state.videoChoice++;state.videoChecking=false;for(const url of state.urls)URL.revokeObjectURL(url);state.urls=[];state.photos=[];state.video=null;$('photos').value='';$('video').value='';$('media-previews').replaceChildren();if(!state.busy)renderSettings();}
  function previews(){for(const url of state.urls)URL.revokeObjectURL(url);state.urls=[];$('media-previews').replaceChildren();
    for(const [index,file] of state.photos.entries()){const box=text('div','','media-preview'),url=URL.createObjectURL(file),image=document.createElement('img');state.urls.push(url);image.src=url;image.alt=`Reference photo ${index+1}`;box.append(image,button('×',()=>{state.photos.splice(index,1);previews();}));$('media-previews').append(box);}
    if(state.video){const box=text('div','','media-preview'),video=document.createElement('video'),url=URL.createObjectURL(state.video);state.urls.push(url);video.src=url;video.muted=true;video.preload='metadata';box.append(video,button('×',()=>{state.video=null;previews();}));$('media-previews').append(box);}
    if(state.mode==='photo-tool')renderSettings();
  }
  function promptCount(){
    const input=$('prompt'),count=`${input.value.length}/${input.maxLength}`;
    $('prompt-count').textContent=count;$('prompt-editor-count').textContent=count;
    document.body.dataset.creationMode=state.mode;
    if(!$('prompt-editor').open){
      const line=parseFloat(getComputedStyle(input).lineHeight)||24;
      const minimum=line*(state.mode==='long'?8:state.mode==='photo-tool'?3:6)+28;
      const maximum=Math.max(minimum,innerHeight/3);
      input.style.height='auto';input.style.height=Math.min(maximum,Math.max(minimum,input.scrollHeight))+'px';
    }
  }
  function expandPrompt(){
    const input=$('prompt'),start=input.selectionStart,end=input.selectionEnd;
    $('prompt-editor-slot').append(input);$('prompt-editor').showModal();input.style.height='100%';
    input.focus();input.setSelectionRange(start,end);promptCount();
  }
  $('expand-prompt').onclick=expandPrompt;
  $('prompt-done').onclick=()=>$('prompt-editor').close();
  $('prompt-editor').addEventListener('close',()=>{
    const input=$('prompt'),start=input.selectionStart,end=input.selectionEnd;
    $('prompt-slot').append(input);promptCount();
    if(state.user){input.focus({preventScroll:true});input.setSelectionRange(start,end);}
  });
  $('expanded-clear').onclick=()=>{$('clear-prompt').click();$('prompt').focus();};
  $('expanded-inspire').onclick=()=>{$('inspire').click();$('prompt').focus();};
  window.addEventListener('resize',promptCount);
  function setBusy(value){state.busy=value;for(const id of ['model','quality','ratio','duration','sound','photos','video','prompt','clear-media','clear-prompt','inspire'])$(id).disabled=value;for(const node of $('media-previews').querySelectorAll('button'))node.disabled=value;$('create').disabled=value||!state.rate||state.videoChecking;$('generation-progress').classList.toggle('hidden',!value);$('cancel-upload').disabled=false;if(!value)renderSettings();}
  async function normalizedImage(file){
    if(file.size>20*1024*1024)throw Error('Choose a photo smaller than 20 MB.');
    const bitmap=await createImageBitmap(file);try{if(bitmap.width*bitmap.height>32_000_000)throw Error('Choose a photo smaller than 32 megapixels.');
      const factor=Math.min(1,2048/Math.max(bitmap.width,bitmap.height)),canvas=document.createElement('canvas');canvas.width=Math.round(bitmap.width*factor);canvas.height=Math.round(bitmap.height*factor);
      const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(bitmap,0,0,canvas.width,canvas.height);
      return await new Promise((resolve,reject)=>canvas.toBlob(blob=>blob?resolve(blob):reject(Error('Could not prepare the photo.')),'image/jpeg',.94));
    } finally {bitmap.close();}
  }
  async function videoInfo(file){
    const media=document.createElement('video'),url=URL.createObjectURL(file);let timer;
    try{media.preload='metadata';media.src=url;return await new Promise((resolve,reject)=>{
      timer=setTimeout(()=>reject(Error('Video metadata could not load. Choose another MP4.')),10000);
      media.onloadedmetadata=()=>resolve({duration:media.duration,width:media.videoWidth,height:media.videoHeight});
      media.onerror=()=>reject(Error('This browser could not read the reference MP4.'));
    });}finally{clearTimeout(timer);media.onloadedmetadata=null;media.onerror=null;URL.revokeObjectURL(url);media.removeAttribute('src');media.load();}
  }
  async function upload(file,kind,epoch,run,active=()=>state.busy&&run===state.createRun){
    const blob=kind==='image'?await normalizedImage(file):file,mime=kind==='image'?'image/jpeg':'video/mp4';
    if(epoch!==state.epoch||!active())throw new DOMException('Cancelled','AbortError');
    const data=await api('/api/v1/assets',{method:'POST',body:JSON.stringify({mime,size:blob.size,kind})});
    const target=new URL(data.upload.url);if(target.protocol!=='https:'||!target.hostname.endsWith('.amazonaws.com'))throw Error('Invalid storage upload address.');
    const form=new FormData();for(const [key,value] of Object.entries(data.upload.fields))form.append(key,value);form.append('file',blob,'reference'+(kind==='image'?'.jpg':'.mp4'));
    await new Promise((resolve,reject)=>{const xhr=new XMLHttpRequest();uploadRequest=xhr;xhr.open('POST',target);xhr.timeout=300000;
      xhr.upload.onprogress=event=>{if(event.lengthComputable)$('upload-progress').value=event.loaded/event.total*100;};
      xhr.onload=()=>{uploadRequest=null;xhr.status>=200&&xhr.status<300?resolve():reject(Error('Upload failed. Check your connection and storage CORS configuration.'));};
      xhr.onerror=()=>{uploadRequest=null;reject(Error('Upload could not reach storage. Please retry.'));};
      xhr.ontimeout=()=>{uploadRequest=null;reject(Error('Upload timed out. Please retry.'));};xhr.onabort=()=>{uploadRequest=null;reject(new DOMException('Cancelled','AbortError'));};xhr.send(form);
    });
    if(epoch!==state.epoch||!active())throw new DOMException('Cancelled','AbortError');
    await api('/api/v1/assets/'+data.asset.id,{method:'POST',body:'{}'});return data.asset.id;
  }
  function draftFingerprint(){return JSON.stringify([state.mode,$('model').value,$('quality').value,$('ratio').value,$('duration').value,$('sound').checked,$('prompt').value,state.photos.map(f=>[f.name,f.size,f.lastModified]),state.video?[state.video.name,state.video.size,state.video.lastModified]:null]);}
  async function beginCreate(){
    if(state.busy||state.videoChecking)return;if(state.submission){toast('Recover your pending creation before starting another.');return;}$('create-error').textContent='';const rate=selectedRate();
    try{
      if(!rate)throw Error('Choose an available model.');if(!$('prompt').value.trim()&&!rate.config.photo_tool)throw Error('Describe your creation first.');
      if(rate.config.photo_tool&&!state.photos.length)throw Error('Add a photo for this Photo Tool.');
      if(rate.config.photo_tool==='object-remove'&&!$('prompt').value.trim())throw Error('Describe the object to remove.');
      if(rate.config.photo_tool==='background-change'&&!state.photoToolPrompt)throw Error('Choose a background.');
      if((state.mode==='photo'||state.templateReferenceRequired)&&!state.photos.length)throw Error('Add a starting photo.');
      if(state.mode==='story'&&!state.video)throw Error('Add a reference video.');
      if(state.mode==='long'&&state.photos.length>2)throw Error('Long Story uses up to two photos.');
      const references=['story','long'].includes(state.mode)?[...state.photos]:[];
      if(state.mode==='story'&&references.length>(rate.config.max_reference_images||0))throw Error('This model supports fewer reference photos.');
      const main=state.video&&['story','long'].includes(state.mode)?state.video:!['long','story','text'].includes(state.mode)?state.photos[0]:null;
      const input=main===state.video&&main?'video':main?'image':'text';
      const prompt=rate.config.photo_tool==='background-change'?state.photoToolPrompt:
        $('prompt').value.trim()||(rate.config.photo_tool?'Apply the selected photo tool.':'');
      const payload={service:rate.id,prompt,input_kind:input,aspect_ratio:$('ratio').value,reference_image_count:references.length};
      if(!isImageMode()){payload.duration=Number($('duration').value);payload.generated_audio=rate.config.generated_audio===true;}
      if(rate.config.duration_from_source){
        const video=document.createElement('video'),url=URL.createObjectURL(main);try{video.src=url;await new Promise((resolve,reject)=>{video.onloadedmetadata=resolve;video.onerror=()=>reject(Error('Could not read video duration.'));});payload.duration=Math.ceil(video.duration);if(!Number.isFinite(payload.duration))throw Error('Could not read video duration.');}finally{URL.revokeObjectURL(url);video.removeAttribute('src');video.load();}
      }
      const draftVersion=draftFingerprint();$('create').disabled=true;
      const quote=await api('/api/v1/quotes',{method:'POST',body:JSON.stringify(payload)});
      if(draftVersion!==draftFingerprint())throw Error('Your draft changed. Press Create again for an updated quote.');
      state.quote={...quote,main,references,input,epoch:state.epoch};$('quote-title').textContent=quote.title;$('quote-cost').textContent=planLabel||`${new Intl.NumberFormat().format(quote.maximum_credits)} credits`;$('quote-balance').textContent=planTier?'':`Your balance: ${new Intl.NumberFormat().format(quote.available_credits)} credits`;$('quote-error').textContent='';
      const image=isImageMode(),reference=state.mode==='story'&&!!rate.config.reference_video;
      $('quote-heading').textContent=rate.config.photo_tool?'Ready to edit your photo?':image?'Ready to create your image?':'Ready to create your video?';
      $('quote-icon').setAttribute('href',(image||rate.config.photo_tool)?'#icon-image':'#icon-video');
      const details=rate.config.photo_tool?[['Photo tool',rate.title.replace(/\s+(1K|2K|720p|1080p)$/,'')],['Input','Your uploaded photo']]:[['Quality',$('quality').value.toUpperCase()],['Aspect ratio',$('ratio').value]];
      if(!image){details.push(['Duration',state.mode==='long'?`${payload.duration/60} minutes`:`${payload.duration} seconds`]);details.push(['Audio',payload.generated_audio?(reference?'Keep reference audio':'Generate audio'):'Muted']);}
      const specs=document.createDocumentFragment();
      for(const [label,value] of details){const row=text('div','','creation-spec-row');row.append(text('span',label),text('strong',value));specs.append(row);}
      $('quote-details').replaceChildren(specs);
      $('quote-warning').classList.toggle('hidden',!reference||!payload.generated_audio);
      $('quote-warning').textContent=reference&&payload.generated_audio?'This keeps the reference audio. A silent reference stays silent; no new audio is generated.':'';
      $('quote-confirm').textContent=quote.available_credits<quote.maximum_credits?($('video-studio-dialog')?'Upgrade Plan':'Add credits'):rate.config.photo_tool?'Generate':image?'Create image':'Create video';$('quote-dialog').showModal();
    }catch(error){if(error.name!=='AbortError')$('create-error').textContent=error.message;}
    finally{$('create').disabled=!state.rate||state.busy||(state.mode==='photo-tool'&&!state.photos.length);}
  }
  async function confirmCreate(){
    if(state.busy)return;const quote=state.quote;if(!quote||quote.epoch!==state.epoch)return;
    if(quote.available_credits<quote.maximum_credits){$('quote-dialog').close();showPage('credits');return;}
    const run=++state.createRun;$('quote-dialog').close();setBusy(true);$('generation-stage').textContent='Preparing your references…';$('upload-progress').value=0;
    try{
      const body={quote_id:quote.id,reference_image_ids:[]};
      if(quote.main){$('generation-stage').textContent='Uploading your reference…';body.asset_id=await upload(quote.main,quote.input,quote.epoch,run);}
      for(const file of quote.references){$('generation-stage').textContent='Uploading character photos…';body.reference_image_ids.push(await upload(file,'image',quote.epoch,run));}
      if(quote.epoch!==state.epoch||!state.busy||run!==state.createRun)throw new DOMException('Cancelled','AbortError');
      state.submission={body,key:crypto.randomUUID(),account:state.user.id};savedStore.setItem('motion-submit:'+state.user.id,JSON.stringify(state.submission));
      await submitSaved();
    }catch(error){if(error.name!=='AbortError')$('create-error').textContent=error.message;}
    finally{if(quote.epoch===state.epoch&&run===state.createRun){setBusy(false);$('recover-create').classList.toggle('hidden',!state.submission);}}
  }
  async function submitSaved(){
    if(!state.submission||state.submission.account!==state.user?.id)return;
    $('cancel-upload').disabled=true;$('generation-stage').textContent='Saving your creation to the cloud queue…';
    const saved=state.submission,result=await api('/api/v1/jobs',{method:'POST',headers:{'Idempotency-Key':saved.key},body:JSON.stringify(saved.body)});
    savedStore.removeItem('motion-submit:'+state.user.id);state.submission=null;$('recover-create').classList.add('hidden');
    state.jobs.set(result.id,result);renderProjects();renderHomeActiveGenerations();
    state.startedJob={id:result.id,account:state.user.id};
    $('generation-started-title').textContent=`Your ${result.kind==='image'?'image':'video'} is generating`;
    $('generation-started-dialog').showModal();
    refreshWallet().catch(()=>{});schedulePoll();
  }
  let pollingEpoch=null;
  const notifiedJobs=new Set();
  function clearJobNotices(){notifiedJobs.clear();document.getElementById('generation-notices')?.remove();}
  function readyNotice(job){
    let tray=document.getElementById('generation-notices');
    if(!tray){tray=document.createElement('aside');tray.id='generation-notices';tray.setAttribute('aria-label','Creation notifications');tray.style.cssText='position:fixed;bottom:90px;right:16px;width:min(360px,calc(100vw - 32px));z-index:80;display:grid;gap:10px';document.body.append(tray);}
    const notice=text('section','','generation-ready-notice');notice.setAttribute('role','status');notice.setAttribute('aria-live','polite');
    notice.style.cssText='padding:18px;border:1px solid var(--accent,#c6a4ff);border-radius:20px;background:var(--panel,#11162a);color:var(--text,#f8f6ff);box-shadow:0 12px 40px #0004';
    notice.append(text('strong','Your '+(job.kind==='image'?'image':'video')+' is ready'),text('p',job.title||'Your creation','muted'));
    const actions=text('div','','generation-ready-actions');actions.style.cssText='display:flex;gap:10px';
    actions.append(button('View result',()=>{notice.remove();const current=state.jobs.get(job.id);if(state.user&&current?.state==='succeeded')previewResult(current);},'primary'),button('Dismiss',()=>notice.remove(),'quiet'));
    notice.append(actions);tray.append(notice);while(tray.children.length>3)tray.firstElementChild.remove();
  }
  function updateJobs(rows,previousJobs=state.jobs){
    let finished=false;
    for(const job of rows){
      const previous=previousJobs.get(job.id);
      // Ignore an older in-flight response that would make a finished card active again.
      if(previous&&!activeStates.has(previous.state)&&activeStates.has(job.state)){state.jobs.set(job.id,previous);continue;}
      if(job.kind==='video'&&job.state==='succeeded'&&['processing','pending'].includes(job.thumbnail_state)){
        job.previewUntil=previous?.previewUntil??Date.now()+120000;
      }
      state.jobs.set(job.id,job);
      if(previous&&activeStates.has(previous.state)&&!activeStates.has(job.state)){
        finished=true;
        if(!notifiedJobs.has(job.id)){
          notifiedJobs.add(job.id);
          if(job.state==='succeeded')readyNotice(job);
          else if(job.state==='failed')toast('Your creation could not finish. Please try again.');
        }
      }
    }
    renderHomeActiveGenerations();
    return finished;
  }
  async function refreshProjects(more=false,silent=false){
    if(!state.user)return;if(!silent)$('projects-error').textContent='';
    const result=await api(more&&state.next?state.next:'/api/v1/jobs');
    const previous=new Map(state.jobs);
    if(!more){state.jobs.clear();for(const job of previous.values())if(activeStates.has(job.state))state.jobs.set(job.id,job);}
    const finished=updateJobs(result.results,previous);state.next=result.next;renderProjects();schedulePoll();
    if(finished)refreshWallet().catch(()=>{});
  }
  function pendingPreview(job){
    return state.page==='projects'&&job.previewUntil>Date.now()&&!job.thumbnail_url;
  }
  function schedulePoll(){
    clearTimeout(pollTimer);
    if(!document.hidden&&state.user&&[...state.jobs.values()].some(job=>activeStates.has(job.state)||pendingPreview(job)))pollTimer=setTimeout(pollActive,state.page==='projects'?15000:30000);
  }
  async function pollActive(){
    const epoch=state.epoch;
    if(document.hidden||!state.user||pollingEpoch===epoch)return;
    pollingEpoch=epoch;
    try{
      const jobs=[...state.jobs.values()];
      const old=jobs.filter(job=>activeStates.has(job.state)).concat(jobs.filter(pendingPreview)).slice(0,12).map(job=>job.id);
      if(!old.length)return;
      const result=await api('/api/v1/jobs?scope=active&tracked='+old.map(encodeURIComponent).join(','));
      const finished=updateJobs(result.results);renderProjects();
      if(state.page==='projects')$('projects-error').textContent='';
      if(finished)await refreshWallet();
    }catch(error){if(epoch===state.epoch&&state.page==='projects'&&error.name!=='AbortError')$('projects-error').textContent='Status updates are delayed. Your creation can continue in the cloud. Use Refresh to check again.';}
    finally{if(pollingEpoch===epoch)pollingEpoch=null;if(epoch===state.epoch)schedulePoll();}
  }
  function studioJobStage(job){
    if(!['submitting','running'].includes(job.state)||!job.studio_progress)return '';
    return {speech_requested:'Creating the voiceover',speech_ready:'Preparing visual assets',
      scene_speech_requested:'Recording scene voiceovers',scene_speech_ready:'Recording scene voiceovers',
      assembling:'Assembling the final video',posting:'Sending to the model'}[job.studio_progress]||'AI model is generating';
  }
  function renderProjects(){
    $('projects').replaceChildren();const rows=[...state.jobs.values()].sort((a,b)=>String(b.created_at).localeCompare(String(a.created_at)));
    for(const job of rows.filter(job=>state.filter==='all'||job.kind===state.filter)){
      const card=text('article','','project-card'),art=text('div','','project-art');
      if(job.thumbnail_url&&job.state==='succeeded'){
        const image=document.createElement('img');
        image.alt=job.title;image.loading='lazy';
        if(job.kind==='video'){
          image.style.objectFit='contain';
          image.onerror=()=>image.replaceWith(text('span','▷'));
        }
        image.src=job.thumbnail_url;art.append(image);
      }else art.append(text('span',job.error_code==='content_policy_violation'?'⊘':job.kind==='image'?'✦':'▷'));
      const creating=activeStates.has(job.state);
      const assembling=job.story_scenes_total&&job.story_scenes_done>=job.story_scenes_total;
      const status=studioJobStage(job)||(job.state==='queued'?'Waiting to start':job.state==='submitting'?'Starting generation':job.state==='uncertain'?'Checking provider status':job.state==='running'?(assembling?'Assembling final video':job.story_scenes_total?`Scenes ready: ${job.story_scenes_done} / ${job.story_scenes_total}`:'Generating '+(job.kind==='image'?'image':'video')):job.state==='succeeded'?'Ready':job.state==='failed'?'Failed':'Cancelled');
      if(creating){
        art.style.background='linear-gradient(135deg,var(--panel,#11162a),var(--selected,#30204d))';
        const progress=document.createElement('progress');progress.setAttribute('aria-label',status);progress.style.cssText='position:absolute;bottom:12px;left:12px;width:calc(100% - 24px);height:6px;accent-color:var(--accent,#c6a4ff)';
        if(job.story_scenes_total&&!assembling&&job.state==='running'){progress.max=job.story_scenes_total;progress.value=job.story_scenes_done;}
        art.append(progress);
      }
      art.append(text('small',pendingPreview(job)?'Ready · Preview preparing':status,'project-status'));card.append(art,text('h3',job.title||'Your creation'));
      const actions=text('div','','project-actions');
      if(job.state==='succeeded'&&job.output_asset_id){
        actions.append(button('Preview',()=>previewResult(job)));
        const link=text('a','Download','quiet');link.href='/app/media/'+job.output_asset_id+'/';link.download='';actions.append(link);
        actions.append(button('Share to MotionMagic',()=>openShareSender(job.id)));
      }
      if(job.state==='queued')actions.append(button('Cancel',async()=>{try{const result=await api('/api/v1/jobs/'+job.id,{method:'DELETE'});state.jobs.set(job.id,result);renderProjects();renderHomeActiveGenerations();await refreshWallet();}catch(error){toast(error.message);}}));
      if(job.error_code==='content_policy_violation')card.append(text('p','Try a different photo or prompt.'));
      if(job.error_code==='speech_too_long')card.append(text('p','Shorten the script and start a new creation.'));
      card.append(actions);$('projects').append(card);
    }
    if(!rows.length)$('projects').append(text('p','Your cloud creations will appear here.','muted'));
    $('more-projects').classList.toggle('hidden',!state.next);
  }
  let shareJob, shareNext, sendPending=false, inboxPending=false;
  const shareCodePattern=/^(?:[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/i;
  const linkCode=value=>{
    const trimmed=value.trim();
    const match=trimmed.match(/#share=([^#]+)$/);
    const code=match?match[1]:trimmed;
    if(!shareCodePattern.test(code))throw Error('Enter a valid MotionMagic invitation link.');
    return code;
  };
  function clearShareFragment(){
    if(location.hash.startsWith('#share='))history.replaceState(history.state,'',location.pathname+location.search);
  }
  function clearSharing(){
    shareJob=null;shareNext=null;sendPending=false;inboxPending=false;
    for(const id of ['share-own-code','share-recipient-code','share-paste-link','share-created-link'])$(id).value='';
    for(const id of ['share-send-status','share-inbox-status','share-inbox-items'])$(id).replaceChildren();
    clearShareFragment();
  }
  function openShareSender(jobId){
    if(!state.user)return;
    shareJob=jobId;
    $('share-recipient-code').value='';
    $('share-created-link').value='';
    $('share-link-result').classList.add('hidden');
    $('share-copy-link').classList.add('hidden');
    $('share-send-status').textContent='';
    $('share-send-dialog').showModal();
  }
  async function sendShare(recipientCode){
    if(!shareJob||sendPending)return;
    const epoch=state.epoch;
    sendPending=true;
    $('share-send-status').textContent=recipientCode?'Sending invitation…':'Creating link…';
    try{
      const payload={job_id:shareJob};
      if(recipientCode)payload.recipient_code=recipientCode;
      const result=await api('/api/v1/shares',{method:'POST',body:JSON.stringify(payload)});
      if(recipientCode){
        $('share-recipient-code').value='';
        $('share-send-status').textContent='Invitation sent to Shared with me.';
      }else{
        const field=$('share-created-link');
        field.value=result.link;
        $('share-link-result').classList.remove('hidden');
        $('share-copy-link').classList.remove('hidden');
        field.select();
        $('share-send-status').textContent='Copy this link and send it to one recipient.';
      }
    }catch(error){
      if(epoch===state.epoch)$('share-send-status').textContent=error.message;
    }finally{if(epoch===state.epoch)sendPending=false;}
  }
  function renderSharedItem(item){
    const card=text('article','','panel');
    const kind=item.kind==='video'?'Video':'Image';
    const title=kind+' from '+item.sender;
    card.append(text('h3',title));
    const actions=text('div','','project-actions');
    if(item.asset_id){
      actions.append(button('Preview',()=>{
        $('share-inbox-dialog').close();
        previewResult({output_asset_id:item.asset_id,kind:item.kind,title});
      }));
      const link=text('a','Download','quiet');
      link.href='/app/media/'+item.asset_id+'/';link.download='';actions.append(link);
    }else{
      actions.append(button('Accept',()=>updateInbox(()=>acceptShare(item.id)),'primary'));
      actions.append(button('Decline',()=>updateInbox(async()=>{
        await api('/api/v1/shares/'+item.id,{method:'DELETE'});
        await refreshInbox();
      })));
    }
    card.append(actions);
    return card;
  }
  async function refreshInbox(next=null){
    const data=await api(next||'/api/v1/shares');
    $('share-own-code').value=data.share_code;
    const items=$('share-inbox-items');
    if(!next)items.replaceChildren();
    for(const item of data.results)items.append(renderSharedItem(item));
    if(!items.childElementCount)items.append(text('p','No shared creations yet.','muted'));
    shareNext=data.next;
    $('share-inbox-more').classList.toggle('hidden',!shareNext);
  }
  async function updateInbox(action){
    if(inboxPending||!state.user)return;
    const epoch=state.epoch;
    inboxPending=true;
    $('share-inbox-status').textContent='Working…';
    try{
      const message=await action();
      $('share-inbox-status').textContent=message||'';
    }catch(error){
      if(epoch===state.epoch)$('share-inbox-status').textContent=error.message;
    }finally{if(epoch===state.epoch)inboxPending=false;}
  }
  async function acceptShare(code){
    await api('/api/v1/shares/accept',{method:'POST',body:JSON.stringify({code})});
    if(location.hash==='#share='+code)clearShareFragment();
    $('share-paste-link').value='';
    await refreshInbox();
    return 'Creation saved to Shared with me.';
  }
  function openShareInbox(invitation=''){
    if(!$('share-inbox-dialog').open)$('share-inbox-dialog').showModal();
    if(invitation)$('share-paste-link').value=invitation;
    updateInbox(()=>refreshInbox());
  }
  function openLinkedInvitation(){
    if(!state.user||!location.hash.startsWith('#share='))return false;
    showPage('projects');
    openShareInbox(location.href);
    return true;
  }
  $('project-filters').insertAdjacentElement('afterend',button('Shared with me',()=>openShareInbox(),'secondary'));
  $('share-send-form').onsubmit=event=>{
    event.preventDefault();
    const code=$('share-recipient-code').value.trim();
    if(shareCodePattern.test(code))sendShare(code);
    else $('share-send-status').textContent='Enter the recipient’s MotionMagic share code.';
  };
  $('share-create-link').onclick=()=>sendShare();
  async function copyShareField(fieldId,statusId,message){
    const field=$(fieldId);
    if(!field.value)return;
    const epoch=state.epoch;
    try{
      await navigator.clipboard.writeText(field.value);
      if(epoch===state.epoch)$(statusId).textContent=message;
    }catch(_){if(epoch===state.epoch)field.select();}
  }
  $('share-copy-link').onclick=()=>copyShareField('share-created-link','share-send-status','Invitation link copied.');
  $('share-send-close').onclick=()=>{if(!sendPending)$('share-send-dialog').close();};
  $('share-send-dialog').addEventListener('cancel',event=>{if(sendPending)event.preventDefault();});
  $('share-accept-form').onsubmit=event=>{
    event.preventDefault();
    updateInbox(()=>acceptShare(linkCode($('share-paste-link').value)));
  };
  $('share-copy-code').onclick=()=>copyShareField('share-own-code','share-inbox-status','Share code copied.');
  $('share-inbox-close').onclick=()=>{if(!inboxPending)$('share-inbox-dialog').close();};
  $('share-inbox-dialog').addEventListener('cancel',event=>{if(inboxPending)event.preventDefault();});
  $('share-inbox-refresh').onclick=()=>updateInbox(()=>refreshInbox());
  $('share-inbox-more').onclick=()=>{if(shareNext)updateInbox(()=>refreshInbox(shareNext));};
  window.addEventListener('hashchange',openLinkedInvitation);

  function renderHomeActiveGenerations(){
    const host=$('home-active-generations');if(!host)return;
    host.replaceChildren();
    const allActive=[...state.jobs.values()].filter(job=>activeStates.has(job.state))
      .sort((a,b)=>String(b.created_at).localeCompare(String(a.created_at)));
    const active=allActive.slice(0,3);
    host.classList.toggle('hidden',!state.user||!active.length);
    if(!state.user||!active.length)return;
    const heading=document.createElement('div');heading.className='home-active-heading';
    const copy=document.createElement('div');copy.append(text('span','YOUR STUDIO','eyebrow'),text('h2',allActive.length===1?'Creating now':`${allActive.length} creations in progress`));
    heading.append(copy,button('View all',()=>showPage('projects'),'home-active-view-all'));
    const list=document.createElement('div');list.className='home-active-list';
    for(const job of active){
      const card=document.createElement('article');card.className='home-active-card';card.setAttribute('aria-busy','true');
      const art=text('div','',`home-active-art ${job.kind==='image'?'is-image':'is-video'}`);
      art.append(text('span',job.kind==='image'?'✦':'▶','home-active-art-icon'));
      const body=document.createElement('div');body.className='home-active-copy';
      body.append(text('span',job.kind==='image'?'AI IMAGE':'AI VIDEO','home-active-kind'));
      body.append(text('h3',job.title||`Your ${job.kind==='image'?'image':'video'}`));
      const assembling=job.story_scenes_total&&job.story_scenes_done>=job.story_scenes_total;
      const status=studioJobStage(job)||(job.state==='queued'?'Waiting for a generation slot':job.state==='submitting'?'Sending to the AI model':job.state==='uncertain'?'Checking generation status':assembling?'Assembling final video':job.story_scenes_total?`Scenes ready: ${job.story_scenes_done} of ${job.story_scenes_total}`:`AI is creating your ${job.kind==='image'?'image':'video'}`);
      body.append(text('p',status,'home-active-status'));
      const progress=document.createElement('progress');progress.setAttribute('aria-label',status);
      if(job.story_scenes_total&&!assembling&&job.state==='running'){progress.max=job.story_scenes_total;progress.value=job.story_scenes_done;}
      body.append(progress);
      card.append(art,body,button('Open projects →',()=>showPage('projects'),'home-active-open'));
      list.append(card);
    }
    host.append(heading,list);
  }
  async function previewResult(job){try{const data=await api('/api/v1/assets/'+job.output_asset_id);$('preview-media').replaceChildren();const media=document.createElement(job.kind==='image'?'img':'video');media.src=data.url;if(job.kind!=='image'){media.controls=true;media.preload='metadata';}else media.alt=job.title;$('preview-media').append(media);$('preview-title').textContent=job.title;$('use-template').classList.add('hidden');$('download-result').classList.remove('hidden');$('download-result').href='/app/media/'+job.output_asset_id+'/';$('preview-dialog').showModal();}catch(error){toast(error.message);}}
  function stopHomeBanners(clear=false){
    clearTimeout(bannerTimer);bannerRun++;
    if(clear){bannerView=null;$('home-featured').replaceChildren();$('home-featured').classList.add('hidden');}
  }
  function renderHomeBanners(){
    stopHomeBanners();
    const target=$('home-featured'),items=state.banners;
    target.classList.toggle('hidden',!items.length);
    if(!items.length){bannerView=null;target.replaceChildren();return;}
    const signature=JSON.stringify(items.map(item=>[item.id,item.image_url,item.title,item.destination,item.display_seconds]));
    if(!bannerView||bannerView.signature!==signature){
      const card=button('',()=>{
        const item=bannerView?.item;if(!item)return;
        const mode={create_image:'image',image_to_video:'photo',text_to_video:'text'}[item.destination];
        if(mode)setMode(mode);else showPage('templates');
      },'home-featured-card');
      const frames=[document.createElement('img'),document.createElement('img')];
      for(const image of frames){image.alt='';image.decoding='async';image.loading='eager';image.width=1500;image.height=500;image.className='banner-frame';image.setAttribute('aria-hidden','true');card.append(image);}
      bannerView={signature,card,frames,index:0,active:0,item:null};target.replaceChildren(card);
    }
    const view=bannerView,run=bannerRun,epoch=state.epoch;
    const current=()=>bannerView===view&&run===bannerRun&&epoch===state.epoch&&state.user&&state.page==='home'&&!document.hidden;
    const prepare=async(image,item)=>{try{image.src=item.image_url;await image.decode();return image.naturalWidth>0;}catch(_){return false;}};
    const reveal=(index,slot)=>{
      const item=items[index];view.index=index;view.active=slot;view.item=item;
      view.card.setAttribute('aria-label',item.title||'Featured creation');
      view.frames.forEach((image,i)=>image.classList.toggle('is-visible',i===slot));
    };
    const schedule=()=>{
      if(!current()||items.length<2||matchMedia('(prefers-reduced-motion: reduce)').matches)return;
      const index=(view.index+1)%items.length,slot=1-view.active;
      // Keep the current frame visible while the next one loads and decodes.
      const ready=(async()=>{await new Promise(resolve=>setTimeout(resolve,260));if(!current())return false;return prepare(view.frames[slot],items[index]);})();
      bannerTimer=setTimeout(async()=>{
        const loaded=await ready;if(!current())return;
        if(loaded)reveal(index,slot);else view.index=index;
        schedule();
      },Math.max(3,Math.min(15,items[view.index].display_seconds||4))*1000);
    };
    if(view.item){schedule();return;}
    prepare(view.frames[0],items[0]).then(loaded=>{
      if(!current())return;
      if(loaded)reveal(0,0);
      schedule();
    });
  }
  function renderTemplates(){
    const hasTemplates=state.templates.length>0;
    document.querySelector('.home-template-panel').classList.remove('hidden');
    const categories=hasTemplates?['All',...new Set(state.templates.map(t=>t.category).filter(Boolean))]:[];
    if(!categories.includes(state.homeCategory))state.homeCategory='All';
    const filters=$('home-category-filters'),categoryKey=JSON.stringify(categories);
    if(filters.dataset.categories!==categoryKey){filters.replaceChildren();for(const category of categories){const tab=button(category,()=>{state.homeCategory=category;renderTemplates();},'');tab.dataset.category=category;filters.append(tab);}filters.dataset.categories=categoryKey;}
    for(const tab of filters.children){const selected=tab.dataset.category===state.homeCategory;tab.classList.toggle('active',selected);tab.setAttribute('aria-pressed',String(selected));}
    const query=$('template-search').value.toLowerCase();
    const home=state.templates.filter(t=>state.homeCategory==='All'||t.category===state.homeCategory).slice(0,10);
    for(const [target,entries] of [[$('home-templates'),home],[$('templates'),state.templates.filter(t=>(t.title+' '+t.category).toLowerCase().includes(query))]]){
      target.classList.toggle('empty-catalogue',!entries.length);
      let cards=templateCardCache.get(target.id);if(!cards){cards=new Map();templateCardCache.set(target.id,cards);}
      const fragment=document.createDocumentFragment();
      for(const item of entries){
        const key=String(item.id),saved=cards.get(key);
        let card=saved?.item===item?saved.card:null;
        if(!card){
          card=button('',()=>previewTemplate(item),'template-card');
          const image=document.createElement('img');image.src=item.poster_url;image.alt=item.title;image.loading='lazy';image.decoding='async';
          const poster=text('span','','template-poster');poster.append(image,text('span','View template','template-action'));
          card.append(poster,text('strong',item.title),text('small',item.category));cards.set(key,{item,card});
        }
        fragment.append(card);
      }
      target.replaceChildren(fragment);
      if(!entries.length){target.append(text('p',query&&hasTemplates?'No templates match your search.':'Templates are temporarily unavailable. Try refreshing shortly.','muted'));target.append(button('Refresh templates',()=>loadTemplates().catch(()=>toast('Could not refresh templates. Please try again.')),'secondary'));}
    }
  }
  function previewTemplate(item){$('preview-media').replaceChildren();const media=document.createElement(item.video_url?'video':'img');media.src=item.video_url||item.poster_url;if(item.video_url){media.controls=true;media.preload='metadata';}else media.alt=item.title;$('preview-media').append(media);$('preview-title').textContent=item.title;$('download-result').classList.add('hidden');$('use-template').classList.remove('hidden');$('use-template').onclick=()=>{
      $('preview-dialog').close();setMode({create_image:'image',text_to_video:'text',image_to_video:'photo'}[item.mode]||'image');$('prompt').value=item.prompt||'';promptCount();
      state.templateReferenceRequired=!!item.requires_reference;const rate=state.rates.find(r=>r.config.app_model_id===item.model_id&&(r.config.resolution||r.config.image_size)===item.resolution&&r.config.generated_audio===item.generated_audio);if(rate){$('model').value=modelId(rate);renderQualities();$('quality').value=rate.config.resolution||rate.config.image_size;$('sound').checked=!!item.generated_audio;renderSettings();}
      if(item.aspect_ratio)$('ratio').value=item.aspect_ratio;if(item.duration)$('duration').value=item.duration;if(item.requires_reference)$('mode-help').textContent='Add your own photo to recreate this template.';estimate();};$('preview-dialog').showModal();}
  async function loadPacks(){
    const run=++packsRun,epoch=state.epoch;
    const current=()=>run===packsRun&&epoch===state.epoch;
    $('payment-error').textContent='';$('orders-error').textContent='';
    $('payment-mode').textContent='Loading current web prices...';
    await Promise.all([
      api('/app/packs/').then(catalog=>{
        if(!current())return;
        state.packs=catalog.packs;$('packs').replaceChildren();
        window.MotionMiniPacks?.render(catalog.packs,pack=>buyPack(pack));
        if(new URLSearchParams(location.search).get('mini')==='1'&&!state.miniOpened){state.miniOpened=true;document.querySelector('[data-explore-mini]')?.click();}
        $('payment-mode').textContent=!catalog.enabled?'Credit pack prices are shown below. Web checkout is temporarily unavailable.':catalog.test?'Razorpay test mode. No live credits are added.':'One-time web purchases via Razorpay. No subscription.';
        document.querySelector('.phone-panel').classList.add('hidden');
        document.querySelector('.payment-explanation').classList.toggle('hidden',!catalog.enabled);
        $('phone').disabled=!catalog.enabled;
        for(const pack of catalog.packs.filter(p=>p.credits>=2500)){
          const card=text('article','','pack-card'+(pack.credits===10000?' featured-pack':''));
          const art=text('span','','pack-coins');art.setAttribute('aria-hidden','true');art.append(document.createElement('i'),document.createElement('i'));card.append(art);
          const logo=document.createElement('img');logo.className='pack-brand';logo.alt='';logo.src=document.querySelector('.public-brand img,.brand img').src;card.append(logo);
          card.append(text('span',pack.credits===10000?'Most popular':'ONE-TIME PACK','popular'),text('h3',pack.title),text('h2',new Intl.NumberFormat().format(pack.credits)),text('p','AI credits'),text('small','Purchased credits never expire'));
          card.append(text('strong',pack.amount_paise>0?money(pack.amount_paise,pack.currency):'Coming soon','pack-price'));
          const available=!!catalog.enabled&&pack.available!==false;
          const buy=button(available?(catalog.test?'Test checkout':'Buy credits'):'Checkout unavailable',()=>buyPack(pack),'primary');
          buy.dataset.packAvailable=String(available);buy.disabled=!available||state.paymentBusy;card.append(buy);$('packs').append(card);
        }
        if(!catalog.packs.length)$('packs').append(text('p','No web packs are available yet. Their separate prices must be configured and synchronized on the server.','notice'));
      }).catch(error=>{if(current()){$('packs').replaceChildren();$('payment-mode').textContent='Prices could not load.';$('payment-error').textContent=error.message+' Use Refresh prices to retry.';}}),
      api('/app/payments/').then(orders=>{if(current())renderOrders(orders.orders);}).catch(error=>{if(current())$('orders-error').textContent='Purchase history could not load. '+error.message;})
    ]);
  }
  let checkoutPhone=null;
  function clearCheckoutPhone(){
    if(!checkoutPhone)return;
    checkoutPhone.run++;checkoutPhone.controller?.abort();checkoutPhone.controller=null;
    checkoutPhone.input.value='';checkoutPhone.pack=null;
    if(checkoutPhone.dialog.open)checkoutPhone.dialog.close();
  }
  function buyPack(pack){
    if(!pack||state.paymentBusy||!state.user)return;
    if(!checkoutPhone){
      const dialog=document.createElement('dialog');dialog.id='checkout-phone-dialog';dialog.className='checkout-phone-dialog';dialog.setAttribute('aria-labelledby','checkout-phone-title');
      const header=text('div','','checkout-phone-header'),intro=text('div','');
      intro.append(text('span','SECURE CHECKOUT','eyebrow'));
      const heading=text('h2','Continue to Razorpay');heading.id='checkout-phone-title';intro.append(heading);
      const close=button(String.fromCharCode(215),()=>clearCheckoutPhone(),'checkout-phone-close');close.setAttribute('aria-label','Close checkout');close.id='checkout-phone-close';header.append(intro,close);
      const summary=text('div','','checkout-phone-summary');summary.id='checkout-phone-summary';summary.setAttribute('data-user-content','');
      const form=document.createElement('form');form.noValidate=true;
      const label=text('label','Phone number');label.htmlFor='checkout-phone';
      const input=document.createElement('input');input.id='checkout-phone';input.type='tel';input.inputMode='tel';input.autocomplete='tel';input.maxLength=16;input.required=true;input.setAttribute('aria-describedby','checkout-phone-help checkout-phone-error');
      const help=text('p','Enter the phone number to use for this checkout.','muted');help.id='checkout-phone-help';
      const error=text('p','','error');error.id='checkout-phone-error';error.setAttribute('role','alert');
      const actions=text('div','','checkout-phone-actions'),proceed=button('Continue to Razorpay',null,'primary'),cancel=button('Cancel',()=>clearCheckoutPhone(),'quiet');proceed.type='submit';proceed.id='checkout-phone-continue';cancel.id='checkout-phone-cancel';actions.append(proceed,cancel);
      form.append(label,input,help,error,actions);dialog.append(header,summary,form);document.body.append(dialog);
      checkoutPhone={dialog,input,summary,error,proceed,pack:null,run:0,controller:null};
      dialog.addEventListener('cancel',event=>{event.preventDefault();clearCheckoutPhone();});
      dialog.addEventListener('close',()=>{checkoutPhone.controller?.abort();});
      input.addEventListener('input',()=>{input.removeAttribute('aria-invalid');error.textContent='';});
      form.onsubmit=async event=>{
        event.preventDefault();const ui=checkoutPhone,phone=input.value.trim();
        if(ui.controller||!ui.pack)return;
        if(!/^\+?[0-9]{10,15}$/.test(phone)){error.textContent='Enter a valid phone number, including country code if needed.';input.setAttribute('aria-invalid','true');input.focus();return;}
        const run=ui.run,epoch=state.epoch,pack=ui.pack,controller=new AbortController();ui.controller=controller;
        $('phone').value=phone;error.textContent='';proceed.disabled=true;input.disabled=true;proceed.textContent='Opening checkout...';
        try{const ok=await submitPack(pack,phone,controller.signal);if(run===ui.run&&epoch===state.epoch&&ok)dialog.close();}
        catch(failure){if(run===ui.run&&epoch===state.epoch&&failure.name!=='AbortError')error.textContent=failure.message;}
        finally{if(run===ui.run){ui.controller=null;proceed.disabled=false;input.disabled=false;proceed.textContent='Continue to Razorpay';}}
      };
    }
    const ui=checkoutPhone;ui.run++;ui.pack=pack;ui.controller=null;ui.error.textContent='';ui.input.removeAttribute('aria-invalid');ui.input.disabled=false;ui.proceed.disabled=false;ui.proceed.textContent='Continue to Razorpay';ui.input.value=$('phone').value;
    ui.summary.replaceChildren(text('strong',new Intl.NumberFormat().format(pack.credits)+' credits'),text('span',money(pack.amount_paise,pack.currency||'INR')));
    if(!ui.dialog.open)ui.dialog.showModal();ui.input.focus();
    window.MotionI18n?.refresh();
  }
  let razorpayScriptPromise=null;
  function loadRazorpay(){if(window.Razorpay)return Promise.resolve();if(!razorpayScriptPromise)razorpayScriptPromise=new Promise((resolve,reject)=>{const script=document.createElement('script');script.src='https://checkout.razorpay.com/v1/checkout.js';script.async=true;script.onload=()=>resolve();script.onerror=()=>{razorpayScriptPromise=null;reject(Error('Razorpay checkout could not load. Check your connection and retry.'));};document.head.append(script);});return razorpayScriptPromise;}
  async function submitPack(pack,phone,signal){if(!pack||state.paymentBusy)return false;if(!/^\+?[0-9]{10,15}$/.test(phone)){$('payment-error').textContent='Enter your phone number for Razorpay checkout.';$('phone').focus();return;}state.paymentBusy=true;$('payment-error').textContent='';let opened=false;for(const node of $('packs').querySelectorAll('button'))node.disabled=true;
    try{let saved;try{saved=JSON.parse(savedStore.getItem('motion-web-purchase:'+state.user.id)||'null');}catch(_){}if(!saved||saved.pack!==pack.id||saved.phone!==phone)saved={pack:pack.id,phone,request_key:crypto.randomUUID()};savedStore.setItem('motion-web-purchase:'+state.user.id,JSON.stringify(saved));const data=await api('/app/payments/',{method:'POST',body:JSON.stringify(saved),signal});await loadRazorpay();const checkout=new window.Razorpay({...data.checkout,handler:async response=>{try{const verified=await api('/app/payments/'+encodeURIComponent(data.order.id)+'/confirm/',{method:'POST',body:JSON.stringify(response)});if(verified.order.state==='paid'){savedStore.removeItem('motion-web-purchase:'+state.user.id);toast(verified.order.test?'Razorpay test payment verified. No live credits were added.':'Payment verified. Your shared credit balance is updated.');await refreshWallet();if(state.page==='credits')await loadPacks();}}catch(error){$('payment-error').textContent=error.message+' You can use Check status under Your web purchases.';}} ,modal:{ondismiss:()=>{state.paymentBusy=false;for(const node of $('packs').querySelectorAll('button'))node.disabled=node.dataset.packAvailable!=='true';checkOrder(data.order.id);}}});checkout.open();opened=true;return true;}
    catch(error){if(error.name!=='AbortError')$('payment-error').textContent=error.message;throw error;}
    finally{if(!opened){state.paymentBusy=false;for(const node of $('packs').querySelectorAll('button'))node.disabled=node.dataset.packAvailable!=='true';}}
  }
  function renderOrders(orders){$('orders').replaceChildren();for(const order of orders){const row=text('div','','order'),info=text('div','');info.append(text('strong',new Intl.NumberFormat().format(order.credits)+' credits'),text('p',money(order.amount_paise)+' · '+order.state+(order.provider==='razorpay'&&order.test?' · test':'')));row.append(info);if(order.provider==='razorpay'&&order.state==='pending')row.append(button('Check status',()=>checkOrder(order.id)));$('orders').append(row);}if(!orders.length)$('orders').append(text('p','Your verified web payments will appear here.','muted'));}
  async function checkOrder(id){try{const data=await api('/app/payments/'+encodeURIComponent(id)+'/verify/',{method:'POST',body:'{}'});if(data.order.state==='paid'){savedStore.removeItem('motion-web-purchase:'+state.user.id);toast(data.order.test?'Test payment verified. No live credits were added.':'Payment verified. Your shared credit balance is updated.');await refreshWallet();}else {if(data.order.expired||['failed','refunded'].includes(data.order.state))savedStore.removeItem('motion-web-purchase:'+state.user.id);toast(data.order.expired&&data.order.state==='pending'?'Checkout expired. Choose a pack again to start a new checkout.':'Payment status: '+data.order.state+'. Pending payments remain recoverable.');}if(state.page==='credits')await loadPacks();}catch(error){$('payment-error').textContent=error.message;}}
  document.querySelectorAll('[data-page]').forEach(node=>node.onclick=()=>showPage(node.dataset.page));
  document.querySelectorAll('[data-mode]').forEach(node=>node.onclick=()=>setMode(node.dataset.mode));
  document.querySelectorAll('[data-open-mode]').forEach(node=>node.onclick=()=>setMode(node.dataset.openMode));
  document.querySelectorAll('[data-filter]').forEach(node=>node.onclick=()=>{state.filter=node.dataset.filter;for(const tab of document.querySelectorAll('[data-filter]'))tab.classList.toggle('active',tab===node);renderProjects();});
  $('refresh-packs').onclick=()=>loadPacks();
  $('model').onchange=renderQualities;$('quality').onchange=renderSettings;$('sound').onchange=()=>{const checked=$('sound').checked;renderSettings();$('sound').checked=checked;renderSettings();};$('ratio').onchange=estimate;$('duration').onchange=estimate;
  $('photos').onchange=()=>{const max=state.mode==='long'?2:state.mode==='story'?(state.rate?.config.max_reference_images||0):1;const files=[...$('photos').files];if(files.length>max){toast(`Choose up to ${max} photo(s) for this model.`);return;}if(files.some(f=>!['image/jpeg','image/png','image/webp'].includes(f.type))){toast('Choose JPG, PNG or WebP photos.');return;}state.photos=files;previews();};
  $('video').onchange=async()=>{
    const file=$('video').files[0],epoch=state.epoch,choice=++state.videoChoice;
    if(!file){state.video=null;previews();return;}
    if(file.size>200*1024*1024||file.type!=='video/mp4'){toast('Choose an MP4 reference smaller than 200 MB.');return;}
    state.videoChecking=true;$('create').disabled=true;
    try{const info=await videoInfo(file);
      if(!Number.isFinite(info.duration)||info.duration<3||info.duration>15||[info.width,info.height].some(edge=>edge<720||edge>3840))throw Error('Reference videos must be 3-15 seconds, with each edge between 720 and 3840 pixels.');
      if(epoch===state.epoch&&choice===state.videoChoice){state.video=file;previews();}
    }catch(error){if(epoch===state.epoch&&choice===state.videoChoice)toast(error.message);}
    finally{if(epoch===state.epoch&&choice===state.videoChoice){state.videoChecking=false;renderSettings();}}
  };
  $('clear-media').onclick=clearMedia;$('clear-prompt').onclick=()=>{$('prompt').value='';promptCount();};$('prompt').oninput=promptCount;
  $('inspire').onclick=()=>{$('prompt').value=state.mode==='long'?'Two adventurers discover a hidden city. They speak English. Begin with a mystery, reveal a secret and end with a hopeful discovery.':state.mode==='image'?'A cinematic portrait in a luminous futuristic city, natural facial features, violet and blue light, beautiful detail.':'A slow cinematic camera move through a golden-hour landscape, natural movement, gentle light and a sense of wonder.';promptCount();};
  $('generation-view-project').onclick=()=>{
    const started=state.startedJob;$('generation-started-dialog').close();
    if(!started||started.account!==state.user?.id)return;
    state.filter='all';document.querySelectorAll('[data-filter]').forEach(node=>node.classList.toggle('active',node.dataset.filter==='all'));
    renderProjects();showPage('projects');
  };
  $('generation-keep-creating').onclick=()=>$('generation-started-dialog').close();
  $('generation-started-dialog').addEventListener('close',()=>{state.startedJob=null;});
  $('create').onclick=beginCreate;$('quote-confirm').onclick=confirmCreate;$('quote-cancel').onclick=()=>$('quote-dialog').close();
  $('cancel-upload').onclick=()=>{if(state.submission){toast('The submission may already be saved. Recover it using the same request.');return;}state.createRun++;uploadRequest?.abort();for(const request of state.requests)request.abort();setBusy(false);};
  $('recover-create').onclick=async()=>{if(state.busy)return;setBusy(true);try{await submitSaved();}catch(error){$('create-error').textContent=error.message;}finally{setBusy(false);}};
  $('balance').onclick=()=>showPage('credits');$('template-search').oninput=renderTemplates;$('refresh-orders').onclick=()=>loadPacks().catch(error=>$('payment-error').textContent=error.message);
  $('refresh-projects').onclick=()=>refreshProjects(false).catch(error=>$('projects-error').textContent=error.message);$('more-projects').onclick=()=>refreshProjects(true).catch(error=>$('projects-error').textContent=error.message);
  $('close-preview').onclick=()=>$('preview-dialog').close();$('preview-dialog').addEventListener('close',()=>{for(const video of $('preview-media').querySelectorAll('video')){video.pause();video.removeAttribute('src');video.load();}$('preview-media').replaceChildren();});
  $('signout').onclick=async()=>{try{await api('/app/logout/',{method:'POST',body:'{}'});window.google?.accounts?.id?.disableAutoSelect();try{localStorage.removeItem('motion-web-account');}catch(_){}forgetAccount();await initialize();}catch(error){toast(error.message);}};
  $('mobile-signout').onclick=()=>$('signout').click();
  function updateSettingsTheme(){$('settings-theme').textContent=document.documentElement.dataset.theme==='light'?'Use dark theme':'Use light theme';}
  function toggleTheme(){window.MotionWebTheme.set(document.documentElement.dataset.theme==='light'?'dark':'light');updateSettingsTheme();}
  $('theme').onclick=toggleTheme;$('settings-theme').onclick=toggleTheme;
  $('open-feedback').onclick=()=>{if(!state.user)return;$('feedback-error').textContent='';$('feedback-message').value='';$('feedback-rating').value='';$('feedback-dialog').showModal();};
  $('cancel-feedback').onclick=()=>$('feedback-dialog').close();
  $('feedback-form').onsubmit=async event=>{
    event.preventDefault();if(!state.user)return;
    const button=$('submit-feedback');button.disabled=true;$('feedback-error').textContent='';
    try{
      const rating=$('feedback-rating').value;
      await api('/api/v1/feedback',{method:'POST',body:JSON.stringify({topic:$('feedback-topic').value,rating:rating?Number(rating):null,message:$('feedback-message').value})});
      $('feedback-dialog').close();toast('Thanks for helping us improve MotionMagic AI.');
    }catch(error){$('feedback-error').textContent=error.message;}
    finally{button.disabled=false;}
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stopHomeBanners();if(!document.hidden&&state.user){if(state.page==='home')renderHomeBanners();refreshWallet().catch(()=>{});pollActive();}});
  window.addEventListener('online',()=>{if(state.user)pollActive();});
  window.addEventListener('storage',event=>{if(event.key==='motion-web-account'&&state.user&&event.newValue!==state.user.id){forgetAccount();initialize();}});
  window.addEventListener('motion-language-change',()=>{
    if(!state.user&&window.google?.accounts?.id&&$('google-button').children.length){
      $('google-button').replaceChildren();
      google.accounts.id.renderButton($('google-button'),{theme:'outline',size:'large',shape:'pill',width:Math.max(200,Math.min(400,Math.floor($('google-button').clientWidth||320))),text:'continue_with',locale:document.documentElement.lang||'en'});
    }
  });
  function setupVideoStudio(){
    const dialog=$('video-studio-dialog');
    if(!dialog)return;
    if(planTier)$('quote-note').textContent='Your plan usage includes work in progress.';
    const host=$('video-studio-content'),status=$('video-studio-status');
    const base='/api/v2/video-studio';
    const aurora=text('div','','studio-aurora'), logo=document.createElement('img');
    logo.src=document.querySelector('link[rel=icon]')?.href||'';
    logo.alt='MotionMagic AI';
    aurora.append(logo);
    $('video-studio-loader').before(aurora);
    const name={template_videos:'Template Videos',images:'AI Images',motion_seconds:'GenAI Video seconds',avatar_videos:'Avatar Videos'};
    let screen=0;
    const options=(select,items)=>{
      for(const [value,label] of items)select.add(new Option(label,value));
    };
    const field=(form,label,node)=>{
      const wrapper=text('label',label);
      wrapper.append(node);form.append(wrapper);
    };
    const send=(suffix,data,headers)=>api(base+suffix,{method:'POST',body:JSON.stringify(data),headers});
    const topUpButton=()=>button('Top Up',()=>{
      dialog.close();
      showPage('credits',true);
    });
    document.addEventListener('motion-plan-limit', event=>{
      if(document.querySelector('.plan-upgrade'))return;
      const popup=document.createElement('dialog');
      popup.className='plan-upgrade';
      popup.setAttribute('aria-labelledby','plan-limit-title');
      const title=text('h2',planTier==='max'?planLabel+' plan limit':'Upgrade your plan');
      title.id='plan-limit-title';
      const close=button('Go back',()=>popup.close());
      const content=text('div','','plan-upgrade-body');
      const view=button(planTier==='max'?'View my plan':'Compare plans',async()=>{
        view.disabled=true;
        try{
          const data=await api(base+'/plans?usage=1');
          if(!popup.open)return;
          if(!data.plan_mode)throw Error('Reopen My Plan to refresh your account.');
          popup.classList.add('comparing');
          title.textContent='My Plan';
          content.replaceChildren();
          renderPlan(data.plan_mode,content);
          close.focus();
        }catch(error){
          view.disabled=false;
          reason.textContent=error.message;
        }
      },'primary');
      const reason=text('p',event.detail);
      content.append(text('strong',planLabel+' plan'),reason,view);
      popup.append(title,content,close);
      popup.addEventListener('close',()=>popup.remove(),{once:true});
      document.body.append(popup);
      popup.showModal();
    });
    function renderPlan(plan,target){
      const {tiers,features}=plan;
      const current=tiers.find(t=>t.id===plan.current);
      const index=tiers.indexOf(current);
      const columns=window.matchMedia('(max-width:850px)').matches?
        [...tiers.slice(index),...tiers.slice(0,index)]:tiers;
      const hero=text('div','','plan-hero');
      hero.append(text('span','✦   CURRENT PLAN'),text('strong',current.name),
        text('small',current.price?'₹'+current.price.toLocaleString('en-IN')+' / month':'One-time free uses'));
      const panel=text('section','','plan-panel'),usage=text('section','','plan-panel');
      const tabs=text('div','','plan-actions plan-switch');
      const showUsage=selected=>{
        panel.hidden=selected;
        usage.hidden=!selected;
        for(const [control,pressed] of [[compare,!selected],[details,selected]]){
          control.setAttribute('aria-pressed',String(pressed));
          control.className=pressed?'primary':'quiet';
        }
      };
      const compare=button('Compare plans',()=>showUsage(false)),details=button('Usage',()=>showUsage(true));
      tabs.append(compare,details);
      showUsage(false);
      const heading=text('div','','plan-heading');
      heading.append(text('h3',plan.reset?'Monthly usage':'Free uses'),
        text('small',plan.reset?(plan.play_product&&!plan.renewing?'Access ends · ':'Next reset · ')+new Date(plan.reset+'T00:00:00Z').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'})+' IST':'One time'));
      const meters=text('div','','plan-meters');
      usage.append(heading,meters);
      const viewport=text('div','','plan-scroll');
      viewport.tabIndex=0;
      viewport.setAttribute('role','region');
      viewport.setAttribute('aria-label','Compare all plans');
      const table=text('table','','plan-grid');
      const header=table.createTHead().insertRow();
      header.append(text('th','Features'));
      for(const tier of columns){
        const th=text('th',tier.id==='pro'?'★ '+tier.name:tier.name,tier===current?'plan-focus':'');
        th.scope='col';
        if(tier===current)th.setAttribute('aria-current','true');
        th.append(text('strong',tier.price?'₹'+tier.price.toLocaleString('en-IN'):'₹0'),
          text('small',tier.price?'per month':'one time'));
        header.append(th);
      }
      const body=table.createTBody();
      for(const f of features){
        const row=body.insertRow(), label=text('th',f.label);
        label.scope='row';
        const total=current.limits[f.key],unit=f.unit?' '+f.unit:'';
        const card=text('div','','plan-meter');
        const info=text('div','','plan-meter-title');
        info.append(text('strong',f.label));
        card.append(info);
        if(f.key==='image_story_seconds'||!total){
          info.append(text('small',f.key==='image_story_seconds'?'Preview only':'Not included'));
          if(f.key==='image_story_seconds')label.append(text('small','Preview only'));
        }else{
          info.append(text('b',Math.max(0,total-f.used)+unit+' left'));
          const meter=document.createElement('progress');
          meter.max=total;meter.value=f.used;meter.setAttribute('aria-label',f.label+' used');
          card.append(meter,text('small',f.used+' of '+total+unit+' used'));
        }
        meters.append(card);
        row.append(label);
        for(const tier of columns){
          const count=tier.limits[f.key];
          row.append(text('td',count?count+unit:'—',tier===current?'plan-focus':''));
        }
      }
      viewport.append(table);
      const bar=text('div','','plan-heading');
      const controls=text('div','','plan-arrows');
      for(const direction of [-1,1]){
        const arrow=button(direction<0?'‹':'›',()=>{
          const step=header.cells[1].getBoundingClientRect().width;
          const end=viewport.scrollWidth-viewport.clientWidth;
          const next=viewport.scrollLeft+direction*step;
          viewport.scrollTo({left:next>end+2?0:next< -2?end:next,
            behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
        });
        arrow.setAttribute('aria-label',direction<0?'Previous plan':'Next plan');
        controls.append(arrow);
      }
      bar.append(text('h3','All plans'),controls);
      const notes=text('details','','plan-notes');
      notes.append(text('summary','How limits work'),
        text('p','Free uses are one-time. Paid limits reset monthly. A dash means the feature isn’t included.'),
        text('p','GenAI time covers Image to Video, Text to Video and Continue Story. Voiceover time is estimated from script length.'));
      panel.append(text('small','Monthly allowances share a generation budget.'),bar,viewport,notes);
      usage.append(text('small','Usage includes work in progress. Voiceover time is estimated from script length.'));
      target.append(hero,tabs,panel,usage,text('small',plan.play_monthly?'Manage monthly subscriptions in MotionMagic AI on Android.':'Preview only · Checkout is disabled','plan-disclaimer'));
    }
    const renderUsage=(data,target=host)=>{
      if(data.plan_mode)return renderPlan(data.plan_mode,target);
      const details=text('section',''), comparison=text('section','');
      const actions=text('div','','plan-actions');
      const upgrade=button('Upgrade Plan',()=>selectUpgrade(true),'primary');
      const viewUsage=button('Credit usage',()=>selectUpgrade(false));
      const topUp=text('div','','plan-top-up');
      topUp.append(text('small','Prefer a one-time purchase?','muted'),topUpButton());
      actions.append(upgrade,viewUsage);
      function selectUpgrade(selected){
        comparison.hidden=!selected;
        details.hidden=selected;
        upgrade.setAttribute('aria-pressed',String(selected));
        viewUsage.setAttribute('aria-pressed',String(!selected));
      }
      selectUpgrade(true);
      const wallet=data.credit_usage;
      if(wallet){
        const panel=text('section','','creation-block studio-balance');
        const count=key=>wallet[key].toLocaleString();
        panel.append(text('strong',[wallet.plan,wallet.status].filter(Boolean).join(' · ')),
          text('h3',count('available')+' credits available'));
        target.append(panel);
        const breakdown=text('section','','creation-block studio-balance');
        if(wallet.expires_at)breakdown.append(text('p','Billing period ends '+new Date(wallet.expires_at).toLocaleDateString(undefined,{dateStyle:'medium'})));
        if(wallet.monthly_granted!=null){
          breakdown.append(text('p',count('monthly_used')+' of '+count('monthly_granted')+' monthly credits used · '+count('monthly_reserved')+' on hold'));
          const used=document.createElement('progress');
          used.max=Math.max(1,wallet.monthly_granted);
          used.value=wallet.monthly_used;
          used.style.width='100%';
          used.setAttribute('aria-label','Monthly credits used');
          breakdown.append(used);
        }
        for(const [label,key] of [['Monthly credits left','monthly'],['Free credits left','free'],['Top-up credits left','purchased']]){
          const line=text('div','');
          line.append(text('span',label),text('strong',count(key)));breakdown.append(line);
        }
        breakdown.append(text('small',count('reserved')+' credits on hold for work in progress. Your available balance already excludes them.','muted'),
          text('small','We use monthly credits first, then free credits, then top-ups.','muted'));
        details.append(breakdown);
      }else target.append(text('p','Credit balance unavailable. Reopen My Plan to retry.'));
      target.append(actions,topUp,details,comparison);
      const usage=text('div','','studio-allowances');
      for(const row of data.free_allowances){
        const line=text('div','','creation-block');
        const status=row.remaining===0?'None left':row.available?row.remaining+' left':'Unavailable';
        line.append(text('strong',name[row.id]),text('p',(row.included-row.remaining)+' of '+row.included+' used · '+status));
        const meter=document.createElement('progress');
        meter.max=Math.max(1,row.included);
        meter.value=row.included-row.remaining;
        meter.setAttribute('aria-label',name[row.id]);
        line.append(meter);
        usage.append(line);
      }
      details.append(text('h3','Free uses'),text('p','These one-time limits are separate from credits. Counts include work in progress.','muted'),usage);
      comparison.append(text('h3','Compare monthly plans'),text('p','Preview only. Prices may change. To buy credits today, choose Top Up.','muted'));
      const list=text('div','','orders');
      for(const plan of data.plans){
        const item=text('article','','order');
        const description=text('div','');
        const counts=plan.estimated_outputs;
        description.append(text('strong',plan.name),text('p',`${plan.monthly_credits.toLocaleString()} credits/month`),
          text('p',`Max length · Image story ${plan.image_story_max_seconds}s · GenAI ${plan.motion_max_seconds}s`));
        if(counts){
          const estimates=text('section','','studio-balance');
          estimates.append(text('small','Estimates if you spend all credits on one type','muted'));
          for(const [key,label] of [
            ['template_videos','Template videos'],['images','AI images'],
            ['image_stories_at_max',`Image stories · ${plan.image_story_max_seconds}s each`],
            ['motion_videos_at_max',`GenAI videos · ${plan.motion_max_seconds}s each`],
            ['avatar_videos_15_seconds','Avatar videos · 15s each']
          ]){
            if(counts[key]==null)continue;
            const line=text('div','');
            line.append(text('span',label),text('strong',counts[key].toLocaleString()));
            estimates.append(line);
          }
          description.append(estimates);
        }
        item.append(description,text('strong',`${money(plan.monthly_price_paise)}/mo`));list.append(item);
      }
      comparison.append(list,text('p','Actual costs depend on the model and settings. Check the cost before you create.','muted'));
    };
    function renderCreation(mode,data,plans,current){
      const isTemplate=mode==='templates'||mode==='sample';
      const kind=isTemplate?'template':mode==='trial'?'genai':mode;
      const form=document.createElement('form'), prompt=document.createElement('textarea');
      const review=button('Review creation',null,'primary'), confirm=button('Create',null,'primary');
      const summary=text('div',''), trial=document.createElement('input');
      const category=document.createElement('select'), template=document.createElement('select');
      const questions=document.createElement('details'), photo=document.createElement('input');
      const aspect=document.createElement('select');
      const subtitles=document.createElement('input'), consent=document.createElement('input');
      const output=document.createElement('select'), style=document.createElement('select'), duration=document.createElement('select');
      const focus=document.createElement('input'), lyrics=document.createElement('textarea');
      const account=state.user.id;
      const recoveryKey='motion-video-studio-submit:'+account;
      let quote=null,key=null,photoId=null,uploaded=null,locked=false;
      const active=()=>current===screen&&state.user?.id===account;
      for(const input of [trial,subtitles,consent])input.type='checkbox';
      subtitles.checked=true;
      photo.type='file';photo.accept='image/jpeg,image/png,image/webp';
      const selectedPhoto=document.createElement('img');
      selectedPhoto.alt='Selected photo';
      selectedPhoto.style.cssText='display:block;width:100%;height:180px;object-fit:contain;border-radius:16px;margin:8px 0';
      function clearPhoto(){
        if(selectedPhoto.src)URL.revokeObjectURL(selectedPhoto.src);
        selectedPhoto.removeAttribute('src');selectedPhoto.remove();
        photo.value='';photoId=null;uploaded=null;
      }
      photo.onchange=()=>{
        const file=photo.files?.[0];
        if(!file){clearPhoto();return;}
        if(selectedPhoto.src)URL.revokeObjectURL(selectedPhoto.src);
        selectedPhoto.src=URL.createObjectURL(file);
        photo.after(selectedPhoto);
      };
      dialog.addEventListener('close',clearPhoto,{once:true});
      prompt.rows=4;prompt.maxLength={template:330,avatar:100,song:300,genai:500}[kind];
      prompt.required=!isTemplate;
      const details=text('div',''), suggestion=text('p','','muted'), script=text('p','','muted');
      const idea=text('div',''), extra=document.createElement('details');
      const loader=$('video-studio-loader');
      form.className='studio-flow';
      summary.className='studio-review';
      script.className='studio-script';
      let analysis=null,editedScenes=null;
      const editor=text('section','','studio-editor');
      editor.hidden=true;
      let slideTimer, pictureSet={}, currentSlide=0, tool='Text', playing=false;
      const previews=new Map();
      function stopSlides(){
        clearTimeout(slideTimer);playing=false;
      }
      function releasePreviews(){
        stopSlides();
        for(const url of previews.values())URL.revokeObjectURL(url);
        previews.clear();
      }
      dialog.addEventListener('close',releasePreviews,{once:true});
      function clearEdits(){
        editedScenes=null;editor.replaceChildren();editor.hidden=true;
        form.classList.remove('on-canvas');review.hidden=false;script.hidden=false;
        releasePreviews();currentSlide=0;
      }
      const defaultFrame=()=>({mode:'fill',x:0,y:0,zoom:1,rotation:0});
      function positionPhoto(image,frame){
        if(!image.naturalWidth){
          image.onload=()=>positionPhoto(image,frame);
          return;
        }
        const [w,h]=aspect.value.split(':').map(Number);
        const turned=frame.rotation%180!==0;
        const iw=image.naturalWidth,ih=image.naturalHeight;
        const scale=(frame.mode==='fit'?Math.min:Math.max)(w/(turned?ih:iw),h/(turned?iw:ih));
        Object.assign(image.style,{
          position:'absolute',maxWidth:'none',maxHeight:'none',
          width:100*scale*iw/w+'%',height:100*scale*ih/h+'%',
          left:(50+frame.x*100)+'%',top:(50+frame.y*100)+'%',
          objectFit:'fill',
          transform:'translate(-50%,-50%) rotate('+frame.rotation+'deg) scale('+frame.zoom+')'
        });
      }
      function photoControls(stage,strip,row){
        const frame=row.frame??=defaultFrame();
        const zoom=document.createElement('input');
        zoom.type='range';zoom.min='0.5';zoom.max='3';zoom.step='0.01';
        zoom.setAttribute('aria-label','Zoom photo');
        const percent=text('span','');
        const modes=text('div','','canvas-tabs');
        const fit=button('Fit',()=>apply({...defaultFrame(),mode:'fit',rotation:frame.rotation}));
        const fill=button('Fill',()=>apply({...defaultFrame(),rotation:frame.rotation}));
        modes.append(fit,fill,button('Rotate',()=>apply({rotation:(frame.rotation+90)%360})));
        const slider=text('div','','photo-zoom');
        slider.append(zoom,percent,button('Reset',()=>apply(defaultFrame())));
        function apply(values){
          Object.assign(frame,values);
          frame.zoom=Math.max(.5,Math.min(3,frame.zoom));
          for(const axis of ['x','y'])frame[axis]=Math.max(-.45,Math.min(.45,frame[axis]));
          zoom.value=frame.zoom;percent.textContent=Math.round(frame.zoom*100)+'%';
          fit.setAttribute('aria-pressed',String(frame.mode==='fit'));
          fill.setAttribute('aria-pressed',String(frame.mode==='fill'));
          positionPhoto(stage.querySelector('img'),frame);
          positionPhoto(strip.children[currentSlide].querySelector('img'),frame);
        }
        zoom.oninput=()=>apply({zoom:Number(zoom.value)});
        editor.append(modes,slider);
        stage.classList.add('moving-photo');
        stage.tabIndex=0;
        stage.setAttribute('aria-label','Move photo with arrow keys or drag. Drag corners to resize.');
        for(let i=0;i<4;i++)stage.append(text('i','','photo-corner'));
        stage.onkeydown=e=>{
          const delta={ArrowUp:[0,-.02],ArrowDown:[0,.02],ArrowLeft:[-.02,0],ArrowRight:[.02,0]}[e.key];
          if(delta){e.preventDefault();apply({x:frame.x+delta[0],y:frame.y+delta[1]});}
        };
        const contacts=new Map();
        let resize=false;
        const distance=(a,b)=>Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY);
        stage.onpointerdown=e=>{
          if(contacts.size>=2||e.button!==0)return;
          e.preventDefault();stage.setPointerCapture(e.pointerId);
          resize=contacts.size===0&&e.target.classList.contains('photo-corner');
          contacts.set(e.pointerId,e);
        };
        stage.onpointermove=e=>{
          const previous=contacts.get(e.pointerId);
          if(!previous)return;
          const bounds=stage.getBoundingClientRect();
          const other=Array.from(contacts.values()).find(point=>point!==previous);
          contacts.set(e.pointerId,e);
          const anchor=other||{clientX:bounds.left+bounds.width/2,clientY:bounds.top+bounds.height/2};
          const factor=resize||other?distance(anchor,e)/Math.max(1,distance(anchor,previous)):1;
          const drag=resize?0:other ? .5 : 1;
          apply({x:frame.x+drag*(e.clientX-previous.clientX)/bounds.width,
            y:frame.y+drag*(e.clientY-previous.clientY)/bounds.height,zoom:frame.zoom*factor});
        };
        stage.onlostpointercapture=stage.onpointerup=stage.onpointercancel=e=>contacts.delete(e.pointerId);
        apply({});
      }
      function costSummary(){
        const cost=quote.credits, balance=state.available;
        const note=planTier?(quote.plan_usage||'Included in your plan'):!cost?'Free allowance · No wallet credits required':
          !Number.isFinite(balance)?cost+' credits · Confirm to start':
          balance<cost?balance+' available · '+(cost-balance)+' more credits required':
          balance+' available · '+(balance-cost)+' left after creation';
        return text('strong',note,'studio-cost');
      }
      function changeScenes(action){
        if(locked)return;
        const i=currentSlide, row=editedScenes[i];
        const images=new Map(editedScenes.map((s,index)=>[s,previews.get(index)]));
        if(action==='add'){
          if(editedScenes.length>=12)return;
          currentSlide++;
          editedScenes.splice(currentSlide,0,{title:'',narration:'',photo_id:'',stock_index:-1,
            position:'Middle',font:'Bold',colour:'White'});
          tool='Text';
        }else if(action==='remove'){
          if(editedScenes.length<=4||!window.confirm('Remove scene '+(i+1)+' and its voiceover?'))return;
          if(images.get(row))URL.revokeObjectURL(images.get(row));
          editedScenes.splice(i,1);
          currentSlide=Math.min(i,editedScenes.length-1);
        }else{
          const next=i+action;
          if(next<0||next>=editedScenes.length)return;
          editedScenes.splice(i,1);
          editedScenes.splice(next,0,row);
          currentSlide=next;
        }
        previews.clear();
        editedScenes.forEach((s,j)=>{if(images.get(s))previews.set(j,images.get(s));});
        drawCanvas(false);
        if(action==='add')editor.querySelector('textarea')?.focus();
      }
      function drawCanvas(viewing){
        form.classList.add('on-canvas');
        editor.hidden=false;review.hidden=viewing;confirm.hidden=!viewing;
        const row=editedScenes[currentSlide];
        const imageFor=(scene,i)=>{
          const image=document.createElement('img');
          image.alt='Scene '+(i+1);
          const src=previews.get(i)||Array.from(stockSelected.values())[scene.stock_index??i]?.thumbnail;
          if(!src&&!pictureSet[scene.picture])return text('div','','new-scene-art');
          image.src=src||'data:image/jpeg;base64,'+pictureSet[scene.picture];
          if(scene.photo_id&&scene.frame)positionPhoto(image,scene.frame);
          return image;
        };
        const heading=text('div','','canvas-heading');
        heading.append(button('←',()=>{
          if(locked)return;
          stopSlides();
          if(viewing)drawCanvas(false);
          else if(window.confirm('Return to the script and discard storyboard edits?')){
            clearEdits();reset();updateOptions();
          }
        }),text('h3',viewing?'04   Review video':'03   Storyboard'));
        const stage=text('div','','canvas-stage');
        stage.dataset.format=aspect.value;
        const title=text('span',row.title,'canvas-title');
        title.dir='auto';
        function styleTitle(){
          title.textContent=row.title;
          title.dataset.position=row.position;title.dataset.font=row.font;title.dataset.colour=row.colour;
          title.classList.toggle('selected',!viewing&&tool==='Text');
          title.style.fontSize='clamp(13px,'+Math.min(10,66/Math.sqrt(Math.max(1,row.title.length)))+'cqw,38px)';
        }
        styleTitle();
        const timing=viewing?' · ~'+row.duration_seconds+'s':'';
        stage.append(imageFor(row,currentSlide),title,text('small',(currentSlide+1)+' / '+editedScenes.length+timing));
        editor.replaceChildren(heading,stage);
        const strip=text('div','','canvas-strip');
        editedScenes.forEach((scene,i)=>{
          const tile=button('',()=>{stopSlides();currentSlide=i;drawCanvas(viewing);});
          const [width,height]=aspect.value.split(':').map(Number);
          tile.style.height=width<height?'82px':'52px';
          tile.style.flexBasis=(width<height?82:52)*width/height+'px';
          tile.append(imageFor(scene,i));tile.setAttribute('aria-pressed',String(i===currentSlide));strip.append(tile);
        });
        if(!viewing&&tool==='Photo'&&row.photo_id)
          editor.append(text('small','Drag to move · Pinch or drag corners to resize','muted'));
        editor.append(strip);
        strip.children[currentSlide]?.scrollIntoView({block:'nearest',inline:'nearest'});
        if(viewing){
          const play=button(playing?'Pause':'▶ Preview scenes',()=>{
            if(playing)stopSlides();
            else{if(currentSlide===editedScenes.length-1)currentSlide=0;playing=true;}
            drawCanvas(true);
          });
          editor.append(play,text('strong',editedScenes.length+' scenes · ~'+quote.duration_seconds+' sec · '+aspect.value),
            text('span',[analysis.language,quote.selection].filter(Boolean).join(' · '),'muted'),
            text('p',row.narration),text('small','Scene preview is silent. Your final video includes the voiceover.','muted'),
            costSummary(),button('Edit canvas',()=>{stopSlides();drawCanvas(false);}));
          confirm.textContent=planTier?'Create video':quote.credits>0&&quote.credits>state.available?'Upgrade Plan · '+quote.credits+' credits needed':quote.credits?'Create video · '+quote.credits+' credits':'Create video · Free allowance';
          if(playing)slideTimer=setTimeout(()=>{
            if(!active()||!playing)return;
            if(currentSlide+1<editedScenes.length)currentSlide++;
            else stopSlides();
            drawCanvas(true);
          },row.duration_seconds*1000);
        }else{
          const controls=text('div','','scene-controls');
          const count=editedScenes.length;
          for(const [label,action,disabled] of [['← Earlier',-1,!currentSlide],['Later →',1,currentSlide===count-1],
            ['+ Scene','add',count>=12],['Remove','remove',count<=4]]){
            const control=button(label,()=>changeScenes(action));
            control.disabled=disabled;
            controls.append(control);
          }
          editor.append(text('strong','Scene '+(currentSlide+1)+' of '+count+' · 4–12 scenes'),controls);
          if(!row.picture&&!row.photo_id)editor.append(text('small','Add a title and voiceover. Artwork appears at review.','muted'));
          const tabs=text('div','','canvas-tabs');
          for(const name of ['Text','Photo','Voice']){
            const tab=button(name,()=>{tool=name;drawCanvas(false);});
            tab.setAttribute('aria-pressed',String(tool===name));tabs.append(tab);
          }
          editor.append(tabs);
          if(tool==='Photo'){
            if(row.photo_id)photoControls(stage,strip,row);
            const picker=document.createElement('input');
            picker.type='file';picker.accept=photo.accept;
            picker.onchange=async()=>{
              const file=picker.files[0];if(!file||locked)return;
              lock(true);status.textContent='Saving your photo…';
              try{
                const id=await upload(file,'image',state.epoch,null,active);
                if(!active())return;
                row.photo_id=id;row.frame=defaultFrame();
                if(previews.has(currentSlide))URL.revokeObjectURL(previews.get(currentSlide));
                previews.set(currentSlide,URL.createObjectURL(file));drawCanvas(false);
              }catch(e){if(active()){lock(false);status.textContent=e.message;}}
              finally{if(active()&&locked)lock(false);}
            };
            picker.hidden=true;
            editor.append(picker,button(row.photo_id?'Replace photo':'Add photo',()=>picker.click()));
            if(row.photo_id)editor.append(button('Remove photo',()=>{
              row.photo_id='';delete row.frame;URL.revokeObjectURL(previews.get(currentSlide));previews.delete(currentSlide);drawCanvas(false);
            }));
          }else{
            const key=tool==='Text'?'title':'narration';
            const input=document.createElement('textarea');
            input.rows=tool==='Text'?1:2;input.maxLength=tool==='Text'?96:330;
            input.dir='auto';input.value=row[key];
            const counter=text('small','','muted');
            const refresh=()=>{
              row[key]=input.value;styleTitle();
              counter.textContent='Voiceover · '+editedScenes.map(s=>s.narration.trim()).join(' ').length+' / 330';
            };
            input.oninput=refresh;refresh();
            input.setAttribute('aria-label',tool==='Text'?'On-screen title':'Voiceover');
            editor.append(input);
            if(tool==='Voice')editor.append(counter);
            else{
              const styles=text('div','','canvas-tabs');
              for(const [property,choices] of Object.entries({font:['Elegant','Bold'],colour:['Gold','White','Pink'],position:['Top','Middle','Bottom']})){
                const select=document.createElement('select');
                select.setAttribute('aria-label',property);
                options(select,choices.map(label=>[label,label]));select.value=row[property];
                select.onchange=()=>{row[property]=select.value;styleTitle();};styles.append(select);
              }
              editor.append(styles);
            }
          }
        }

      }
      const stockSelected=new Map(), stockPanel=document.createElement('details');
      const stockQuery=document.createElement('input'), stockResults=text('div',''), stockNote=text('p','','muted');
      const stockOrder=text('p','','muted');
      let stockVersion=0;
      function stockPicker(){
        stockSelected.clear();stockVersion++;
        stockResults.replaceChildren();stockOrder.textContent='';stockNote.textContent='';
        stockQuery.value=template.value.replaceAll('-',' ');
        stockPanel.open=false;
      }
      if(isTemplate&&data.pixabay){
        stockQuery.maxLength=80;
        stockQuery.placeholder='Try Kerala backwaters';
        stockQuery.addEventListener('keydown',event=>{
          if(event.key==='Enter'){event.preventDefault();search.click();}
        });
        const search=button('Search Pixabay',async()=>{
          if(locked||stockQuery.value.trim().length<2)return;
          const version=++stockVersion;
          stockResults.replaceChildren();stockNote.textContent='Searching Pixabay...';
          try{
            const response=await send('/stock/search',{query:stockQuery.value.trim()});
            if(version!==stockVersion||!active())return;
            stockNote.textContent=response.results.length?'Choose clips in scene order. Tap again to remove.':'No clips found. Try a different search.';
            for(const clip of response.results){
              const tile=button('',()=>{
                if(locked)return;
                if(stockSelected.has(clip.id))stockSelected.delete(clip.id);
                else if(stockSelected.size<6)stockSelected.set(clip.id,clip);
                else{stockNote.textContent='Six clips selected. Remove one to change it.';return;}
                reset();refresh();
              });
              const img=document.createElement('img');
              img.src=clip.thumbnail;img.width=128;img.height=82;img.loading='lazy';img.alt='Video by '+clip.author;
              img.referrerPolicy='no-referrer';img.style.objectFit='cover';
              tile.dataset.clip=String(clip.id);
              tile.append(img,text('span',clip.author+' ? '+clip.duration+'s'),text('strong',''));
              stockResults.append(tile);
            }
            refresh();
          }catch(e){if(version===stockVersion)stockNote.textContent='Pixabay unavailable. Retry or use default backgrounds.';}
        });
        function refresh(){
          const ids=Array.from(stockSelected.keys());
          stockOrder.replaceChildren();
          ids.forEach((id,i)=>stockOrder.append(button('Scene '+(i+1)+' ? Remove',()=>{
            if(!locked){stockSelected.delete(id);reset();refresh();}
          })));
          for(const tile of stockResults.children){
            const pos=ids.indexOf(Number(tile.dataset.clip));
            tile.setAttribute('aria-pressed',String(pos>=0));
            tile.lastChild.textContent=pos<0?'':'Scene '+(pos+1);
          }
        }
        const credit=text('a','Videos by Pixabay');
        credit.href='https://pixabay.com/';credit.target='_blank';credit.rel='noopener noreferrer';
        stockResults.style.cssText='display:flex;gap:8px;overflow-x:auto;padding:8px 0';
        stockPanel.append(text('summary','Choose video backgrounds (optional)'),credit,
          text('p','Only your search terms go to Pixabay. Leave out personal details. Unassigned scenes use default backgrounds.','muted'));
        field(stockPanel,'Search videos',stockQuery);
        stockPanel.append(search,stockNote,stockOrder,stockResults);
      }
      const skip=button('Skip optional details',()=>{
        if(locked)return;
        reset();
        if(questions.hidden){clearEdits();applyTemplate();}
        else{
          clearEdits();questions.hidden=true;questions.replaceChildren();clearPhoto();
          skip.textContent='Personalise this video';questions.oninput();
        }
      });
      const intro={genai:['GenAI Video','Create an image or motion video from your idea.'],
        avatar:['Avatar Video','A 5-second speaking portrait'],song:['AI Song + Video','15 seconds · Original music and animated waveform']}[kind];
      function studioCover(subtitle,reviewing=false){
        const card=text('div','','creation-cover');
        card.append(text('small',reviewing?'02   REVIEW':'01   CREATE'),text('h3',intro[0]),text('span',subtitle));
        if(reviewing&&kind==='avatar')card.append(selectedPhoto.cloneNode());
        return card;
      }
      if(!isTemplate){
        $('video-studio-dialog-title').textContent='Video Studio';
        form.dataset.creation=kind;
        form.append(studioCover(intro[1]));
      }
      if(isTemplate){
        options(category,[['','Choose a category'],...data.categories.map(row=>[row.id,row.id==='other'?'Other':row.id])]);
        category.required=true;
        if(mode==='sample')category.value='birthday';
        idea.append(text('strong','01   Idea   /   02   Script   /   03   Scenes   /   04   Review','studio-step'));
        field(idea,'Choose a category',category);
        field(idea,'Describe your idea',prompt);
        prompt.placeholder='Describe the occasion, names and mood';
        const hint=text('p','Describe the mood and language, or start with Script: and paste 4–12 lines to keep your words. Leave blank for a sample. Your idea is sent to OpenAI for planning when configured.','muted');
        idea.append(hint);
        form.append(idea,details);
        const showPrompt=()=>{hint.hidden=prompt.parentElement.hidden=!category.value;};
        showPrompt();
        details.hidden=true;
        details.append(button('Edit idea',()=>{
          if(locked)return;
          reset();idea.hidden=false;prompt.oninput();updateOptions();prompt.focus();
        }),suggestion,script,skip,questions,extra);
        extra.append(text('summary','Video options'));
        if(data.pixabay)extra.append(stockPanel);
        options(aspect,[['9:16','Portrait (9:16)'],['16:9','Landscape (16:9)'],['1:1','Square (1:1)']]);
        field(extra,'Video format',aspect);
        field(extra,'Show subtitles',subtitles);
        prompt.oninput=()=>{clearEdits();analysis=null;details.hidden=true;clearPhoto();questions.replaceChildren();showPrompt();};
      }else if(kind==='avatar'){
        prompt.placeholder='Write a short line for your portrait to speak.';
        field(form,'Portrait photo',photo);photo.required=true;
        field(form,'What should they say?',prompt);field(form,'I have permission to animate this portrait',consent);
        consent.required=true;
      }else if(kind==='song'){
        prompt.placeholder='Dreamy acoustic pop with warm vocals and a gentle beat';
        lyrics.maxLength=600;lyrics.rows=3;
        field(form,'Genre and mood',prompt);field(form,'Original lyrics (optional)',lyrics);
      }else{
        prompt.placeholder='Describe your subject, setting and movement.';
        const modes=[['motion','Motion video'],['image','AI image']];
        options(output,modes.filter(([value])=>Object.hasOwn(plans.generation.genai,value)||
          plans.trial_options[value==='image'?'images':'motion_seconds']?.length));
        options(style,[['cartoon','Cartoon'],['realistic','Realistic'],['vector','2D Vector']]);
        const settings=text('div','','creation-settings');
        field(settings,'Output',output);field(settings,'Style',style);field(settings,'Duration',duration);
        form.append(settings);
        focus.maxLength=120;field(form,'Describe what you want to create',prompt);
        field(form,'Visual focus (optional)',focus);
      }
      field(form,'Use free allowance',trial);
      review.type='submit';confirm.hidden=true;
      confirm.classList.add('creation-submit');
      form.append(editor,review,summary,confirm);host.append(form);
      function applyTemplate(){
        stockPicker();
        const selected=data.templates.find(item=>item.id===template.value);
        const inputs=analysis.inputs[template.value];
        const preview=()=>{
          const name=analysis.recipient||questions.querySelector('[name=recipient]')?.value.trim()||({'birthday-for-mom':'Mom','birthday-for-dad':'Dad'}[template.value]||'Maya');
          const draft=analysis.script||selected.default_prompt;
          script.textContent=category.value==='birthday'?draft.replaceAll('[name]',name):draft;
        };
        questions.oninput=()=>{if(!editedScenes)preview();};
        clearPhoto();
        questions.replaceChildren(text('summary','Personalise your video (optional)'));
        questions.open=true;
        skip.textContent='Skip optional details';
        skip.hidden=questions.hidden=!inputs.photo_label&&!inputs.questions.length;
        for(const row of inputs.questions){
          const input=document.createElement('input');input.name=row.id;input.maxLength=48;
          field(questions,row.label,input);
        }
        if(inputs.photo_label)field(questions,inputs.photo_label+' (optional)',photo);
        preview();
      }
      function filterTemplates(){
        const presets=data.templates.filter(item=>!category.value||item.category===category.value);
        template.replaceChildren();options(template,presets.map(item=>[item.id,item.title]));
        if(presets.some(item=>item.id===analysis.template_id))template.value=analysis.template_id;
        applyTemplate();
      }
      function updateOptions(){
        const allowance={template:'template_videos',avatar:'avatar_videos',
          genai:output.value==='motion'?'motion_seconds':'images'}[kind];
        const free=plans.trial_options[allowance]||[];
        if(planTier)trial.checked=planTier==='free'&&free.length>0;else if(!free.length)trial.checked=false;
        trial.parentElement.hidden=!!planTier||!free.length||(isTemplate&&!analysis);
        if(kind==='genai'){
          const previous=duration.value;
          const seconds=trial.checked?free:plans.generation.genai.motion||[];
          duration.replaceChildren();options(duration,seconds.map(value=>[String(value),value+' sec']));
          if(seconds.includes(Number(previous)))duration.value=previous;
          duration.parentElement.hidden=output.value!=='motion';
        }
        const paid=kind==='genai'?Object.hasOwn(plans.generation.genai,output.value):plans.generation.exports[kind];
        const analyzing=isTemplate&&!analysis;
        review.textContent=analyzing?(!category.value?'Choose a category':prompt.value.trim()?'Write my script':'Use a sample'):isTemplate?'Open canvas':'Review creation';
        if(editedScenes)review.textContent='Review video →';
        review.disabled=locked||(analyzing&&!category.value)||!(analyzing||paid||trial.checked);
        if(!locked)status.textContent=paid||trial.checked||analyzing?'':'This creation service is temporarily unavailable.';
      }
      function reset(){
        quote=null;key=null;summary.replaceChildren();confirm.hidden=true;
        form.classList.remove('creation-review');
        if(editedScenes)editor.hidden=false;
      }
      function lock(value){
        locked=value;
        loader.hidden=!value;
        form.setAttribute('aria-busy',String(value));
        form.inert=value;
        dialog.classList.toggle('studio-working',value);
        for(const input of form.querySelectorAll('input,textarea,select'))input.disabled=value;
        confirm.disabled=value;updateOptions();
      }
      if(isTemplate){
        category.onchange=prompt.oninput;template.onchange=applyTemplate;
        trial.checked=mode==='sample';
      }
      form.oninput=()=>{reset();updateOptions();};
      form.onchange=()=>{reset();updateOptions();};
      updateOptions();
      form.onsubmit=async event=>{
        event.preventDefault();if(locked)return;
        if(editedScenes?.some(s=>!s.title.trim()||!s.narration.trim())){
          status.textContent='Each scene needs a title and voiceover.';status.scrollIntoView({block:'nearest'});return;
        }
        if(editedScenes&&editedScenes.map(s=>s.narration.trim()).join(' ').length>330){
          status.textContent='Shorten the voiceover to 330 characters.';status.scrollIntoView({block:'nearest'});return;
        }
        reset();lock(true);status.textContent='Checking your usage…';
        try{
          if(isTemplate&&!analysis){
            status.textContent='Planning your scenes and writing the script…';
            const result=await send('/templates/analyze',{prompt:prompt.value,category:category.value,canvas:true});
            if(!active())return;
            if(prompt.value.trim()&&!['llm','script'].includes(result.source))
              throw new Error('Could not write your voiceover. Retry or begin with Script: and paste 4–12 lines.');
            const selected=data.templates.find(item=>item.id===result.template_id);
            if(!selected)throw new Error('Please reopen AI Video to reload templates.');
            analysis=result;category.value=selected.category;
            const traits=['gender','texture','accent','age'].map(key=>result.voice_profile?.[key])
              .filter(value=>value&&value!=='auto').map(value=>value.replaceAll('_',' '));
            suggestion.textContent=['02   Script',selected.title,result.language,result.voice_tone,result.voice_pace,...traits,'Customise each scene on the canvas'].filter(Boolean).join(' · ');
            filterTemplates();details.hidden=false;idea.hidden=true;
            details.scrollIntoView({block:'start'});
            return;
          }
          const request={kind,prompt:analysis?.script||prompt.value,trial:trial.checked};
          if(analysis?.voice_profile)request.voice_profile=analysis.voice_profile;
          if(analysis?.voice_tone)request.voice_tone=analysis.voice_tone;
          if(analysis?.voice_pace)request.voice_pace=analysis.voice_pace;
          if(analysis?.language_code)request.language_code=analysis.language_code;
          const file=photo.files?.[0];
          if(file&&file!==uploaded){
            status.textContent='Saving your reference photo…';
            photoId=await upload(file,'image',state.epoch,null,active);uploaded=file;
          }
          if(file)request.photo_id=photoId;
          if(isTemplate)Object.assign(request,{canvas:true,template_id:template.value,category:category.value,aspect_ratio:aspect.value,subtitles:subtitles.checked,
            sample:mode==='sample'&&!file,answers:Object.fromEntries(Array.from(questions.querySelectorAll('input[name]'))
              .filter(input=>input.value.trim()).map(input=>[input.name,input.value]))});
          if(isTemplate){
            if(stockSelected.size)request.stock_tokens=Array.from(stockSelected.values(),clip=>clip.token);
            request.titles=analysis.titles||[];
            if(editedScenes)request.scene_edits=editedScenes.map(scene=>({...scene,photo_id:scene.photo_id||''}));
            if(category.value==='birthday'&&analysis.recipient)request.answers.recipient=analysis.recipient;
          }
          if(kind==='avatar')request.consent=consent.checked;
          if(kind==='song')request.lyrics=lyrics.value;
          if(kind==='genai')Object.assign(request,{mode:output.value,style:style.value,focus:focus.value,
            duration_seconds:output.value==='motion'?Number(duration.value):null});
          if(!active())return;
          status.textContent='Checking your usage…';
          const result=await send(isTemplate?'/quotes?preview=hd':'/quotes',request);
          if(!active())return;
          quote=result;key=crypto.randomUUID();
          if(isTemplate){
            const viewing=!!editedScenes;
            pictureSet=result.artwork;
            editedScenes=result.scenes;
            if(file&&!viewing)tool="Photo";
            if(file&&!viewing)editedScenes.forEach((row,i)=>{if(row.photo_id)previews.set(i,URL.createObjectURL(file));});
            currentSlide=0;drawCanvas(viewing);
            editor.scrollIntoView({block:'start'});
            return;
          }
          form.classList.add('creation-review');
          const outputName=kind==='avatar'?'Talking portrait':kind==='song'?'Original song · Animated waveform':output.selectedOptions[0]?.text;
          const description=[outputName,kind==='genai'?style.selectedOptions[0]?.text:'',
            result.duration_seconds?result.duration_seconds+' sec':''].filter(Boolean).join(' · ');
          const edit=button('← Edit',()=>{
            if(locked)return;
            reset();updateOptions();form.scrollIntoView({block:'start'});prompt.focus({preventScroll:true});
          });
          summary.append(edit,studioCover(description,true));
          function reviewBlock(label,value){
            if(!value?.trim())return;
            const block=text('div','','creation-block');
            const body=text('p',value);body.dir='auto';
            block.append(text('strong',label),body);summary.append(block);
          }
          reviewBlock(kind==='avatar'?'Spoken script':kind==='song'?'Genre and mood':'Your prompt',prompt.value);
          if(kind==='song')reviewBlock('Lyrics',lyrics.value);
          if(kind==='genai')reviewBlock('Visual focus',focus.value);
          const language=plans.languages?.[result.language_code];
          reviewBlock('Creation details',[result.model,result.aspect_ratio,language?'Voiceover · '+language:''].filter(Boolean).join(' · '));
          summary.append(costSummary());
          confirm.textContent=planTier?'Create':result.credits>0&&result.credits>state.available?'Upgrade Plan · '+result.credits+' credits needed':result.credits?'Create · '+result.credits+' credits':'Create · Free allowance';
          confirm.hidden=false;
          summary.scrollIntoView({block:'start'});
          edit.focus({preventScroll:true});
        }catch(error){if(active()){
          lock(false);
          if(error.status===402&&error.code!=='plan_limit')showCreditOptions();
          status.textContent=error.name==='AbortError'?'Planning timed out. Your idea is saved here. Please retry.':error.message;
          status.scrollIntoView({block:'nearest'});
        }}
        finally{if(active()&&locked)lock(false);}
      };
      async function showCreditOptions(){
        stopSlides();
        const options=text('section','','studio-credit-options');
        const body=text('div','Loading My Plan…');
        options.append(button('← Back to review',()=>{
          options.remove();
          form.hidden=false;
          (confirm.hidden?review:confirm).focus();
        }),body);
        form.hidden=true;
        host.append(options);
        options.scrollIntoView({block:'start'});
        try{
          const data=await api(base+'/plans?usage=1');
          if(!active()||!options.isConnected)return;
          body.replaceChildren();
          renderUsage(data,body);
          if(data.credit_usage){
            state.available=data.credit_usage.available;
            if(quote)form.querySelector('.studio-cost')?.replaceWith(costSummary());
            if(quote&&state.available>=quote.credits)confirm.textContent='Create · '+quote.credits+' credits';
          }
        }catch(error){
          body.replaceChildren(text('p',error.message),topUpButton());
        }
      }
      confirm.onclick=async()=>{
        if(!quote||!active()||locked)return;
        if(quote.credits>0&&quote.credits>state.available)return showCreditOptions();
        savedStore.setItem(recoveryKey,JSON.stringify({id:quote.id,key,credits:quote.credits}));
        stopSlides();lock(true);status.textContent='Queueing your creation…';
        try{
          const result=await send('/jobs',{quote_id:quote.id},{'Idempotency-Key':key});
          savedStore.removeItem(recoveryKey);
          if(!active())return;
          updateJobs([result]);renderProjects();schedulePoll();
          if(typeof refreshWallet==='function')refreshWallet().catch(()=>{});
          dialog.close();showPage('projects');toast('Your creation is queued in My Projects.');
        }catch(error){
          if(error.status>=400&&error.status<500&&error.status!==429)savedStore.removeItem(recoveryKey);
          if(active()){
            lock(false);
            status.textContent=error.message;
            if(error.status===402&&error.code!=='plan_limit')showCreditOptions();
            if(error.status===409&&error.message.startsWith('Quote expired')){
              if(isTemplate)drawCanvas(false);
              else reset();
              updateOptions();
              status.textContent='Price expired. Review your creation again to check the latest cost.';
              status.scrollIntoView({block:'nearest'});
            }
          }
        }
      };
    }
    async function open(mode,retryKey=null){
      if(!state.user)return;
      const current=++screen;
      const recoveryKey='motion-video-studio-submit:'+state.user.id;
      $('video-studio-dialog-title').textContent={plans:'My Plan & Usage',templates:'AI Video',sample:'Try a sample',
        trial:'GenAI Video',avatar:'Avatar Video',song:'AI Song + Video'}[mode];
      $('video-studio-loader').hidden=false;
      status.textContent='Loading…';host.replaceChildren();
      if(!dialog.open)dialog.showModal();
      try{
        let pending;
        try{pending=JSON.parse(savedStore.getItem(recoveryKey)||'null');}catch(_){}
        if(mode!=='plans'&&pending?.id&&pending?.key){
          if(retryKey!==pending.key){
            status.textContent='Your last submission was interrupted.';
            const price=planTier?'your plan allowance':pending.credits===0?'your free allowance':Number.isFinite(pending.credits)?
              pending.credits+' credits':'the previously approved cost';
            host.append(text('p','Check My Projects first. Retrying uses the same request and may start the creation using '+price+' if it never reached the server.'),
              button('Check My Projects',()=>{dialog.close();showPage('projects');},'primary'),
              button('Retry submission',()=>open(mode,pending.key)),
              button('Start fresh',()=>{
                savedStore.removeItem(recoveryKey);
                open(mode);
              }),
              text('small','Starting fresh does not cancel any job already in progress.','muted'));
            return;
          }
          try{
            const result=await send('/jobs',{quote_id:pending.id},{'Idempotency-Key':pending.key});
            savedStore.removeItem(recoveryKey);
            if(current!==screen)return;
            updateJobs([result]);renderProjects();schedulePoll();
            dialog.close();showPage('projects');toast('Your creation is in My Projects.');return;
          }catch(error){
            if(!(error.status>=400&&error.status<500&&error.status!==429))throw error;
            savedStore.removeItem(recoveryKey);
            if(current!==screen)return;
            status.textContent=error.message;
            host.append(button('Start fresh',()=>open(mode)));
            if(error.status===402)host.append(button('My Plan',()=>open('plans')));
            return;
          }
        }
        const [plans,templates]=await Promise.all([api(base+'/plans'+(mode==='plans'?'?usage=1':'')),
          ['sample','templates'].includes(mode)?api(base+'/templates'):null]);
        if(current!==screen)return;
        status.textContent='';
        if(mode==='plans')renderUsage(plans);
        else renderCreation(mode,templates,plans,current);
      }catch(error){if(current===screen){
        status.textContent=error.name==='AbortError'?'Loading timed out. Reopen Video Studio to retry.':error.message;
        host.replaceChildren(button('Retry',()=>open(mode)));
        if(mode==='plans'&&!planTier)host.append(topUpButton());
      }}
      finally{if(current===screen)$('video-studio-loader').hidden=true;}
    }

    dialog.addEventListener('close',()=>{screen++;dialog.classList.remove('studio-working');host.replaceChildren();$('video-studio-loader').hidden=true;});
    document.querySelectorAll('[data-video-studio]').forEach(control=>control.onclick=()=>open(control.dataset.videoStudio));
  }
  setupVideoStudio();
  initialize();
})();
