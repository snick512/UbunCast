# UbunCast style guide

## Direction

Keep attention on the program, source signals and output state. The dashboard is the administrator area; configuration belongs in focused source and studio dialogs. Operational controls stay visible and do not move when their state changes.

Use plain action labels: **Start stream**, **Stop**, **Mute**, **Unmute**, **Save replay**. Do not label a stream “on air” until FFmpeg has reported output progress. Show failed or finalizing outputs explicitly.

## Public-facing language

UbunCast is an audio-first Linux studio for both independent broadcasting and
everyday conversations. Emphasize the sound the user creates, rather than the
destination or a single third-party application.

- For the audio cable, use **Use UbunCast as an input in other applications
  where possible**. Describe the **UbunCast microphone** as a way to bring the
  broadcast-ready voice processing and balanced mix used for RTMP broadcasts
  and Icecast streams into conversations with peers, friends and family,
  meetings, voice or video calls and recordings.
- Use app-neutral labels such as **Use UbunCast as an input** in website calls
  to action, navigation, social-preview descriptions and introductory copy.
  Specific applications may appear as optional examples or troubleshooting
  instructions, not as the headline or implied exclusive integrations.
- Be accurate about routing: the virtual microphone emits the finished
  **Main mix**. Separate Icecast Radio-only sources must also be routed to
  Main to be heard there. The cable works without starting a broadcast or
  recording. The receiving application must accept a system microphone;
  its own noise suppression, gain, downmixing and compression can change
  the audio. Do not promise compatibility with every application or platform.
- Keep website, README, release documentation and in-app help consistent.
  Use plain accessible action labels, clear capability descriptions and
  explicit requirements rather than app-specific marketing claims.

## Color and typography

| Token | Dark default | Light default |
| --- | --- | --- |
| Background | `#000000` | `#f3f4f9` |
| Panel | `#14141d` | `#ffffff` |
| Main text | `#f1eff8` | `#191923` |
| Secondary text | `#9693ac` | `#68687c` |
| Border | `#282735` | `#dcdde8` |
| Pink accent | `#ff4da6` | `#a83278` |

Green, purple, blue, red and orange are selectable alternatives. The default type size is **10.5 pt** with a system sans-serif family. Font family and size are application-wide preferences; source text has independent typography. Every named palette color has an optional custom override. Custom background / text selections derive readable companion colors unless those are also explicitly overridden.

Semantic signal colors remain green / yellow / red regardless of the accent. Meter color represents level, never decorative activity. Use text, state and accessible control labels alongside color.

## Desktop components

- Use the shared theme in `ubuncast/ui/theme.py`; avoid per-dialog copies of the palette.
- Put sources on the left, the program and mixer in the center, and output controls on the right. Splitters and scroll areas adapt to smaller displays.
- Put **Studio / Playlists** workspace tabs at the top left, with Alt+1 / Alt+2 shortcuts. Keep playlist transport above its searchable library and scrollable rotation / routing settings. Switching workspaces or scenes preserves audio and output state; selecting a playlist to edit does not start it. Keep each playlist's playback order and shuffle memory separate, and expose the player as a global mixer input.
- Use restrained panel borders, 12 px panel corners, small eyebrow labels and one prominent stream action.
- Use the common form builder for spacing, numeric bounds, color pickers, file selection and font selection.
- Give settings plain-language tooltips and a small, keyboard-accessible ? button that expands an inline explanation. Keep help in the secondary text color and wrap it within the form width. Show explanations initially in Production tone and Voice isolation; keep other forms compact until help is requested. Explain what a control changes, which way to adjust it and any relevant sound-quality tradeoff.
- Center dialogs within the available screen. Keep long forms scrollable, group them by purpose, and preserve a visible save / cancel area.
- Put detailed capture and encoder errors in Activity / tooltips; keep dashboard notices short and actionable. Never display stream keys, source passwords or database passwords in diagnostics.
- Persist user choices. Changes to live faders, source mute and layer position should not restart unrelated devices or outputs.
- Give every input an accessible name on its actual focus target. Associate visible labels with that input; name chooser buttons and icon-only actions by purpose. Keep password controls protected. Expose native checked / disabled states and readable numeric units.
- Preserve table items and keyboard focus during refreshes. Supply keyboard alternatives for preview dragging and double-click actions. Keep focus indicators visible in dark and light modes. Announce meaningful transitions and errors, not every meter or clock update.
- Keep broadcast server selections and per-server controls in Broadcast destinations, with separate RTMP / Icecast pages. Main output cards remain aggregate controls.
- Keep **Play on system output** visible above each displayed pad bank. Its native checked state follows the selected bank and persists independently of headphone monitoring. Starter sounds have descriptive role / title / duration labels; adding defaults fills empty, unlabelled slots without replacing user choices.
- Keep pad playback controls directly below the program preview, including for audio-only scenes or a hidden preview. Identify the bank / slot in a selector, place Play / Pause beside the seek slider, and show elapsed / duration / remaining time beneath it. Preserve the user's seek handle and target during refreshes; commit mouse seeks on release and provide native keyboard steps and labelled read-only timing.
- Show per-slot Loop as a native checked toggle on each pad and beside its selected preview controls. Preserve the current voice when it changes. Place Metadata beside Audio mixer / Recordings, retain unsaved typing during polls, and distinguish desired titles from each server's accepted title or error. Keep the full form scrollable and allow long rows to wrap on small windows.

## Mobile console

Use semantic HTML, real buttons and labels, a 44 px minimum button height, keyboard focus styles and a layout that fits a phone without horizontal scrolling. Reuse the desktop appearance preferences with system font fallbacks and a local dark / light toggle. Use `textContent` for dynamic source / scene names and errors.

Controls reflect authoritative studio state. Show connection loss visibly, allow reconnection, and report command errors. The remote is an operational console; service credentials and arbitrary filesystem settings belong in the desktop administrator dialogs.

## Accessibility review checklist

Target WCAG 2.2 AA for web interfaces and comparable native-widget
accessibility on Linux. Use the [accessibility audit](docs/accessibility-and-destinations.md)
as an ongoing record rather than a conformance claim.

- Test keyboard-only operation, visible focus (including primary, quiet,
  checked and icon controls), normal and large font sizes, both modes and
  every built-in accent. Target 4.5:1 for normal text and 3:1 for controls
  and their focus indicators; use a readable on-accent foreground and
  theme-aware error colors. Custom color overrides require their own check.
- Prefer native controls and persistent names. Preserve visible label words
  in accessible names for speech recognition. Ensure labels, field help,
  values and state are available through the actual focused widget.
- Give every web page meaningful landmarks, a working skip link and
  heading structure. On focus-changing navigation or modal open/close,
  move focus deliberately and restore it to the opener when appropriate.
  Avoid focus traps and fixed headers that obscure focused content at zoom.
- Support 320 CSS-pixel reflow, 200% zoom, minimum 24 CSS-pixel targets
  (prefer 44), reduced motion and forced colors; retain readable link
  underlines and never use color alone for status or selection.
- Keep live regions mounted where practical, announce meaningful state
  changes once, and never re-announce unchanged polling text or continually
  announce meters. Include captions and text walkthroughs for published
  demonstration videos; live streams require a caption-capable source.
- Run desktop accessibility tests and web automated checks, then manually
  verify with Orca/AT-SPI, NVDA and VoiceOver where available. Automated
  checks cannot verify the full screen-reader experience.
