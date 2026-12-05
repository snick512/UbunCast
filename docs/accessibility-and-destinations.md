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
