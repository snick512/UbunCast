'use strict';
const $ = id => document.getElementById(id);
let csrf = '', limits = {height:720,fps:24,video_kbps:1400,audio_kbps:96,max_minutes:120};
let stream = null, session = null, facing = 'environment', muted = false, busy = false, generation = 0;
let wake = null, audioContext = null, meterTimer = null, pollTimer = null;
let requestId = 0;
let expandedViewfinder = false;
const viewfinderInert = new Set();
const orientations = {auto:[4,3],landscape:[16,9],portrait:[9,16]};
let recordingAvailable=false, recordingRequested=null, recordingPending=false;
function recordingControls(){
  const unavailable=!recordingAvailable||!session?.ready||session.stopping||recordingPending;
  $('desktop-record').disabled=unavailable||recordingRequested===true;
  $('desktop-record-stop').disabled=unavailable||recordingRequested===false;
  $('desktop-record').setAttribute('aria-pressed',String(recordingRequested===true));
  const recordingDetail=!recordingAvailable?'Desktop recording access is not enabled on Relay.':recordingRequested===true?'Recording requested; the paired desktop must be online and allow mobile control.':recordingRequested===false?'Stop requested for this mobile session.':'Automatic recording follows desktop settings. Relay recordings are separate.';
  if ($('desktop-record-detail').textContent !== recordingDetail) $('desktop-record-detail').textContent = recordingDetail;
}


function note(text, error=false) {
  const node = $(error?'error':'notice');
  node.textContent = text; node.hidden = !text;
}
function status(text, live=false) {
  if ($('status').textContent !== text) $('status').textContent = text;
  $('status').classList.toggle('live', live);
  $('viewfinder-state').textContent=text;
}
async function api(path, body) {
  const options = {credentials:'same-origin',cache:'no-store'};
  if (body !== undefined) {
    options.method='POST'; options.headers={'Content-Type':'application/json','X-CSRF-Token':csrf};
    options.body=JSON.stringify(body);
  }
  const controller=typeof AbortController==='function'?new AbortController():null;
  const deadline=controller?setTimeout(()=>controller.abort(),8000):null;
  if(controller)options.signal=controller.signal;
  try {
    const response = await fetch('/api/mobile/'+path,options);
    const data = await response.json();
    if (!response.ok) {const error=new Error(data.error || 'The relay could not complete the request.');error.status=response.status;throw error;}
    return data;
  } finally {if(deadline)clearTimeout(deadline);}
}
function connectionFailure() {
  const error=new Error('The secure media connection failed. Check the relay and your network.');
  error.connectionFailure=true;return error;
}
async function connectionMessage(error) {
  if(!error.connectionFailure)return error.message;
  try {
    const data=await api('state');
    if(!data.receiver_running)return 'Start the RTMP receiver in the relay dashboard before broadcasting from your phone.';
    return 'The relay is reachable, but the secure media WebSocket could not open. Check that the HTTPS proxy forwards WebSocket upgrades for /api/mobile/socket. The relay dashboard Activity log may show the rejection.';
  } catch(check) {
    return check.status?check.message:'The relay could not be reached. Check your connection and reopen the broadcaster.';
  }
}
function theme(mode) {
  document.body.classList.toggle('light',mode==='light');
  $('theme').textContent=mode==='light'?'Dark':'Light';
  $('theme').setAttribute('aria-label','Switch to '+(mode==='light'?'dark':'light')+' mode');
  try { localStorage.setItem('ubuncast-mobile-theme',mode); } catch {}
}
let savedTheme='dark'; try { savedTheme=localStorage.getItem('ubuncast-mobile-theme')||'dark'; } catch {}
theme(savedTheme);
$('theme').onclick=()=>theme(document.body.classList.contains('light')?'dark':'light');

function orientation() {
  const value=$('orientation').value;
  return Object.prototype.hasOwnProperty.call(orientations,value)?value:'auto';
}
try {
  const saved=localStorage.getItem('ubuncast-mobile-orientation');
  if(Object.prototype.hasOwnProperty.call(orientations,saved))$('orientation').value=saved;
} catch {}
function cameraFrame(p) {
  const [w,h]=orientations[orientation()];
  // Keep both dimensions even. Explicit formats use an exact 16:9 or 9:16
  // canvas within the administrator's maximum video height.
  if(orientation()==='auto')return {width:Math.round(p.height*4/3),height:p.height};
  const multiple=Math.max(2,Math.floor(p.height/(2*h))*2);
  return {width:w*multiple,height:h*multiple};
}
function nativeViewfinder() {return document.fullscreenElement===$('viewfinder');}
function viewfinderOpen() {return expandedViewfinder||nativeViewfinder();}
function setExpandedViewfinder(open) {
  expandedViewfinder=open;
  $('viewfinder').classList.toggle('expanded',open);
  if(open){
    // The immersive fallback must not leave keyboard/screen-reader navigation
    // free to move behind the overlay. Native fullscreen handles this itself.
    for(const node of document.querySelectorAll?.('header, footer, .skip, #studio > :not(#viewfinder), #notice, #error')||[]){
      if(!node.inert){node.inert=true;viewfinderInert.add(node);}
    }
  }else{
    for(const node of viewfinderInert)node.inert=false;
    viewfinderInert.clear();
  }
  syncViewfinder();
}
function syncViewfinder(){
  const area=$('viewfinder'),button=$('viewfinder-fullscreen'),action=$('viewfinder-action');
  const active=viewfinderOpen(),native=nativeViewfinder(),hasVideo=Boolean(stream?.getVideoTracks().length);
  area.classList.toggle('native-fullscreen',native);
  document.body.classList.toggle('viewfinder-open',active);
  area.classList.toggle('landscape',orientation()==='landscape');
  const video=$('preview');
  area.classList.toggle('portrait',orientation()==='portrait'||(orientation()==='auto'&&hasVideo&&video.videoHeight>video.videoWidth));
  button.disabled=!hasVideo&&!active;
  button.textContent=active?(native?'Exit fullscreen':'Exit expanded view'):document.fullscreenEnabled?'Fullscreen viewfinder':'Expand viewfinder';
  button.setAttribute('aria-pressed',String(active));
  action.hidden=!active;
  action.textContent=session||busy?'Stop broadcast':'Go live';
  action.classList.toggle('stop',Boolean(session||busy));
  action.classList.toggle('primary',!session&&!busy);
  action.disabled=!session&&!busy&&(!csrf||!hasVideo);
}
async function exitViewfinder(){
  if(expandedViewfinder)setExpandedViewfinder(false);
  if(nativeViewfinder()&&document.exitFullscreen){try{await document.exitFullscreen();}catch{}}
  syncViewfinder();
}
async function toggleViewfinder(){
  if(viewfinderOpen()){await exitViewfinder();return;}
  if(!stream?.getVideoTracks().length)return;
  const area=$('viewfinder');
  if(document.fullscreenEnabled&&typeof area.requestFullscreen==='function'){
    try {
      await area.requestFullscreen();
      // The camera could have been stopped while the fullscreen request was pending.
      if(!stream?.getVideoTracks().length)await exitViewfinder();
      else syncViewfinder();
      return;
    } catch {}
  }
  // iPhones and embedded browsers may not support element fullscreen.
  // Keep the same video element and media stream in a page-filling overlay.
  if(stream?.getVideoTracks().length)setExpandedViewfinder(true);
}
$('viewfinder-fullscreen').onclick=toggleViewfinder;
$('viewfinder-action').onclick=()=>session||busy?stopLive():goLive();
document.addEventListener('fullscreenchange',syncViewfinder);
for(const event of ['loadedmetadata','resize'])$('preview').addEventListener?.(event,syncViewfinder);
document.addEventListener('keydown',event=>{
  if(expandedViewfinder&&event.key==='Escape'){event.preventDefault();exitViewfinder();$('viewfinder-fullscreen').focus();}
  if(expandedViewfinder&&event.key==='Tab'){
    const buttons=[$('viewfinder-fullscreen'),$('viewfinder-action')].filter(button=>!button.disabled&&!button.hidden);
    if(buttons.length){event.preventDefault();const index=buttons.indexOf(document.activeElement);buttons[(index+(event.shiftKey?-1:1)+buttons.length)%buttons.length].focus();}
  }
});

function controls() {
  const live=Boolean(session);
  recordingControls();
  $('go-live').disabled=busy||live||!csrf;
  $('stop').disabled=!live&&!busy;
  $('mode').disabled=live||busy; $('quality').disabled=live||busy;
  $('orientation').disabled=live||busy||$('mode').value==='audio';
  $('flip').disabled=busy||$('mode').value==='audio';
  $('preview-toggle').disabled=live||busy;
  $('mute').disabled=!stream;
  $('mute').textContent=muted?'Unmute microphone':'Mute microphone';
  $('mute').setAttribute('aria-pressed',String(muted));
  $('flip').textContent=facing==='environment'?'Use front camera':'Use rear camera';
  $('camera-label').textContent=$('mode').value==='audio'?'Microphone only':facing==='environment'?'Rear camera':'Front camera';
  $('preview').classList.toggle('front',facing==='user');
  $('preview-toggle').textContent=stream?'Close preview':$('mode').value==='audio'?'Preview microphone':'Preview camera';
  syncViewfinder();
}
function profile() {
  const quality=$('quality').value;
  return {height:Math.min(limits.height,quality==='saver'?480:quality==='standard'?720:limits.height),
    fps:Math.min(limits.fps,quality==='saver'?15:quality==='standard'?24:limits.fps),
    video:Math.min(limits.video_kbps,quality==='saver'?700:quality==='standard'?1400:limits.video_kbps)*1000,
    audio:Math.min(limits.audio_kbps,quality==='saver'?64:quality==='standard'?96:limits.audio_kbps)*1000};
}
function supported() {
  if (!window.isSecureContext) throw new Error('Open this relay over HTTPS to use your phone camera and microphone.');
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder || !window.WebSocket)
    throw new Error('This browser cannot broadcast camera media. Open the page in Safari on iPhone or Chrome on Android.');
}
function mime(audioOnly) {
  const candidates=audioOnly?['audio/mp4;codecs=mp4a.40.2','audio/mp4','audio/webm;codecs=opus','audio/webm']:
    ['video/mp4','video/mp4;codecs=avc1.42E028,mp4a.40.2','video/webm;codecs=vp8,opus','video/webm'];
  const chosen=candidates.find(value=>MediaRecorder.isTypeSupported(value));
  if (!chosen) throw new Error('No supported MP4 or WebM capture format was found in this browser.');
  return chosen;
}
function closePreview() {
  if (stream) stream.getTracks().forEach(track=>track.stop());
  stream=null; exitViewfinder(); $('preview').srcObject=null; $('preview-empty').hidden=false;
  $('preview-empty').querySelector('p').textContent='Your preview appears here.';
  if (meterTimer) clearInterval(meterTimer); meterTimer=null;
  if (audioContext) audioContext.close().catch(()=>{}); audioContext=null;
  $('meter').value=0; controls();
}
function meter(media) {
  try {
    const Audio=window.AudioContext||window.webkitAudioContext;
    if (!Audio) return;
    audioContext=new Audio(); audioContext.resume().catch(()=>{});
    const analyser=audioContext.createAnalyser(); analyser.fftSize=256;
    audioContext.createMediaStreamSource(media).connect(analyser);
    const values=new Uint8Array(analyser.fftSize);
    meterTimer=setInterval(()=>{analyser.getByteTimeDomainData(values);let sum=0;
      for(const value of values) sum+=((value-128)/128)**2;
      $('meter').value=Math.min(1,Math.sqrt(sum/values.length)*4);},150);
  } catch {}
}
async function preview() {
  supported(); const current=++generation; const p=profile(), frame=cameraFrame(p); closePreview();
  const constraints={audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true},
    video:$('mode').value==='audio'?false:{facingMode:{ideal:facing},height:{ideal:frame.height},width:{ideal:frame.width},
      ...(orientation()==='auto'?{}:{aspectRatio:{ideal:frame.width/frame.height}}),frameRate:{ideal:p.fps,max:p.fps}}};
  let media;
  try{media=await navigator.mediaDevices.getUserMedia(constraints);}
  catch(error){
    if(current!==generation||!constraints.video||!['OverconstrainedError','ConstraintNotSatisfiedError'].includes(error.name))throw error;
    // Use the camera's native geometry when its browser cannot fulfill the
    // requested size. The relay still creates the selected output canvas.
    media=await navigator.mediaDevices.getUserMedia({audio:constraints.audio,
      video:{facingMode:{ideal:facing},frameRate:{ideal:p.fps}}});
  }
  if(current!==generation){media.getTracks().forEach(track=>track.stop());throw new Error('Camera request cancelled.');}
  stream=media; media.getAudioTracks().forEach(track=>track.enabled=!muted); $('preview').srcObject=media;
  $('preview-empty').hidden=$('mode').value!=='audio';
  if($('mode').value==='audio') $('preview-empty').querySelector('p').textContent='Microphone preview is ready.';
  else $('preview').play().catch(()=>{});
  meter(media); controls(); return media;
}
async function wakeScreen() {
  if (navigator.wakeLock && document.visibilityState==='visible') {
    try { wake=await navigator.wakeLock.request('screen'); } catch {}
  }
}
function releaseWake() { if(wake)wake.release().catch(()=>{});wake=null; }
function closed(ws) {
  return new Promise(resolve=>{if(ws.readyState===WebSocket.CLOSED)return resolve();
    ws.addEventListener('close',resolve,{once:true});setTimeout(()=>{try{ws.close();}catch{}resolve();},8000);});
}
async function stopLive() {
  const old=session; requestId++; generation++; busy=true; controls();
  if(old){
    old.stopping=true;
    clearInterval(old.timer);
    if(old.recorder && old.recorder.state!=='inactive') {
      await new Promise(resolve=>{old.recorder.addEventListener('stop',resolve,{once:true});
        try{old.recorder.stop();}catch{resolve();}setTimeout(resolve,2500);});
    }
    if(old.ws.readyState===WebSocket.OPEN) {old.ws.send(JSON.stringify({event:'stop'}));await closed(old.ws);}
    else {try{old.ws.close();}catch{}}
    if(session===old)session=null;
  }
  closePreview();releaseWake();busy=false;controls();status('Broadcast stopped');
  $('on-air-detail').textContent='Your phone is off air. A connected desktop resumes automatically.';
}
async function goLive() {
  if(busy||session)return;
  const request=++requestId;
  busy=true;controls();note('',true);note('');status('Preparing your phone…');
  try {
    supported(); const media=stream||await preview();
    if(request!==requestId)return;
    const audioOnly=$('mode').value==='audio', type=mime(audioOnly), p=profile();
    const format=audioOnly?'auto':orientation();
    const ws=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+'/api/mobile/socket','ubuncast.broadcast.v1');
    const current={ws,recorder:null,stopping:false,ready:false,bytes:0,lastBytes:0,started:Date.now(),timer:null};
    session=current;
    await new Promise((resolve,reject)=>{
      let settled=false;
      const finish=error=>{if(settled)return;settled=true;clearTimeout(deadline);if(error)reject(error);else resolve();};
      const deadline=setTimeout(()=>finish(connectionFailure()),10000);
      ws.onopen=()=>ws.send(JSON.stringify({event:'start',csrf,mime:type,audio_only:audioOnly,orientation:format,video_height:p.height}));
      ws.onmessage=event=>{try{const data=JSON.parse(event.data);if(data.error){finish(new Error(data.error));if(current.ready&&!current.stopping){note(data.error,true);stopLive();}}
        else if(data.event==='ready'&&!settled){current.ready=true;finish();}else if(data.event==='desktop_recording'&&session===current){recordingPending=false;recordingAvailable=data.available;recordingRequested=data.requested??null;recordingControls();}}catch(error){finish(error);}};
      ws.onerror=()=>{if(!current.ready)finish(connectionFailure());};
      ws.onclose=()=>{finish(connectionFailure());if(current.ready&&session===current&&!current.stopping){note('Your mobile connection ended. The desktop resumes if connected. Tap Go live to reconnect.',true);stopLive();}};
    });
    if(session!==current||current.stopping)return;
    const recorder=new MediaRecorder(media,{mimeType:type,audioBitsPerSecond:p.audio,...(audioOnly?{}:{videoBitsPerSecond:p.video})});
    current.recorder=recorder;
    recorder.ondataavailable=event=>{
      if(!event.data?.size||ws.readyState!==WebSocket.OPEN)return;
      if(event.data.size>2*1024*1024||ws.bufferedAmount>4*1024*1024){note('The phone paused capture or the upload fell behind. Lower quality and reconnect.',true);if(!current.stopping)stopLive();return;}
      ws.send(event.data);current.bytes+=event.data.size;
    };
    recorder.onerror=()=>{note('Your browser stopped camera capture. Reconnect with a lower quality setting.',true);stopLive();};
    recorder.onstop=()=>{if(!current.stopping&&session===current){note('Camera capture ended. Reconnect when your phone is ready.',true);stopLive();}};
    recorder.start(1000); busy=false; controls();status('Preparing mobile broadcast…');
    $('on-air-detail').textContent='Sending your phone. The relay will give it priority when its media is ready.';
    current.timer=setInterval(()=>{const seconds=Math.floor((Date.now()-current.started)/1000);
      $('elapsed').textContent=String(Math.floor(seconds/60)).padStart(2,'0')+':'+String(seconds%60).padStart(2,'0');
      $('upload').textContent=Math.round((current.bytes-current.lastBytes)*8/1000)+' kbps sent';current.lastBytes=current.bytes;
      if(ws.readyState===WebSocket.OPEN)ws.send(JSON.stringify({event:'ping'}));},1000);
    wakeScreen(); poll();
  } catch(error) {if(request===requestId){const message=await connectionMessage(error);if(request===requestId){note(message,true);await stopLive();}}}
}
function render(data) {
  if(data.limits)limits=data.limits;
  if(data.title)$('show-title').textContent=data.title;
  const inputs=data.inputs||{};
  recordingAvailable=Boolean(data.desktop_recording?.enabled);recordingRequested=data.desktop_recording?.requested??null;recordingPending=false;recordingControls();
  $('desktop-state').textContent=inputs.desktop?(inputs.active==='mobile'?'Desktop in standby':'Desktop connected'):'Desktop not connected';
  $('limit-hint').textContent='Relay limit: '+limits.height+'p / '+limits.fps+' FPS · up to '+limits.max_minutes+' minutes per mobile connection.';
  if(session&&!session.stopping&&!busy){
    const live=inputs.active==='mobile'&&data.live;
    status(live?'On air · mobile priority':'Preparing mobile broadcast…',live);
    $('on-air-detail').textContent=live?'Your phone is the selected public broadcast.':
      'Sending media. Your desktop stays selected until the phone is ready.';
  }
}
async function poll() {
  if(!csrf)return;
  try{render(await api('state'));}catch(error){note(error.message,true);if(session)await stopLive();if(error.status===401){csrf='';generation++;closePreview();$('studio').hidden=true;$('login').hidden=false;$('password').focus();}}
}
async function enter(data) {
  render(data);$('login').hidden=true;$('studio').hidden=false;controls();$('show-title').focus();
  if(pollTimer)clearInterval(pollTimer);pollTimer=setInterval(poll,2500);
}
$('login-form').onsubmit=async event=>{event.preventDefault();try{const data=await api('login',{password:$('password').value});csrf=data.csrf;$('password').value='';note('',true);await enter(data);}catch(error){note(error.message,true);}};
$('logout').onclick=async()=>{await stopLive();try{await api('logout',{});}catch{}csrf='';if(pollTimer)clearInterval(pollTimer);$('login').hidden=false;$('studio').hidden=true;$('password').focus();};
$('preview-toggle').onclick=async()=>{if(stream){generation++;closePreview();return;}busy=true;controls();try{await preview();status('Preview only');}catch(error){note(error.message,true);}finally{busy=false;controls();}};
function requestDesktopRecording(enabled){
  if(!session?.ready||session.ws.readyState!==WebSocket.OPEN||!recordingAvailable)return;
  recordingPending=true;recordingControls();
  try{session.ws.send(JSON.stringify({event:'desktop_recording',enabled}));}
  catch(error){recordingPending=false;recordingControls();note('Could not send recording request.',true);}
}
$('desktop-record').onclick=()=>requestDesktopRecording(true);
$('desktop-record-stop').onclick=()=>requestDesktopRecording(false);
$('go-live').onclick=goLive;$('stop').onclick=stopLive;
$('mute').onclick=()=>{if(stream){muted=!muted;stream.getAudioTracks().forEach(track=>track.enabled=!muted);controls();}};
$('flip').onclick=async()=>{const wasLive=Boolean(session),hadPreview=Boolean(stream);if(wasLive)await stopLive();else{generation++;closePreview();}facing=facing==='environment'?'user':'environment';controls();if(wasLive)await goLive();else if(hadPreview){busy=true;controls();try{await preview();}catch(error){note(error.message,true);}finally{busy=false;controls();}}};
for(const name of ['mode','quality','orientation'])$(name).onchange=async()=>{
  if(session||busy)return;
  if(name==='orientation'){try{localStorage.setItem('ubuncast-mobile-orientation',orientation());}catch{}}
  const reopen=Boolean(stream)&&name==='orientation';
  generation++;closePreview();controls();
  if(reopen){
    busy=true;controls();
    try{await preview();status('Preview only');}catch(error){note(error.message,true);}
    finally{busy=false;controls();}
  }
};
document.addEventListener('visibilitychange',()=>{if(session){if(document.hidden)note('Keep this page visible and the phone unlocked. Capture may pause in the background; the desktop resumes if your mobile feed stops.');else wakeScreen();}});
window.addEventListener('pagehide',()=>{generation++;if(session){session.stopping=true;try{session.recorder?.stop();session.ws.close();}catch{}}closePreview();releaseWake();});
window.addEventListener('beforeunload',event=>{if(session){event.preventDefault();event.returnValue='';}});
(async()=>{try{const data=await api('session');if(data.authenticated){csrf=data.csrf;await enter(data);}}catch(error){note(error.message,true);}})();
