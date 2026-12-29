# Web servers, reverse proxies and WebSockets

A reverse proxy is a web server that receives requests for your domain and passes them to another application. With UbunCast, it can accept HTTPS connections, forward the Relay website and mobile broadcaster, and serve your exported audience player independently. Relay can remain on the same machine's private loopback HTTP listener (`127.0.0.1:8788` by default).

Use your own Linux computer, a LAN or VPN host, a VPS or a dedicated server. There is no required hosting provider. Nginx, Apache, Caddy and other appropriately configured HTTP reverse proxies can be used.

## Understand the traffic

| Route or port | Where it goes |
| --- | --- |
| HTTPS / | Relay administrator website and ordinary HTTP requests. |
| HTTPS /broadcast/ | Phone camera/microphone publisher page. |
| WSS /api/mobile/socket | The live phone media connection. WebSocket upgrade must reach Relay. |
| HTTPS /api/desktop-recording/ | Authorized Desktop pairing/recording requests and original mobile feed. Keep credentials intact and access restricted. |
| HTTPS /media/ | HLS status, playlists, captions and live media in local delivery mode. |
| Separate viewer website | Static files extracted from the viewer ZIP; its browser requests the configured media origin. |
| Native RTMP TCP 1935 (default) | The Studio/native publisher connects to Relay's separate RTMP receiver; not HTTP or WebSocket. |

The browser phone broadcaster signs in over HTTPS, then upgrades the connection at `/api/mobile/socket` to a secure WebSocket (WSS) when you tap Go live. This allows ongoing two-way communication, including incoming camera and microphone media. A dashboard that loads correctly does not prove that live publishing works.

## Prepare the server

These are **illustrative complete site configurations**, not live changes or a production hardened deployment. They assume one reverse proxy on the same machine as Relay, directly receiving clients, and the example HTTPS origin `https://relay.example.com`. Replace all domains, certificate file paths, directories, ports and network ranges. Use **one** of the web servers, not all of them on port 443 simultaneously. Follow the [TLS and renewal guide](tls-certificates.md) before enabling HTTPS configuration that references certificate files.

- Keep Relay's web listener on loopback; run it with the matching public origin: `./run.sh serve --public-url https://relay.example.com`. Do not expose port 8788 directly.
- In Relay **Mobile input**, enable mobile publishing, choose a distinct publishing password, and trust only the proxy address actually connecting to Relay, normally `127.0.0.1/32`. Configure permitted publisher networks separately.
- The examples restrict the full Relay site to example trusted LAN/VPN ranges (192.168.1.0/24 and 10.66.0.0/24) and loopback. Adjust to your actual client networks. A phone on mobile data outside those networks will need the VPN or another deliberately authorized network.
- Keep Relay's administrator and publishing authentication. Never treat a proxy, a hidden URL or CORS as a substitute for authentication and network policy. Expose audience media only if intended.
- A single edge proxy must discard client-supplied forwarding claims and send a reliable source address on both ordinary requests and the WebSocket handshake. Preserve the original Host and Origin, cookies, and authorization. Relay rejects ambiguous forwarding headers. A CDN or second proxy needs an explicitly verified client-IP chain; do not use these single-edge examples unchanged behind one.

## Nginx: complete example

The following belongs inside the existing Nginx `http` context (commonly included from a site configuration). Define the map once. The first virtual host redirects HTTP, the second forwards the entire private Relay site and its socket/recording routes. The third HTTPS virtual host serves a separate static viewer. Certificate files must exist before using those TLS blocks.

~~~nginx
map $http_upgrade $ubuncast_connection {
    default upgrade;
    ''      close;
}

server {
    listen 80;
    server_name relay.example.com;
    return 301 https://relay.example.com$request_uri;
}

server {
    listen 80;
    server_name watch.example.com;
    return 301 https://watch.example.com$request_uri;
}

server {
    listen 443 ssl;
    server_name relay.example.com;

    ssl_certificate /etc/letsencrypt/live/relay.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/relay.example.com/privkey.pem;

    # Private by default: replace with your actual LAN/VPN networks.
    allow 127.0.0.1;
    allow 192.168.1.0/24;
    allow 10.66.0.0/24;
    deny all;

    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header Forwarded "";
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $ubuncast_connection;
    proxy_cache off;

    location = /api/mobile/socket {
        proxy_pass http://127.0.0.1:8788;
        proxy_buffering off;
        proxy_read_timeout 75s;
        proxy_send_timeout 75s;
    }

    location ^~ /api/desktop-recording/ {
        proxy_pass http://127.0.0.1:8788;
        proxy_buffering off;
        proxy_read_timeout 20s;
    }

    location ^~ /media/ {
        # To intentionally publish local HLS only, replace the
        # inherited allowlist for this location with: allow all;
        proxy_pass http://127.0.0.1:8788;
    }

    location / {
        proxy_pass http://127.0.0.1:8788;
    }
}

server {
    listen 443 ssl;
    server_name watch.example.com;

    ssl_certificate /etc/letsencrypt/live/watch.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/watch.example.com/privkey.pem;

    root /srv/ubuncast-viewer;
    index index.html;
    autoindex off;

    # Add the same allow/deny network policy if this viewer is private.
    location = /viewer-config.json {
        add_header Cache-Control "no-store" always;
    }

    location / {
        try_files $uri $uri/ =404;
    }
}
~~~

Extract the viewer ZIP into `/srv/ubuncast-viewer` before enabling the watch site. Nginx passes the incoming Authorization header by default; do not strip it from the Desktop recording route. All the proxy locations inherit the server-level forwarding headers; if you override a proxy header in a location, ensure the full required header set remains effective.

Check and reload on a typical systemd Linux installation:

~~~bash
sudo nginx -t
sudo systemctl reload nginx
~~~

For an existing working HTTPS site, merge the socket and desktop recording locations rather than replacing the entire configuration. The official [UbunCast Nginx snippet](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/deploy/nginx-mobile.conf.example) uses the same ports and timeouts. See [Nginx WebSocket proxying](https://nginx.org/en/docs/http/websocket.html) and [proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html).

## Apache: complete example

Use Apache HTTP Server 2.4.47 or later with `mod_proxy_http` WebSocket upgrade support. On Debian/Ubuntu, the relevant modules are proxy, proxy_http, ssl and headers. On another distribution, consult its module configuration. A separate WebSocket tunnel module is not necessary for this modern HTTP upgrade example.

~~~bash
sudo a2enmod proxy proxy_http ssl headers
~~~

Example site configuration (merge with existing SSL virtual hosts, do not duplicate active listeners):

~~~apache
<VirtualHost *:80>
    ServerName relay.example.com
    Redirect permanent / https://relay.example.com/
</VirtualHost>

<VirtualHost *:80>
    ServerName watch.example.com
    Redirect permanent / https://watch.example.com/
</VirtualHost>

<VirtualHost *:443>
    ServerName relay.example.com
    SSLEngine on
    SSLCertificateFile /etc/letsencrypt/live/relay.example.com/fullchain.pem
    SSLCertificateKeyFile /etc/letsencrypt/live/relay.example.com/privkey.pem

    ProxyRequests Off
    ProxyPreserveHost On

    # Direct edge only. Discard incoming client-supplied claims.
    RequestHeader unset Forwarded early
    RequestHeader unset X-Forwarded-For early
    RequestHeader unset X-Forwarded-Host early
    RequestHeader set X-Forwarded-Proto "https"
    ProxyAddHeaders On

    <Location "/">
        Require ip 127.0.0.1 192.168.1.0/24 10.66.0.0/24
    </Location>

    # Optional: only for intended public local HLS delivery.
    # <Location "/media/">
    #     Require all granted
    # </Location>

    # Specific paths MUST precede the catch-all ProxyPass.
    ProxyPass "/api/mobile/socket" "http://127.0.0.1:8788/api/mobile/socket" upgrade=websocket timeout=75
    ProxyPass "/api/desktop-recording/" "http://127.0.0.1:8788/api/desktop-recording/" timeout=20
    ProxyPass "/" "http://127.0.0.1:8788/"
    ProxyPassReverse "/" "http://127.0.0.1:8788/"
</VirtualHost>

<VirtualHost *:443>
    ServerName watch.example.com
    SSLEngine on
    SSLCertificateFile /etc/letsencrypt/live/watch.example.com/fullchain.pem
    SSLCertificateKeyFile /etc/letsencrypt/live/watch.example.com/privkey.pem

    DocumentRoot /srv/ubuncast-viewer
    <Directory "/srv/ubuncast-viewer">
        Options -Indexes
        AllowOverride None
        Require all granted
        DirectoryIndex index.html
    </Directory>

    <Files "viewer-config.json">
        Header always set Cache-Control "no-store"
    </Files>
</VirtualHost>
~~~

Replace the viewer's `Require all granted` with the intended LAN/VPN allowlist for private playback. Apache adds the immediate real client IP to X-Forwarded-For after removing the untrusted incoming claim in this single-edge example. Keep Authorization intact; do not enable caching or response transformation for the Desktop feed or mobile socket.

On a typical Debian/Ubuntu installation, enable the site with `a2ensite` if necessary, then check and reload:

~~~bash
sudo apachectl configtest
sudo systemctl reload apache2
~~~

See [UbunCast's Apache snippet](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/deploy/apache-mobile.conf.example) and [Apache ProxyPass and WebSocket upgrades](https://httpd.apache.org/docs/2.4/mod/mod_proxy.html#proxypass). Older Apache releases use different WebSocket configuration; update or follow the applicable [mod_proxy_wstunnel documentation](https://httpd.apache.org/docs/2.4/mod/mod_proxy_wstunnel.html).

## Caddy: complete example

The repository includes a [Caddyfile example](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/deploy/Caddyfile.example). Caddy handles ordinary HTTP requests and WebSocket upgrades automatically. The following variation restricts the Relay site's access by default, serves an independent static viewer, and lets Caddy manage HTTPS for valid public domain names.

~~~caddy
relay.example.com {
    @outside {
        not remote_ip 127.0.0.1/32 192.168.1.0/24 10.66.0.0/24
    }
    respond @outside 403

    reverse_proxy 127.0.0.1:8788 {
        header_up -Forwarded
    }
}

watch.example.com {
    root * /srv/ubuncast-viewer
    header /viewer-config.json Cache-Control "no-store"
    file_server
}
~~~

For a private viewer, restrict its site to your intended networks as well. For public direct HLS, use a dedicated `handle /media/*` block to proxy the intended media, and a fallback `handle` block containing the private network restriction and proxy for all other paths. Preserve the same forwarding-header policy on both. Confirm only intended media is exposed; keep other Relay paths restricted. Use the [Caddy reverse_proxy documentation](https://caddyserver.com/docs/caddyfile/directives/reverse_proxy) for advanced routing and trusted proxy handling. Its default forwarding policy ignores untrusted incoming X-Forwarded-* claims on a direct edge.

Validate and reload a typical packaged service:

~~~bash
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
sudo systemctl reload caddy
~~~

Standard automatic HTTPS normally obtains and renews certificates without Certbot. See [certificate management](tls-certificates.md#caddy-and-managed-https).

## lighttpd and other web servers

lighttpd is an alternative lightweight HTTP server and static web host. Recent lighttpd versions support WebSocket reverse proxying through **mod_proxy**; WebSocket support in that module was introduced in 1.4.46. The documented switch is:

~~~lighttpd
# Fragment for an existing mod_proxy configuration.
proxy.header += ("upgrade" => "enable")
~~~

Use `mod_proxy` with the Relay's HTTP backend at 127.0.0.1:8788, not `mod_wstunnel` as a raw WebSocket endpoint. Configure the actual HTTPS virtual host, private access rules, preserved Host, sanitized single X-Forwarded-For and no conflicting Forwarded header. Do not assume the defaults meet Relay's strict client-address checks. This is a starting reference, not a complete validated lighttpd Relay configuration. For static viewer hosting, serve the complete extracted directory from the intended virtual host. See [lighttpd WebSocket documentation](https://redmine.lighttpd.net/projects/lighttpd/wiki/WebSockets) and [mod_proxy](https://redmine.lighttpd.net/projects/lighttpd/wiki/mod_proxy).

Other possible infrastructure:

- [Traefik](https://doc.traefik.io/traefik/expose/overview/): HTTP router with WebSocket upgrade support, particularly useful for container deployments. Configure TLS, restrictions and trusted forwarding headers.
- [HAProxy](https://www.haproxy.com/documentation/haproxy-configuration-tutorials/protocol-support/websocket/): HTTP reverse proxy/load balancer with WebSocket tunnel timeouts. Apply the Relay routes and real client-address policy. Do not assume running multiple Relay processes is a shared broadcast cluster.
- A managed CDN or HTTPS tunnel may support WebSockets, but its upstream connections, timeout policy, streaming restrictions, trusted client-address chain and access controls need separate review. Native RTMP uses its own TCP receiver and is not automatically forwarded by an HTTP proxy.

You may also host the player on any ordinary static web server (including a different provider), independent of the proxy terminating the Relay site.

## Test the whole route

1. Confirm your server's configuration test succeeds. Check the trusted HTTPS certificate and ordinary dashboard/publisher page from an authorized device. Confirm unauthorized devices cannot reach private controls.
2. Open the phone at `https://relay.example.com/broadcast/`, sign in, grant permission, and tap Go live. In browser developer tools, inspect the WebSocket request to `/api/mobile/socket`; a successful HTTP/1.1 upgrade normally reports 101 Switching Protocols.
3. If the connection fails, inspect Relay **Activity & account** and the proxy error log. A 403 can indicate origin, network or authentication policy; 502/504 can indicate a backend connection or timeout problem. Never bypass certificate checks or network restrictions to make a test pass.
4. Test actual audio/video delivery, CC and an authorized Desktop recording request, not just the WebSocket handshake. Verify the viewer's actual origin and HLS/status URLs. When local delivery is private, all clients need the appropriate LAN/VPN access.
5. If opening `/media/` to public viewers, explicitly verify ONLY the intended media becomes reachable, not administrative APIs, archive downloads or publisher/recording controls. Keep viewer statistics off unless separately reachable on purpose. Do not cache live playlists, status or error responses; leave the media and status access policy consistent.

The proxy examples are based on the repository deployment documentation and upstream server manuals. They have not been executed against installed proxy servers or real phones in this wiki preview; validate and test them in your actual deployment before use.

[Host your own viewer](own-website.md) · [SSL/TLS and Let’s Encrypt renewal](tls-certificates.md) · [Mobile broadcaster troubleshooting](https://github.com/snick512/UbunCast/blob/main/ubuncast-relay/relay/broadcaster/README.md#if-the-secure-media-connection-fails)
