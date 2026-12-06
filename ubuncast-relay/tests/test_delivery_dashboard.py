"""Exercise the actual dashboard's provider selector and settings submission."""

from html.parser import HTMLParser
import json
import tempfile
import unittest

from relay.config import Config
from relay.http import ROOT
from tests.test_r2 import R2_PROFILE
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
const fetch=async(path,options={})=>{if(options.method==='POST'){posts.push({path,body:JSON.parse(options.body)});return{ok:true,json:async()=>({ok:true})};}if(path==='/api/session')return{ok:true,json:async()=>({authenticated:false})};if(path==='/api/settings')return{ok:true,json:async()=>savedSettings};if(path.startsWith('/api/state'))return{ok:true,json:async()=>({state:'listening',receiver_running:true,delivery:'waiting',delivery_provider:'r2',uptime:0,stats:{usage:[]},events:[],viewer:{source_url:'https://media.example.com/ubuncast-live/live.m3u8'}})};throw new Error('Unknown request: '+path);};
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
            values["r2"].update(R2_PROFILE, enabled=False)
            config.save(values)
            public = config.public()
        context = JSC.Context.new()
        metadata = {"nodes": controls.nodes, "fields": controls.fields, "tabs": controls.tabs}
        self.evaluate(context, "const controlData=" + json.dumps(metadata) + ";const savedSettings=" + json.dumps(public) + ";" + FIXTURE)
        self.evaluate(context, (ROOT / "web" / "dashboard.js").read_text())
        self.evaluate(context, "loadSettings();")
        return context

    def test_selector_keeps_old_s3_choice_and_shows_the_r2_form_on_change(self):
        context = self.context()
        self.assertEqual(self.evaluate(context, "nodes['delivery-provider'].value").to_string(), "s3")
        self.assertTrue(self.evaluate(context, "!nodes['s3-profile'].hidden&&nodes['r2-profile'].hidden").to_boolean())
        self.evaluate(context, "nodes['delivery-provider'].value='r2';nodes['delivery-provider'].onchange();")
        self.assertTrue(self.evaluate(context, "nodes['s3-profile'].hidden&&!nodes['r2-profile'].hidden").to_boolean())
        self.evaluate(context, "nodes['r2-account-id'].value='ABCDEF0123456789ABCDEF0123456789';nodes['r2-jurisdiction'].value='eu';nodes['r2-jurisdiction'].onchange();")
        self.assertEqual(self.evaluate(context, "nodes['r2-endpoint'].value").to_string(), "https://abcdef0123456789abcdef0123456789.eu.r2.cloudflarestorage.com")

    def test_save_sends_only_selected_credentials_and_switches_both_flags(self):
        context = self.context()
        self.evaluate(context, "nodes['delivery-provider'].value='r2';nodes['r2-access-key-id'].value='new-r2-id';nodes['r2-secret-access-key'].value='new-r2-secret';nodes['secret-key'].value='unfinished-other-profile';nodes['settings-form'].onsubmit({preventDefault(){}});")
        payload = json.loads(self.evaluate(context, "JSON.stringify(posts[0])").to_string())
        self.assertEqual(payload["path"], "/api/settings")
        settings = payload["body"]["settings"]
        self.assertTrue(settings["r2"]["enabled"])
        self.assertEqual(settings["r2"]["secret_access_key"], "new-r2-secret")
        self.assertEqual(settings["s3"], {"enabled": False})
        self.evaluate(context, "nodes['delivery-provider'].value='local';globalThis.localChanges=collectSettings();")
        self.assertEqual(json.loads(self.evaluate(context, "JSON.stringify(localChanges.s3)").to_string()), {"enabled": False})
        self.assertEqual(json.loads(self.evaluate(context, "JSON.stringify(localChanges.r2)").to_string()), {"enabled": False})
