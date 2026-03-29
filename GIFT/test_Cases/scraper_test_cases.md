# Scraper Test Cases

Scope: scraper.py

## Functional

### TC-SCR-001: Missing input file
- **Preconditions:** urls.csv does not exist at /app/urls.csv
- **Steps:** Run the container
- **Expected:** Script prints error about missing input file and exits gracefully (no crash)

### TC-SCR-002: Empty input file
- **Preconditions:** urls.csv exists but is empty
- **Steps:** Run the container
- **Expected:** No scraping occurs; no exceptions; log file remains unchanged or only startup entries

### TC-SCR-003: Whitespace-only rows
- **Preconditions:** urls.csv contains blank lines and whitespace-only rows
- **Steps:** Run the container
- **Expected:** Blank rows are skipped without errors

### TC-SCR-003B: Commented rows
- **Preconditions:** urls.csv contains lines starting with # (comments)
- **Steps:** Run the container
- **Expected:** Commented rows are skipped without errors

### TC-SCR-003C: Whitespace around URLs
- **Preconditions:** urls.csv has URLs with leading/trailing spaces
- **Steps:** Run the container
- **Expected:** URLs are trimmed and processed normally

### TC-SCR-004: Invalid URL format
- **Preconditions:** urls.csv includes invalid URLs (e.g., "ht!tp://bad")
- **Steps:** Run the container
- **Expected:** Each invalid URL is logged as failed; processing continues for other URLs

### TC-SCR-004B: robots.txt disallow
- **Preconditions:** robots.txt disallows the target URL for the current user-agent
- **Steps:** Run the container
- **Expected:** URL is skipped and logged as disallowed

### TC-SCR-004C: robots.txt missing/unreachable
- **Preconditions:** robots.txt is missing or unreachable
- **Steps:** Run the container
- **Expected:** Scraper allows the URL and continues

### TC-SCR-004D: robots.txt cache TTL
- **Preconditions:** robots.txt cached; TTL not expired
- **Steps:** Scrape multiple URLs on same domain within TTL window
- **Expected:** robots.txt is not refetched; cached rules used

### TC-SCR-004E: robots.txt cache expiry
- **Preconditions:** robots.txt cached; TTL expired
- **Steps:** Scrape a URL on the same domain after TTL
- **Expected:** robots.txt is refetched and cache refreshed

### TC-SCR-005: Duplicate URLs
- **Preconditions:** urls.csv contains the same URL multiple times
- **Steps:** Run the container
- **Expected:** First scrape saves file; subsequent duplicates are skipped due to file existence

### TC-SCR-006: Root domain URL
- **Preconditions:** urls.csv contains https://example.com
- **Steps:** Run the container
- **Expected:** File is stored as /app/data/example_com/index.html

### TC-SCR-007: Trailing slash path
- **Preconditions:** urls.csv contains https://example.com/docs/
- **Steps:** Run the container
- **Expected:** Saved file path uses last segment ("docs") and ends with .html (no suffix)

### TC-SCR-008: Query string in URL
- **Preconditions:** urls.csv contains https://example.com/page?x=1
- **Steps:** Run the container
- **Expected:** File name includes a unique suffix to avoid collisions; content downloads successfully

### TC-SCR-008B: Fragment in URL
- **Preconditions:** urls.csv contains https://example.com/page#section
- **Steps:** Run the container
- **Expected:** File name includes a unique suffix to avoid collisions; content downloads successfully

### TC-SCR-008C: Query/fragment unique storage
- **Preconditions:** urls.csv contains https://example.com/page?x=1 and https://example.com/page?x=2
- **Steps:** Run the container
- **Expected:** Files are stored with unique suffixes to avoid collisions

### TC-SCR-009: URL with no path but with query
- **Preconditions:** urls.csv contains https://example.com/?x=1
- **Steps:** Run the container
- **Expected:** Saved as index.html; query ignored

### TC-SCR-010: Very long path
- **Preconditions:** urls.csv contains a URL with long nested paths
- **Steps:** Run the container
- **Expected:** Directory hierarchy is created; file saved; no path errors on Linux

### TC-SCR-011: Non-HTML content
- **Preconditions:** urls.csv contains a URL that returns binary data
- **Steps:** Run the container
- **Expected:** Content is still saved; BeautifulSoup prettify may modify output; no crash

### TC-SCR-011B: Large response
- **Preconditions:** urls.csv contains a URL that returns a very large response (e.g., >50MB)
- **Steps:** Run the container
- **Expected:** Response is saved without memory errors; process continues

### TC-SCR-011C: Large HTML exceeds limit
- **Preconditions:** URL returns HTML larger than MAX_HTML_BYTES
- **Steps:** Run the container
- **Expected:** HTML is saved as raw stream (no prettify) to avoid memory pressure

### TC-SCR-012: HTTP 404
- **Preconditions:** urls.csv includes a URL that returns 404
- **Steps:** Run the container
- **Expected:** Request raises; failure logged; script continues

### TC-SCR-012B: HTTP 429/503 rate limiting
- **Preconditions:** urls.csv includes a URL returning 429 or 503
- **Steps:** Run the container
- **Expected:** Request retries with backoff; final outcome logged

### TC-SCR-013: Slow response
- **Preconditions:** URL responds after >30s but <60s
- **Steps:** Run the container
- **Expected:** Request completes within 60s timeout; file saved

### TC-SCR-013B: Domain crawl delay respected
- **Preconditions:** robots.txt specifies Crawl-delay or CRAWL_DELAY_DEFAULT > 0
- **Steps:** Scrape multiple URLs on same domain in sequence
- **Expected:** Requests are spaced by the configured delay

### TC-SCR-014: Timeout
- **Preconditions:** URL never responds (hangs >60s)
- **Steps:** Run the container
- **Expected:** Request times out; failure logged; processing continues

### TC-SCR-014B: DNS resolution failure
- **Preconditions:** urls.csv includes a non-resolvable domain
- **Steps:** Run the container
- **Expected:** Failure logged; processing continues

## Tor Control / Rotation

### TC-SCR-015: Tor control port not ready
- **Preconditions:** Tor service is slow to start
- **Steps:** Run the container
- **Expected:** Script retries up to 15 times, then proceeds with scraping even if controller is None

### TC-SCR-016: Control port auth fails
- **Preconditions:** Control port password mismatch
- **Steps:** Run the container
- **Expected:** Bootstrap monitoring prints errors; scraping still starts; rotation attempts may fail and retry

### TC-SCR-017: Rotation success
- **Preconditions:** Tor control port accessible and authenticated
- **Steps:** Process a random number of successes between ROTATE_MIN and ROTATE_MAX
- **Expected:** `Signal.NEWNYM` is sent; new IP fetched; success logged

### TC-SCR-017B: User-agent rotates with IP
- **Preconditions:** User_Agents.json has multiple entries
- **Steps:** Trigger an IP rotation
- **Expected:** User-agent changes after rotation and is used for subsequent requests

### TC-SCR-018: Rotation failures then fallback
- **Preconditions:** Control port intermittently fails
- **Steps:** Force 5 rotation attempts to fail
- **Expected:** Logs each failure; returns current IP at the end

## File/IO

### TC-SCR-019: Data directory not writable
- **Preconditions:** /app/data is read-only
- **Steps:** Run the container
- **Expected:** Write failures logged; script continues for next URLs

### TC-SCR-019B: Disk full
- **Preconditions:** /app/data disk is full
- **Steps:** Run the container and attempt to write a file
- **Expected:** Failure logged; script continues or exits gracefully

### TC-SCR-020: Log file not writable
- **Preconditions:** /app/scraper.log is read-only
- **Steps:** Trigger a log write
- **Expected:** Permission error handled; warning printed; script continues

### TC-SCR-020B: Log directory missing
- **Preconditions:** /app/ does not allow log file creation or log directory missing
- **Steps:** Trigger a log write
- **Expected:** Permission error handled; warning printed; script continues

## Resilience

### TC-SCR-021: Unexpected exception in scrape_url
- **Preconditions:** Inject a bad response object or raise in BeautifulSoup
- **Steps:** Run the container
- **Expected:** Error logged; script continues

### TC-SCR-022: Non-HTTP URL scheme
- **Preconditions:** urls.csv includes file:// or ftp:// URLs
- **Steps:** Run the container
- **Expected:** URL is rejected or logged as failed; processing continues

### TC-SCR-023: URL normalization collisions
- **Preconditions:** urls.csv includes https://example.com/page and https://example.com/page/
- **Steps:** Run the container
- **Expected:** Stored to the same file path; second request is skipped if file exists

### TC-SCR-024: Proxy-only enforcement
- **Preconditions:** Host has direct internet access but Tor is down
- **Steps:** Run the container and attempt a request
- **Expected:** Requests fail via proxy; no direct outbound requests succeed

### TC-SCR-025: Unsafe TOR_PROXY config
- **Preconditions:** TOR_PROXY env is empty or uses socks5:// (not socks5h://)
- **Steps:** Run the container
- **Expected:** Script exits with a critical error to prevent IP/DNS leakage

## Concurrency

### TC-SCR-026: Multi-worker distribution
- **Preconditions:** WORKERS > 1 and urls.csv contains multiple URLs
- **Steps:** Run the container
- **Expected:** Each URL is processed once; no duplicates; files are created once

### TC-SCR-027: Global rotation with workers
- **Preconditions:** WORKERS > 1 and rotation threshold reached
- **Steps:** Run the container
- **Expected:** Single rotation event updates IP and user-agent for all workers

### TC-SCR-028: Shared domain crawl delay
- **Preconditions:** WORKERS > 1 and crawl delay enabled
- **Steps:** Scrape multiple URLs from the same domain concurrently
- **Expected:** Requests respect the shared per-domain delay
