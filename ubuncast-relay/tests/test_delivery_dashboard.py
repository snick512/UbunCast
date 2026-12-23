"""Exercise the actual dashboard's provider selector and settings submission."""

from html.parser import HTMLParser
import json
import tempfile
import unittest

from relay.config import Config
from relay.http import ROOT
from tests.test_viewer_script import JSC


class Controls(HTMLParser):
    def __init__(self):
        super().__init__()
        self.nodes = {}
        self.fields = []
        self.tabs = []
        self.feed((ROOT / "web" / "index.html").read_text())

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-setting" in attrs:
            identifier = attrs.get("id", "setting-" + attrs["data-setting"])
            self.nodes[identifier] = attrs
            self.fields.append(identifier)
        if "id" in attrs:
            self.nodes[attrs["id"]] = attrs
        if "data-tab" in attrs:
            self.tabs.append(attrs["id"])


FIXTURE = r"""
class Element{constructor(attrs={}){this.value=attrs.value||'';this.type=attrs.type||'';this.hidden=false;this.checked=false;this.textContent='';this.classes=new Set();this.dataset={};for(const [key,value]of Object.entries(attrs)){if(key.startsWith('data-'))this.dataset[key.slice(5)]=value;}this.classList={toggle:(key,on)=>on?this.classes.add(key):this.classes.delete(key),contains:key=>this.classes.has(key)};}setAttribute(key,value){this[key]=value;}focus(){document.activeElement=this;}append(){}replaceChildren(){}reset(){}}
const nodes=Object.fromEntries(Object.entries(controlData.nodes).map(([id,attrs])=>[id,new Element(attrs)]));
const document={body:new Element(),getElementById(id){if(!nodes[id])throw new Error('Unknown control: '+id);return nodes[id];},querySelectorAll(selector){if(selector==='[data-setting]')return controlData.fields.map(id=>nodes[id]);if(selector==='[data-tab]')return controlData.tabs.map(id=>nodes[id]);throw new Error('Unknown selector: '+selector);},createElement:()=>new Element()};
const localStorage={getItem:()=>null,setItem(){}},setInterval=()=>0,setTimeout=()=>0,clearTimeout=()=>{},confirm=()=>true;
const posts=[];
const fetch=async(path,options={})=>{if(options.method==='POST'){posts.push({path,body:JSON.parse(options.body)});return{ok:true,json:async()=>({ok:true})};}if(path==='/api/session')return{ok:true,json:async()=>({authenticated:false})};if(path==='/api/settings')return{ok:true,json:async()=>savedSettings};if(path.startsWith('/api/state'))return{ok:true,json:async()=>({state:'listening',receiver_running:true,delivery:'waiting',delivery_provider:'s3',uptime:0,stats:{usage:[]},events:[],viewer:{source_url:'https://media.example.com/ubuncast-live/live.m3u8'}})};throw new Error('Unknown request: '+path);};
"""


@unittest.skipUnless(JSC, "JavaScriptCore is optional for dashboard behavior tests")
class DeliveryDashboardTests(unittest.TestCase):
    def evaluate(self, context, code):
        value = context.evaluate(code, -1)
        error = context.get_exception()
        self.assertIsNone(error, error.to_string() if error else "")
        return value

    def context(self):
        controls = Controls()
        with tempfile.TemporaryDirectory() as directory:
            config = Config(directory)
            values = config.snapshot()
            values["ingest"]["enabled"] = False
            values["s3"].update(enabled=True, endpoint="https://s3.example.com", bucket="old-bucket",
                                access_key="old-access-key", secret_key="old-secret-key", public_base_url="https://old.example.com")
            config.save(values)
            public = config.public()
        context = JSC.Context.new()
        metadata = {"nodes": controls.nodes, "fields": controls.fields, "tabs": controls.tabs}
        self.evaluate(context, "const controlData=" + json.dumps(metadata) + ";const savedSettings=" + json.dumps(public) + ";" + FIXTURE)
        self.evaluate(context, (ROOT / "web" / "dashboard.js").read_text())
        self.evaluate(context, "loadSettings();")
        return context

    def test_selector_preserves_s3_choice_and_can_switch_to_local_playback(self):
        context = self.context()
        self.assertEqual(self.evaluate(context, "nodes['delivery-provider'].value").to_string(), "s3")
        self.assertTrue(self.evaluate(context, "!nodes['s3-profile'].hidden").to_boolean())
        self.evaluate(context, "nodes['delivery-provider'].value='local';nodes['delivery-provider'].onchange();")
        self.assertTrue(self.evaluate(context, "nodes['s3-profile'].hidden").to_boolean())

    def test_s3_settings_save_and_local_playback_preserves_saved_credentials(self):
        context = self.context()
        self.evaluate(context, "nodes['delivery-provider'].value='s3';nodes['access-key'].value='new-s3-id';nodes['secret-key'].value='new-s3-secret';nodes['settings-form'].onsubmit({preventDefault(){}});")
        payload = json.loads(self.evaluate(context, "JSON.stringify(posts[0])").to_string())
        self.assertEqual(payload["path"], "/api/settings")
        settings = payload["body"]["settings"]
        self.assertTrue(settings["s3"]["enabled"])
        self.assertEqual(settings["s3"]["access_key"], "new-s3-id")
        self.assertEqual(settings["s3"]["secret_key"], "new-s3-secret")
        self.assertEqual(set(settings), {"server", "ingest", "transcode", "audience_captions", "whisper", "recording", "mobile", "s3", "viewer", "database"})
        self.evaluate(context, "nodes['delivery-provider'].value='local';globalThis.localChanges=collectSettings();")
        self.assertEqual(json.loads(self.evaluate(context, "JSON.stringify(localChanges.s3)").to_string()), {"enabled": False})

    def test_whisper_backend_model_and_key_removal_controls(self):
        context = self.context()
        self.assertTrue(self.evaluate(context, "nodes['whisper-model'].disabled").to_boolean())
        self.evaluate(context, "nodes['whisper-backend'].value='server';nodes['whisper-backend'].onchange();nodes['whisper-model'].value='custom/server-model';nodes['whisper-clear-key'].checked=true;")
        self.assertFalse(self.evaluate(context, "nodes['whisper-model'].disabled").to_boolean())
        self.assertTrue(self.evaluate(context, "nodes['caption-model'].disabled").to_boolean())
        result = json.loads(self.evaluate(context, "JSON.stringify(collectSettings().whisper)").to_string())
        self.assertEqual(result["api_model"], "custom/server-model")
        self.assertEqual(result["backend"], "server")
        self.assertIsNone(result["api_key"])
