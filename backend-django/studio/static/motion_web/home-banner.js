'use strict';
(() => {
  const video=document.getElementById('home-banner-video'),button=document.getElementById('home-banner-toggle');
  if(!video||!button)return;
  const reduced=matchMedia('(prefers-reduced-motion: reduce)'),home=document.getElementById('page-home'),studio=document.getElementById('studio');
  let visible=false,paused=false,manual=false;
  function update(){
    const allowed=visible&&!document.hidden&&!home.classList.contains('hidden')&&!studio.classList.contains('hidden')&&document.body.dataset.authenticated==='true';
    if(!allowed||paused||(!manual&&(reduced.matches||navigator.connection?.saveData))){video.pause();return;}
    if(!video.getAttribute('src'))video.src=video.dataset.src;
    video.muted=true;video.play().catch(()=>{});
  }
  new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;update();},{threshold:.2}).observe(video);
  const observer=new MutationObserver(update);
  for(const element of [home,studio])observer.observe(element,{attributes:true,attributeFilter:['class']});
  observer.observe(document.body,{attributes:true,attributeFilter:['data-authenticated']});
  document.addEventListener('visibilitychange',update);reduced.addEventListener('change',update);
  button.onclick=()=>{manual=true;paused=!video.paused;update();};
  video.addEventListener('playing',()=>{button.textContent='Pause video';button.setAttribute('aria-label','Pause banner video');});
  video.addEventListener('pause',()=>{button.textContent='Play video';button.setAttribute('aria-label','Play banner video');});
  video.addEventListener('error',()=>{video.pause();video.style.visibility='hidden';video.parentElement.style.backgroundImage=`url("${video.poster}")`;video.parentElement.style.backgroundSize='contain';video.parentElement.style.backgroundRepeat='no-repeat';video.parentElement.style.backgroundPosition='right center';button.hidden=true;});
})();
