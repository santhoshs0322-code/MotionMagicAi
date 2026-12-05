'use strict';
(() => {
  const video=document.getElementById('home-banner-video');
  if(!video)return;
  const home=document.getElementById('page-home'),studio=document.getElementById('studio');
  let visible=false;
  function update(){
    const allowed=visible&&!document.hidden&&!home.classList.contains('hidden')&&!studio.classList.contains('hidden')&&document.body.dataset.authenticated==='true';
    if(!allowed){video.pause();return;}
    if(!video.getAttribute('src'))video.src=video.dataset.src;
    video.muted=true;video.play().catch(()=>{});
  }
  new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;update();},{threshold:.2}).observe(video);
  const observer=new MutationObserver(update);
  for(const element of [home,studio])observer.observe(element,{attributes:true,attributeFilter:['class']});
  observer.observe(document.body,{attributes:true,attributeFilter:['data-authenticated']});
  document.addEventListener('visibilitychange',update);
  video.addEventListener('error',()=>{video.pause();video.style.visibility='hidden';video.parentElement.style.backgroundImage=`url("${video.poster}")`;video.parentElement.style.backgroundSize='contain';video.parentElement.style.backgroundRepeat='no-repeat';video.parentElement.style.backgroundPosition='right center';});
})();
