# Live captions and transcripts

Captions make spoken information available as text. They help people who are deaf or hard of hearing, audiences watching without sound, and anyone who finds reading easier. Automatic recognition can make mistakes or miss words, so check important content and correct recorded transcripts before publishing.

## Choose the type of captions you need

| Where | What audiences get |
| --- | --- |
| Desktop **Live captions (Whisper)** source | Text drawn into the program picture and video recordings; not switchable by viewers. |
| Relay **Audience captions** | Optional selectable WebVTT subtitles in the compatible public viewer; independent of the desktop overlay. |
| Desktop mobile recording | Off, selectable subtitle track, burned into video, or a separate SRT file. See [mobile recording](mobile-recording.md). |

## Add desktop live captions

1. For local recognition, install the optional dependency from the repository root: 
   
   ~~~bash
   ./install.sh --captions
   ~~~
   
   You can instead configure an existing compatible Whisper API server without installing local model weights.
2. Add a microphone. Choose **Add source → Live captions (Whisper)**. Put captions above your background/camera in the source list.
3. Choose the input you want to recognize, such as **Microphones on Main**, a particular source, Main or Radio. Select the spoken language.
4. In **Caption appearance**, choose vertical and horizontal alignment, font, size, colors, background, opacity and margins. Check the sample preview.
5. Save, wait for Listening status, and speak. Text appears after the recognition window. Hiding the source clears the overlay and finishes its pending transcript.

Use the Captions tab to review recognition status, search saved transcript cues, and export SRT or WebVTT. First use may download local weights if permitted.

## Local recognition or your own server

**Settings → Whisper** selects the backend. Local mode keeps speech on the machine. Smaller models may run faster; larger models can take more CPU, RAM and time. The default desktop source model is base.en, English, on CPU; device and language settings can vary by source. CUDA is optional for local recognition and requires a suitable supported installation.

Server mode accepts the API URL, optional API key, installed model ID and request timeout. The server must support the documented compatible audio transcription API. Speech windows are sent to that configured server, not automatically to another provider. Use HTTPS outside trusted local networking. Suggestions do not install models. Relay's Audience captions has independent Whisper setup; localhost there means the Relay machine.

## How much hardware does Whisper need?

Live speech recognition is a substantial second workload, not just a text overlay. Whisper must repeatedly process speech while your computer is also capturing audio, encoding video, sending streams or recording. A model that finishes an offline transcription successfully may still be too slow to deliver useful live captions. In CPU-only mode, both sustained CPU performance and available system RAM matter.

### Choose a model that fits your machine

The following are **conservative whole-machine planning estimates** for one CPU-only recognizer using an efficient implementation such as faster-whisper with INT8 where supported, on a relatively modern CPU. They are not tested UbunCast minimum requirements, nor measurements of a model's memory consumption. Allow additional capacity for your operating system, Studio, Relay, FFmpeg, recording, other programs and additional caption sources. A VPS vCPU is not necessarily equivalent to a dedicated physical CPU core.

| Model | Suggested CPU-only starting point |
| --- | --- |
| tiny / tiny.en | 1–2 modern vCPUs, 2–4 GB RAM. A good first experiment on a very small dedicated VPS. Expect more recognition errors. |
| base / base.en | 2–4 modern vCPUs, 4 GB RAM for dedicated recognition. Allow 8 GB or more if sharing with other substantial workloads. A sensible first choice for English live captions using base.en. |
| small / small.en | 4–6 modern cores or sustained vCPUs, 6–8 GB RAM. Potentially better recognition, with more CPU and memory pressure. |
| medium / medium.en | 6–8 fast cores or sustained vCPUs, 8–16 GB RAM. Prefer 16 GB if other services are running. Test whether recognition keeps up. |
| turbo (large-v3-turbo) | 6–12 fast cores or sustained vCPUs, 12–16 GB RAM. Still a substantial model, optimized for faster transcription. A compatible GPU is worth considering. |
| large-v3 | 8–16 or more fast cores or sustained vCPUs, 16–32 GB RAM. CPU-only recognition may still fall behind speech; a suitable GPU is strongly recommended for dependable live use. |

The .en variants are intended for English speech. Choose a multilingual variant when broadcasting in other languages. Bigger models can improve recognition in difficult conditions, but are not guaranteed to produce better captions in every situation. Download size, operating system memory, CPU speed, recognition window, decoding settings and simultaneous work all affect what is practical.

### Why base.en and large-v3 are so different

OpenAI lists approximately 74 million parameters for base and 1.55 billion for large: about 21 times as many. The published faster-whisper [base.en model weight file](https://huggingface.co/Systran/faster-whisper-base.en/blob/main/model.bin) is 145 MB; the [large-v3 weight file](https://huggingface.co/Systran/faster-whisper-large-v3/blob/main/model.bin) is about 3.09 GB. These are download sizes, not running RAM requirements. Recognition needs additional working memory, and loading or quantizing weights can change how much memory is used.

The [faster-whisper CPU benchmark](https://github.com/SYSTRAN/faster-whisper#benchmark) illustrates the cost even of the smaller **small** model: transcribing a 13-minute sample on an Intel Core i7-12700K with eight threads used 1,477 MB of RAM in INT8 mode and finished in 1 minute 42 seconds. The FP32 run used 2,257 MB and took 2 minutes 37 seconds. These are measured offline results for that particular host and configuration, not measurements of base.en or large-v3, and not live concurrent Studio/Relay benchmarks. INT8 can reduce memory and processing cost, but it does not eliminate the need for sufficient resources.

### A home computer versus a VPS

- **At home:** Your existing desktop may already be a good place to run Whisper. Check its actual processor, available RAM and GPU. A modern computer with 8–16 GB RAM is a reasonable place to try base.en or small.en, provided the rest of the broadcast has enough headroom. Do not assume a 16 GB computer can run large-v3 on CPU in real time while encoding video.
- **On a 1-vCPU, 2 GB VPS:** Treat even base.en as an experiment, not a supported capacity promise. Start with tiny.en if the machine is also handling a live stream, then try base.en if enough memory and CPU are available. Avoid large-v3 on this class of server. A successful download or model initialization does not mean your captions will remain timely throughout a show.
- **On a larger VPS:** For dedicated base.en recognition, start by evaluating 2–4 sustained modern vCPUs and 4 GB RAM. Increase that allocation if Relay is also transcoding or recording. Shared or burstable vCPUs may slow down under sustained load or when other tenants are busy. More RAM alone does not solve slow recognition, and heavy swapping can make live captions impractical.
- **With a compatible GPU:** GPU acceleration can move much of the recognition work away from the CPU. OpenAI's [upstream Whisper model reference](https://github.com/openai/whisper#available-models-and-languages) lists approximate GPU VRAM of 1 GB for tiny/base, 2 GB for small, 5 GB for medium, 6 GB for turbo and 10 GB for large. These are upstream PyTorch GPU figures, not system RAM requirements or faster-whisper guarantees. For large-v3, a compatible CUDA GPU with 12 GB or more VRAM is a sensible starting point to investigate; check the actual backend and leave room for any other GPU workloads. Efficient runtimes and compute types may use less VRAM.
- **Split the work:** Run the compatible Whisper server on your more capable home computer, a separate compute VPS or a suitable GPU host, and configure UbunCast's Whisper server URL. The recognition server performs the expensive work, but UbunCast still captures speech and the connection adds latency. Speech is sent to that configured server; use a trusted private network or HTTPS and secure any API key.

### Test before going on air

1. Warm up the selected model, then rehearse 15–30 minutes of representative speech with the actual stream destinations, recording, overlays and other services running. Rehearse for the full show length if possible.
2. Observe CPU utilization and memory with tools such as `top`, `htop` and `free -h` (and `nvidia-smi` on a compatible NVIDIA GPU). Watch available RAM, swap growth, CPU contention or throttling, encoder errors and out-of-memory exits.
3. Check recognition time and actual caption cues. As an illustrative example, processing 10 seconds of speech in 5 seconds leaves some processing headroom; taking 12 seconds repeatedly is slower than speech and may cause delayed or missing cues. Real audience latency also includes recognition windows, network delivery, video buffering and configured synchronization delay.
4. If captions fall behind, try a smaller model or a compatible efficient compute type, reduce competing workloads, or move recognition to a separate machine. Re-test. Choose usable captions over a bigger model name.

Further reading: [OpenAI Whisper model comparison](https://github.com/openai/whisper#available-models-and-languages), [faster-whisper benchmarks](https://github.com/SYSTRAN/faster-whisper#benchmark), [CTranslate2 quantization and compute types](https://opennmt.net/CTranslate2/quantization.html), and [planning your broadcast hardware](performance.md).

## Add selectable captions for your website

In Relay, use **Audience captions** to enable caption publication and choose the source scope and recognition setup. Configure the speech context/window and additional audience synchronization delay between broadcasts. Test the viewer's CC control from an actual audience device (LAN, VPN or remote) and confirm actual spoken cues appear. The Relay guide explains installation and timing.

**Tip:** Keep music low during spoken words, use a clean speech input when possible, speak clearly, and test timing with real sentences. If text is missing, look at caption status, available model, input meter and Relay activity. A CC button alone does not prove valid spoken text is arriving.

[Desktop captions guide](https://github.com/snick512/UbunCast/blob/main/docs/captions.md) · [Relay audience captions guide](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/README.md#live-audience-captions-optional)
