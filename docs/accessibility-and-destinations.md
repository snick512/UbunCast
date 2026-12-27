# Accessibility and broadcast destinations

Follow-up validation for 0.0.1.1-alpha, 2026-12-05.

## Accessibility checks

The desktop checks cover names and descriptions on actual form inputs,
contextual chooser and icon labels, readable help content, error focus,
native mute state, keyboard gain changes, preview positioning, and selection
preservation during table updates. Native gain values use decibels rather
than tenths-of-a-decibel counters. Audio meters expose read-only peak / RMS
text, refreshed at most once per second and when focused.

The console checks verify label / tab relationships and persistent status /
error regions. The actual JavaScript is executed with a DOM fixture using
JavaScriptCore to check contextual action names, readable meter values,
keyboard tab selection and preserved focus during polling. JavaScriptCore is
an optional test runtime; it is not an application dependency.

The source and settings layouts were inspected offscreen in the available
Qt / PyQt6 environment. The primary PySide6 binding exposes Qt announcement
events when supported by its version; PyQt retains native status-bar and
focused-message fallbacks.

An isolated AT-SPI bus check was attempted, but this sandbox rejects the
socket needed to start D-Bus. **A live Orca / AT-SPI reading session was not
verified.** Check reading order, speech / braille output, platform dialogs
and announcements with the target desktop's screen reader. Qt's normal
accessibility bridge remains enabled; the application does not replace it
with a custom speech engine.

## Follow-up accessibility audit — 2026-12-27

Scope: Desktop Studio and settings, mobile remote console, Relay dashboard,
mobile broadcaster, exported public viewer, UbunCast overview and
performance GitHub Pages, and the personal GitHub Pages homepage.
Use WCAG 2.2 AA as the web target, with native Qt accessibility equivalents.
This is an engineering audit, not a certification.

| Finding | Remediation |
| --- | --- |
| Primary, quiet, selected, list and tab controls could lose a distinct keyboard focus cue | Explicit theme-aware native focus rules; two-tone preview focus; stronger control borders |
| Some light-mode errors and selection text or custom-accent button text had inadequate contrast | Theme-aware error colors; contrast-selected on-accent text; normal-text and control-boundary contrast tests across all 12 built-in mode/accent combinations |
| Long settings rows or tiny help buttons were harder to use at larger text sizes | Wrap long form rows and scale help targets with the font |
| Website and Relay control focus could be hard to see; mobile navigation or authentication could hide the focused element | Stronger focus treatment, focusable skip targets, focus handoff on menu and login transitions, reduced motion and forced-colors styles |
| Light-mode mixer button and default pink homepage accent; links with insufficient non-color distinction; preview/control labels overriding visible text | Correct color tokens, underline inline links and retain native visible-text names |
| Live-region polling could re-announce identical Relay status | Update only changed status and recording/caption text; retain readable state and native toggle semantics |
| Audio cable help privileged one third-party app | App-neutral input instructions; clearly identify Main mix and system microphone requirement |

### Verification

- PySide6 offscreen: 11 targeted desktop/console checks collected, 10 passed,
  1 skipped because the optional JavaScriptCore runtime was unavailable.
  New tests cover all built-in theme/accent contrast combinations, custom
  black/white accent foregrounds, keyboard focus selectors and the
  app-neutral cable description.
- JavaScript parser checks passed for all shipped JavaScript reviewed.
- axe-core in an isolated Qt WebEngine browser: zero automatically detected
  WCAG 2/2.1/2.2 A/AA violations on the seven sampled pages in dark and
  light modes (14 scans), after the fixes. Offline copies supplied the
  server-relative stylesheets. Scans covered public/static or initial login
  states; media assets and the live backends were not connected.
  Automated checks flagged items requiring human review, including
  photographic/gradient contrast, media caption availability and some ARIA
  or visible-label checks. A zero-violation scan is not proof of conformance.
- Full interactive screen-reader speech/braille, every large-font layout,
  all authenticated and live broadcast states, real-device media controls
  and caption timing remain manual verification tasks. In particular, do
  not treat the existing AT-SPI/D-Bus limitation as a passing Orca test.

Manual release checks: navigate Studio, Playlists and every dialog using
Tab, Shift+Tab, arrows, Enter and Space; verify source/scene selection and
error announcements using Orca. Check browser menus, dialogs, forms and
player controls with keyboard-only and relevant screen readers, at 200%
zoom and a 320 CSS-pixel viewport. Verify actual live captions and audio
descriptions/transcripts where relevant. Recheck custom appearance colors.

## Multiple destinations

Two RTMP / H.264-AAC outputs and two Icecast outputs (MP3 and Opus) were
encoded simultaneously with real FFmpeg processes while recording and
replay also ran. Each test substitutes a local file for the network URL.
The shared source-decoder PID stayed unchanged; stopping one destination
kept the others active, and all finalization identifiers were released.

Distinct program / radio tones verify that both RTMP destinations receive
the program bus and both Icecast destinations receive the radio bus. Probing
the encoded files verifies the individual codec choices and video tracks.
An unreachable second RTMP destination verifies failure isolation and retry
cleanup without interrupting the first destination or recording.

These checks validate local capture sharing, encoding, routing and output
lifecycle. Actual RTMP / Icecast server handshakes, TLS, authentication and
upload capacity still require testing against the intended services. Each
destination has an independent encoder, so test the intended resolution,
frame rate, output count and upload bandwidth on the broadcast machine.

Run the complete suite with:

```bash
QT_QPA_PLATFORM=offscreen python3 -m unittest discover -s tests -v
```

References: [Qt widget accessibility](https://doc.qt.io/qt-6/accessible-qwidget.html),
[Qt accessibility activation](https://doc.qt.io/qt-6/qaccessible.html),
[ARIA action / toggle buttons](https://www.w3.org/WAI/ARIA/apg/patterns/button/),
and [ARIA meter semantics](https://www.w3.org/WAI/ARIA/apg/patterns/meter/).
