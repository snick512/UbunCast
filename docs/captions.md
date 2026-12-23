# Live captions as a source

UbunCast 0.0.1.10-alpha adds **Live captions (Whisper)** to the existing Add source dialog. Each caption source has its own speech input, recognizer and appearance. Put it above your camera or background in the Sources list so the text appears in front.

## Setup

1. For local recognition, run `./install.sh --captions` from the repository root. This installs the optional `faster-whisper` dependency in UbunCast's environment. You can combine `--captions`, `--desktop` and `--mysql`. Manual installation: `.venv/bin/python -m pip install -e '.[captions]'`. To use an existing server, configure **Settings → Whisper** as described below; no local Whisper package or weights are needed.
2. Add and configure your microphone, then select **Add source → Live captions (Whisper)**.
3. On **Source**, choose the audio to recognize and spoken language. For local recognition, choose the model here or set a model for all desktop captions in **Settings → Whisper**. The default is **Microphones on Main**, `base.en`, English, CPU with INT8 and two recognition threads.
4. On **Caption appearance**, select vertical position, horizontal alignment, font and styling. The sample preview updates while editing.
5. Save and wait for **Captions → Listening to studio audio** before speaking. For local recognition, first use downloads model weights into `whisper-models/` inside the private profile when downloads are allowed. Local recognition keeps speech on this computer. Server mode sends speech to the configured server.

Use the source's visibility checkbox or **Captions → Hide captions** to stop recognition. Hiding or changing scenes clears the overlay immediately, then finishes queued speech in the background. Showing the source starts a new transcript session. Capture / model changes restart that caption source; appearance changes preserve its loaded model and session. Restarting UbunCast restores the saved visibility, so visible caption sources load automatically.

Missing dependencies, unavailable CUDA, invalid model folders and other load / inference errors appear in the source status and Captions tab. After correcting the cause, hide and show the source to retry. Other studio sources and outputs continue running.

## Whisper setup and model selection

**Settings → Whisper** selects the backend for studio caption sources and mobile recording captions. Existing profiles keep local faster-whisper and their saved source models. Stop outputs before changing these settings; applying a backend, model or credential change restarts visible caption sources with a new transcript session.

For **Local Whisper**, select a model such as `tiny.en`, `base.en`, `small`, `medium`, `large-v3` or `turbo`. **Use each source / recording model** preserves each source's model and custom folder, and the Mobile recording model. Selecting a model here overrides those model / folder choices for desktop captions; device, download permission, language and timing remain specific to the source or recording.

For **Existing Whisper API server**, configure:

| Setting | Example / behavior |
| --- | --- |
| Server API URL | `http://127.0.0.1:8000/v1` or `http://192.168.1.20:8000/v1`; an origin or complete `/audio/transcriptions` URL also works. Custom API base paths are retained. |
| Server API key | Optional Bearer token. Blank permits an unauthenticated local server. The desktop field can be cleared to remove a saved key. |
| Server model name | Choose a suggestion or type the exact installed model ID, such as `Systran/faster-whisper-small`. Suggestions do not install models. |
| Server request timeout | 2–120 seconds; default 10. Caption queues and shutdown waiting remain bounded. |

The server must support the OpenAI-compatible multipart audio transcription API with `response_format=verbose_json`. UbunCast sends 16 kHz mono WAV speech windows and requests word timestamps. Segment timestamps are also accepted; a JSON response containing only `text` is timed over the submitted speech window. Language detection omits the language field; a fixed language is sent as its code. English translation uses the matching `/audio/translations` endpoint, which the server must also support. Model support and available languages depend on the selected server model.

Server mode ignores local model folders, downloads, CPU/CUDA and thread choices. It does not import faster-whisper or download local weights. No service is selected automatically, and server failure does not switch to a local or other hosted service. Authentication, connection, invalid-response and timeout errors appear in caption status; fix the server/settings and hide/show the source to retry. HTTP is suitable for a trusted local network; use HTTPS elsewhere. Requests do not follow redirects or use environment HTTP proxies. Keys stay in private settings, are masked in Settings and redacted from application error reporting.

The [standalone Relay](../ubuncast-relay/README.md#live-audience-captions-optional) has independent settings under **Audience captions → Whisper setup**. A localhost URL there refers to the Relay computer. Its API key is never returned by the settings API or included in worker command arguments.

## Position and styling

| Control | Behavior |
| --- | --- |
| Vertical position | Top, center or bottom |
| Horizontal alignment | Left, centered or right; positions the box and aligns its text |
| Caption font / size | Font family; size is pixels at 720p and scales with canvas height |
| Bold / italic | Font styles |
| Caption color | Text color, independent of the studio theme |
| Background / opacity | Box color and transparency; 0 opacity removes the box |
| Source opacity | Transparency of the entire caption source |
| Safe margin | Inset as a percentage of the shorter canvas dimension |
| Characters / lines | Short caption blocks, wrapped to the available width, with one to three visible lines |
| Maximum display time | Clear old text after silence; show queued caption blocks in order |

These controls give nine anchored placements. Captions use these anchors instead of free dragging or X/Y coordinates. Source ordering still controls which layers cover others. At unusually large font sizes, visible text may be shortened to fit the line limit; the full recognized text remains in history.

## Audio and recognition

- **Microphones on Main** sums unmuted microphone sources routed to Main. Music, desktop audio and pads are excluded.
- **Main / program mix** recognizes the same mix sent to ordinary recordings and RTMP. **Radio mix** follows the independent Radio routes.
- **A specific source** recognizes that source's processed audio after its gain and mute. It must be present in the active scene. The playlist player is available when configured.
- Source DSP runs once in the existing capture path. The caption source reuses that PCM; it does not open the microphone again or change output / monitor routing.

CPU uses INT8. `tiny.en` is a lighter English model; `base.en` is the default; larger models trade more compute and memory for different recognition behavior. Use a multilingual model such as `base` or `small` for languages other than English, then set `en`, `fr`, `es`, `ja`, another supported Whisper language code, or `auto`. English-only `.en` models reject other fixed languages and translation. **Translate speech to English** asks a multilingual model for English output; it is not an arbitrary target-language translator. For translation, choose a model trained for that task rather than `turbo`.

CUDA / FP16 is optional and requires an NVIDIA GPU plus the CUDA and cuDNN libraries compatible with the installed CTranslate2 version. There is no silent CPU fallback when CUDA fails. A local model folder must contain a converted faster-whisper / CTranslate2 model with `model.bin`, `config.json` and `tokenizer.json`; ordinary Whisper `.pt` files are incompatible. Turn off **Download model if missing** for cached / local use; offline mode is set in the inference process.

The **Caption timing** page sets the maximum speech window (default 4 seconds), phrase-ending silence (600 ms), speech gate (-45 dBFS) and CPU threads. Silence can end a window early. A short pre-roll and overlap retain context around speech and window boundaries, and a speech detector checks each window before decoding. This is phrase-window recognition, not zero-delay word-by-word streaming; accuracy, accents, noise and latency need checking on your actual setup. Loading a model does not retain speech spoken before it is ready.

Each visible local caption source loads its own model, so start with one source per scene. The recognizer or server client runs in a separate process. Raw audio, inference jobs, returned words, recent captions and live presentation queues are bounded. Slow recognition drops windows and leaves timestamp gaps instead of stalling the mixer; dropped duration and recognition backlog appear in Captions. Use a smaller model, fewer simultaneous caption sources or an appropriate GPU if recognition cannot keep up.

## Transcripts and subtitles

The **Captions** tab lists saved sessions and searches their recognized text. The transcript view shows the latest 300 matching cues; export streams the entire selected session from SQL in pages, independently of the search filter. Export **SRT** or **WebVTT** to the file you choose. Wait for a hidden source to finish if you need its last phrase included.

Timestamps use captured audio time, not the later moment when recognition finishes. A session's zero is source activation. If recording began 10 seconds after that activation, set **Export start** to `10` seconds to align the subtitles with that recording. Cues before that time are omitted, a crossing cue is clipped to zero, and later cues are shifted. New visibility / recognizer sessions are separate exports; exporting does not automatically attach subtitles to recordings or merge sessions.

Captions are composited into the picture, so they reach video recordings, replay and RTMP, including a downstream UbunCast Relay viewer. They are **open / burned-in captions**, not embedded CEA-608/708 or a switchable HLS subtitle rendition. Audio-only Icecast / RTMP / recordings have no caption picture, but their speech can still be recognized and exported. Exported subtitle text escapes markup.

Session and cue data live in a separate private `captions.sqlite3`; appearance and recognition options stay with each source's JSON settings in the studio database. Caption data participates in the existing SQLite ↔ optional MySQL / MariaDB migration. Hide caption sources and wait for their workers to finish before migrating. History persists across restarts and has no automatic retention deletion; account for it in profile backups and storage planning.

## Validation and upstream documentation

Automated tests cover caption configuration, nine anchored layouts and scaling, source-editor persistence and accessibility, source visibility, process cancellation / failures, bounded overload, final-phrase flushing, silence, downsampling, overlap timestamps, history search, paged SRT / WebVTT export and database migration. An isolated known-text inference fixture exercises PCM through a separate process into the actual Qt compositor and a real FFmpeg video recording. It does not measure Whisper's speech-recognition accuracy.

Release validation completed 197 desktop tests (196 passed and one optional JavaScriptCore check skipped in the virtual environment). Both console JavaScript checks passed separately with the system runtime. The 25 targeted caption / migration checks, offline repository policy, CLI / audio benchmark and versioned wheel verification also passed.

The development environment could not access the package index to install faster-whisper or download weights. Real microphone recognition, end-to-end latency / accuracy, multilingual models and CUDA need verification after installing the optional dependency and a model on the target machine.

- [faster-whisper installation, model / compute options and VAD](https://github.com/SYSTRAN/faster-whisper)
- [Whisper model and language / translation behavior](https://github.com/openai/whisper)

Run targeted tests with `QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest tests.test_captions tests.test_migration -v`.
