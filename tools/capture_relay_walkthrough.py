#!/usr/bin/env python3
"""Capture real Relay dashboard and exported viewer using loopback only.

Requires Python Playwright, Chromium, Pillow and ffmpeg, plus the vendored Video.js
distribution (run the Relay vendor-player command). A disposable demo profile and
a synthetic RTMP feed are used. No S3 credentials are entered or cloud services contacted.
"""
from pathlib import Path
import argparse, http.client, io, json, os, secrets, shutil, subprocess, sys, tempfile, time, urllib.parse, zipfile
from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
RELAY=ROOT/"ubuncast-relay"
sys.path.insert(0,str(RELAY))
from relay.config import Config
from relay.security import hash_password
FPS=12; W,H=1280,720
def font(n,bold=False):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans"+("-Bold" if bold else "")+".ttf",n)
class Recorder:
    def __init__(self,output):
        self.output=output;self.frames=0;self.cues=[]
        self.proc=subprocess.Popen(["ffmpeg","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24","-s","1280x720","-r",str(FPS),"-i","-","-c:v","libx264","-threads","2","-preset","fast","-crf","27","-pix_fmt","yuv420p","-movflags","+faststart",str(output)],stdin=subprocess.PIPE)
    def frame(self, page, caption, pointer=None):
        raw=Image.open(io.BytesIO(page.screenshot(animations="disabled"))).convert("RGB")
        ow,oh=raw.size;raw.thumbnail((1250,590),Image.Resampling.LANCZOS)
        canvas=Image.new("RGB",(W,H),"#090910");d=ImageDraw.Draw(canvas)
        d.text((22,13),"UBUNCAST   /   REAL RELAY WALKTHROUGH",fill="#ff4da6",font=font(16,True))
        d.text((1258,14),"03 / SELF-HOST YOUR WEB PLAYER",fill="#aca8c1",font=font(15),anchor="ra")
        x,y=(W-raw.width)//2,42+(590-raw.height)//2;canvas.paste(raw,(x,y))
        if pointer:
            try:
                b=page.locator(pointer).first.bounding_box()
                if b:
                    px=x+int((b["x"]+b["width"]/2)*raw.width/ow);py=y+int((b["y"]+b["height"]/2)*raw.height/oh)
                    d.ellipse((px-15,py-15,px+15,py+15),outline="#ff4da6",width=3)
                    d.polygon([(px,py),(px+5,py+23),(px+10,py+16),(px+17,py+16)],fill="white",outline="#0a0a10")
            except Exception:pass
        d.rectangle((0,642,W,H),fill="#14141d");d.rectangle((0,642,W,645),fill="#ff4da6")
        # Wrap long instructions into two lines at a comfortable readable size.
        words=caption.split();lines=[""]
        for word in words:
            trial=(lines[-1]+" "+word).strip()
            if d.textlength(trial,font=font(23,True))>1230 and lines[-1]:lines.append(word)
            else:lines[-1]=trial
        for i,line in enumerate(lines):d.text((23,654+i*27),line,fill="#f1eff8",font=font(23,True))
        return canvas
    def shot(self,page,caption,seconds=4,pointer=None,live=False):
        start=self.frames;n=round(seconds*FPS)
        if live:
            for _ in range(n):
                t=time.monotonic();self.proc.stdin.write(self.frame(page,caption,pointer).tobytes());self.frames+=1;time.sleep(max(0,1/FPS-(time.monotonic()-t)))
        else:
            im=self.frame(page,caption,pointer);self.proc.stdin.write(im.tobytes()*n);self.frames+=n
        self.cues.append((start/FPS,self.frames/FPS,caption))
    def close(self):
        self.proc.stdin.close()
        if self.proc.wait():raise RuntimeError("ffmpeg encode failed")
        def stamp(t):
            ms=round(t*1000);return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}"
        self.output.with_suffix(".vtt").write_text("WEBVTT\n\n"+"\n\n".join(f"{stamp(a)} --> {stamp(b)}\n{c}" for a,b,c in self.cues)+"\n")
def wait_http(url):
    target=urllib.parse.urlsplit(url)
    if target.scheme!='http' or target.hostname!='127.0.0.1' or target.username or target.password:
        raise ValueError('Demo probes must use direct loopback HTTP.')
    for _ in range(60):
        connection=http.client.HTTPConnection('127.0.0.1',target.port,timeout=.5)
        try:
            connection.request('GET',target.path or '/')
            if connection.getresponse().status==200:return
        except Exception:time.sleep(.1)
        finally:connection.close()
    raise RuntimeError("Local server did not answer")
def wait_until(check,timeout=20):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        try:
            if check(): return
        except Exception: pass
        time.sleep(.2)
    raise RuntimeError("Timed out waiting for expected local state")
def main():
    p=argparse.ArgumentParser();p.add_argument("--output",default=str(ROOT/"docs/media"));p.add_argument("--chromium",default=shutil.which("chromium"));args=p.parse_args()
    out=Path(args.output).resolve();out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="relay-walkthrough-") as tmp:
        tmp=Path(tmp);config=Config(tmp/"data");v=config.snapshot()
        password=secrets.token_urlsafe(24);key=secrets.token_urlsafe(32)
        v["security"]["password_hash"]=hash_password(password)
        v["server"].update(host="127.0.0.1",port=18788,public_url="http://127.0.0.1:18788",viewer_origin="http://127.0.0.1:18789")
        v["ingest"].update(host="127.0.0.1",advertised_host="127.0.0.1",port=19355,stream_key=key)
        v["transcode"].update(height=480,fps=15,segment_seconds=1,window_segments=4,video_kbps=800)
        config.save(v)
        server=subprocess.Popen([sys.executable,"-m","relay","serve","--data-dir",str(tmp/"data"),"--host","127.0.0.1","--port","18788","--public-url","http://127.0.0.1:18788"],cwd=RELAY,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        web=stream=None
        try:
            wait_http("http://127.0.0.1:18788/")
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=args.chromium,args=["--no-sandbox"],headless=True)
                page=browser.new_page(viewport={"width":1360,"height":750},accept_downloads=True,device_scale_factor=1)
                page.goto("http://127.0.0.1:18788/");page.locator("#admin-password").wait_for()
                r=Recorder(out/"relay-setup.mp4")
                r.shot(page,"On Linux, run ./install.sh and ./run.sh serve in ubuncast-relay/.",5,"#admin-password")
                page.fill("#admin-password",password);page.click("#login-form button");page.locator("#app").wait_for(state="visible")
                page.click("#tab-input");page.click("#reveal-key");wait_until(lambda:len(page.locator("#publish-key").input_value())>0);page.click("#reveal-key")
                r.shot(page,"RTMP input: copy the server URL and private key into Studio’s RTMP destination.",5,"#publish-server")
                page.click("#tab-transcode");r.shot(page,"Select Video & audio. Set HLS bitrate, frame rate and segment size.",5,"#output-mode")
                page.click("#tab-s3");page.select_option("#delivery-provider","s3");page.fill("#endpoint","https://s3.example.com");page.fill("#bucket","my-broadcasts");page.fill("#bucket-url","https://media.example.com")
                r.shot(page,"Optional S3: enter your real provider, bucket and credentials. Example values only.",5,"#endpoint")
                page.locator("#bucket-url").scroll_into_view_if_needed();r.shot(page,"Set the public HTTPS bucket/CDN URL; configure public reads and viewer-origin CORS.",5,"#bucket-url")
                # Revert to local without saving cloud configuration or contacting any provider.
                page.select_option("#delivery-provider","local")
                page.click("#tab-viewer");page.fill("#viewer-title","The Night Shift · Local Demo");page.fill("#description","Original demo broadcast — loopback testing only.");page.fill("#viewer-origin","http://127.0.0.1:18789")
                r.shot(page,"Public viewer: set title, welcome text, public relay URL and viewer origin.",5,"#viewer-title")
                page.click("#save");page.locator("#notice").wait_for(state="visible");page.locator("#playback-url").scroll_into_view_if_needed()
                r.shot(page,"Save, then download the viewer ZIP. Extract all files on your static web host.",5,'a[href="/api/viewer/export"]')
                with page.expect_download() as d:page.click('a[href="/api/viewer/export"]')
                downloaded=d.value;archive=tmp/"viewer.zip";downloaded.save_as(archive)
                viewer_dir=tmp/"viewer";viewer_dir.mkdir()
                with zipfile.ZipFile(archive) as z:z.extractall(viewer_dir)
                web=subprocess.Popen([sys.executable,"-m","http.server","18789","--bind","127.0.0.1","--directory",str(viewer_dir)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                wait_http("http://127.0.0.1:18789/")
                view=browser.new_page(viewport={"width":1360,"height":750},device_scale_factor=1)
                view.goto("http://127.0.0.1:18789/");view.wait_for_timeout(700)
                r.shot(view,"The exported viewer is now hosted separately. It waits while the source is offline.",4)
                # Actual localhost RTMP publisher; never contacts a real external destination.
                stream=subprocess.Popen(["ffmpeg","-v","error","-re","-f","lavfi","-i","testsrc2=size=854x480:rate=15","-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","40","-c:v","libx264","-threads","2","-preset","ultrafast","-g","15","-pix_fmt","yuv420p","-c:a","aac","-b:a","80k","-f","flv",f"rtmp://127.0.0.1:19355/live/{key}"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                page.click("#tab-overview");wait_until(lambda:"live" in page.locator("#live-state").inner_text().lower(),timeout=25)
                r.shot(page,"The relay is live from a real local RTMP test publisher; HLS is being generated.",4)
                # Video.js click-to-play after a live status update.
                view.reload();view.wait_for_timeout(1100)
                play=view.locator(".vjs-big-play-button")
                play.wait_for(state="visible",timeout=20000);play.click()
                wait_until(lambda:view.locator("video").evaluate("v => v.currentTime")>0.2,timeout=20)
                r.shot(view,"The exported web player is playing real HLS. For production, use HTTPS and your domain.",4,live=True)
                r.close();subprocess.run(["ffmpeg","-v","error","-y","-ss","31","-i",str(out/"relay-setup.mp4"),"-frames:v","1","-q:v","4",str(out/"relay-setup.jpg")],check=True)
                browser.close();print("Verified real local RTMP → HLS → exported viewer playback.",flush=True)
        finally:
            for process in (stream,web,server):
                if process and process.poll() is None:
                    process.terminate()
                    try:process.wait(timeout=5)
                    except subprocess.TimeoutExpired:process.kill()
if __name__=="__main__":main()
