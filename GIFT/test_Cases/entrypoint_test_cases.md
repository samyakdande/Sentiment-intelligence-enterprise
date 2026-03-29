# Entrypoint Test Cases

Scope: entrypoint.sh

## Functional

### TC-ENT-001: Tor background start
- **Steps:** Run container with entrypoint.sh
- **Expected:** Tor starts in background; process remains running

### TC-ENT-002: Python runs in foreground
- **Steps:** Run container with entrypoint.sh
- **Expected:** `python scraper.py` runs in foreground and keeps container alive

### TC-ENT-003: Exit behavior
- **Steps:** Make scraper.py exit immediately
- **Expected:** Container exits; Tor process is terminated with container

### TC-ENT-003B: Non-zero exit on fatal error
- **Steps:** Force scraper.py to exit with non-zero code on fatal config error
- **Expected:** Container exits with same non-zero status

## Edge

### TC-ENT-004: Tor fails to start
- **Steps:** Remove tor binary or corrupt torrc
- **Expected:** Tor error in logs; scraper still starts and fails on control port

### TC-ENT-006: Restart resilience
- **Steps:** Restart container multiple times
- **Expected:** Tor and scraper start cleanly each time without leftover state

### TC-ENT-005: Script not executable
- **Steps:** Remove execute permission from entrypoint.sh and set as ENTRYPOINT
- **Expected:** Container fails to start with permission error
