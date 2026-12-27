# Captive Portal

See [Captive Portal Administration](https://wiki.iiab.io/go/FAQ#Captive_Portal_Administration:_What_tips_&_tricks_exist%3F) in the IIAB FAQ.

## Theory of Operation

Most operating systems detect a captive portal with an HTTP connectivity probe. HTTPS interception can trigger a man-in-the-middle warning, so IIAB answers only HTTP probes.

Each operating system sends an initial HTTP probe to one of its own websites to test Internet access. The IIAB captive portal uses the hostname list in `checkurls` and redirects those probe requests to the IIAB server, which forwards them to the IIAB homepage.

The portal is active with these settings:

```yaml
captiveportal_enabled: True
iiab_gateway_enabled: False
```

While the portal is active:

- Probe hostnames resolve to `captiveportal_probe_ip` (`198.51.100.1` by default), an unroutable TEST-NET-2 address from RFC 5737.
- External LAN TCP port 80 traffic redirects to the IIAB server. This includes clients such as Samsung devices that resolve probes with their own DNS. Destinations in the configured LAN subnet are excluded, so local HTTP services stay reachable.
- Other hostnames resolve to the IIAB LAN address, so URLs such as `http://a` and unknown OEM probes reach the portal. `/etc/hosts.dnsmasq` entries and DHCP leases keep their addresses, `localhost` stays on `127.0.0.1`, and names in the IIAB domain (`.lan` by default) resolve locally.
- The role renders `capture-dnsmasq.j2` to `/etc/iiab/captiveportal-dnsmasq`. `iiab-gen-iptables` copies it to `/etc/dnsmasq.d/capture` and removes it under the same condition as the port-80 redirect, so DNS diversion and the redirect change together.

When the portal is inactive, `iiab-gen-iptables` removes the generated dnsmasq fragment.

The normal IIAB NGINX server handles the configured LAN IP, the host's own IPv4 addresses, and local aliases (`box.lan` and `box.local`) before the captive portal default server. This lets `http://<lan-ip>/`, `http://<wan-ip>/`, and mDNS clients reach IIAB without the canonical FQDN, while external IPv4 literals such as `http://1.1.1.1` go to the portal. Port-80 DNAT preserves the `Host` header, so matching every IPv4 literal would serve the menu and skip the portal. When the portal is disabled, the normal server matches any IPv4 literal.

`box.lan` is the canonical DNS name. `box.local` comes from mDNS/Avahi, and the portal's dnsmasq catch-all resolves it while the portal is active. The normal server also proxies `/captive_splash` and `/iiab_banner6.png` to the portal, so the splash is available without HSTS at the LAN address and canonical names (for example `http://10.10.10.10/captive_splash` and `http://box.lan/captive_splash`).

## Components

The role uses these files:

1. `checkurls` -- source list of URLs that at least one operating system uses for connectivity probes.
1. `capture.conf.j2` -- NGINX default server for unmatched probe requests.
1. `captiveportal-nginx.conf.j2` -- splash locations installed in NGINX `conf.d` so the normal server serves them on the LAN address and canonical names.
1. `capture-dnsmasq.j2` -- dnsmasq diversion rendered from the `checkurls` list to `/etc/iiab/captiveportal-dnsmasq` and activated as `/etc/dnsmasq.d/capture` by `iiab-gen-iptables`.
1. `capture_wsgi.py` -- determines the client agent, stores short-lived client state in memory, and responds with redirects for each operating system.
1. `captiveportal-gunicorn.service.j2` -- systemd unit that runs `capture_wsgi.py` with Gunicorn on `/run/captiveportal/gunicorn.sock`.

### Gunicorn Service and Socket

The `captiveportal-gunicorn.service` unit runs Gunicorn as the dynamic user `www-captiveportal` in the web server group (`apache_user`, typically `www-data`). Its socket listens on `/run/captiveportal/gunicorn.sock`, which NGINX can reach through that group, and the generated captive portal NGINX configuration proxies to that socket over HTTP. Running under a separate user prevents the portal from reaching the Admin Console's root command socket.

Gunicorn is installed in `/usr/local/gunicorn` instead of using the distro `python3-gunicorn` package. Debian trixie provides Gunicorn 23.0, which does not support the service's `--no-control-socket` option; Ubuntu 26.04+ provides 25.1 or later. The role therefore requires `gunicorn>=25.1` for consistent behavior on both distributions.

The service uses Gunicorn with one worker and four threads, so client state remains shared in memory across requests. The application writes logs to stderr, which systemd records in the journal. Inspect startup and application errors with:

```bash
sudo journalctl -u captiveportal-gunicorn.service
```

The service stores client state in memory only. Entries expire after 15 minutes without a request, and restarting the service loses all state; there is no client-state database. The splash display timer (8 seconds) starts only when the shared splash page is served. The unconditional allow timer completes a client 12 seconds after its first request, so clients that never open the splash page still pass.

When `capture_wsgi.py` runs directly for debugging, it listens on TCP port `9090` by default. Override the port with `--port` or `CAPTIVE_PORTAL_PORT`; the command-line flag takes precedence. The systemd service does not use TCP.

Set `captiveportal_log_probes: True` to log each probe URL at INFO level. Each entry contains the probe host, path, and query string in the Gunicorn journal:

```bash
sudo journalctl -u captiveportal-gunicorn.service
```

When the portal is active, the same setting also logs external LAN HTTP requests before redirection. These kernel firewall messages use the `WWW-ATTEMPT:` prefix:

```bash
sudo dmesg | grep 'WWW-ATTEMPT:'
```

IIAB does not advertise RFC 8910 Captive Portal API discovery. DHCP option 114 requires an HTTPS URL with a certificate the client trusts, and IIAB does not provide one for this portal. Discovery therefore relies on HTTP probes.

Apple and Android clients see one shared informational splash page, as in Nodogsplash's pre-authentication flow. Desktop probes (Windows/NCSI, Firefox, and Linux) first redirect to that splash page, then to the configured IIAB homepage after the grace period. The page states that the network provides offline access.

The splash page lists manual IIAB addresses (`http://box.lan` and `http://box.local` with the default `iiab_hostname: box`) as large text that users can select or tap to copy. Both names resolve to the IIAB server while the portal is active (see `capture-dnsmasq.j2`). This helps clients that cannot resolve the FQDN through mDNS. `captiveportal_alt_hostnames` defaults to `{{ iiab_hostname }}.local`, the name Avahi advertises; the client must support mDNS.

The splash page refreshes after 8 seconds on desktop clients so the captive portal backend can return the final `302` to the IIAB homepage. Apple desktop clients can close the window; mobile clients can close the page. After 8 seconds of display, every client completes automatically, even if the page was closed. Clients that never open the splash page complete 12 seconds after their first request. Apple clients receive Apple's `Success` response on their next connectivity probe, and Android clients receive the no-content response their connectivity check expects. As in Nodogsplash, a repeated pre-authentication request keeps the client in the splash flow, and completion changes only that client's subsequent probe responses. Web pages cannot reliably close the operating system's sign-in window.

Probe redirects point to `http://<lan-ip>/captive_splash`, not to a relative path on the probe hostname. Several probe hostnames are HSTS-preloaded (for example `fedoraproject.org`), so a browser that upgrades `http://<probe-host>/captive_splash` to HTTPS never reaches the portal. The LAN address is reachable from every LAN client and is not HSTS. The normal NGINX server proxies `/captive_splash` and `/iiab_banner6.png` to the portal, so `http://box.lan/captive_splash` and `http://<lan-ip>/captive_splash` are reliable manual splash URLs.

macOS Safari handles `captive.apple.com` silently even when the URL is typed manually, so it can fail to show a sign-in window. On macOS, open `http://box.local` (mDNS) or `http://box` in a regular browser. GNOME's portal check fetches `http://fedoraproject.org/static/hotspot.txt`; the portal treats it like the other probes instead of returning homepage HTML that can leave the embedded browser hanging.

### Curl Integration Test

Run the integration test on the IIAB host while the portal is enabled:

```bash
bash roles/captiveportal/tests/captiveportal-curl.sh
```

The test sends requests through the local NGINX listener and uses a separate loopback source address for each simulated client, so in-memory client state does not leak between cases. The defaults assume the canonical host is `box.lan`. Override `CAPTIVE_PORTAL_TEST_HOME_URL` and the other `CAPTIVE_PORTAL_TEST_*` variables for a different configuration.

| Variable | Default | Purpose |
| --- | --- | --- |
| `CAPTIVE_PORTAL_TEST_LOCAL_IP` | First address from `hostname -I`, or `127.0.0.1` | Verifies that a host address reaches the normal homepage, not the captive portal default server. |
| `CAPTIVE_PORTAL_TEST_LAN_IP` | `LAN_IP` from `/etc/iiab/iiab.env` | Expected LAN address for splash redirects. |
| `CAPTIVE_PORTAL_TEST_SPLASH_URL` | `http://<lan-ip>/captive_splash` | Expected splash URL. |

Restart `captiveportal-gunicorn.service` before rerunning the test to exercise the pre-authentication splash flow again. Otherwise, a client that completed within the last 15 minutes remains authenticated.

After completion, each recognized connectivity probe receives the success answer its operating system expects instead of a redirect to the splash page:

* Chromium-family browsers (Chrome, Edge, Opera) and their Google/Edge `generate_204` endpoints: `204 No Content`.
* Android vendor probes (`generate_204`, MIUI, Huawei/Honor, Samsung): `204 No Content`.
* Firefox (`detectportal.firefox.com/success.txt`): the literal body `success`.
* Linux desktop checks: Ubuntu and openSUSE receive `204 No Content`; Fedora and KDE receive `OK`; GNOME NetworkManager receives `NetworkManager is online`.
* Windows NCSI (`www.msftncsi.com/ncsi.txt`): the literal body `Microsoft NCSI`; Windows Connect Test (`www.msftconnecttest.com/connecttest.txt`): the literal body `Microsoft Connect Test`.
* iOS/macOS (Apple hosts): the classic HTML `Success` page.

This prevents repeated sign-in prompts and "Limited connection" or "No internet access" warnings while the connection is active. Completion expires after 15 minutes without a request; the next request starts a new portal session. An unknown hostname receives `204 No Content` after completion if its path looks like a probe, for example an unrecognized OEM fork or a client that resolves probes with its own DNS. Some Android versions also perform HTTPS validation, which requires a trusted certificate; IIAB does not intercept it. In offline mode, forwarded external HTTPS connections receive a TCP reset, and local IIAB HTTPS services remain reachable. The portal intercepts only HTTP traffic.

If the portal backend is unavailable, its NGINX server answers probe requests with a `302` to the IIAB homepage, not a `502`. A stopped or wedged Gunicorn instance therefore does not appear to clients as a lack of Internet access.

For direct runs, use `--log-probes` (or `--log-urls`) or set `CAPTIVE_PORTAL_LOG_PROBES=1`. The `--log-file` option writes these entries to a rotating file.

The Admin Console remains a separate socket-activated uWSGI instance, `uwsgi-app@admin-console.service`, on the Unix socket `/run/uwsgi/admin-console.socket`. The Captive Portal's Gunicorn service does not use TCP port `9090`.

## Extending and Debugging

Run `capture_wsgi.py` interactively to expose Python errors. Stop the captive portal service first:

```bash
sudo systemctl stop captiveportal-gunicorn.service
```

Stopping this service does not stop the Admin Console service.

Run `capture_wsgi.py -v --port 9090` in a terminal for debug-level logging. You can also set `CAPTIVE_PORTAL_PORT=9090`. To write a rotating file log during direct debugging, pass `--log-file /tmp/captiveportal.log` or set `CAPTIVE_PORTAL_LOG_FILE=/tmp/captiveportal.log`.

To find probe URLs that the portal does not handle, install tcpdump with the distribution package manager and capture LAN DNS traffic:

```bash
sudo tcpdump -i <lan-interface> -w capture.pcap
```

Open `capture.pcap` in Wireshark and inspect the DNS queries.

## Known Problems

1. Some Android versions perform an HTTPS connectivity check after the captive portal flow. IIAB does not intercept HTTPS, so the check requires a trusted certificate and can still report limited connectivity after the HTTP portal session completes.
2. Browsers with HSTS or HTTPS-First can upgrade a probe URL such as `http://fedoraproject.org/static/hotspot.txt` to HTTPS before the portal answers. The browser then fails with a connection error instead of showing the splash page. This is browser policy, not a portal redirect. Probe redirects use the LAN address (`http://<lan-ip>/captive_splash`) to avoid the upgrade for clients that follow the redirect, but a URL typed directly into a browser is still upgraded. When testing from a browser on an HSTS probe host, use `http://box.lan`, `http://box.local`, or `http://<lan-ip>/captive_splash`.
