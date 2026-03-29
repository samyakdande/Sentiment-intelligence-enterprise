# Dockerfile Test Cases

Scope: Dockerfile

## Build

### TC-DOC-001: Build succeeds
- **Steps:** Build image from Dockerfile
- **Expected:** Image builds without errors; dependencies installed

### TC-DOC-002: Tor config applied
- **Steps:** Build and inspect /etc/tor/torrc in container
- **Expected:** SocksPort, ControlPort, and CookieAuthentication are present

### TC-DOC-003: Non-root user permissions
- **Steps:** Run container, check `id` and write to /app/data
- **Expected:** User is debian-tor; /app/data is writable

### TC-DOC-004: Tor starts and listens
- **Steps:** Start container, check listening ports
- **Expected:** Tor listens on 9050 (Socks) and 9051 (Control)

### TC-DOC-005: Entrypoint CMD execution
- **Steps:** Run container
- **Expected:** Tor starts and scraper.py executes in same container lifecycle

### TC-DOC-005B: Tor readiness before scraper
- **Steps:** Run container and tail logs during startup
- **Expected:** Tor reports listening/bootstrapped before scraper attempts control connection

## Edge

### TC-DOC-006: Control password mismatch
- **Steps:** Change control password in code only; rebuild
- **Expected:** Control auth fails; scraper still runs, rotation logs failures

### TC-DOC-007: Tor data dir permissions
- **Steps:** Remove chown line and rebuild
- **Expected:** Tor fails to start due to permission errors

### TC-DOC-008: SocksPort bound to localhost
- **Steps:** Inspect /etc/tor/torrc
- **Expected:** SocksPort is bound to 127.0.0.1 to avoid open proxy exposure

### TC-DOC-010: Cookie auth readable
- **Steps:** Inspect /etc/tor/torrc and run container as debian-tor
- **Expected:** CookieAuthFileGroupReadable is set; scraper can authenticate without a password

### TC-DOC-009: Healthcheck behavior (if added)
- **Steps:** Add healthcheck that validates Tor port; run container
- **Expected:** Healthcheck reports healthy once Tor is ready
