#!/usr/bin/env python3
"""Create UbunCast's original, captioned audio-first marketing motion graphics.

Requires Pillow, NumPy, FFmpeg (libx264 + AAC) and DejaVu Sans fonts.
These are illustrations, not captures of the UbunCast UI. The scores are
synthesized here, not copied from existing compositions or recordings.
Run: python3 tools/generate_marketing_media.py docs/media
"""
import math
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SCENE = 960, 540, 20, 5
BG, PANEL, TEXT, MUTED, BORDER, PINK, GREEN, PURPLE, BLUE, ORANGE = (
    '#000000','#14141d','#f1eff8','#9693ac','#282735','#ff4da6',
    '#65f59b','#ae83ff','#51b8ff','#ffa454')
FONT_DIR=Path('/usr/share/fonts/truetype/dejavu')
def font(size, bold=False):
    return ImageFont.truetype(str(FONT_DIR / ('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf')),size)
F={s:font(s) for s in (15,17,19,20,22,24,27,30)}
B={s:font(s,True) for s in (14,17,21,24,26,30,34,37,41,45,49,55)}

def label(d, xy, text, size=20, bold=False, fill=TEXT, anchor=None):
    d.text(xy,text,font=(B if bold else F)[size],fill=fill,anchor=anchor)

def panel(d,x,y,w,h,color=PANEL):
    d.rounded_rectangle((x,y,x+w,y+h),radius=13,fill=color,outline=BORDER,width=2)

def waveform(d, x,y,w,h,t,color=PINK):
    for i in range(43):
        p=i/42; env=0.20+0.8*math.sin(math.pi*p)**.65
        a=h/2*env*(.24+.76*abs(math.sin(i*.79+t*2.7)+.28*math.sin(i*.38-t*2.1))/1.28)
        xx=x+p*w
        d.rounded_rectangle((xx-3,y+h/2-a,xx+3,y+h/2+a),radius=3,fill=color)

def card(d,x,y,w,h,title,sub,color=PINK):
    panel(d,x,y,w,h)
    d.rounded_rectangle((x+14,y+15,x+20,y+h-15),radius=3,fill=color)
    label(d,(x+34,y+17),title,24,True)
    label(d,(x+34,y+55),sub,17,fill=MUTED)

def arrow(d,x1,y1,x2,y2,color=MUTED):
    d.line((x1,y1,x2,y2),fill=color,width=3)
    a=math.atan2(y2-y1,x2-x1)
    d.polygon([(x2,y2),(x2-11*math.cos(a-.52),y2-11*math.sin(a-.52)),(x2-11*math.cos(a+.52),y2-11*math.sin(a+.52))],fill=color)

def header(d,topic,i):
    d.rounded_rectangle((32,28,75,71),radius=11,fill='#0b0b12',outline=BORDER)
    cx,cy=54,50
    for r in (13,20):
        d.arc((cx-r,cy-r,cx+r,cy+r),125,235,fill=PINK,width=3)
        d.arc((cx-r,cy-r,cx+r,cy+r),305,55,fill=PINK,width=3)
    d.ellipse((cx-5,cy-5,cx+5,cy+5),fill=PINK)
    label(d,(88,51),'UbunCast',26,True,anchor='lm')
    label(d,(928,51),topic,17,fill=MUTED,anchor='rm')
    d.line((32,88,928,88),fill=BORDER,width=2)
    for j in range(4):
        d.rounded_rectangle((32+j*226,515,32+j*226+213,519),radius=2,fill=PINK if j<=i else BORDER)

def headline(d,first,second=None,kicker=None):
    if kicker: label(d,(36,103),kicker,17,True,PINK)
    label(d,(36,137),first,45,True)
    if second: label(d,(36,193),second,41,True,PINK)

def footer(d,text):
    label(d,(36,467),text,19,fill=MUTED)

def frame(kind,t):
    i=min(3,int(t/SCENE)); u=t-i*SCENE
    im=Image.new('RGB',(W,H),BG); d=ImageDraw.Draw(im)
    header(d,('AUDIO-FIRST BROADCASTING','CREATIVE FLOW','INDEPENDENT BROADCASTING')[kind],i)
    if kind==0:
        if i==0:
            headline(d,'Built for modern','live broadcasting.','INTERNET RADIO  /  LIVE TALK  /  AUDIO CASTS')
            panel(d,36,275,892,145); waveform(d,64,294,832,105,t)
            footer(d,'Your voice. Your music. Your broadcast.')
        elif i==1:
            headline(d,'Find your sound.','Keep it clear.','RADIO READY PRODUCTION')
            for j,(title,sub,c) in enumerate([('Mic','Your voice',GREEN),('Isolate','RNNoise option',PURPLE),('Shape','EQ + compression',BLUE),('Mix','Program / Radio',PINK)]):
                x=36+j*225; panel(d,x,279,200,138); label(d,(x+16,298),title,30,True,c); label(d,(x+16,342),sub,17,fill=MUTED); 
                if j<3: arrow(d,x+204,346,x+221,346)
            footer(d,'Local voice processing and independent audio routes.')
        elif i==2:
            headline(d,'Cue what you feel.','Not what comes next.','AUDIO PAD')
            names=['INTRO','TALK BED','SEGUE','STINGER','OUTRO','QUIZ','CUE 7','CUE 8','CUE 9','CUE 10']
            on=0 if u<1.35 else 1 if u<3.5 else 2
            for j,name in enumerate(names):
                x=36+(j%5)*180;y=267+(j//5)*87
                panel(d,x,y,169,75,PINK if j==on else PANEL)
                label(d,(x+12,y+13),name,17,True,'#101018' if j==on  else TEXT)
                label(d,(x+12,y+43),'LOOP' if j==1 else 'PLAY',15,fill='#101018' if j==on else MUTED)
            footer(d,'Ten cue slots per bank. Play, pause, loop, stop or seek.')
        else:
            headline(d,'Go live.','Keep the moment.','ONE STUDIO, MULTIPLE OUTPUTS')
            card(d,36,267,285,158,'Live radio','2 Icecast servers',GREEN)
            card(d,337,267,285,158,'Live stream','2 RTMP destinations',BLUE)
            card(d,638,267,290,158,'Record + replay','Up to 6 stereo tracks',PINK)
            footer(d,'Open source for Linux  •  snick512.github.io/UbunCast')
    elif kind==1:
        if i==0:
            headline(d,'Let your inspiration','direct the flow.','THE SHOW IS YOURS')
            panel(d,36,275,892,145); waveform(d,64,294,832,105,t,PURPLE)
            footer(d,'Start with a microphone. Add what your show needs.')
        elif i==1:
            headline(d,'Speak. Cue. Create.','No playlist required.','MANUAL CONTROL')
            card(d,36,267,279,158,'Microphone','Live talk or interviews',GREEN)
            card(d,337,267,279,158,'Audio Pad','Jingles + looping beds',PINK)
            card(d,638,267,290,158,'Mixer','Balance voice and cues',BLUE)
            footer(d,'Layer pad sounds whenever inspiration strikes.')
        elif i==2:
            headline(d,'Add music when','you want it.','OPTIONAL PLAYLISTS')
            panel(d,36,266,892,167)
            tracks=[('01','Opening track'),('02','Late-night groove'),('03','Closing theme')]
            for j,(n,name) in enumerate(tracks):
                yy=278+j*47
                if j==1: d.rounded_rectangle((49,yy,914,yy+42),radius=7,fill='#292137')
                label(d,(63,yy+21),n,17,fill=MUTED,anchor='lm')
                label(d,(113,yy+21),name,22,fill=TEXT,anchor='lm')
                label(d,(895,yy+21),'PLAYING' if j==1 else 'QUEUED',17,True,PINK if j==1 else MUTED,anchor='rm')
            footer(d,'Import tracks, play in order or choose Real Shuffle.')
        else:
            headline(d,'Make the rotation','work for you.','REAL SHUFFLE + SECONDARY PLAYLIST')
            for j,(name,sub,c) in enumerate([('Music','All tracks before repeats',PINK),('Break','Optional IDs or ads',ORANGE),('Resume','Back to your music',GREEN)]):
                x=36+j*301; panel(d,x,267,280,158);label(d,(x+17,286),name,30,True,c);label(d,(x+17,339),sub,17,fill=MUTED)
                if j<2: arrow(d,x+282,346,x+298,346)
            footer(d,'Configurable intervals. Music resumes when the break ends.')
    else:
        if i==0:
            headline(d,'Your studio.','Your audience. Your domain.','BROADCAST ON YOUR TERMS')
            panel(d,36,275,892,145); waveform(d,64,294,832,105,t,BLUE)
            footer(d,'Audio first. Add an independent video destination when you want it.')
        elif i==1:
            headline(d,'Control from','your browser.','DESKTOP MOBILE CONSOLE · TRUSTED LAN')
            card(d,36,267,279,158,'Outputs','Start / stop selected servers',PINK)
            card(d,337,267,279,158,'Scenes + sources','Switch, mute, show / hide',BLUE)
            card(d,638,267,290,158,'Record + replay','Start, stop, save moments',GREEN)
            footer(d,'Connect by IP address and password. Monitor program and source levels.')
        elif i==2:
            headline(d,'One studio.','Two independent routes.','SIMULTANEOUS OUTPUTS')
            label(d,(36,259),'VIDEO + PROGRAM AUDIO',17,True,PINK)
            label(d,(36,365),'AUDIO-ONLY RADIO MIX',17,True,GREEN)
            for y,nodes,c in [(287,[('RTMP','Video + audio'),('Relay','Transcode to HLS'),('S3 / CDN','Public media'),('Your website','Video.js viewer')],PINK),(393,[('Icecast','Audio-only'),('Radio listeners','Audio stream')],GREEN)]:
                for j,(title,sub) in enumerate(nodes):
                    x=36+j*225;panel(d,x,y,201,67)
                    label(d,(x+11,y+9),title,21,True,c)
                    label(d,(x+11,y+39),sub,15,fill=MUTED)
                    if j<len(nodes)-1:arrow(d,x+204,y+34,x+220,y+34,c)
            label(d,(928,481),'Separate mixes from UbunCast Studio',17,fill=MUTED,anchor='rm')
        else:
            headline(d,'Host the experience','on your own domain.','UBUNCAST RELAY + PUBLIC VIEWER')
            card(d,36,267,279,158,'Receive','Stream-key RTMP input',GREEN)
            card(d,337,267,279,158,'Deliver','HLS to S3 or local origin',BLUE)
            card(d,638,267,290,158,'Watch','Export Video.js viewer ZIP',PINK)
            footer(d,'Brand your viewer. Ordinary HLS latency. No platform required.')
    return im

def synth(path,kind,duration):
    """Original mellow electropop score with a short cue sound on section change."""
    sr=24000; t=np.arange(int(sr*duration))/sr; y=np.zeros(t.shape)
    chords=[(130.81,164.81,196.00),(110,130.81,164.81),(87.31,110,130.81),(98,123.47,146.83)]
    for k,chord in enumerate(chords):
        start=k*SCENE; seg=(t>=start)&(t<start+SCENE); tt=t[seg]-start
        env=np.minimum(tt/.22,1)*np.minimum((SCENE-tt)/.35,1)
        for f in chord:
            y[seg]+=.045*env*np.sin(2*np.pi*f*tt)+.012*env*np.sin(2*np.pi*f*2*tt)
        for k2,note in enumerate([0,2,1,2,0,1,2,1,0,2]):
            st=start+k2*.5; mask=(t>=st)&(t<st+.48); v=t[mask]-st; f=chord[note]*(4 if kind else 2)
            y[mask]+=.115*np.sin(2*np.pi*f*v)*np.minimum(v/.018,1)*np.exp(-7*v)
            if k2%2==0:
                y[mask]+=.09*np.sin(2*np.pi*(75*v-34*v*v))*np.exp(-22*v)
        if k>0:
            mask=(t>=start)&(t<start+.35);v=t[mask]-start
            y[mask]+=.06*np.sin(2*np.pi*(420*v+350*v*v))*np.exp(-10*v)*np.minimum(v/.01,1)
    y*=np.minimum(t/.35,1)*np.minimum((duration-t)/.45,1)
    y=np.int16(np.clip(y,-.85,.85)*32767)
    with wave.open(str(path),'wb') as f:
        f.setparams((1,2,sr,0,'NONE','not compressed')); f.writeframes(y.tobytes())

def produce(out,kind,name):
    duration=4*SCENE
    with tempfile.TemporaryDirectory() as td:
        audio=Path(td)/'score.wav'; synth(audio,kind,duration)
        target=out/(name+'.mp4')
        cmd=['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i',str(audio),'-c:v','libx264','-preset','medium','-crf','29','-pix_fmt','yuv420p','-c:a','aac','-b:a','48k','-ar','24000','-movflags','+faststart','-shortest',str(target)]
        p=subprocess.Popen(cmd,stdin=subprocess.PIPE)
        try:
            for n in range(FPS*duration):
                p.stdin.write(frame(kind,n/FPS).tobytes())
            p.stdin.close()
            if p.wait()!=0: raise RuntimeError('FFmpeg failed')
        finally:
            if p.poll() is None: p.kill()
        frame(kind,1.25).save(out/(name+'.jpg'),quality=88,optimize=True)

if __name__=='__main__':
    dest=Path(sys.argv[1] if len(sys.argv)>1 else 'docs/media'); dest.mkdir(parents=True,exist_ok=True)
    for k,n in enumerate(('audio-first','creative-flow','independent-broadcast')): produce(dest,k,n)
