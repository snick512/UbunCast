#!/usr/bin/env python3
"""Record real UbunCast Qt widgets in a disposable profile, with scripted Qt clicks.

No existing profile, microphone, camera, speakers, network output, or cloud service is used.
pip install Pillow numpy PySide6; FFmpeg is required. Run from repository root.
"""
from __future__ import annotations

import argparse, os, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtTest import QTest
from ubuncast.qt import Qt, QtCore, QtGui, QtWidgets as W
from ubuncast.config import Config, source_defaults
from ubuncast.storage import Store
from ubuncast.controller import Controller
from ubuncast.media.engine import Engine
from ubuncast.media.starter_sounds import AUDIO_ASSETS
from ubuncast.ui.window import Window
from ubuncast.ui.source_dialog import SourceDialog
from capture_readme import artwork

SIZE=(1280,720)
FPS=12
FONT="/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
BOLD="/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def font(n,bold=False): return ImageFont.truetype(BOLD if bold else FONT,n)
def click(widget): QTest.mouseClick(widget,Qt.MouseButton.LeftButton)
def pix(widget):
    pm=QtGui.QPixmap(widget.size())
    pm.fill(widget.palette().color(QtGui.QPalette.ColorRole.Window))
    widget.render(pm)
    buf=QtCore.QBuffer()
    buf.open(QtCore.QIODevice.OpenModeFlag.WriteOnly);pm.save(buf,"PNG")
    from io import BytesIO
    return Image.open(BytesIO(bytes(buf.data()))).convert("RGB")
def composite(img, caption, label, point=None, box=None):
    if box:
        img=img.crop(box)
        if point: point=(point[0]-box[0],point[1]-box[1])
    canvas=Image.new("RGB",SIZE,"#090910");d=ImageDraw.Draw(canvas)
    d.text((22,13),"UBUNCAST   /   REAL STUDIO WALKTHROUGH",fill="#ff4da6",font=font(16,True))
    d.text((1258,14),label,fill="#aca8c1",font=font(15),anchor="ra")
    img.thumbnail((1246,585),Image.Resampling.LANCZOS)
    x,y=(1280-img.width)//2,42+(585-img.height)//2
    canvas.paste(img,(x,y)); d=ImageDraw.Draw(canvas)
    d.rounded_rectangle((x-1,y-1,x+img.width,y+img.height),radius=2,outline="#403447",width=1)
    if point:
        sx=img.width/(box[2]-box[0] if box else point[2] if len(point)>2 else img.width)
        sy=img.height/(box[3]-box[1] if box else point[3] if len(point)>3 else img.height)
        px,py=x+int(point[0]*sx),y+int(point[1]*sy)
        d.ellipse((px-15,py-15,px+15,py+15),outline="#ff4da6",width=3)
        d.polygon([(px,py),(px+5,py+23),(px+10,py+16),(px+17,py+16)],fill="#ffffff",outline="#0a0a10")
    d.rectangle((0,642,1280,720),fill="#14141d")
    d.rectangle((0,642,1280,645),fill="#ff4da6")
    d.text((24,674),caption,fill="#f1eff8",font=font(25,True),anchor="lm")
    return canvas
class Recorder:
    def __init__(self,app,output,title):
        self.app=app;self.output=Path(output);self.title=title;self.frames=0;self.cues=[];self.last=None
        self.proc=subprocess.Popen(["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24","-s","1280x720","-r",str(FPS),"-i","-","-c:v","libx264","-threads","2","-preset","fast","-crf","26","-pix_fmt","yuv420p","-movflags","+faststart",str(self.output)],stdin=subprocess.PIPE)
    def shot(self, widget, caption, seconds=3, target=None, crop=None, live=False):
        self.app.processEvents()
        if target is not None:
            p=target.mapTo(widget,target.rect().center())
            point=(p.x(),p.y(),widget.width(),widget.height())
        else:point=None
        if crop and point: point=point[:2]
        n=round(seconds*FPS);start=self.frames
        if not live:
            image=composite(pix(widget),caption,self.title,point,crop);self.last=image
            self.proc.stdin.write(image.tobytes()*n);self.frames+=n
            # Let the actual Qt/media state advance; video holds are edited, not real-time.
            self.app.processEvents()
        else:
            deadline=time.monotonic()
            for _ in range(n):
                self.app.processEvents()
                image=composite(pix(widget),caption,self.title,point,crop);self.last=image
                self.proc.stdin.write(image.tobytes());self.frames+=1
                deadline+=1/FPS;time.sleep(max(0,deadline-time.monotonic()))
        self.cues.append((start/FPS,self.frames/FPS,caption))
    def close(self):
        self.proc.stdin.close()
        if self.proc.wait()!=0:raise RuntimeError("FFmpeg failed")
        def ts(t):
            ms=round(t*1000);return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}"
        self.output.with_suffix(".vtt").write_text("WEBVTT\n\n"+"\n\n".join(f"{ts(a)} --> {ts(b)}\n{c}" for a,b,c in self.cues)+"\n")
        print(self.output.name,self.frames/FPS,flush=True)
def pump(app,seconds=.3):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        app.processEvents();time.sleep(.02)
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--output",default=str(ROOT/"docs/media"));args=parser.parse_args()
    out=Path(args.output);out.mkdir(parents=True,exist_ok=True)
    app=W.QApplication([]);app.setStyle("Fusion")
    with tempfile.TemporaryDirectory(prefix="ubuncast-walkthrough-") as tmp:
        p=Path(tmp);config=Config(p);values=config.snapshot();values["video"].update(width=1280,height=720,fps=15)
        values["appearance"]["font_family"]="DejaVu Sans";values["playlists"]["local_output"]=False;config.save(values)
        store=Store(p,values["database"]);engine=Engine(values,p);c=Controller(config,store,engine)
        store.rename_scene(c.scene_id,"On the Air · Demo")
        artwork(p/"night-shift.png")
        # Use actual bundled audio, with the pad's local speaker output switched off.
        settings=source_defaults("sample_pad")
        settings["pads"]["2"].update(path="builtin:packet-shift.flac",label="Segue · Packet Shift")
        pad_id=store.save_source({"scene_id":c.scene_id,"name":"Show jingles","kind":"sample_pad","settings":settings,"gain_db":-9})
        image=source_defaults("image");image["path"]=str(p/"night-shift.png");store.save_source({"scene_id":c.scene_id,"name":"Show artwork","kind":"image","settings":image,"gain_db":0})
        # A real custom audio file, deliberately silent at first until the user adds it.
        audio_file=p/"Talk-bed.wav"
        subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","sine=frequency=165:sample_rate=48000:duration=30","-af","volume=0.16,tremolo=f=2:d=0.5","-ac","2",str(audio_file)],check=True)
        c.refresh_sources();engine.start()
        w=Window(c);w.resize(1440,900);w.show();pump(app,.5)
        w.splitter.setSizes([325,825,280]);w.sources_splitter.setSizes([220,600]);w.center_splitter.setSizes([470,400]);pump(app,.5)
        try:
            rec=Recorder(app,out/"add-source.mp4","01 / ADD A SOURCE")
            add=next(b for b in w.findChildren(W.QPushButton) if b.accessibleName()=="Add source")
            rec.shot(w,"Click + Add source in Studio.",3,add,crop=(0,0,1120,790))
            errors=[]
            def configure_dialog():
                try:
                    dlg=app.activeModalWidget()
                    if not isinstance(dlg,SourceDialog):raise RuntimeError("Source dialog did not open")
                    dlg.resize(950,650);pump(app,.25)
                    rec.shot(dlg,"Choose a source type: microphone, audio file, pad, or more.",3,dlg.kind)
                    # Selecting and entering values uses the real widgets and change signals.
                    dlg.kind.setFocus()
                    dlg.kind.setCurrentIndex(dlg.kind.findData("audio_file"));pump(app,.2)
                    rec.shot(dlg,"Select Audio file for a local talk bed.",3,dlg.kind)
                    dlg.name.setFocus();dlg.name.selectAll();QTest.keyClicks(dlg.name,"Talk bed");pump(app,.1)
                    path=dlg.form.fields["settings.path"][0];path.setFocus();QTest.keyClicks(path,str(audio_file));pump(app,.15)
                    rec.shot(dlg,"Name it and choose your existing audio file.",4,path)
                    save=dlg.findChild(W.QDialogButtonBox).button(W.QDialogButtonBox.StandardButton.Save)
                    rec.shot(dlg,"Save to add the source to the active scene.",3,save)
                    click(save)
                except Exception as e:
                    errors.append(e)
                    if app.activeModalWidget():app.activeModalWidget().reject()
            QtCore.QTimer.singleShot(300,configure_dialog);click(add)
            if errors:raise errors[0]
            pump(app,.6)
            assert any(s["name"]=="Talk bed" for s in store.sources(c.scene_id))
            rec.shot(w,"The new source appears in the mixer with its own level and mute.",4,None,crop=(0,0,1160,900),live=True)
            rec.close();subprocess.run(["ffmpeg","-v","error","-y","-ss","9","-i",str(out/"add-source.mp4"),"-frames:v","1","-q:v","4",str(out/"add-source.jpg")],check=True)
            # Remove demo audio from the pad clip so its meter changes are easy to see.
            for source in store.sources(c.scene_id):
                if source["name"]=="Talk bed":
                    source["muted"]=True;store.save_source(source)
            c.refresh_sources();pump(app,.5)
            pad=w.sample_pad.buttons[1]
            assert pad.isEnabled(),"Pad did not become available"
            rec=Recorder(app,out/"play-pad.mp4","02 / PLAY AN AUDIO PAD")
            rec.shot(w,"With an assigned sound, click pad 2 to play the segue.",3,pad,crop=(0,100,1120,900))
            play_at=rec.frames/FPS
            click(pad);pump(app,.2)
            rec.shot(w,"The pad lights up. Watch the real transport and audio meter.",3,pad,crop=(0,100,1120,900),live=True)
            click(pad);pump(app,.15)
            pause_at=rec.frames/FPS
            rec.shot(w,"Click the same tile to pause. Click again to resume.",3,pad,crop=(0,100,1120,900))
            resume_at=rec.frames/FPS
            click(pad);pump(app,.1)
            rec.shot(w,"Resume the sound without leaving Studio.",2.5,pad,crop=(0,100,1120,900),live=True)
            stop=w.sample_pad.stop_buttons[1];stop_at=rec.frames/FPS
            click(stop);pump(app,.2)
            rec.shot(w,"Use the small square to stop and rewind this slot.",3,stop,crop=(0,100,1120,900))
            rec.close();subprocess.run(["ffmpeg","-v","error","-y","-ss","5","-i",str(out/"play-pad.mp4"),"-frames:v","1","-q:v","4",str(out/"play-pad.jpg")],check=True)
            # Sync the actual original bundled cue as a demonstration soundtrack,
            # not a claim of speaker or program-output capture.
            raw=out/"play-pad.mp4";temp=out/"play-pad-mux.mp4"
            d1=pause_at-play_at;d2=stop_at-resume_at
            filt=f"[1:a]asplit=2[a][b];[a]atrim=0:{d1},asetpts=PTS-STARTPTS,adelay={round(play_at*1000)}:all=1[x];[b]atrim={d1}:{d1+d2},asetpts=PTS-STARTPTS,adelay={round(resume_at*1000)}:all=1[y];[x][y]amix=inputs=2:normalize=0,volume=0.45,apad=whole_dur={rec.frames/FPS}[audio]"
            subprocess.run(["ffmpeg","-v","error","-y","-i",str(raw),"-i",str(AUDIO_ASSETS/"packet-shift.flac"),"-filter_complex",filt,"-map","0:v","-map","[audio]","-c:v","copy","-c:a","aac","-b:a","80k","-t",str(rec.frames/FPS),"-movflags","+faststart",str(temp)],check=True)
            temp.replace(raw)
        finally:
            w.timer.stop();w.hide();engine.shutdown();store.close()
if __name__=="__main__":main()
