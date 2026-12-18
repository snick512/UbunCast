#!/usr/bin/env python3
"""Generate the website-only Mixer Playground's original, synchronized stems.
Requires NumPy, SciPy and FFmpeg built with the flite and libmp3lame filters.
No recordings, Internet services or UbunCast program assets are used.
"""
import subprocess
from pathlib import Path
import tempfile

import numpy as np
from scipy.signal import butter, sosfilt

SR=24000
DURATION=60
N=SR*DURATION
OUT=Path(__file__).resolve().parents[1]/"docs"/"media"/"mixer"
OUT.mkdir(parents=True, exist_ok=True)
rng=np.random.default_rng(362180)
def blank(): return np.zeros(N,np.float32)
def ts(d): return np.arange(round(d*SR))/SR
def fade(x, length=.015):
    f=min(round(length*SR),len(x)//2)
    if f:
        x[:f]*=np.linspace(0,1,f)
        x[-f:]*=np.linspace(1,0,f)
    return x
def add(track, start, sample, amp=1):
    i=round(start*SR)
    if i>=N:return
    m=min(N-i,len(sample))
    track[i:i+m]+=amp*sample[:m]
def sine(f,t): return np.sin(2*np.pi*f*t)
def hz(note): return 440*2**((note-69)/12)
def noise(t): return rng.normal(0,1,len(t))
def filtered(x,kind,cut):
    return sosfilt(butter(2,cut,btype=kind,fs=SR,output='sos'),x)
def normalize(track, peak):
    return fade(track * (peak/max(1e-9,np.max(np.abs(track)))), .04)

def save(name, track, peak, bitrate):
    track=normalize(track,peak).astype('<f4')
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','f32le','-ar',str(SR),'-ac','1','-i','pipe:0','-codec:a','libmp3lame','-b:a',bitrate,'-ar',str(SR),'-metadata',f'title=UbunCast website playground - {name}','-write_xing','1',str(OUT/(name+'.mp3'))],input=track.tobytes(),check=True)

# Original nonsense phonemes delivered by the offline Flite synthetic voice.
voice=blank()
phrases=[
 (0.65,"Zabba doova, frim mugglee! Nappa shoo? Blimzo wava, tika foon."),
 (7.8,"Dreeba glonk, wibba noosha. Floopa drim, kazoozie, vram ba loo."),
 (15.0,"Wembley zikka, badda floog. Ninno veevo, shumma naka? Vibble doop!"),
 (22.0,"Glooba nando, skibble pesh. Faraminka, dabbla zoosh, prikka voo."),
 (29.0,"Mippa frando! Trundla piko. Zomma laa, brebba loom, quizzle nok."),
 (36.0,"Choompa dibbi? Waffla zim! Brelly fano, donga ploof, treema zoom."),
 (43.0,"Bim bam, ziffo nunga. Veeza moffa, blonka chee. Zabba looloo!"),
 (50.0,"Grippa dolly, vam a neeka. Flim fla, zoggada, preepa neeb. Toovaloo!")
]
with tempfile.TemporaryDirectory() as td:
    phrasefile=Path(td)/'phrase.txt'
    for i,(when,line) in enumerate(phrases):
        phrasefile.write_text(line)
        speed=[1.03,1.08,1.0,1.05][i%4]
        p=subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-f','lavfi','-i',f'flite=textfile={phrasefile}:voice=rms','-af',f'atempo={speed},highpass=f=105,lowpass=f=4300,acompressor=threshold=0.1:ratio=2.2','-ar',str(SR),'-ac','1','-f','f32le','pipe:1'],check=True,capture_output=True)
        speech=np.frombuffer(p.stdout,dtype='<f4').copy()
        # Fit each phrase and leave a pause for other faders.
        speech=speech[:round(6.2*SR)]
        add(voice,when,fade(speech,.025))
save('voice',voice,.53,'40k')

# Gentle original synth talk bed; 10 six-second chord phrases, exactly 60s.
bed=blank()
chords=[(57,60,64,67),(53,57,60,64),(60,64,67,71),(55,59,62,65),(57,60,64,67),
        (53,57,60,64),(48,55,60,64),(55,59,62,65),(53,57,60,64),(55,59,62,65)]
for i,chord in enumerate(chords):
    t=ts(6)
    env=np.minimum(1,t/.75)*np.minimum(1,(6-t)/.75)
    for j,note in enumerate(chord):
        f=hz(note)
        pad=(sine(f,t)+.24*sine(f*2,t+.035)+.18*sine(f*1.003,t))*.073
        add(bed,i*6,pad*env*(.8+.2*sine(.2,t+j/4)))
    for j in range(12):
        t=ts(.43)
        f=hz(chord[j%4]+12)
        tone=(sine(f,t)+.25*sine(f*2,t))*np.exp(-7*t)
        add(bed,i*6+j*.5,fade(tone,.012),.10)
    for j in range(6):
        t=ts(.86); f=hz(chord[0]-12)
        add(bed,i*6+j,fade(sine(f,t)*np.exp(-2.7*t),.025),.18)
save('bed',bed,.25,'40k')

# 120 BPM percussion, with a lightly varied pattern.
drums=blank()
for i in range(120):
    at=i*.5
    if i%4 in (0,2):
        t=ts(.26); phase=2*np.pi*(49*t+19*(1-np.exp(-20*t))/20)
        add(drums,at,fade(np.sin(phase)*np.exp(-15*t),.003),.8)
    if i%4 in (1,3):
        t=ts(.18); z=filtered(noise(t),'bandpass',[850,6500])
        add(drums,at,fade((.72*z+.23*sine(185,t))*np.exp(-21*t),.003),.53)
    for j in (0,.25):
        t=ts(.095); z=filtered(noise(t),'highpass',4700)
        add(drums,at+j,fade(z*np.exp(-48*t),.002),.18 if j==0 else .10)
save('drums',drums,.28,'32k')

# Brief original broadcast-style chimes.
jing=blank()
for k,at in enumerate([.08,6.9,14.1,21.1,28.1,35.1,42.1,49.1,57.2]):
    motif=[69,76,81] if k%2==0 else [71,74,78,83]
    for j,n in enumerate(motif):
        t=ts(.8); f=hz(n)
        s=(sine(f,t)+.42*sine(2.01*f,t)+.19*sine(3*f,t))*np.exp(-5.9*t)
        add(jing,at+j*.17,fade(s,.01),.42)
save('jingles',jing,.30,'32k')

# Fictional quiet control-room hum, air, and occasional paper rustle.
room=blank(); t=ts(60)
air=filtered(noise(t),'bandpass',[180,1500])
room+=.16*air+.035*sine(60,t)+.012*sine(120,t)*(1+.25*sine(.25,t))
for at in [4.1,11.6,19.2,24.8,32.5,40.2,47.8,55.0]:
    t=ts(.7); r=filtered(noise(t),'bandpass',[600,3400]); e=np.sin(np.pi*t/.7)**2
    add(room,at,r*e,.25)
save('room',room,.15,'24k')

# Playful boings, laser blips and bubbly sweeps.
fx=blank()
for i,at in enumerate([3.4,9.9,13.3,18.9,25.1,31.9,38.9,45.3,52.1,56.1]):
    t=ts(.86); freq=280+110*(i%4)
    if i%3==0:
        phase=2*np.pi*(freq*t+30*np.sin(2*np.pi*4*t)/(2*np.pi*4))
        tone=np.sin(phase)*np.exp(-4.1*t)
    elif i%3==1:
        phase=2*np.pi*(freq*t+520*t*t)
        tone=np.sin(phase)*np.exp(-7*t)
    else:
        phase=2*np.pi*(freq*t+35*np.sin(2*np.pi*7*t)/(2*np.pi*7))
        tone=(np.sin(phase)+.25*np.sin(2*phase))*np.exp(-5*t)
    add(fx,at,fade(tone,.018),.65)
save('fx',fx,.29,'32k')
print("Rendered 6 original 60-second tracks to",OUT)
