from html.parser import HTMLParser
import json
import shutil
import subprocess
import unittest

from relay.http import ROOT
from tests import test_delivery_dashboard as dashboard
from tests.test_viewer_script import JSC


FIXTURE = r"""
const window=globalThis, listeners={}, nodes={};
class Element {
 constructor(){this.value='';this.textContent='';this.hidden=false;this.disabled=false;this.srcObject=null;this.muted=true;this.classes=new Set();this.paragraph={textContent:''};this.classList={toggle:(key,on)=>on?this.classes.add(key):this.classes.delete(key),contains:key=>this.classes.has(key)};}
 setAttribute(key,value){this[key]=value;} querySelector(){return this.paragraph;} play(){return Promise.resolve();} focus(){}
}
for(const id of identifiers)nodes[id]=new Element();nodes.mode.value='video';nodes.quality.value='standard';nodes.orientation.value='auto';
const document={body:new Element(),hidden:false,visibilityState:'visible',getElementById:id=>{if(!nodes[id])throw new Error('Unknown node: '+id);return nodes[id];},addEventListener:(name,callback)=>listeners[name]=callback};
window.addEventListener=(name,callback)=>listeners[name]=callback;window.isSecureContext=true;
const storage=[],timers=[];let timerId=0;const localStorage={getItem:()=>null,setItem:(key,value)=>storage.push({key,value})};
const setInterval=callback=>{timers.push(callback);return ++timerId;},clearInterval=()=>{},setTimeout=()=>++timerId,clearTimeout=()=>{};
const location={protocol:'https:',host:'relay.example.com'};
const captures=[],websockets=[],recorders=[],requests=[];
let supportedTypes=['video/mp4','audio/mp4'],mobileReady=false,delayedCapture=null;
let socketFailure=false,socketServerError='',stateError='';
function media(constraints){const audio={kind:'audio',enabled:true,stopped:false,stop(){this.stopped=true;}},video={kind:'video',enabled:true,stopped:false,stop(){this.stopped=true;}};
 const result={audio,video,tracks:constraints.video===false?[audio]:[audio,video],getTracks(){return this.tracks;},getAudioTracks(){return[audio];},getVideoTracks(){return constraints.video===false?[]:[video];}};return result;}
const navigator={mediaDevices:{getUserMedia:constraints=>{captures.push({constraints});if(delayedCapture)return delayedCapture;const result=media(constraints);captures.at(-1).media=result;return Promise.resolve(result);}}};
class MediaRecorder {
 static isTypeSupported(value){return supportedTypes.includes(value);}
 constructor(stream,options){this.stream=stream;this.options=options;this.mimeType=options.mimeType;this.state='inactive';this.listeners={};recorders.push(this);}
 addEventListener(name,callback){(this.listeners[name]??=[]).push(callback);}
 start(timeslice){this.state='recording';this.timeslice=timeslice;}
 data(size){this.ondataavailable?.({data:{size}});mobileReady=true;}
 stop(){this.state='inactive';this.data(99);this.onstop?.();for(const callback of this.listeners.stop||[])callback();}
}
class WebSocket {
 static OPEN=1;static CLOSED=3;
 constructor(url,protocol){this.url=url;this.protocol=protocol;this.readyState=1;this.bufferedAmount=0;this.sent=[];this.listeners={};websockets.push(this);Promise.resolve().then(()=>{if(socketFailure){this.onerror?.();this.close();}else this.onopen?.();});}
 addEventListener(name,callback){(this.listeners[name]??=[]).push(callback);}
 send(value){this.sent.push(value);if(typeof value==='string'){const data=JSON.parse(value);if(data.event==='start')Promise.resolve().then(()=>{this.onmessage?.({data:JSON.stringify(socketServerError?{error:socketServerError}:{event:'ready'})});if(socketServerError)this.close();});if(data.event==='stop')this.close();}}
 close(){if(this.readyState===3)return;this.readyState=3;mobileReady=false;Promise.resolve().then(()=>{this.onclose?.();for(const callback of this.listeners.close||[])callback();});}
}
window.MediaRecorder=MediaRecorder;window.WebSocket=WebSocket;
const fetch=async(path,options={})=>{requests.push({path,options});const state={receiver_running:true,live:mobileReady,title:'Phone broadcast',inputs:{desktop:true,mobile:mobileReady,active:mobileReady?'mobile':'desktop'},limits:{height:720,fps:24,video_kbps:1400,audio_kbps:96,max_minutes:120}};
 if(path==='/api/mobile/session')return{ok:true,json:async()=>({authenticated:false})};
 if(path==='/api/mobile/login')return{ok:true,json:async()=>({csrf:'mobile-csrf',...state})};
 if(path==='/api/mobile/state'&&stateError)return{ok:false,status:401,json:async()=>({error:stateError})};
 return{ok:true,json:async()=>state};};
"""


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.inputs, self.labels = set(), [], set()
        self.feed((ROOT / "broadcaster" / "index.html").read_text())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "id" in attrs:
            assert attrs["id"] not in self.ids
            self.ids.add(attrs["id"])
        if tag in {"input", "select"}:
            self.inputs.append(attrs["id"])
        if tag == "label":
            self.labels.add(attrs.get("for"))


class MobilePageTests(unittest.TestCase):
    def test_phone_page_has_visible_labels_inline_preview_and_scalable_viewport(self):
        page = Page()
        self.assertTrue(set(page.inputs) <= page.labels)
        text = (ROOT / "broadcaster" / "index.html").read_text()
        self.assertIn("playsinline", text)
        self.assertIn("viewport-fit=cover", text)
        self.assertNotIn("user-scalable=no", text)


@unittest.skipUnless(JSC, "JavaScriptCore is optional for browser behavior tests")
class MobileFrontendTests(unittest.TestCase):
    evaluate = dashboard.DeliveryDashboardTests.evaluate

    def context(self, before=""):
        context = JSC.Context.new()
        self.evaluate(context, "const identifiers=" + json.dumps(sorted(Page().ids)) + ";" + FIXTURE + before)
        self.evaluate(context, (ROOT / "broadcaster" / "broadcast.js").read_text())
        self.evaluate(context, "csrf='mobile-csrf';enter({receiver_running:true,inputs:{desktop:true,active:'desktop'}});")
        return context

    def test_safari_uses_mp4_without_requesting_camera_until_user_action(self):
        context = self.context()
        self.assertEqual(self.evaluate(context, "captures.length").to_int32(), 0)
        self.evaluate(context, "goLive();")
        self.assertEqual(self.evaluate(context, "recorders.length").to_int32(), 1)
        self.assertEqual(self.evaluate(context, "recorders[0].mimeType").to_string(), "video/mp4")
        self.assertEqual(self.evaluate(context, "websockets[0].url").to_string(), "wss://relay.example.com/api/mobile/socket")
        self.evaluate(context, "recorders[0].data(1000);poll();")
        self.assertIn("On air", self.evaluate(context, "nodes.status.textContent").to_string())
        self.evaluate(context, "stopLive();")
        sent = json.loads(self.evaluate(context, "JSON.stringify(websockets[0].sent)").to_string())
        self.assertEqual(sent[-2], {"size": 99}, "The final MediaRecorder chunk must precede Stop.")
        self.assertEqual(json.loads(sent[-1]), {"event": "stop"})
        self.assertTrue(self.evaluate(context, "captures[0].media.getTracks().every(track=>track.stopped)").to_boolean())

    def test_android_webm_audio_only_and_mute_controls(self):
        context = self.context("supportedTypes=['audio/webm;codecs=opus','video/webm;codecs=vp8,opus'];")
        self.evaluate(context, "nodes.mode.value='audio';goLive();")
        self.assertTrue(self.evaluate(context, "captures[0].constraints.video===false").to_boolean())
        self.assertEqual(self.evaluate(context, "recorders[0].mimeType").to_string(), "audio/webm;codecs=opus")
        self.evaluate(context, "nodes.mute.onclick();")
        self.assertFalse(self.evaluate(context, "captures[0].media.audio.enabled").to_boolean())
        self.evaluate(context, "stopLive();")

    def test_camera_switch_reconnects_and_stops_old_capture(self):
        context = self.context()
        self.evaluate(context, "goLive();")
        self.evaluate(context, "nodes.flip.onclick();")
        self.assertEqual(self.evaluate(context, "websockets.length").to_int32(), 2)
        self.assertTrue(self.evaluate(context, "captures[0].media.getTracks().every(track=>track.stopped)").to_boolean())
        self.assertEqual(self.evaluate(context, "captures[1].constraints.video.facingMode.ideal").to_string(), "user")
        self.evaluate(context, "stopLive();")

    def test_camera_switch_preserves_microphone_mute(self):
        context = self.context()
        self.evaluate(context, "goLive();")
        self.evaluate(context, "nodes.mute.onclick();nodes.flip.onclick();")
        self.assertFalse(self.evaluate(context, "captures[1].media.audio.enabled").to_boolean())
        self.assertTrue(self.evaluate(context, "muted").to_boolean())
        self.evaluate(context, "stopLive();")

    def test_upload_backlog_and_insecure_context_stop_cleanly(self):
        context = self.context()
        self.evaluate(context, "goLive();")
        self.evaluate(context, "websockets[0].bufferedAmount=5*1024*1024;recorders[0].data(1000);")
        self.assertTrue(self.evaluate(context, "session===null").to_boolean())
        self.assertIn("upload fell behind", self.evaluate(context, "nodes.error.textContent").to_string())
        insecure = self.context("window.isSecureContext=false;")
        self.evaluate(insecure, "goLive();")
        self.assertEqual(self.evaluate(insecure, "captures.length").to_int32(), 0)
        self.assertIn("HTTPS", self.evaluate(insecure, "nodes.error.textContent").to_string())

    def test_stop_during_camera_permission_cannot_start_a_late_broadcast(self):
        context = self.context("let releaseCamera;delayedCapture=new Promise(resolve=>releaseCamera=resolve);")
        self.evaluate(context, "goLive();stopLive();releaseCamera(media({video:true}));")
        self.assertEqual(self.evaluate(context, "websockets.length").to_int32(), 0)
        self.assertTrue(self.evaluate(context, "nodes['go-live'].disabled===false").to_boolean())

    def test_socket_error_and_close_preserve_actionable_proxy_diagnosis(self):
        context = self.context("socketFailure=true;")
        self.evaluate(context, "goLive();")
        self.assertIn("WebSocket", self.evaluate(context, "nodes.error.textContent").to_string())
        self.assertIn("/api/mobile/socket", self.evaluate(context, "nodes.error.textContent").to_string())
        self.assertEqual(self.evaluate(context, "recorders.length").to_int32(), 0)
        self.assertTrue(self.evaluate(context, "session===null&&!busy").to_boolean())
        self.assertTrue(self.evaluate(context, "captures[0].media.getTracks().every(track=>track.stopped)").to_boolean())

    def test_connection_failure_surfaces_current_publishing_policy_error(self):
        context = self.context("socketFailure=true;stateError='This IP address is not allowed to publish mobile streams.';")
        self.evaluate(context, "goLive();")
        self.assertEqual(self.evaluate(context, "nodes.error.textContent").to_string(),
                         "This IP address is not allowed to publish mobile streams.")
        self.assertTrue(self.evaluate(context, "session===null&&!busy").to_boolean())

    def test_encoder_setup_rejection_is_not_overwritten_by_socket_close(self):
        context = self.context("socketServerError='Another mobile publisher is already connected.';")
        self.evaluate(context, "goLive();")
        self.assertEqual(self.evaluate(context, "nodes.error.textContent").to_string(),
                         "Another mobile publisher is already connected.")
        self.assertEqual(self.evaluate(context, "recorders.length").to_int32(), 0)
        self.assertTrue(self.evaluate(context, "session===null&&!busy").to_boolean())

    def test_password_is_not_saved_in_browser_storage(self):
        context = self.context()
        self.evaluate(context, "nodes.password.value='a-private-mobile-password';nodes['login-form'].onsubmit({preventDefault(){}});")
        self.assertEqual(self.evaluate(context, "nodes.password.value").to_string(), "")
        self.assertNotIn("a-private-mobile-password", self.evaluate(context, "JSON.stringify(storage)").to_string())

    def test_quality_presets_honor_the_relay_limits(self):
        context = self.context()
        self.evaluate(context, "limits={height:1080,fps:30,video_kbps:3000,audio_kbps:192};nodes.quality.value='maximum';")
        self.assertEqual(json.loads(self.evaluate(context, "JSON.stringify(profile())").to_string()),
                         {"height": 1080, "fps": 30, "video": 3000000, "audio": 192000})
        self.evaluate(context, "nodes.quality.value='saver';")
        self.assertEqual(json.loads(self.evaluate(context, "JSON.stringify(profile())").to_string()),
                         {"height": 480, "fps": 15, "video": 700000, "audio": 64000})


@unittest.skipUnless(shutil.which("node"), "Node is optional for browser behavior tests")
class MobileViewfinderTests(unittest.TestCase):
    def run_broadcaster(self, checks):
        script = (
            "const identifiers=" + json.dumps(sorted(Page().ids)) + ";" + FIXTURE +
            "\nconst assert=require('node:assert/strict'); const tick=()=>new Promise(resolve=>setImmediate(resolve));\n" +
            (ROOT / "broadcaster" / "broadcast.js").read_text() +
            "\n(async()=>{await tick();csrf='mobile-csrf';await enter({receiver_running:true,inputs:{desktop:true,active:'desktop'}});" +
            checks + "})().catch(error=>{console.error(error);process.exitCode=1;});"
        )
        result = subprocess.run(["node"], input=script, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_capture_modes_and_socket_start_match_the_selected_orientation(self):
        self.run_broadcaster(r"""
assert.equal(captures.length,0);
nodes.orientation.value='portrait';nodes.quality.value='saver';await nodes.orientation.onchange();
assert.equal(captures.length,0);
await nodes['preview-toggle'].onclick();
assert.equal(captures[0].constraints.video.width.ideal,270);
assert.equal(captures[0].constraints.video.height.ideal,480);
assert.equal(captures[0].constraints.video.aspectRatio.ideal,9/16);
assert.equal(nodes.viewfinder.classList.contains('portrait'),true);
nodes.orientation.value='landscape';await nodes.orientation.onchange();
assert.equal(captures[0].media.tracks.every(t=>t.stopped),true);
assert.equal(captures[1].constraints.video.width.ideal,832);
assert.equal(captures[1].constraints.video.height.ideal,468);
assert.equal(nodes.viewfinder.classList.contains('landscape'),true);
await goLive();
assert.equal(JSON.parse(websockets[0].sent[0]).orientation,'landscape');
assert.equal(JSON.parse(websockets[0].sent[0]).video_height,480);
assert.equal(nodes.orientation.disabled,true);
await stopLive();
assert.equal(nodes.orientation.disabled,false);
nodes.mode.value='audio';await nodes.mode.onchange();await goLive();
assert.equal(captures.at(-1).constraints.video,false);
assert.equal(JSON.parse(websockets.at(-1).sent[0]).orientation,'auto');
assert.equal(nodes.orientation.disabled,true);
assert.equal(nodes['viewfinder-fullscreen'].disabled,true);
await stopLive();
""")

    def test_landscape_falls_back_to_native_camera_and_avoids_level_3_h264(self):
        self.run_broadcaster(r"""
nodes.orientation.value='landscape';
const native=navigator.mediaDevices.getUserMedia;
let attempted=0;
navigator.mediaDevices.getUserMedia=constraints=>{
  if(++attempted===1){const error=new Error('Width not supported');error.name='OverconstrainedError';return Promise.reject(error);}
  return native(constraints);
};
supportedTypes=['video/mp4','video/mp4;codecs=avc1.42E01E,mp4a.40.2'];
await goLive();
assert.equal(attempted,2);
assert.equal(captures[0].constraints.video.width,undefined);
assert.equal(recorders[0].mimeType,'video/mp4');
assert.equal(JSON.parse(websockets[0].sent[0]).orientation,'landscape');
await stopLive();
""")

    def test_immersive_fallback_preserves_capture_and_exits_on_stop(self):
        self.run_broadcaster(r"""
const behind=new Element();document.querySelectorAll=()=>[behind];
await nodes['preview-toggle'].onclick();
const original=stream;
await nodes['viewfinder-fullscreen'].onclick();
assert.equal(nodes.viewfinder.classList.contains('expanded'),true);
assert.equal(behind.inert,true);
assert.equal(nodes['viewfinder-fullscreen']['aria-pressed'],'true');
assert.equal(nodes['viewfinder-action'].textContent,'Go live');
await nodes['viewfinder-action'].onclick();
assert.equal(stream,original);assert.equal(captures.length,1);
assert.equal(recorders.length,1);assert.equal(nodes['viewfinder-action'].textContent,'Stop broadcast');
await nodes['viewfinder-fullscreen'].onclick();
assert.equal(nodes.viewfinder.classList.contains('expanded'),false);
assert.equal(behind.inert,false);assert.equal(recorders[0].state,'recording');
await nodes['viewfinder-fullscreen'].onclick();await nodes['viewfinder-action'].onclick();
assert.equal(viewfinderOpen(),false);
assert.equal(original.tracks.every(t=>t.stopped),true);
assert.equal(nodes['viewfinder-fullscreen'].disabled,true);
""")

    def test_native_fullscreen_external_exit_and_rejected_request_fallback(self):
        self.run_broadcaster(r"""
document.fullscreenEnabled=true;
document.exitFullscreen=async()=>{document.fullscreenElement=null;listeners.fullscreenchange();};
nodes.viewfinder.requestFullscreen=async()=>{document.fullscreenElement=nodes.viewfinder;listeners.fullscreenchange();};
await nodes['preview-toggle'].onclick();const original=stream;
await nodes['viewfinder-fullscreen'].onclick();
assert.equal(nativeViewfinder(),true);
assert.equal(nodes['viewfinder-fullscreen']['aria-pressed'],'true');
await document.exitFullscreen();
assert.equal(nodes['viewfinder-fullscreen']['aria-pressed'],'false');
nodes.viewfinder.requestFullscreen=async()=>{throw Error('Not supported');};
await nodes['viewfinder-fullscreen'].onclick();
assert.equal(expandedViewfinder,true);
listeners.keydown({key:'Escape',preventDefault(){}});
assert.equal(expandedViewfinder,false);
assert.equal(stream,original);assert.equal(captures.length,1);
""")
