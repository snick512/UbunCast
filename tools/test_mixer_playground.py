"""Local Chromium regression test of the demo, including audio graph."""
from pathlib import Path
import functools
import http.server
import os
import threading

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1] / "docs"
class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args): pass
server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
threading.Thread(target=server.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{server.server_port}/"
with sync_playwright() as pw:
    browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM", "/usr/bin/chromium"),args=["--no-sandbox"])
    page = browser.new_page(viewport={"width":1440,"height":900})
    errors=[]
    requests=[]
    page.on("pageerror",lambda error:errors.append(str(error)))
    page.on("request",lambda req:requests.append(req.url))
    # Observe real Web Audio buffers/sources without changing the production code.
    page.add_init_script("""
    window.__audioCheck={contexts:0,nodes:[],gains:[]};
    const C=window.AudioContext;
    window.AudioContext=class extends C {
      constructor(...args){super(...args);window.__audioCheck.contexts++;window.__audioCheck.ctx=this;}
      createBufferSource(){const src=super.createBufferSource(); const start=src.start.bind(src);src.start=(...args)=>{window.__audioCheck.nodes.push({src,args});return start(...args)};return src;}
      createGain(){const gain=super.createGain();window.__audioCheck.gains.push(gain);return gain;}
    };
    """)
    page.goto(url)
    page.locator("#mixer-unmute").scroll_into_view_if_needed()
    assert page.locator("#mixer-state").inner_text().startswith("Muted")
    assert page.evaluate("window.__audioCheck.contexts") == 0
    assert not [u for u in requests if "/media/mixer/" in u]
    page.locator("#mixer-unmute").click()
    page.wait_for_function("document.querySelector('#mixer-state').textContent.startsWith('Playing')",timeout=20000)
    assert len([u for u in requests if "/media/mixer/" in u])==6
    page.wait_for_function("document.querySelector('#mixer-progress').value>.5")
    nodes=page.evaluate("window.__audioCheck.nodes.map(({src,args})=>({duration:src.buffer.duration,loop:src.loop,start:args[0],offset:args[1],end:src.loopEnd}))")
    assert len(nodes)==6 and len({n['start'] for n in nodes})==1 and all(n['duration']==60 and n['end']==60 and n['loop'] for n in nodes)
    page.wait_for_function("parseFloat(document.querySelector('#mixer-meter-fill').style.transform.match(/[0-9.]+/)[0])>0.1")
    sliders=page.locator(".demo-fader")
    for i in range(6): sliders.nth(i).press("Home")
    page.wait_for_timeout(500)
    assert page.evaluate("window.__audioCheck.gains.slice(1).every(g=>g.gain.value<.001)")
    assert page.locator("#mixer-meter-fill").evaluate("e=>e.style.transform")=="scaleX(0)"
    sliders.nth(0).press("End")
    page.wait_for_function("parseFloat(document.querySelector('#mixer-meter-fill').style.transform.match(/[0-9.]+/)[0])>0.1",timeout=10000)
    page.locator("#reset-faders").click()
    assert sliders.nth(0).input_value()=="66"
    page.locator("#mixer-unmute").click()
    assert page.locator("#mixer-state").inner_text().startswith("Muted")
    assert page.evaluate("window.__audioCheck.ctx.state") in ("suspended","running")
    paused=page.locator("#mixer-progress").evaluate("el=>el.value")
    page.wait_for_timeout(300)
    assert page.locator("#mixer-progress").evaluate("el=>el.value")==paused
    page.locator("#mixer-unmute").click()
    page.wait_for_function("document.querySelector('#mixer-state').textContent.startsWith('Playing')")
    assert page.evaluate("window.__audioCheck.nodes.length")==12
    assert page.evaluate("window.__audioCheck.nodes[6].args[1]")>0
    # A real media play event mutes demo; no overlapping tutorial sound.
    page.locator("video").first.evaluate("v=>v.dispatchEvent(new Event('play'))")
    assert page.locator("#mixer-state").inner_text()=="Muted · video playing"
    page.reload()
    assert page.locator("#mixer-state").inner_text().startswith("Muted")
    assert page.evaluate("window.__audioCheck.contexts")==0
    for w in (1440,1024,880,768,390,320):
        page.set_viewport_size({"width":w,"height":850})
        card=page.locator("#mixer-playground")
        card.scroll_into_view_if_needed()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert card.evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        assert page.locator(".demo-fader").count()==6
        card.screenshot(path=f"/tmp/ubuncast-mixer-{w}.png")
        print(f"Responsive mixer {w}px: passed")
    assert not errors,errors
    print("Playback, default mute, six exact synchronized loops, audio gain/meter, mute, resume, reset and video interaction passed.")
    browser.close()
server.shutdown()
