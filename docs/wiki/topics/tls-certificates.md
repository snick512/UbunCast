# HTTPS, SSL certificates and automatic renewals

HTTPS encrypts traffic between a browser and your web server. It is especially important when signing in to Relay, sending phone camera/microphone media, or sharing a public viewer. TLS is the modern protocol often called SSL. A certificate lets the browser verify the server's identity. A reverse proxy can manage HTTPS while Relay itself listens only on the local computer.

Let's Encrypt is a free certificate authority. Certbot is one widely used ACME client that can request and renew certificates. You may use other ACME clients or a hosting provider's managed HTTPS instead. A certificate does not create a private audience, open an RTMP port, or protect your configuration automatically; use appropriate network and authentication controls.

## Choose a certificate method

| Your setup | What to do |
| --- | --- |
| Public DNS name on Nginx or Apache | Use Let's Encrypt with the appropriate Certbot plugin or webroot HTTP-01 validation, assuming the public domain is reachable on port 80. |
| Private LAN/VPN with a domain you control | Use DNS-01 validation of a real registered domain; serve the hostname privately (for example using split DNS). No public web listener is required for DNS validation. |
| Local-only hostname | Consider a private certificate authority whose root is securely trusted by each client device. Plain HTTP is suitable only for a limited trusted-network playback test, not phone browser camera publishing or sending credentials across untrusted networks. |
| Caddy | Caddy can request and renew TLS certificates itself. For internal-only names, its local CA is an option when all intended clients trust the root. |
| Managed static hosting | Use the host's own HTTPS and certificate renewal for the viewer domain. Relay and the media origin may need a different certificate. |

HTTP-01 requires that Let's Encrypt can reach the challenge URL at your public domain on TCP port 80. DNS-01 validates a DNS TXT record and is an appropriate option for private deployments or wildcard domain certificates. For automatic DNS renewal, use your DNS provider's supported API/plugin and appropriately restricted credentials. Do not publish a private administrator site just to get a certificate. See [Let's Encrypt challenge types](https://letsencrypt.org/docs/challenge-types/).

All example names here are placeholders. Replace them with real hostnames you control, matching the DNS, TLS certificate, Relay public URL, viewer origin and reverse proxy.

## Request certificates with Certbot

Follow [Certbot's official installation instructions](https://certbot.eff.org/instructions) for your operating system, web server and installation method. Do not mix distribution packages with a second Certbot installation. For an existing working Nginx or Apache HTTP site, the corresponding plugin can complete HTTP validation and install HTTPS configuration:

~~~bash
# Choose the command matching your web server.
sudo certbot --nginx -d relay.example.com
sudo certbot --nginx -d watch.example.com

# OR, for Apache:
sudo certbot --apache -d relay.example.com
sudo certbot --apache -d watch.example.com
~~~

These commands assume each domain has an appropriate working HTTP virtual host and the corresponding plugin is installed. They can modify web-server configuration. Back it up first, review the changes, and retain the private network policy for Relay on HTTPS. Request only certificates for hostnames you actually host. For a separate viewer machine, run the certificate client there for its own hostname.

### Webroot: keep control of your proxy configuration

Use webroot validation if you want Certbot to obtain certificates without automatically rewriting your reverse proxy. Create a dedicated challenge directory on the web server:

~~~bash
sudo mkdir -p /var/www/acme/.well-known/acme-challenge
~~~

For Nginx, use this temporary HTTP-only site first. It serves the challenge path without forwarding to the dashboard. After issuing the certificates, keep the challenge location and replace the non-challenge 404 with an HTTPS redirect. Use this port 80 block **instead of** the unconditional redirect shown in the proxy tutorial if using webroot renewal.

~~~nginx
server {
    listen 80;
    server_name relay.example.com;

    location ^~ /.well-known/acme-challenge/ {
        root /var/www/acme;
        try_files $uri =404;
    }
    location / {
        # After valid HTTPS is installed:
        # return 301 https://relay.example.com$request_uri;
        return 404;
    }
}
~~~

Repeat the block for watch.example.com if the viewer is on this machine, with a fixed redirect to its own HTTPS hostname.

For Apache, an equivalent initial HTTP-only site can use the challenge webroot as its DocumentRoot; once the certificate is installed, use a conditional redirect that excludes the challenge path. Enable mod_rewrite if using that redirect.

~~~apache
<VirtualHost *:80>
    ServerName relay.example.com
    DocumentRoot /var/www/acme
    <Directory "/var/www/acme">
        Options -Indexes
        AllowOverride None
        Require all granted
    </Directory>

    # After valid HTTPS is installed, enable mod_rewrite and:
    # RewriteEngine On
    # RewriteCond %{REQUEST_URI} !^/\.well-known/acme-challenge/
    # RewriteRule ^ https://relay.example.com%{REQUEST_URI} [R=301,L]
</VirtualHost>
~~~

Repeat the VirtualHost for watch.example.com if hosted here, replacing the redirect with that hostname. Use fixed redirect targets and an appropriate default virtual host so unmatched hosts are not accepted. Only serve the designated challenge directory with public read access; keep credentials and other private data outside it.

Check/reload the selected HTTP configuration, then request each certificate (these examples assume both domains resolve to this machine):

~~~bash
sudo certbot certonly --webroot -w /var/www/acme -d relay.example.com
sudo certbot certonly --webroot -w /var/www/acme -d watch.example.com
sudo certbot certificates
~~~

Use the reported certificate and key paths in the HTTPS virtual hosts. Common paths are `/etc/letsencrypt/live/relay.example.com/fullchain.pem` and `privkey.pem`, but certificate names can have suffixes; use the actual output. Never make private keys world-readable. Verify the full configuration before enabling/reloading the HTTPS blocks from the [reverse proxy guide](reverse-proxy.md). Keep the challenge route available for scheduled renewal.

For a private LAN/VPN host using DNS-01 instead, follow the appropriate [Certbot DNS plugin instructions](https://eff-certbot.readthedocs.io/en/stable/using.html#dns-plugins). Use the DNS provider's verified API instructions. A manually entered TXT record without an automated hook will not provide unattended renewal. Keep DNS API credentials private, use narrowly scoped tokens, and test renewal.

## Renew automatically

Most Certbot installation methods already provide a scheduled renewal task, such as a systemd timer or cron job. Check before creating another one:

~~~bash
systemctl list-timers --all | grep -i certbot
sudo grep -R 'certbot.*renew' /etc/crontab /etc/cron.d /etc/cron.daily 2>/dev/null
sudo certbot renew --dry-run
~~~

The dry run tests renewal against a staging service. It does not intentionally replace the active certificates. Check every configured certificate's result. Inspect your installation's timer/service name and official instructions; if it provides `certbot.timer` but it is disabled, enable that existing unit:

~~~bash
sudo systemctl enable --now certbot.timer
systemctl list-timers certbot.timer
~~~

Some packaged or snap installations use different timer names. Do not invent a timer or schedule a second cron task when renewals are already automated.

### Cron fallback (only if needed)

If there is genuinely no automatic renewal task, create a root-owned file such as `/etc/cron.d/certbot-renew-local`. Choose a time offset appropriate for your host so renewal attempts are spread out. Example system cron entry (verify the binary path with `command -v certbot`):

~~~cron
# Check twice a day; Certbot renews only certificates due for renewal.
17 3,15 * * * root /usr/bin/certbot renew -q
~~~

Keep the file readable by root and not writable by other users (0644 or stricter according to OS requirements), ensure the cron service is running, and monitor errors. On systems using root's personal crontab rather than /etc/cron.d, omit the root username field. Prefer the bundled renewal schedule when available. Avoid forced renewal on every run; unnecessary requests can hit CA rate limits.

### Reload the web server after a successful renewal

A web server may need to reload the renewed key and certificate from disk. Certbot's deploy hook executes after successful renewal. With webroot/certonly certificates, configure the appropriate executable hook, especially if the installer does not already reload the service. Example `/etc/letsencrypt/renewal-hooks/deploy/reload-webserver.sh`:

~~~bash
#!/bin/sh
set -eu
PATH=/usr/sbin:/usr/bin:/sbin:/bin
# Choose ONE web server installed on this machine.
nginx -t
systemctl reload nginx
~~~

For Apache replace the final two commands with `apachectl configtest` and `systemctl reload apache2` (service names differ across distributions). For lighttpd or other services, verify and use the appropriate service-specific configuration check and reload action. Keep the hook root-owned, not writable by other users, and executable. Do not create duplicate reload hooks if the installer already handles them.

~~~bash
sudo chmod 755 /etc/letsencrypt/renewal-hooks/deploy/reload-webserver.sh
sudo certbot renew --dry-run
~~~

The ordinary dry run does not execute deploy hooks by default; test the hook or use Certbot's documented `--run-deploy-hooks` with a dry run during a maintenance window, after verifying that reloading will not interrupt a critical broadcast. Avoid stopping the server unnecessarily.

## Caddy and managed HTTPS

Caddy's [automatic HTTPS](https://caddyserver.com/docs/automatic-https) can issue and renew certificates using public ACME authorities such as Let's Encrypt. Use the real hostname in the Caddyfile, make its persistent certificate storage writable by the service, and meet the selected challenge requirements. Do not run a separate Certbot cron job for Caddy-managed certificates. A Caddy local CA can secure a private hostname, but the root certificate must be installed and trusted on each intended phone or computer. Do not dismiss certificate warnings to enable your phone's camera.

For managed hosting or other proxies, follow that platform's ACME configuration and renewal instructions. If a CDN terminates HTTPS at its edge, ensure the connection to your actual origin is also appropriately secured and authenticated.

## Monitor and verify

- Confirm both Relay and the viewer show a trusted certificate matching their actual hosts. A public certificate for your viewer does not automatically secure a different media origin.
- Check renewal service logs or cron mail, Certbot's reported expiration dates and the actual certificate served. Investigate failed renewals promptly.
- As a quick inspection from another machine (this prints issuer and dates, not a complete certificate-trust test):

~~~bash
openssl s_client -connect relay.example.com:443 -servername relay.example.com </dev/null 2>/dev/null | openssl x509 -noout -issuer -dates
~~~

- Recheck the mobile WSS connection, HLS playback and captions after server changes. Keep backups of relevant configuration and certificate account/renewal data securely.
- Never upload private keys or ACME credentials to static websites, GitHub, the Wiki or viewer ZIPs.

Official resources: [Let's Encrypt documentation](https://letsencrypt.org/docs/) · [Challenge types](https://letsencrypt.org/docs/challenge-types/) · [Certbot installation instructions](https://certbot.eff.org/instructions) · [Certbot automated renewals](https://eff-certbot.readthedocs.io/en/stable/using.html#automated-renewals) · [Certbot renewal hooks](https://eff-certbot.readthedocs.io/en/stable/using.html#renewing-certificates) · [Caddy automatic HTTPS](https://caddyserver.com/docs/automatic-https).

[Web server examples](reverse-proxy.md) · [Host your own live player](own-website.md)
