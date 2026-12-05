"use strict";
let csrf = null, current = null, busy = false, noticeTimer;
const $ = id => document.getElementById(id);
const running = s => ["starting", "active"].includes(s);
const audioKinds = new Set(["microphone", "desktop_audio", "audio_file", "tone"]);
function notice(message) { $("notice").textContent = message; $("notice").classList.add("visible"); clearTimeout(noticeTimer); noticeTimer = setTimeout(() => $("notice").classList.remove("visible"), 6000); }
async function api(path, body) {
  const response = await fetch(path, body === undefined ? {cache:"no-store"} : {method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":csrf || ""},body:JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) { if(response.status === 401 && path !== "/api/login") showLogin(); throw new Error(data.error || "Studio unavailable"); }
  return data;
}
function showLogin(){
  csrf=null; $("studio").hidden=true; $("login").hidden=false;
  api("/api/session").then(session=>{$("password-label").hidden=!session.requires_password;}).catch(()=>{});
}
function width(db){ return `${Math.max(0, Math.min(100, (db + 60) / 60 * 100))}%`; }
function duration(seconds){ const n=Math.floor(seconds || 0); return `${Math.floor(n/60)}:${String(n%60).padStart(2,"0")}`; }
async function command(action,args={}) {
  if(busy) return;
  busy=true;
  try { await api("/api/action",{action,args}); await refresh(); if(action === "replay.save") notice("Saving replay on the desktop…"); }
  catch(error){ notice(error.message); }
  finally{ busy=false; }
}
function theme(appearance={}) {
  let light=(localStorage.getItem("ubuncast-theme") || appearance.mode) === "light";
  if(appearance.background_color){const c=appearance.background_color;light=.2126*parseInt(c.slice(1,3),16)+.7152*parseInt(c.slice(3,5),16)+.0722*parseInt(c.slice(5,7),16)>150;}
  const colors={"Pink":"#ff4da6","Green":"#65f59b","Purple":"#ae83ff","Blue":"#51b8ff","Red":"#ff596d","Orange":"#ffa454"};
  const lightColors={"Pink":"#a83278","Green":"#157541","Purple":"#7540bf","Blue":"#245cba","Red":"#ba3443","Orange":"#a45515"};
  const bg=appearance.background_color || (light?"#f3f4f9":"#000000"),text=appearance.text_color || (light?"#191923":"#f1eff8");
  const mix=amount=>"#"+[1,3,5].map(i=>Math.round(parseInt(bg.slice(i,i+2),16)*(1-amount)+parseInt(text.slice(i,i+2),16)*amount).toString(16).padStart(2,"0")).join("");
  const custom=Boolean(appearance.background_color || appearance.text_color);
  const values={bg,text,surface:appearance.surface_color || (custom?mix(.05):light?"#ffffff":"#14141d"),muted:appearance.muted_text_color || (custom?mix(.62):light?"#68687c":"#9693ac"),accent:appearance.accent_color || (light?lightColors:colors)[appearance.accent] || colors.Pink,border:custom?mix(.17):light?"#dcdde8":"#282735",buttonText:light?"#ffffff":"#101018"};
  for(const [key,value] of Object.entries(values)) document.documentElement.style.setProperty(`--${key}`, value);
  document.documentElement.style.colorScheme=light?"light":"dark";
  if(appearance.font_family) document.documentElement.style.fontFamily=`"${appearance.font_family}",system-ui,sans-serif`;
  if(appearance.font_size) document.documentElement.style.fontSize=`${Math.max(13,appearance.font_size*4/3)}px`;
}
function render(state){
  current=state; theme(state.appearance); $("login").hidden=true; $("studio").hidden=false;
  $("connection").textContent="Connected";
  $("scene-title").textContent=state.scenes.find(x=>x.id===state.scene_id)?.name || "Studio";
  $("master-level").style.width=width(state.master.peak); $("level-text").textContent=state.master.peak<=-89?"−∞ dBFS":`${state.master.peak.toFixed(1)} dBFS`;
  const names={rtmp:"Video / RTMP",icecast:"Radio / Icecast",record:"Local recording",replay:"Replay buffer"};
  for(const [key,label] of Object.entries(names)){
    let card=document.getElementById(`output-${key}`);
    if(!card){ card=document.createElement("div");card.id=`output-${key}`;card.className="output";const title=document.createElement("strong");title.textContent=label;const status=document.createElement("div");const button=document.createElement("button");button.onclick=()=>command(`${key}.${running(current.outputs[key].state)?"stop":"start"}`);card.append(title,status,button);$("outputs").append(card); }
    card.hidden=!state.modules[key]; const output=state.outputs[key], live=running(output.state);
    card.classList.toggle("active",live); card.children[1].textContent=output.state==="failed"?(output.error || "Failed"): `${output.state} ${live?"· "+duration(output.elapsed):""}`;
    card.children[2].textContent=output.state==="stopping"?"Finishing…":live?"Stop":"Start";card.children[2].disabled=output.state==="stopping";
  }
  $("replay-status").textContent=`${state.replay.seconds}s · ${state.replay.megabytes} MB`;
  $("replay-card").hidden=!state.modules.replay;
  $("save-replay").disabled=!state.replay.segments || state.exporting || !running(state.outputs.replay.state);
  $("save-replay").textContent=state.exporting?"Saving…":"Save last moments";
  const signature=JSON.stringify(state.scenes);
  if($("scenes").dataset.signature!==signature){$("scenes").replaceChildren(...state.scenes.map(scene=>new Option(scene.name,scene.id)));$("scenes").dataset.signature=signature;}
  $("scenes").value=state.scene_id;
  const ids=new Set(state.sources.map(s=>s.id));
  for(const child of [...$("sources").children]) if(!ids.has(child.dataset.id)) child.remove();
  for(const source of state.sources){
    let row=document.getElementById(`source-${source.id}`);
    const audio=source.has_audio;
    if(!row){row=document.createElement("div");row.id=`source-${source.id}`;row.dataset.id=source.id;row.className="source";const info=document.createElement("div");info.append(document.createElement("strong"),document.createElement("small"));const button=document.createElement("button");button.onclick=()=>{const src=current.sources.find(s=>s.id===source.id);command(audio?"source.mute":"source.visible",{id:src.id,value:audio?!src.muted:!src.visible});};const meter=document.createElement("div");meter.className="meter";meter.append(document.createElement("div"));row.append(info,button,meter);$("sources").append(row);}
    row.children[0].children[0].textContent=source.name;row.children[0].children[1].textContent=source.kind.replaceAll("_"," ");
    row.children[1].textContent=audio?(source.muted?"Unmute":"Mute"):(source.visible?"Hide":"Show");row.children[1].setAttribute("aria-pressed",audio?String(source.muted):String(!source.visible));
    row.children[2].hidden=!audio;row.children[2].children[0].style.width=width(source.muted?-90:source.levels.peak);
    $("sources").append(row);
  }
}
async function refresh(){if(!csrf)return;try{render(await api("/api/status"));}catch(error){$("connection").textContent="Disconnected";notice(error.message);}}
$("login-form").onsubmit=async event=>{event.preventDefault();try{const result=await api("/api/login",{password:$("password").value});csrf=result.csrf;$("password").value="";await refresh();}catch(error){notice(error.message);}};
$("save-replay").onclick=()=>command("replay.save");$("mute-all").onclick=()=>command("master.mute",{value:true});
$("scenes").onchange=()=>command("scene.select",{id:$("scenes").value});
$("theme").onclick=()=>{localStorage.setItem("ubuncast-theme",document.documentElement.style.colorScheme==="light"?"dark":"light");theme(current?.appearance);};
$("logout").onclick=async()=>{try{await api("/api/logout",{});}catch(error){notice(error.message);}showLogin();};
api("/api/session").then(session=>{csrf=session.csrf;$("password-label").hidden=!session.requires_password;return refresh();}).catch(error=>notice(error.message));
setInterval(refresh,700);
