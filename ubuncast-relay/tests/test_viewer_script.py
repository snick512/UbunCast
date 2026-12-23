"""Run the actual viewer script through live/offline/reconnect transitions."""

import json
import unittest

from relay.http import ROOT

try:
    import gi
    gi.require_version("JavaScriptCore", "4.1")
    from gi.repository import JavaScriptCore as JSC
except (ImportError, ValueError):
    JSC = None


FIXTURE = r"""
const window=globalThis;
class Element{constructor(){this.hidden=false;this.textContent='';this.classes=new Set();this.classList={toggle:(key,on)=>on?this.classes.add(key):this.classes.delete(key),contains:key=>this.classes.has(key)};this.style={setProperty(){}};}setAttribute(key,value){this[key]=value;}}
const nodes=Object.fromEntries(['title','description','state','standby','standby-title','standby-detail','error','theme'].map(key=>[key,new Element()]));
const document={baseURI:'https://watch.example.com/',body:new Element(),documentElement:new Element(),getElementById:id=>nodes[id],title:''};
const location={protocol:'https:'},localStorage={getItem:()=>null,setItem(){}};
class URL{constructor(value,base){if(!/^https?:/.test(value)&&base)value=base.slice(0,base.lastIndexOf('/')+1)+value;const match=/^(https?):\/\/([^/?#]+)([^?#]*)/.exec(value);if(!match)throw new Error('Invalid URL');this.protocol=match[1]+':';this.username=match[2].includes('@')?'bad':'';this.password='';this.href=value;this.searchParams={set:(key,value)=>{this.href=this.href.split('?')[0]+'?'+key+'='+encodeURIComponent(value);}};}}
let now=1000000;Date.now=()=>now;
const config={title:'My live show',description:'Welcome.',source_url:'https://media.example.com/live/live.m3u8',status_url:'https://media.example.com/live/live.json',theme:'dark',accent:'pink',analytics_url:''};
let broadcast={live:true,updated_at:now/1000,session:'first'};
const requests=[],timers=[],player={sources:[],listeners:{},errorValue:null,on(event,callback){this.listeners[event]=callback;},error(value){if(arguments.length)this.errorValue=value;return this.errorValue;},src(value){this.sources.push(value.src);},paused(){return true;},pause(){this.didPause=true;},play(){this.didPlay=true;return Promise.resolve();}};
const fetch=async(url,options)=>{requests.push({url,options});return {ok:true,json:async()=>url==='viewer-config.json'?config:JSON.parse(JSON.stringify(broadcast))};};
const setInterval=callback=>{timers.push(callback);return 1;};
window.videojsReady=Promise.resolve(()=>player);
"""


@unittest.skipUnless(JSC, "JavaScriptCore is optional for JavaScript behavior tests")
class ViewerScriptTests(unittest.TestCase):
    def evaluate(self, context, code):
        value = context.evaluate(code, -1)
        error = context.get_exception()
        self.assertIsNone(error, error.to_string() if error else "")
        return value

    def context(self, before=""):
        context = JSC.Context.new()
        self.evaluate(context, FIXTURE + before + (ROOT / "viewer" / "viewer.js").read_text())
        return context

    def test_all_shipped_javascript_parses(self):
        context = JSC.Context.new()
        for path in (ROOT / "viewer").glob("*.js"):
            self.evaluate(context, "new Function(" + json.dumps(path.read_text()) + ");")
        self.evaluate(context, "new Function(" + json.dumps((ROOT / "web" / "dashboard.js").read_text()) + ");")

    def test_bucket_only_playback_reconnects_without_any_relay_requests(self):
        context = self.context()
        self.assertEqual(self.evaluate(context, "nodes.state.textContent").to_string(), "Live")
        self.assertEqual(self.evaluate(context, "player.sources.length").to_int32(), 1)
        self.assertTrue(self.evaluate(context, "player.sources[0].includes('broadcast=first')").to_boolean())
        self.evaluate(context, "broadcast.session='second';timers[0]();")
        self.assertTrue(self.evaluate(context, "player.sources[1].includes('broadcast=second')").to_boolean())
        self.assertTrue(self.evaluate(context, "requests.every(item=>item.url==='viewer-config.json'||item.url.startsWith('https://media.example.com/'))").to_boolean())
        self.evaluate(context, "broadcast.live=false;timers[0]();")
        self.assertTrue(self.evaluate(context, "!nodes.standby.hidden").to_boolean())
        self.assertEqual(self.evaluate(context, "nodes.state.textContent").to_string(), "Offline")
        self.evaluate(context, "broadcast.live=true;broadcast.session='third';timers[0]();")
        self.assertTrue(self.evaluate(context, "player.sources[2].includes('broadcast=third')").to_boolean())

    def test_stale_cached_online_status_does_not_claim_a_live_broadcast(self):
        context = self.context("broadcast.updated_at=900;")
        self.assertEqual(self.evaluate(context, "nodes.state.textContent").to_string(), "Offline")
        self.assertEqual(self.evaluate(context, "player.sources.length").to_int32(), 0)

    def test_https_viewer_explains_mixed_content_configuration(self):
        context = self.context("config.source_url='http://media.example.com/live.m3u8';")
        self.assertIn("HTTPS playback URL", self.evaluate(context, "nodes.error.textContent").to_string())
        self.assertEqual(self.evaluate(context, "player.sources.length").to_int32(), 0)


# Node also exercises the toolbar in environments without GTK/JavaScriptCore.
import shutil
import subprocess


CONTROL_FIXTURE = r"""
class Events {
  constructor(){this.events=new Map();}
  addEventListener(name,fn){if(!this.events.has(name))this.events.set(name,new Set());this.events.get(name).add(fn);}
  removeEventListener(name,fn){this.events.get(name)?.delete(fn);}
  emit(name){for(const fn of this.events.get(name)||[])fn({type:name});}
}
for(const id of ['cc-toggle','cc-status','pip-toggle','pip-status','viewer-control-message','caption-note'])nodes[id]=new Element();
const media=Object.assign(new Events(),{readyState:0,videoWidth:0,videoHeight:0});
const stage={values:{},style:{setProperty(name,value){stage.values[name]=value;}}};
document.querySelector=selector=>selector==='.stage'?stage:null;
const tracks=Object.assign(new Events(),{length:0});
const track=(kind,mode='disabled')=>({kind,mode});
const cc=track('captions'),sub=track('subtitles'),metadata=track('metadata','hidden');
player.textTracks=()=>tracks;
player.el=()=>({querySelector:()=>media});
const events=new Events();
player.on=(event,fn)=>events.addEventListener(event,fn);
document.pictureInPictureEnabled=true;
media.requestPictureInPicture=async()=>{document.pictureInPictureElement=media;media.emit('enterpictureinpicture');};
document.exitPictureInPicture=async()=>{document.pictureInPictureElement=null;media.emit('leavepictureinpicture');};
const tick=()=>new Promise(resolve=>setImmediate(resolve));
const assert=require('node:assert/strict');
"""


@unittest.skipUnless(shutil.which("node"), "Node is optional for JavaScript behavior tests")
class ViewerControlTests(unittest.TestCase):
    def run_viewer(self, checks):
        script = (
            FIXTURE + CONTROL_FIXTURE +
            (ROOT / "viewer" / "viewer.js").read_text() +
            "\n(async()=>{await tick();" + checks +
            "})().catch(error=>{console.error(error);process.exitCode=1;});"
        )
        result = subprocess.run(
            ["node"], input=script, text=True, capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_caption_toggle_syncs_with_track_list_and_native_menu(self):
        self.run_viewer(r"""
assert.equal(nodes.state.textContent,'Live');
assert.equal(nodes['cc-toggle'].disabled,true);
Object.assign(tracks,{0:cc,1:sub,2:metadata,length:3});
tracks.emit('addtrack');
assert.equal(nodes['cc-toggle'].disabled,false);
nodes['cc-toggle'].onclick();
assert.equal(cc.mode,'showing');
assert.equal(nodes['cc-toggle']['aria-pressed'],'true');
assert.equal(metadata.mode,'hidden');
nodes['cc-toggle'].onclick();
assert.equal(cc.mode,'disabled');
assert.equal(nodes['cc-status'].textContent,'Off');
// Change language using Video.js, then toggle off/on through our button.
sub.mode='showing';tracks.emit('change');
assert.equal(nodes['cc-toggle']['aria-pressed'],'true');
nodes['cc-toggle'].onclick();
nodes['cc-toggle'].onclick();
assert.equal(sub.mode,'showing');assert.equal(cc.mode,'disabled');
tracks.length=0;tracks.emit('removetrack');
assert.equal(nodes['cc-toggle'].disabled,true);
broadcast.live=false;await timers[0]();
assert.equal(nodes['cc-toggle']['aria-pressed'],'false');
broadcast.live=true;broadcast.session='next';await timers[0]();
assert.equal(nodes['cc-toggle'].disabled,true);
Object.assign(tracks,{0:cc,length:1});tracks.emit('addtrack');
assert.equal(nodes['cc-toggle'].disabled,false);
""")

    def test_session_master_switches_aspect_and_retains_caption_choice(self):
        self.run_viewer(r"""
const portrait='a'.repeat(32),landscape='b'.repeat(32);
Object.assign(broadcast,{session:portrait,manifest:portrait+'/master.m3u8',captions:true,video_orientation:'portrait'});
await timers[0]();
assert.equal(player.sources.at(-1),'https://media.example.com/live/'+portrait+'/master.m3u8');
assert.equal(stage.values['--media-aspect'],String(9/16));
media.videoWidth=720;media.videoHeight=1280;media.emit('loadedmetadata');
Object.assign(tracks,{0:cc,length:1});tracks.emit('addtrack');
nodes['cc-toggle'].onclick();
assert.equal(cc.mode,'showing');
tracks.length=0;tracks.emit('removetrack');
Object.assign(broadcast,{session:landscape,manifest:landscape+'/master.m3u8',video_orientation:'landscape'});
await timers[0]();
assert.equal(player.sources.at(-1),'https://media.example.com/live/'+landscape+'/master.m3u8');
assert.equal(stage.values['--media-aspect'],String(16/9));
media.videoWidth=1280;media.videoHeight=720;media.emit('loadedmetadata');
const next=track('subtitles');Object.assign(tracks,{0:next,length:1});tracks.emit('addtrack');
assert.equal(next.mode,'showing');assert.equal(nodes['cc-toggle']['aria-pressed'],'true');
nodes['cc-toggle'].onclick();assert.equal(next.mode,'disabled');
Object.assign(broadcast,{captions:false,manifest:'https://evil.example/fake.m3u8'});
await timers[0]();
assert.equal(player.sources.at(-1),'https://media.example.com/live/live.m3u8?broadcast='+landscape);
assert.match(nodes['caption-note'].textContent,/not available/);
""")

    def test_picture_in_picture_native_events_error_and_offline(self):
        self.run_viewer(r"""
assert.equal(nodes['pip-toggle'].disabled,true);
media.readyState=2;media.videoWidth=1920;media.emit('loadeddata');
assert.equal(nodes['pip-toggle'].disabled,false);
await nodes['pip-toggle'].onclick();
assert.equal(document.pictureInPictureElement,media);
assert.equal(nodes['pip-toggle']['aria-pressed'],'true');
await document.exitPictureInPicture();
assert.equal(nodes['pip-toggle']['aria-pressed'],'false');
media.requestPictureInPicture=async()=>{throw Error('Denied');};
await nodes['pip-toggle'].onclick();
assert.equal(nodes['viewer-control-message'].hidden,false);
assert.equal(nodes['pip-toggle']['aria-pressed'],'false');
document.pictureInPictureElement=media;media.emit('enterpictureinpicture');
broadcast.live=false;await timers[0]();
assert.equal(nodes['pip-toggle'].disabled,false);
await nodes['pip-toggle'].onclick();
assert.equal(nodes['pip-toggle'].disabled,true);
""")

    def test_webkit_fallback_unsupported_and_audio_only(self):
        self.run_viewer(r"""
document.pictureInPictureEnabled=false;
media.readyState=2;media.videoWidth=1920;media.emit('resize');
assert.equal(nodes['pip-toggle'].disabled,true);
media.webkitSupportsPresentationMode=mode=>mode==='picture-in-picture';
media.webkitPresentationMode='inline';
media.webkitSetPresentationMode=mode=>{media.webkitPresentationMode=mode;media.emit('webkitpresentationmodechanged');};
media.emit('resize');
assert.equal(nodes['pip-toggle'].disabled,false);
await nodes['pip-toggle'].onclick();
assert.equal(media.webkitPresentationMode,'picture-in-picture');
assert.equal(nodes['pip-toggle']['aria-pressed'],'true');
await nodes['pip-toggle'].onclick();
assert.equal(media.webkitPresentationMode,'inline');
config.audio_only=true;media.emit('resize');
assert.equal(nodes['pip-toggle'].disabled,true);
""")
