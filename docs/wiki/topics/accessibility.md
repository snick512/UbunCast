# Make the studio and your show accessible

Everyone should be able to create and enjoy a show. UbunCast aims for keyboard access, screen-reader-friendly control names and understandable status, with WCAG 2.2 AA as a web development target. This is an ongoing effort, not a certification.

## Personalize Studio

![UbunCast appearance settings with dark/light modes, selectable accents, fonts and custom colors.](../screenshots/appearance.png)

Open **Studio settings → Appearance** to adjust fonts, size, colors, dark/light mode, visible modules and shortcuts. Choose a comfortable arrangement; use readable contrast rather than relying on bright color alone.

| Keyboard action | In Studio |
| --- | --- |
| Tab / Shift+Tab | Move between controls. |
| Enter on selected source or recording | Edit source or open recording. |
| Space | Toggle a selected source's checkbox or open focused help. |
| Arrow / Shift+arrow in preview | Move a selected visual source one / ten pixels. |
| Alt+1 / Alt+2 | Studio / Playlists. |
| F9 | Save recent replay if available. |

Meters have textual peak/RMS readings and units. Controls should announce names and checked/disabled state. The Qt accessibility bridge is used on Linux. If your desktop does not detect a screen reader, the technical guide suggests trying the following launch environment:

~~~bash
QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 ./run.sh
~~~

Test on your actual system and report specific missing names, focus problems or unreadable controls. Current audits include automated and offscreen checks, but live Orca/AT-SPI speech/braille and all device/broadcast states have not been fully verified.

## Make your own broadcasts inclusive

- Provide [captions](captions.md) for spoken content, and transcripts or written descriptions for important media. Check accuracy before publishing recordings.
- Explain important visual information verbally instead of saying only "look here".
- Give titles and artwork high contrast, readable type and generous spacing.
- Keep speech intelligible and avoid unnecessarily loud sudden sound effects.
- Offer a text summary and, where possible, an audio-only option for listeners with limited bandwidth or visual access.
- Test the viewer with keyboard, screen reader, and a small screen; confirm the CC control exposes actual cue text. Do this from a real intended audience device on the LAN, VPN or public network as appropriate.

**Tip:** Ask your audience what works for them. Accessibility is a habit, not a switch. [Report an accessibility issue](https://github.com/snick512/UbunCast/issues) with the version, OS, screen reader and expected behavior, without including private recordings or credentials.

[Accessibility audit and verification limits](https://github.com/snick512/UbunCast/blob/main/docs/accessibility-and-destinations.md) · [Style guide](https://github.com/snick512/UbunCast/blob/main/STYLE_GUIDE.md)
