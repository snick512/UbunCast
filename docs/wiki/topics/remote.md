# Control Studio from your phone

The **mobile web console** lets a phone or computer browser operate your already-running Linux Desktop Studio over a trusted local network. It is like a remote control, not a phone camera broadcaster and not your audience's viewer.

## Set up the remote

1. Open **Studio settings → Mobile console**.
2. Enable the console, choose **Mobile / LAN**, set a password of at least eight characters, and select a port (default 8787).
3. Apply. The studio footer displays the console address. On a phone connected to the same trusted network, open the displayed HTTP address, for example `http://YOUR-COMPUTER-LAN-IP:8787`.
4. Sign in and confirm you see the authoritative studio state.

You can start and stop RTMP or Icecast destinations, switch existing scenes, mute sources, start and stop recordings or replay, and save a clip. The mobile recording card appears if enabled. The console provides readable meters and status. Credentials, detailed source edits, pad triggering, playlist transport and gain faders are not offered in the current browser UI; use Desktop for those.

## Keep the three browser tools distinct

- **Mobile console:** Controls Desktop over your trusted LAN. It does not publish the phone camera.
- **Mobile broadcaster:** Runs on Relay at /broadcast/ over HTTPS and sends your phone's own microphone or camera.
- **Public viewer:** An audience-facing player, not an administrator panel. Host it locally on a LAN, over a private VPN, or on a remote host. See [your own viewer](own-website.md).

The Desktop console uses HTTP; passwords and cookies are not encrypted on the network. Do not expose that port directly to the public internet. For authorized remote control, consider a trusted private VPN; the mobile console remains distinct from Relay HTTPS/mobile publishing. A local-only console may use no password, but LAN mode requires one. Keep the local Studio open and connected.

**Tip:** Before a show, try starting and stopping a private recording remotely. If the console loses connection, verify the Desktop's real state before sending another action.

[Mobile console documentation](https://github.com/snick512/UbunCast/blob/main/docs/desktop-guide.md#mobile-web-console) · [Mobile browser broadcasting](mobile.md)
