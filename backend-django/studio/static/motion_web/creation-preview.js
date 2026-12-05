'use strict';
(() => {
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  for(const video of document.querySelectorAll('.creation-preview-video')){
    const button=video.closest('.creation-preview').querySelector('.preview-play');
    let visible=false,paused=false,manual=false;
    function update(){
      if(!visible||document.hidden||paused){video.pause();return;}
      if(!manual&&(reduced.matches||navigator.connection?.saveData))return;
      if(!video.getAttribute('src'))video.src=video.dataset.src;
      video.muted=true;video.play().catch(()=>{});
    }
    new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;update();},{threshold:.2}).observe(video);
    document.addEventListener('visibilitychange',update);
    reduced.addEventListener('change',()=>{if(reduced.matches&&!manual)video.pause();else update();});
    button.onclick=()=>{manual=true;paused=!video.paused;update();};
    video.addEventListener('playing',()=>{button.textContent='Pause video';button.setAttribute('aria-label','Pause example video');});
    video.addEventListener('pause',()=>{button.textContent='Play video';button.setAttribute('aria-label','Play example video');});
    video.addEventListener('error',()=>{button.disabled=true;button.textContent='Preview unavailable';});
  }
})();
