/* Website-only audio playground. This never accesses an UbunCast instance. */
(() => {
  "use strict";
  const panel = document.getElementById("mixer-playground");
  if (!panel) return;
  const faders = [...panel.querySelectorAll(".demo-fader")];
  const toggle = document.getElementById("mixer-unmute");
  const status = document.getElementById("mixer-state");
  const reset = document.getElementById("reset-faders");
  const progress = document.getElementById("mixer-progress");
  const clock = document.getElementById("mixer-clock");
  const meter = document.getElementById("mixer-meter-fill");
  const Audio = window.AudioContext || window.webkitAudioContext;
  const PERIOD = 60;
  let context, master, analyser, samples, buffers, startTime;
  let sources = [], gains = [], playing = false, loading = false, frame = 0;
  let offset = 0, generation = 0;
  const syncFader = (fader, i) => {
    const value = Number(fader.value);
    fader.style.setProperty("--level", value + "%");
    fader.nextElementSibling.textContent = value + "%";
    fader.setAttribute("aria-valuetext", value + " percent");
    // Short smoothing avoids zipper noise as a slider is dragged.
    if (gains[i] && context) gains[i].gain.setTargetAtTime(value / 100, context.currentTime, .012);
  };
  faders.forEach((fader, i) => {
    syncFader(fader, i);
    fader.addEventListener("input", () => syncFader(fader, i));
  });
  reset.addEventListener("click", () => faders.forEach((fader, i) => {
    fader.value = fader.defaultValue;
    syncFader(fader, i);
  }));

  if (!Audio) {
    status.textContent = "Audio unavailable in this browser";
    return;
  }
  toggle.disabled = false;
  const setStatus = (message, active = false) => {
    toggle.textContent = active ? "Mute demo" : "Unmute demo";
    toggle.dataset.playing = String(active);
    status.textContent = message;
  };
  const stopNodes = () => {
    sources.forEach(source => { try { source.stop(); } catch (_) {} source.disconnect(); });
    gains.forEach(gain => gain.disconnect());
    sources = []; gains = [];
  };
  const setPosition = position => {
    progress.value = position;
    clock.textContent = "0:" + String(Math.floor(position)).padStart(2,"0") + " / 1:00";
  };
  const tick = () => {
    if (!playing || !context) return;
    const position = ((Math.max(0, context.currentTime - startTime) + offset) % PERIOD);
    setPosition(position);
    analyser.getFloatTimeDomainData(samples);
    let power = 0;
    for (const sample of samples) power += sample * sample;
    const rms = Math.sqrt(power / samples.length);
    const level = rms > 0.0001 ? Math.max(0, Math.min(1, (20 * Math.log10(rms) + 48) / 48)) : 0;
    meter.style.transform = "scaleX(" + level + ")";
    frame = requestAnimationFrame(tick);
  };
  const mute = (message = "Muted · sound off") => {
    ++generation;
    if (playing && context) offset = (offset + Math.max(0, context.currentTime - startTime)) % PERIOD;
    playing = false;
    loading = false;
    cancelAnimationFrame(frame);
    if (master && context) master.gain.setValueAtTime(0, context.currentTime);
    stopNodes();
    if (context?.state === "running") context.suspend().catch(() => {});
    toggle.disabled = false;
    meter.style.transform = "scaleX(0)";
    setPosition(offset);
    setStatus(message);
  };

  const createContext = () => {
    context = new Audio();
    master = context.createGain();
    master.gain.value = 0;
    analyser = context.createAnalyser();
    analyser.fftSize = 512;
    samples = new Float32Array(analyser.fftSize);
    // A conservative master level and dynamics compressor prevent overload.
    const limiter = context.createDynamicsCompressor();
    limiter.threshold.value = -12;
    limiter.knee.value = 8;
    limiter.ratio.value = 5;
    limiter.attack.value = .003;
    limiter.release.value = .20;
    master.connect(limiter).connect(analyser).connect(context.destination);
  };

  const loadBuffers = async () => {
    // MP3 encoders may add a few padding samples; enforce the same exact
    // 60-second frame count on all stems at this context's sample rate.
    return Promise.all(faders.map(async fader => {
      const response = await fetch("media/mixer/" + fader.dataset.track + ".mp3");
      if (!response.ok) throw new Error("Sound could not be loaded");
      const decoded = await context.decodeAudioData(await response.arrayBuffer());
      if (decoded.duration < PERIOD - .2) throw new Error("Incomplete sound loop");
      const aligned = context.createBuffer(1, Math.round(PERIOD * context.sampleRate), context.sampleRate);
      aligned.getChannelData(0).set(decoded.getChannelData(0).subarray(0, aligned.length));
      return aligned;
    }));
  };

  const unmute = async () => {
    if (playing || loading) return;
    const token = ++generation;
    loading = true;
    setStatus("Loading sounds…");
    toggle.textContent = "Cancel";
    try {
      if (!context || context.state === "closed") { createContext(); buffers = null; }
      // Resume synchronously in the user gesture, including Safari/iOS.
      await context.resume();
      if (token !== generation) return;
      if (!buffers) {
        const loaded = await loadBuffers();
        if (token !== generation) return;
        buffers = loaded;
      }
      if (token !== generation) return;
      if (context.state !== "running" || document.hidden) {
        mute("Muted · click to resume");
        return;
      }
      master.gain.setValueAtTime(.70, context.currentTime);
      // A single shared start time and loopEnd keep every stem in phase.
      startTime = context.currentTime + .06;
      sources = buffers.map((buffer, i) => {
        const source = context.createBufferSource();
        source.buffer = buffer;
        source.loop = true;
        source.loopStart = 0;
        source.loopEnd = PERIOD;
        const gain = context.createGain();
        gain.gain.value = Number(faders[i].value) / 100;
        gains.push(gain);
        source.connect(gain).connect(master);
        source.start(startTime, offset);
        return source;
      });
      loading = false;
      playing = true;
      setStatus("Playing · 60s loop", true);
      tick();
    } catch (error) {
      if (token !== generation) return;
      mute("Audio unavailable · try again");
      console.warn("UbunCast website playground:", error);
    }
  };
  toggle.addEventListener("click", () => playing || loading ? mute() : unmute());
  // Never play on arrival. Also avoid competing audio with the tutorials
  // and prevent the demo from continuing unexpectedly in a hidden tab.
  document.addEventListener("play", event => {
    if (event.target instanceof HTMLVideoElement && (playing || loading)) mute("Muted · video playing");
  }, true);
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && (playing || loading)) mute();
  });
  window.addEventListener("pagehide", () => {
    if (playing || loading) mute();
  });
})();
