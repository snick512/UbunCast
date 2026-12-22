'use strict';
(()=>{
const $=id=>document.getElementById(id);
let config,player,session=null,sourceSet=false,wasPlaying=false,played=false,lastReset=0,busy=false;
const colors={dark:{pink:'#ff4da6',green:'#65f59b',purple:'#b89aff',blue:'#69bdff',red:'#ff7587',orange:'#ffaf69'},light:{pink:'#a83278',green:'#177743',purple:'#6741b0',blue:'#2468a0',red:'#bb2342',orange:'#985617'}};
let savedTheme;try{savedTheme=localStorage.getItem('relay-viewer-theme');}catch{}
function theme(mode){mode=mode==='light'?'light':'dark';document.body.classList.toggle('light',mode==='light');document.documentElement.style.setProperty('--accent',colors[mode][config?.accent]||colors[mode].pink);$('theme').textContent=mode==='light'?'Dark mode':'Light mode';$('theme').setAttribute('aria-label',`Switch to ${mode==='light'?'dark':'light'} mode`);}
$('theme').onclick=()=>{savedTheme=document.body.classList.contains('light')?'dark':'light';theme(savedTheme);try{localStorage.setItem('relay-viewer-theme',savedTheme);}catch{}};
theme(savedTheme==='light'?'light':'dark');
function publicURL(value){const parsed=new URL(value,document.baseURI);if(!['http:','https:'].includes(parsed.protocol)||parsed.username||parsed.password)throw new Error('The broadcaster must configure an HTTP(S) playback URL.');if(location.protocol==='https:'&&parsed.protocol==='http:')throw new Error('This secure viewer needs an HTTPS playback URL.');return parsed.href;}
function report(event){if(config.analytics_url)fetch(config.analytics_url,{method:'POST',mode:'cors',credentials:'omit',headers:{'Content-Type':'application/json'},body:JSON.stringify({event}),keepalive:true}).catch(()=>{});}
function state(text,live){if($('state').textContent!==text)$('state').textContent=text;$('state').classList.toggle('live',live);}
// The external toolbar mirrors real player state, including the built-in
// Video.js captions menu and browser-managed picture-in-picture controls.
let trackList,media,selectedTrack,captionPreference=null,restoreCaptions=false,applyingCaption=false;
let currentManifest='',currentCaptionTrack=null,layoutReady=false,orientationHint='auto';
try{const preference=localStorage.getItem('relay-viewer-captions');if(preference==='on'||preference==='off')captionPreference=preference==='on';}catch{}
function rememberCaptions(value){
  captionPreference=value;
  try{localStorage.setItem('relay-viewer-captions',value?'on':'off');}catch{}
}
function resizeStage(){
  const stage=document.querySelector?.('.stage');
  if(!stage)return;
  const width=Number(media?.videoWidth),height=Number(media?.videoHeight);
  const ratio=layoutReady&&width>0&&height>0?Math.min(4,Math.max(.25,width/height)):orientationHint==='portrait'?9/16:16/9;
  stage.style.setProperty('--media-aspect',String(ratio));
  // Audio-only CSS retains its compact layout.
}
function mediaLayout(){layoutReady=true;resizeStage();refreshControls();}
function syncCaptionPreference(tracks){
  if(!sourceSet||!restoreCaptions||!tracks.length||applyingCaption)return;
  if(captionPreference===null){restoreCaptions=false;return;}
  restoreCaptions=false;applyingCaption=true;
  try{
    const preferred=tracks.includes(selectedTrack)?selectedTrack:tracks.find(t=>t.mode==='showing')||tracks[0];
    for(const track of tracks)track.mode=captionPreference&&track===preferred?'showing':'disabled';
  }finally{applyingCaption=false;}
}
function trackChanged(event){
  if(!applyingCaption&&sourceSet&&!restoreCaptions&&event?.type==='change'){
    const tracks=getCaptionTracks();
    if(tracks.length)rememberCaptions(tracks.some(track=>track.mode==='showing'));
  }
  if(event?.type==='addtrack'&&sourceSet&&captionPreference!==null)restoreCaptions=true;
  refreshControls();
}
const trackEvents=['change','addtrack','removetrack'];
const mediaEvents=['enterpictureinpicture','leavepictureinpicture','webkitpresentationmodechanged','loadedmetadata','loadeddata','resize','emptied'];
function getCaptionTracks(){
  return Array.from(trackList||[]).filter(track=>track.kind==='captions'||track.kind==='subtitles');
}
function pipActive(){
  return Boolean(media&&(document.pictureInPictureElement===media||media.webkitPresentationMode==='picture-in-picture'));
}
function pipMethod(){
  if(!media||media.disablePictureInPicture)return null;
  if(document.pictureInPictureEnabled&&typeof media.requestPictureInPicture==='function'&&typeof document.exitPictureInPicture==='function')return 'standard';
  if(typeof media.webkitSetPresentationMode==='function'&&typeof media.webkitSupportsPresentationMode==='function'&&media.webkitSupportsPresentationMode('picture-in-picture'))return 'webkit';
  return null;
}
function buttonState(id,active,available,label,reason){
  const button=$(id),status=$(id.replace('-toggle','-status'));
  if(!button)return;
  button.disabled=!available;
  button.setAttribute('aria-pressed',String(active));
  button.setAttribute('title',reason||label);
  button.setAttribute('aria-label',reason?label+' — '+reason:label);
  if(status)status.textContent=active?'On':available?'Off':'Unavailable';
}
function refreshControls(){
  if(!player)return;
  const nextTracks=player.textTracks?.();
  if(nextTracks!==trackList){
    for(const event of trackEvents)trackList?.removeEventListener?.(event,trackChanged);
    trackList=nextTracks;
    for(const event of trackEvents)trackList?.addEventListener?.(event,trackChanged);
  }
  const nextMedia=player.el?.()?.querySelector('video');
  if(nextMedia!==media){
    for(const event of mediaEvents)media?.removeEventListener(event,refreshControls);
    for(const event of ['loadedmetadata','resize'])media?.removeEventListener(event,mediaLayout);
    media=nextMedia;
    for(const event of mediaEvents)media?.addEventListener(event,refreshControls);
    for(const event of ['loadedmetadata','resize'])media?.addEventListener(event,mediaLayout);
  }
  const tracks=getCaptionTracks();syncCaptionPreference(tracks);
  const showing=tracks.find(track=>track.mode==='showing');
  if(showing)selectedTrack=showing;
  const ccAvailable=sourceSet&&tracks.length>0;
  buttonState('cc-toggle',ccAvailable&&Boolean(showing),ccAvailable,'Closed captions',ccAvailable?'':sourceSet?'Available when a caption track is loaded':'No active broadcast');
  const active=pipActive(),method=pipMethod();
  const canEnter=sourceSet&&!config?.audio_only&&Boolean(method)&&media.readyState>0&&media.videoWidth>0;
  const reason=active||canEnter?'':config?.audio_only?'Audio-only broadcast':!method?'Picture-in-Picture is not supported by this browser':!sourceSet?'No active broadcast':'Start playing video first';
  buttonState('pip-toggle',active,active||canEnter,'Picture-in-Picture',reason);
}
function controlMessage(message=''){
  const note=$('viewer-control-message');
  if(note){note.textContent=message;note.hidden=!message;}
}
function setupControls(){
  if($('cc-toggle'))$('cc-toggle').onclick=()=>{
    if($('cc-toggle').disabled)return;
    const tracks=getCaptionTracks(),showing=tracks.find(track=>track.mode==='showing');
    rememberCaptions(!showing);restoreCaptions=false;
    if(showing){
      selectedTrack=showing;
      for(const track of tracks)if(track.mode==='showing')track.mode='disabled';
    }else if(tracks.length){
      const track=tracks.includes(selectedTrack)?selectedTrack:tracks[0];
      for(const item of tracks)item.mode=item===track?'showing':'disabled';
    }
    controlMessage();
    refreshControls();
  };
  if($('pip-toggle'))$('pip-toggle').onclick=async()=>{
    if($('pip-toggle').disabled)return;
    controlMessage();
    try{
      if(document.pictureInPictureElement===media)await document.exitPictureInPicture();
      else if(media?.webkitPresentationMode==='picture-in-picture')media.webkitSetPresentationMode('inline');
      else if(pipMethod()==='standard')await media.requestPictureInPicture();
      else if(pipMethod()==='webkit')media.webkitSetPresentationMode('picture-in-picture');
      else throw new Error('Picture-in-Picture is unavailable.');
    }catch(error){controlMessage('Could not change Picture-in-Picture. Check your browser settings or try again during playback.');}
    finally{refreshControls();}
  };
  for(const event of ['loadstart','loadedmetadata','loadeddata','playing','emptied','error','texttrackchange'])player.on(event,refreshControls);
  refreshControls();
}
function offline(text='Offline'){state(text,false);if($('caption-note'))$('caption-note').hidden=true;$('standby').hidden=false;if(player&&!player.paused())player.pause();sourceSet=false;session=null;currentManifest='';currentCaptionTrack=null;layoutReady=false;orientationHint='auto';resizeStage();refreshControls();}
function manifestURL(info){
  // Only accept the exact relay-generated relative path for this session;
  // never follow arbitrary URLs supplied by status JSON.
  if(/^[a-f0-9]{32}$/.test(info.session||'')&&info.manifest===info.session+'/master.m3u8')
    return new URL(info.manifest,config.source_url).href;
  const url=new URL(config.source_url,document.baseURI);
  url.searchParams.set('broadcast',info.session||'live');
  return url.href;
}
function source(info){
  if(!player)return;
  const url=manifestURL(info);
  const oldTracks=getCaptionTracks();
  if(oldTracks.some(t=>t.mode==='showing'))rememberCaptions(true);
  sourceSet=false;selectedTrack=null;restoreCaptions=true;layoutReady=false;orientationHint=info.video_orientation||'auto';
  resizeStage();
  player.error(null);player.src({src:url,type:'application/x-mpegURL'});
  sourceSet=true;session=info.session;currentManifest=url;currentCaptionTrack=Boolean(info.captions);lastReset=Date.now();
  refreshControls();if(wasPlaying)player.play().catch(()=>{});
}
async function poll(){if(busy||!config||!player)return;busy=true;try{const response=await fetch(config.status_url,{cache:'no-store',mode:'cors',credentials:'omit'});if(!response.ok)throw new Error('Broadcast status is unavailable.');const info=await response.json();const fresh=Number.isFinite(info.updated_at)&&Math.abs(Date.now()/1000-info.updated_at)<30;if(info.live&&fresh){state('Live',true);if($('caption-note')){const note=$('caption-note');note.hidden=false;note.textContent=!info.captions?'Live captions are not available for this broadcast.':({loading:'Automatic captions are loading; video and audio continue.',unavailable:'Automatic caption recognition is currently unavailable; playback continues.',degraded:'Automatic captions may be incomplete; playback continues.'})[info.caption_state]||'Use CC to turn automatic captions on or off.';}$('standby').hidden=true;$('error').hidden=true;if(!sourceSet||info.session!==session||manifestURL(info)!==currentManifest||Boolean(info.captions)!==currentCaptionTrack||(player.error()&&Date.now()-lastReset>10000))source(info);}else offline('Offline');}catch(error){state('Checking connection',false);$('standby-detail').textContent='Waiting for the broadcast connection. This page will try again automatically.';if(!sourceSet)$('standby').hidden=false;}finally{busy=false;refreshControls();}}
(async()=>{try{const response=await fetch('viewer-config.json',{cache:'no-store'});if(!response.ok)throw new Error('The viewer configuration is missing. Export the viewer from the relay dashboard and upload every extracted file.');config=await response.json();config.source_url=publicURL(config.source_url);config.status_url=publicURL(config.status_url);if(config.analytics_url)config.analytics_url=publicURL(config.analytics_url);document.title=config.title;$('title').textContent=config.title;$('description').textContent=config.description;document.body.classList.toggle('audio',Boolean(config.audio_only));theme(savedTheme||config.theme||'dark');report('visit');const videojs=await window.videojsReady;player=videojs('broadcast',{controls:true,autoplay:false,preload:'none',liveui:true,playsinline:true,html5:{vhs:{withCredentials:false}}});setupControls();player.on('playing',()=>{wasPlaying=true;if(!played){played=true;report('play');}});player.on('error',()=>{state('Reconnecting',false);$('error').textContent='Playback was interrupted. Retrying automatically; check your connection if it continues.';$('error').hidden=false;});await poll();setInterval(poll,5000);}catch(error){state('Unavailable',false);$('standby-title').textContent='The broadcast is not available yet.';$('standby-detail').textContent='Please try again later.';$('error').textContent=error.message;$('error').hidden=false;}})();
})();
