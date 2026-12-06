'use strict';
// The installer vendors a fixed Video.js build. The CDN is a fallback for manual source-only installs.
window.videojsReady=new Promise((resolve,reject)=>{
  function load(base,fallback){const style=document.createElement('link');style.rel='stylesheet';style.href=base+'video-js.min.css';document.head.append(style);const script=document.createElement('script');script.src=base+'video.min.js';script.onload=()=>window.videojs?resolve(window.videojs):reject(new Error('Video.js did not initialize.'));script.onerror=()=>{style.remove();script.remove();if(fallback)load('https://vjs.zencdn.net/8.24.2/',false);else reject(new Error('The player could not load. Ask the broadcaster to install the local Video.js files.'));};document.head.append(script);}
  load('vendor/',true);
});
// Keep initialization failures handled while the public configuration is being fetched.
window.videojsReady.catch(()=>{});
