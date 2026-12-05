'use strict';
(() => {
  const video=document.getElementById('login-intro'),toggle=document.getElementById('intro-toggle'),expand=document.getElementById('intro-expand');
  if(!video||!toggle)return;
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  let visible=false,manual=false,paused=false,scheduled=false;
  const allowed=()=>visible&&!document.hidden&&document.body.dataset.authenticated!=='true'&&!document.getElementById('login').classList.contains('hidden');
  function play(){if(!video.getAttribute('src'))video.src=video.dataset.src;video.muted=true;video.play().catch(()=>{toggle.textContent='Play intro';toggle.setAttribute('aria-label','Play intro video');});}
  function update(){
    if(!allowed()||paused){video.pause();return;}
    if(!manual&&(reduced.matches||navigator.connection?.saveData))return;
    if(scheduled)return;scheduled=true;
    const start=()=>{scheduled=false;if(allowed()&&!paused&&(manual||(!reduced.matches&&!navigator.connection?.saveData)))play();};
    if(manual)start();else if('requestIdleCallback' in window)requestIdleCallback(start,{timeout:1500});else setTimeout(start,500);
  }
  new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;update();},{threshold:.2}).observe(video);
  new MutationObserver(update).observe(document.body,{attributes:true,attributeFilter:['data-authenticated']});
  new MutationObserver(update).observe(document.getElementById('login'),{attributes:true,attributeFilter:['class']});
  document.addEventListener('visibilitychange',update);reduced.addEventListener('change',()=>{if(reduced.matches&&!manual)video.pause();else update();});
  toggle.onclick=()=>{manual=true;if(!video.paused){paused=true;video.pause();}else{paused=false;update();}};
  video.addEventListener('playing',()=>{toggle.textContent='Pause intro';toggle.setAttribute('aria-label','Pause intro video');});
  video.addEventListener('pause',()=>{toggle.textContent='Play intro';toggle.setAttribute('aria-label','Play intro video');});
  video.addEventListener('error',()=>{video.pause();toggle.textContent='Preview unavailable';toggle.disabled=true;});
  if(expand)expand.onclick=()=>{if(video.requestFullscreen)video.requestFullscreen().catch(()=>{});else if(video.webkitEnterFullscreen)video.webkitEnterFullscreen();};
})();
