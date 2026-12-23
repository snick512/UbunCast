"use strict";
let csrf = null, current = null, busy = false, noticeTimer;
const $ = id => document.getElementById(id);
const running = s => ["starting", "active"].includes(s);
const audioKinds = new Set(["microphone", "desktop_audio", "audio_file", "tone"]);
function setText(element,text){if(element.textContent!==text)element.textContent=text;}
function speak(message,error=false){setText($(error?"errors":"announcements"),message);}
function notice(message,error=false) { setText($("notice"),message); speak(message,error); $("notice").classList.add("visible"); clearTimeout(noticeTimer); noticeTimer = setTimeout(() => $("notice").classList.remove("visible"), 6000); }
async function api(path, body) {
  const response = await fetch(path, body === undefined ? {cache:"no-store"} : {method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":csrf || ""},body:JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) { if(response.status === 401 && path !== "/api/login") showLogin(); throw new Error(data.error || "Studio unavailable"); }
  return data;
}
function showLogin(){
  const wasConnected=!$("studio").hidden;
  csrf=null; $("studio").hidden=true; $("login").hidden=false;
  return api("/api/session").then(session=>{$("password-label").hidden=!session.requires_password;if(wasConnected || !$("login").contains(document.activeElement)) $(session.requires_password?"password":"connect").focus();}).catch(()=>{});
}
function meter(element,db,name){const value=Math.max(-90,Math.min(0,Number.isFinite(db)?db:-90));element.setAttribute("role","meter");element.setAttribute("aria-label",name);element.setAttribute("aria-valuemin","-90");element.setAttribute("aria-valuemax","0");element.setAttribute("aria-valuenow",String(value));element.setAttribute("aria-valuetext",value<=-89?"Silence, below -89 dBFS":`${value.toFixed(1)} decibels full scale`);}
function width(db){ return `${Math.max(0, Math.min(100, (db + 60) / 60 * 100))}%`; }
function duration(seconds){ const n=Math.floor(seconds || 0); return `${Math.floor(n/60)}:${String(n%60).padStart(2,"0")}`; }
function selectView(id,focus=false){for(const name of ["studio","destinations"]){const selected=name===id,tab=$("tab-"+name);tab.setAttribute("aria-selected",String(selected));tab.tabIndex=selected?0:-1;$(name+"-panel").hidden=!selected;if(selected && focus)tab.focus();}}
function renderDestinations(state,previous){
  const changes=[];
  for(const destination of state.destinations || []){
    let card=document.getElementById("destination-"+destination.id);
    if(!card){
      card=document.createElement("section");card.id="destination-"+destination.id;card.className="card";
      const heading=document.createElement("h3"),label=document.createElement("label"),checkbox=document.createElement("input"),caption=document.createElement("span"),status=document.createElement("p"),button=document.createElement("button");
      heading.id=card.id+"-title";card.setAttribute("aria-labelledby",heading.id);checkbox.type="checkbox";
      checkbox.onchange=()=>command("destination.select",{id:destination.id,value:checkbox.checked});label.append(checkbox,caption);
      button.onclick=()=>{const dest=current.destinations.find(item=>item.id===destination.id);command(dest.kind+"."+(running(dest.state)?"stop":"start"),{destination:dest.id});};
      card.append(heading,label,status,button);$("destinations").append(card);
    }
    const slot=(destination.kind==="rtmp"?"RTMP":"Icecast")+(destination.id.endsWith("_2")?" 2":" 1"),context=destination.name===slot?slot:destination.name+" ("+slot+")";
    setText(card.children[0],context);setText(card.children[1].children[1],"Use "+destination.name);
    const checkbox=card.children[1].children[0];checkbox.checked=destination.selected;checkbox.disabled=!state.modules[destination.kind];checkbox.setAttribute("aria-label","Use "+context+" for group starts");
    setText(card.children[2],!destination.configured?"Needs setup on desktop":destination.state+" "+(running(destination.state)?duration(destination.elapsed):"")+(destination.state==="active" && destination.buffered_seconds>=.5?" · Buffered "+destination.buffered_seconds.toFixed(1)+" s":"")+(destination.error?" · "+destination.error:""));
    const button=card.children[3],action=destination.state==="stopping"?"Finishing":running(destination.state)?"Stop":"Start";
    setText(button,action==="Finishing"?"Finishing…":action);button.setAttribute("aria-label",action+" "+context);button.disabled=!state.modules[destination.kind] || destination.state==="stopping" || (!running(destination.state) && !destination.configured);
    const old=previous?.destinations?.find(item=>item.id===destination.id);
    if(old && old.state!==destination.state)changes.push(context+": "+destination.state+"."+(destination.state==="failed"?" "+destination.error:""));
  }
  return changes;
}
async function command(action,args={}) {
  if(busy) return;
  busy=true;
  try { await api("/api/action",{action,args}); await refresh(); if(action === "replay.save") notice("Saving replay on the desktop…"); }
  catch(error){ notice(error.message,true); }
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
  $("theme").setAttribute("aria-pressed",String(light));
  if(appearance.font_family) document.documentElement.style.fontFamily=`"${appearance.font_family}",system-ui,sans-serif`;
  if(appearance.font_size) document.documentElement.style.fontSize=`${Math.max(13,appearance.font_size*4/3)}px`;
}
function render(state){
  const previous=current, connecting=$("studio").hidden;
  const focused=$("studio").contains(document.activeElement)?document.activeElement:null;
  current=state; theme(state.appearance); $("login").hidden=true; $("studio").hidden=false;
  setText($("connection"),"Connected");
  setText($("scene-title"),state.scenes.find(x=>x.id===state.scene_id)?.name || "Studio");
  $("master-level").style.width=width(state.master.peak); setText($("level-text"),state.master.peak<=-89?"−∞ dBFS":`${state.master.peak.toFixed(1)} dBFS`);
  meter($("program-meter"),state.master.peak,"Program audio level");
  const names={rtmp:"Video / RTMP",icecast:"Radio / Icecast",record:"Local recording",remote_record:"Mobile recording",replay:"Replay buffer"};
  const changes=renderDestinations(state,previous);
  for(const [key,label] of Object.entries(names)){
    if(!state.outputs[key])continue;
    let card=document.getElementById(`output-${key}`);
    if(!card){ card=document.createElement("div");card.id=`output-${key}`;card.className="output";const title=document.createElement("strong");title.textContent=label;const status=document.createElement("div");const button=document.createElement("button");button.onclick=()=>command(`${key}.${running(current.outputs[key].state)?"stop":"start"}`);card.append(title,status,button);$("outputs").append(card); }
    card.hidden=!state.modules[key]; const output=state.outputs[key], live=running(output.state);
    card.setAttribute("role","group");card.setAttribute("aria-label",label);
    if(previous && previous.outputs[key]?.state!==output.state && state.modules[key] && (!state.destinations || !["rtmp","icecast"].includes(key)))changes.push(`${label}: ${output.state}.`);
    card.classList.toggle("active",live); card.children[1].textContent=output.state==="failed"?(output.error || "Failed"): `${output.state} ${live?"· "+duration(output.elapsed):""}`;
    const action=output.state==="stopping"?"Finishing":live?"Stop":"Start";
    setText(card.children[2],action==="Finishing"?"Finishing…":action);card.children[2].setAttribute("aria-label",`${action} ${label}`);card.children[2].disabled=output.state==="stopping";
  }
  $("replay-status").textContent=`${state.replay.seconds}s · ${state.replay.megabytes} MB`;
  $("replay-card").hidden=!state.modules.replay;
  $("save-replay").disabled=!state.replay.segments || state.exporting || !running(state.outputs.replay.state);
  $("save-replay").textContent=state.exporting?"Saving…":"Save last moments";
  const signature=JSON.stringify(state.scenes);
  if($("scenes").dataset.signature!==signature){$("scenes").replaceChildren(...state.scenes.map(scene=>new Option(scene.name,scene.id)));$("scenes").dataset.signature=signature;}
  if($("scenes").value!==state.scene_id)$("scenes").value=state.scene_id;
  const captions=Object.entries(state.captions || {});
  $("captions-card").hidden=!captions.length;
  setText($("captions-status"),captions.map(([id,c])=>(state.sources.find(s=>s.id===id)?.name || "Captions")+": "+c.state+(c.error?" · "+c.error:"")+(c.dropped_seconds?" · Dropped "+c.dropped_seconds.toFixed(1)+" s":"")).join("; "));
  setText($("captions-text"),captions.map(([,c])=>c.text).filter(Boolean).join("\n"));
  const ids=new Set(state.sources.map(s=>s.id));
  for(const child of [...$("sources").children]) if(!ids.has(child.dataset.id)) child.remove();
  for(const [index,source] of state.sources.entries()){
    let row=document.getElementById(`source-${source.id}`);
    const audio=source.has_audio;
    if(!row){row=document.createElement("div");row.id=`source-${source.id}`;row.dataset.id=source.id;row.className="source";const info=document.createElement("div");info.append(document.createElement("strong"),document.createElement("small"));const button=document.createElement("button");button.onclick=()=>{const src=current.sources.find(s=>s.id===source.id);command(audio?"source.mute":"source.visible",{id:src.id,value:audio?!src.muted:!src.visible});};const meter=document.createElement("div");meter.className="meter";meter.append(document.createElement("div"));row.append(info,button,meter);$("sources").append(row);}
    const sourceKind=({sample_pad:"Audio Pad",video_pad:"Video Pad"})[source.kind]||source.kind.replaceAll("_"," ");
    setText(row.children[0].children[0],source.name);setText(row.children[0].children[1],sourceKind+" · "+(audio?(source.muted?"Muted":"Unmuted"):(source.visible?"Visible":"Hidden")));
    const action=audio?(source.muted?"Unmute":"Mute"):(source.visible?"Hide":"Show");
    setText(row.children[1],action);row.children[1].setAttribute("aria-label",`${action} ${source.name}`);row.children[1].removeAttribute("aria-pressed");row.classList.toggle("muted",audio && source.muted);
    row.setAttribute("role","group");row.setAttribute("aria-label",source.name);
    row.children[2].hidden=!audio;row.children[2].children[0].style.width=width(source.muted?-90:source.levels.peak);
    meter(row.children[2],source.muted?-90:source.levels.peak,source.name+" audio level");
    if($("sources").children[index]!==row)$("sources").insertBefore(row,$("sources").children[index] || null);
  }
  if(connecting){$("scene-title").focus();speak("Connected to studio.");}
  else if(focused && focused.isConnected && !focused.disabled && document.activeElement!==focused)focused.focus({preventScroll:true});
  else if(focused && !focused.isConnected){$("sources-title").focus();speak("The selected source was removed.");}
  if(changes.length)speak(changes.join(" "));
}
async function refresh(){if(!csrf)return;try{render(await api("/api/status"));}catch(error){setText($("connection"),"Disconnected");notice(error.message,true);}}
$("login-form").onsubmit=async event=>{event.preventDefault();try{const result=await api("/api/login",{password:$("password").value});csrf=result.csrf;$("password").value="";await refresh();}catch(error){notice(error.message,true);$("password").focus();}};
$("save-replay").onclick=()=>command("replay.save");$("mute-all").onclick=()=>command("master.mute",{value:true});
$("scenes").onchange=()=>command("scene.select",{id:$("scenes").value});
for(const [index,name] of ["studio","destinations"].entries()){
  const tab=$("tab-"+name);tab.onclick=()=>selectView(name);
  tab.onkeydown=event=>{if(["ArrowLeft","ArrowRight","Home","End"].includes(event.key)){event.preventDefault();selectView(event.key==="Home"?"studio":event.key==="End"?"destinations":index===0?"destinations":"studio",true);}};
}
$("theme").onclick=()=>{localStorage.setItem("ubuncast-theme",document.documentElement.style.colorScheme==="light"?"dark":"light");theme(current?.appearance);};
$("logout").onclick=async()=>{try{await api("/api/logout",{});}catch(error){notice(error.message,true);}showLogin();};
api("/api/session").then(session=>{csrf=session.csrf;$("password-label").hidden=!session.requires_password;return refresh();}).catch(error=>notice(error.message));
setInterval(refresh,700);
