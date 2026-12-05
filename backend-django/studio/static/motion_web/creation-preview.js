'use strict';
(() => {
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  for(const video of document.querySelectorAll('.creation-preview-video')){
    let visible=false;
    function update(){
      if(!visible||document.hidden){video.pause();return;}
      if(!video.getAttribute('src'))video.src=video.dataset.src;
      video.muted=true;
      if(!reduced.matches&&!navigator.connection?.saveData)video.play().catch(()=>{});
    }
    new IntersectionObserver(entries=>{visible=entries[0].isIntersecting;update();},{threshold:.2}).observe(video);
    document.addEventListener('visibilitychange',update);
    reduced.addEventListener('change',()=>{if(reduced.matches)video.pause();else update();});
  }
})();
