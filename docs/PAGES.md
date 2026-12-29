# UbunCast promotional website

GitHub Pages publishes https://ubuncast.org/ from the `main` branch's `/docs` directory. The custom domain contains three sites:

- `/` and `/performance/`: the product and performance pages maintained here.
- `/wiki/`: a generated static mirror of the public [UbunCastWiki](https://github.com/snick512/UbunCastWiki) repository.
- `/Tunes/`: a generated static mirror of the public [UbunTunes](https://github.com/snick512/UbunTunes) repository's `docs/` directory.

The companion repositories remain independently editable. Refresh their generated mirrors whenever their public website content changes. GitHub's managed branch-based Pages deployment is used because custom Actions jobs are currently blocked by the account's billing issue. No shared token or Cloudflare Worker is required. Canonical URLs, social previews and cross-links use `ubuncast.org`. Do not edit the mirrored files directly or assign a competing custom domain to the companion repositories. DNS-only apex and www records allow GitHub Pages to issue HTTPS certificates.

### Refresh the companion sites

From a fresh UbunCast checkout, with the Wiki and Tunes repositories cloned alongside it, pull the latest `main` in all three repositories. Then run:

```sh
build="$(mktemp -d)/site"
python3 tools/build_pages.py --wiki ../UbunCastWiki --tunes ../UbunTunes --output "$build"
rsync -a --delete "$build/wiki/" docs/wiki/
rsync -a --delete "$build/Tunes/" docs/Tunes/
git diff --stat
git add docs/wiki docs/Tunes
git commit -m "Refresh Wiki and Tunes website mirrors"
git push origin main
```

Review the changes before committing. The `--delete` option applies only to these generated mirror directories; it removes files that were removed in the source. Never run it against the rest of `docs/`. The root `docs/CNAME` belongs to UbunCast and must remain `ubuncast.org`.

- `index.html` — marketing-first product copy aligned with the README, screenshot walkthrough, installation, accessibility, comparison, technical glossary, and performance quick links.
- `site.css` — desktop dark/light palette, six accents, layered parallax background and responsive layouts.
- `site.js` — local appearance preferences, copying installation commands, and a keyboard-accessible screenshot lightbox.
- `mixer.js` — independent, browser-only audio mixer playground; Web Audio and six original synchronized 60-second MP3 stems in `media/mixer/`. No sound downloads or autoplay until an explicit click on Unmute demo.
- `ubuncast.svg` — existing application icon, copied from the desktop assets.
- `screenshots/` — existing real application screenshots, reused rather than duplicated.
- `media/` — generated studio photograph (`studio-parallax.webp`), actual desktop walkthroughs (source and Audio Pad) and real relay-dashboard walkthrough, with captions/posters. Prior motion explainer assets remain in the repository. Capture tools: `tools/capture_walkthroughs.py` and `tools/capture_relay_walkthrough.py`.
- `.nojekyll` — serve the static site without Jekyll conversion.

The independent-broadcasting and browser-control marketing sections are based on the current desktop guide, console HTML/JavaScript, relay dashboard and viewer source, and relay README. The dual output illustration depicts two direct desktop outputs (RTMP through the relay to HLS and an independent Icecast mount). Do not advertise browser actions absent from the current console UI or imply that the relay provisions domains/buckets or forwards Icecast. Example domains are non-operational.

The `#mobile` section describes the separate relay 0.5.1 broadcaster at `/broadcast/`: iPhone / Android camera or microphone publishing, mobile priority, automatic return to a connected desktop, source-network controls and HTTPS / WebSocket setup. Its handover sequence is an explanatory illustration, not a live state display. Each handover creates a new HLS / recording session and has ordinary playback delay. The `#control` section continues to describe the desktop's trusted-LAN remote console. Keep these two interfaces and their credentials distinct. The promotional site links to setup instructions; publishing takes place on the operator's own relay.

The `#audio-cable` section presents UbunCast as a virtual microphone / input for compatible applications, not a single named service. Show how users can bring the broadcast-ready sound shaped for RTMP and Icecast into everyday conversations. Explain that audio cable carries Main; a separate Radio-only mix must be routed to Main as appropriate. Follow the [style guide](../STYLE_GUIDE.md) for public-facing language.

When releasing a new version, update the version text and relevant feature/installation copy in `index.html`, alongside the README. For screenshots, refer to `screenshots/README.md`.

GitHub Pages serves static files only; this promotional site has no server-side admin dashboard, database, visitor tracking, external fonts or analytics cookies. Local storage is used only for appearance preferences. GitHub repository Traffic provides repository statistics when available; it does not measure visits to this independent site.
 
To serve a preview locally from the repository root:

```sh
python3 -m http.server 8000 --directory docs
```

Open http://localhost:8000/ in a browser and test both color modes, narrow viewport layout, keyboard focus, all six interactive faders and reset, screenshot lightbox navigation (including arrow keys, Escape and focus return), direct image links with JavaScript disabled, and the copy control. No build or dependencies are needed for the main product preview. To preview the combined site, clone the companion repositories beside UbunCast and run `python3 tools/build_pages.py --wiki ../UbunCastWiki --tunes ../UbunTunes --output _site`, then serve `_site` locally.

The interactive mixer is a website-only audio playground, not an application feature or a studio connection. All six sliders change their own track gain in real time; the six equal-length stems share a single Web Audio clock and loop continuously until muted. The voice is offline synthesized nonsense; all other tracks are original synthesized effects. Recreate the media with `python tools/generate_mixer_demo.py` (NumPy, SciPy, FFmpeg with Flite and LAME). Muting pauses the shared timeline; reload returns to muted. Playback also mutes when a tutorial video starts or when the page is hidden. No microphone permission, recording or streaming is involved. Screenshot links (including the expandable gallery and production tone / appearance text links) open a shared native dialog with previous/next navigation and full-size previews; preserve the underlying image URLs for graceful fallback.

The background is an original generated low-key photograph of a radio studio (not a photograph of the UbunCast development team). It is a decorative fixed layer with a scroll-responsive transform, disabled under prefers-reduced-motion. The mobile menu, video controls, audio mixer and lightbox use no third-party runtime. The desktop demos use scripted clicks/typing on real Qt widgets in a disposable profile; the relay walkthrough uses a disposable localhost setup. Only the standalone local demonstration is tested; examples of cloud storage and DNS are not live credentials or production infrastructure.
