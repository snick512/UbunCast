"""Console semantics and live rendering, without opening a network listener."""

from html.parser import HTMLParser
import json
from pathlib import Path
import unittest

try:
    import gi
    gi.require_version("JavaScriptCore", "4.1")
    from gi.repository import JavaScriptCore as JSC
except (ImportError, ValueError):
    JSC = None

WEB = Path(__file__).parents[1] / "ubuncast" / "web"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.root = {"tag": "document", "attributes": {}, "children": [], "text": ""}
        self.stack, self.ids = [self.root], {}
        self.feed((WEB / "index.html").read_text())

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attributes": dict(attrs), "children": [], "text": ""}
        self.stack[-1]["children"].append(node)
        identifier = node["attributes"].get("id")
        if identifier:
            if identifier in self.ids:
                raise AssertionError("Duplicate HTML id: " + identifier)
            self.ids[identifier] = node
        if tag not in {"meta", "link", "input", "br", "img", "hr"}:
            self.stack.append(node)

    def handle_endtag(self, tag):
        if self.stack[-1]["tag"] == tag:
            self.stack.pop()

    def handle_data(self, data):
        self.stack[-1]["text"] += data


DOM_FIXTURE = r"""
class Element {
  constructor(tag,attributes={}){this.tagName=tag;this.attributes={};this.children=[];this.parentNode=null;this._text='';this.style={setProperty(key,value){this[key]=value;}};this.dataset={};this.hidden=false;this.disabled=false;this.checked=false;this.value='';this.classes=new Set();this.classList={add:name=>this.classes.add(name),remove:name=>this.classes.delete(name),toggle:(name,on)=>on?this.classes.add(name):this.classes.delete(name)};for(const [key,value] of Object.entries(attributes))this.setAttribute(key,value??'');}
  setAttribute(key,value){this.attributes[key]=String(value);if(key==='id')this.id=String(value);if(key==='hidden')this.hidden=true;if(key==='tabindex')this.tabIndex=Number(value);}
  getAttribute(key){return this.attributes[key]??null;}
  removeAttribute(key){delete this.attributes[key];}
  get textContent(){return this._text+this.children.map(child=>child.textContent).join('');}
  set textContent(value){for(const child of this.children)child.parentNode=null;this.children=[];this._text=String(value);}
  get isConnected(){return this===document.documentElement || Boolean(this.parentNode?.isConnected);}
  contains(node){return this===node || this.children.some(child=>child.contains(node));}
  remove(){if(this.contains(document.activeElement))document.activeElement=document.body;if(this.parentNode){const siblings=this.parentNode.children;siblings.splice(siblings.indexOf(this),1);this.parentNode=null;}}
  append(...children){for(const child of children){child.remove();this.children.push(child);child.parentNode=this;}}
  insertBefore(child,reference){child.remove();const index=this.children.indexOf(reference);this.children.splice(index<0?this.children.length:index,0,child);child.parentNode=this;}
  replaceChildren(...children){for(const child of [...this.children])child.remove();this.append(...children);}
  focus(){document.activeElement=this;}
}
const document={documentElement:null,body:null,activeElement:null,createElement:tag=>new Element(tag),getElementById(id){function find(node){if(node.id===id)return node;for(const child of node.children){const match=find(child);if(match)return match;}return null;}return find(this.documentElement);}};
function materialize(node){const element=new Element(node.tag,node.attributes);element._text=node.text;for(const child of node.children){const item=materialize(child);element.children.push(item);item.parentNode=element;}return element;}
const localStorage={getItem:()=>null,setItem(){}};
const setInterval=()=>0,setTimeout=()=>0,clearTimeout=()=>{};
const fetch=async()=>({ok:true,status:200,json:async()=>({csrf:null,requires_password:true})});
function Option(text,value){const option=new Element('option');option.textContent=text;option.value=value;return option;}
"""


class ConsoleAccessibilityTests(unittest.TestCase):
    def test_live_regions_and_tab_relations_exist_before_updates(self):
        page = Page()
        self.assertEqual(page.ids["announcements"]["attributes"]["aria-live"], "polite")
        self.assertEqual(page.ids["errors"]["attributes"]["role"], "alert")
        for identifier, node in page.ids.items():
            for attribute in ("for", "aria-controls", "aria-labelledby"):
                for target in node["attributes"].get(attribute, "").split():
                    self.assertIn(target, page.ids, (identifier, attribute))
        self.assertEqual(page.ids["program-meter"]["attributes"]["role"], "meter")

    @unittest.skipUnless(JSC, "JavaScriptCore test runtime is not installed")
    def test_actual_console_script_preserves_focus_and_exposes_actions_and_meter_values(self):
        page = Page()
        context = JSC.Context.new()
        code = DOM_FIXTURE + "\ndocument.documentElement=materialize(" + json.dumps(page.root["children"][0]) + ");document.body=document.documentElement.children.find(node=>node.tagName==='body');document.activeElement=document.body;\n"
        code += (WEB / "console.js").read_text()
        state = {"appearance": {"mode": "dark"}, "scene_id": "main", "scenes": [{"id": "main", "name": "Main"}],
                 "master": {"peak": -18.2}, "modules": {key: True for key in ("rtmp", "icecast", "record", "replay")},
                 "outputs": {key: {"state": "stopped", "elapsed": 0, "error": ""} for key in ("rtmp", "icecast", "record", "replay")},
                 "replay": {"seconds": 0, "megabytes": 0, "segments": 0}, "exporting": False,
                 "sources": [{"id": "microphone", "name": "Desk microphone", "kind": "microphone", "has_audio": True, "muted": False, "visible": True, "levels": {"peak": -18}}],
                 "destinations": [{"id": key, "name": key, "kind": kind, "selected": True, "configured": True, "state": "stopped", "elapsed": 0, "error": ""} for key, kind in (("rtmp", "rtmp"), ("rtmp_2", "rtmp"), ("icecast", "icecast"), ("icecast_2", "icecast"))]}
        code += "\nconst state=" + json.dumps(state) + ";\n" + r"""
function check(value,message){if(!value)throw new Error(message);}
render(state);
const sourceButton=$('source-microphone').children[1];sourceButton.focus();render(JSON.parse(JSON.stringify(state)));
check(document.activeElement===sourceButton,'Polling lost source button focus');
check(sourceButton.getAttribute('aria-label')==='Mute Desk microphone','Source action is not labelled');
check(sourceButton.getAttribute('aria-pressed')===null,'Action labels must not conflict with a toggle state');
check($('program-meter').getAttribute('aria-valuetext').includes('18.2'),'Meter is missing its readable value');
check($('destination-rtmp_2').children[3].getAttribute('aria-label').includes('RTMP 2'),'Second server action lacks its context');
$('tab-studio').onkeydown({key:'ArrowRight',preventDefault(){}});
check($('tab-destinations').getAttribute('aria-selected')==='true','Keyboard did not switch destination tab');
check($('studio-panel').hidden && !$('destinations-panel').hidden,'Tab panels are not synchronized');
check(document.activeElement===$('tab-destinations'),'Keyboard tab focus was lost');
state.destinations[1].state='active';state.outputs.rtmp.state='active';render(JSON.parse(JSON.stringify(state)));
check($('destination-rtmp_2').children[3].getAttribute('aria-label').startsWith('Stop '),'Running server does not expose a stop action');
state.sources.push({id:'captions',name:'Caption overlay',kind:'captions',has_audio:false,muted:false,visible:true,levels:{peak:-90}});
state.captions={captions:{state:'active',text:'<b>Caption text stays plain</b>',error:'',dropped_seconds:1.5}};
render(JSON.parse(JSON.stringify(state)));
check(!$('captions-card').hidden,'Live caption panel was hidden');
check($('captions-text').textContent==='<b>Caption text stays plain</b>','Caption text was altered');
check($('captions-text').children.length===0,'Caption text became markup');
check($('captions-status').textContent.includes('Dropped 1.5 s'),'Caption overload was not shown');
check($('source-captions').children[1].getAttribute('aria-label')==='Hide Caption overlay','Caption source hide action is not labelled');
let captionAction=null;command=(action,args)=>{captionAction={action,args};};
$('source-captions').children[1].onclick();
check(captionAction.action==='source.visible' && captionAction.args.value===false,'Caption source did not use the shared visibility command');
state.captions={};render(JSON.parse(JSON.stringify(state)));
check($('captions-card').hidden,'Caption panel did not clear when its worker was removed');
true;
"""
        value = context.evaluate(code, -1)
        error = context.get_exception()
        self.assertIsNone(error, error.to_string() if error else "")
        self.assertTrue(value.to_boolean())


if __name__ == "__main__":
    unittest.main()
