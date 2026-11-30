'use strict';
(() => {
  const root=document.documentElement;
  function set(mode){
    const value=mode==='light'?'light':'dark';root.dataset.theme=value;
    const meta=document.querySelector('meta[name="theme-color"]');if(meta)meta.content=value==='light'?'#fff7ed':'#0c1930';
    try{localStorage.setItem('motion-web-theme',value);}catch(_){}
  }
  let saved;try{saved=localStorage.getItem('motion-web-theme');}catch(_){}
  set(saved||root.dataset.theme);
  window.MotionWebTheme={set};
})();
