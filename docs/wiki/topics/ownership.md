# Own and protect your content

UbunCast gives you tools to create locally and decide where your broadcasts are delivered. Owning your experience means keeping your original files, knowing where copies travel, and controlling who has access. The MIT license covers project code; dependencies and third-party media have their own licenses.

## Decide what to share

Only broadcast media you have the rights or permission to use. If you record guests, understand the rules that apply where you are and obtain appropriate consent. Do not inadvertently share private notifications, screen contents, credentials, faces, or conversations. Consider an offline rehearsal before publishing sensitive material.

Keep your locally saved recordings, captions and artwork. Download Relay archives to a location you control. A platform or CDN is a delivery choice, not necessarily a permanent archive.

## Choose where your content can be reached

The viewer and actual media may be hosted on your own computer, LAN, authorized VPN, VPS or dedicated server. A publicly accessible HLS address can be shared with others, even if your player page is obscure. For a private show, restrict both the static viewer and the live media using the intended network/access policy. Optional public object storage is a separate sharing decision, not a required component. See [host your own player and media](own-website.md).

## Protect the controls and credentials

- Use separate passwords/keys for Relay administration, RTMP ingest, mobile publishing, Desktop capture and storage upload. Keep them private.
- Put Relay administration behind HTTPS and appropriate access controls. Trust only verified reverse proxy hops and monitor certificate renewal. [Proxy examples](reverse-proxy.md) and [certificate management](tls-certificates.md) explain the distinction. Prefer a private or encrypted route for ingest across untrusted networks.
- Do not expose the Desktop's HTTP mobile console directly to the internet.
- Scope storage credentials and public reads to the intended live prefix. Align retention with your obligations and needs.
- Back up private config/data directories securely. Do not commit config files, passwords or stream keys to GitHub. Rotate exposed credentials.
- Keep Desktop, Relay and system/media dependencies updated. Review the project's security audit; not every deployment or dependency has been independently certified.

Local caption recognition processes speech on the device. Using an external Whisper server sends speech to the configured endpoint. If audience captions are public, their spoken content is public too. Optional Relay aggregate viewer totals are off by default.

## Where is my data?

The desktop normally stores a private profile under $XDG_CONFIG_HOME/ubuncast or ~/.config/ubuncast; Relay uses its private data directory. Settings are JSON, while scenes, sources, playlists, activity, recording catalogs, usage counts and transcript cues use SQLite by default. Media files are stored in your configured recording and source locations. Replay-cache is disposable; don't mistake it for a backup.

Optional MySQL/MariaDB migration is for people who need that database backend; it is never required. See the technical guide and back up first. Stop outputs and finish captions/imports before migrating to an empty database. Switching back copies the active data to SQLite. Protect database connectivity and backup archives.

**Tip:** Keep a simple inventory of which service receives which output, what you retain, and what you can delete. Test backup restoration before relying on it. Never share secret settings in a support request.

[Data and migration reference](https://github.com/snick512/UbunCast/blob/main/docs/desktop-guide.md#data-and-optional-mysql-mariadb) · [Security policy and audit](https://github.com/snick512/UbunCast/blob/main/SECURITY.md) · [MIT license](https://github.com/snick512/UbunCast/blob/main/LICENSE.txt)
