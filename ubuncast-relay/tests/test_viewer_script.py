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
class URL{constructor(value,base){const match=/^(https?):\/\/([^/?#]+)([^?#]*)/.exec(value);if(!match)throw new Error('Invalid URL');this.protocol=match[1]+':';this.username=match[2].includes('@')?'bad':'';this.password='';this.href=value;this.searchParams={set:(key,value)=>{this.href=this.href.split('?')[0]+'?'+key+'='+encodeURIComponent(value);}};}}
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
