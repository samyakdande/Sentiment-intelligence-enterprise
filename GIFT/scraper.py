"""
Amazon India Luggage – Competitive Intelligence Scraper
========================================================
Keeps the original GIFT infrastructure (Tor, robots.txt, retry, UA rotation)
and adds structured parsing for:
  - Product listings  → data/products.csv
  - Customer reviews  → data/reviews.csv

Flow per brand URL in urls.csv:
  1. Fetch search results page  → parse product cards
  2. For each product ASIN      → fetch product page → parse reviews
  3. Paginate reviews via ?pageNumber=N on the all-reviews URL
"""

import os, csv, time, datetime, requests, random, re, hashlib, json
import urllib.robotparser, multiprocessing as mp
from bs4 import BeautifulSoup
from urllib.parse import urlparse, urljoin, urlencode, parse_qs, urlunparse
from stem import Signal
from stem.control import Controller
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# ── Config ────────────────────────────────────────────────────────────────────
INPUT_FILE              = os.getenv("INPUT_FILE",              "/app/urls.csv")
DATA_DIR                = os.getenv("DATA_DIR",                "/app/data")
LOG_FILE                = os.getenv("LOG_FILE",                "/app/scraper.log")
ROTATE_MIN              = int(os.getenv("ROTATE_MIN",          "5"))
ROTATE_MAX              = int(os.getenv("ROTATE_MAX",          "7"))
REQUEST_TIMEOUT         = int(os.getenv("REQUEST_TIMEOUT",     "60"))
MAX_HTML_BYTES          = int(os.getenv("MAX_HTML_BYTES",      str(5 * 1024 * 1024)))
RETRY_TOTAL             = int(os.getenv("RETRY_TOTAL",         "3"))
RETRY_BACKOFF           = float(os.getenv("RETRY_BACKOFF",     "0.5"))
TOR_PROXY               = os.getenv("TOR_PROXY",               "socks5h://127.0.0.1:9050")
CONTROL_PORT            = int(os.getenv("TOR_CONTROL_PORT",    "9051"))
CONTROL_PASSWORD        = os.getenv("TOR_CONTROL_PASSWORD",    "")
ALLOWED_SCHEMES         = {"http", "https"}
USER_AGENTS_FILE        = os.getenv("USER_AGENTS_FILE",        "/app/User_Agents.json")
ROBOTS_TTL              = int(os.getenv("ROBOTS_TTL",          "3600"))
CRAWL_DELAY_DEFAULT     = float(os.getenv("CRAWL_DELAY_DEFAULT","1"))
CRAWL_DELAY_RESPECT_ROBOTS = os.getenv("CRAWL_DELAY_RESPECT_ROBOTS", "1") == "1"
WORKERS                 = int(os.getenv("WORKERS",             "1"))
PRODUCTS_PER_BRAND      = int(os.getenv("PRODUCTS_PER_BRAND",  "10"))
REVIEWS_PER_PRODUCT     = int(os.getenv("REVIEWS_PER_PRODUCT", "20"))

PROXIES = {"http": TOR_PROXY, "https": TOR_PROXY}

DEFAULT_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
]

ROBOTS_CACHE       = {}
DOMAIN_LAST_ACCESS = {}
DOMAIN_LOCK        = None

# ── Helpers (unchanged from original GIFT) ────────────────────────────────────

def _load_user_agents():
    try:
        with open(USER_AGENTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list) and data:
            return [str(ua).strip() for ua in data if str(ua).strip()]
        if isinstance(data, dict) and data.get("user_agents"):
            return [str(ua).strip() for ua in data["user_agents"] if str(ua).strip()]
    except Exception as e:
        write_log(f"WARN: Failed to load user agents: {e}")
    return DEFAULT_USER_AGENTS

def _authenticate_controller(controller):
    if CONTROL_PASSWORD:
        controller.authenticate(password=CONTROL_PASSWORD)
    else:
        # Try cookie auth first (default in Docker), fall back to no-auth
        try:
            controller.authenticate()
        except Exception:
            cookie_path = "/var/lib/tor/control_auth_cookie"
            if os.path.exists(cookie_path):
                with open(cookie_path, "rb") as f:
                    controller.authenticate(chroot_path=None, cookie=f.read())

def _sanitize_component(value, max_len=80):
    safe = re.sub(r"[^a-zA-Z0-9._-]+", "_", value)
    return safe[:max_len] if safe else "index"

def _build_unique_suffix(parsed):
    sig = f"{parsed.path}|{parsed.query}|{parsed.fragment}"
    return hashlib.sha256(sig.encode()).hexdigest()[:8]

def _normalize_url(raw_url):
    if raw_url is None:
        return None
    url = raw_url.strip()
    if not url or url.startswith("#"):
        return None
    parsed = urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.netloc:
        return None
    return url

def _get_robot_parser(session, parsed):
    key = parsed.netloc
    cached = ROBOTS_CACHE.get(key)
    if cached and (time.time() - cached["fetched_at"] <= ROBOTS_TTL):
        return cached
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    crawl_delay = None
    try:
        r = session.get(robots_url, timeout=REQUEST_TIMEOUT)
        if r.status_code == 200:
            rp.parse(r.text.splitlines())
            if CRAWL_DELAY_RESPECT_ROBOTS:
                try:
                    crawl_delay = rp.crawl_delay("*")
                except Exception:
                    pass
        else:
            rp.allow_all = True
    except Exception:
        rp.allow_all = True
    cached = {"parser": rp, "fetched_at": time.time(), "crawl_delay": crawl_delay}
    ROBOTS_CACHE[key] = cached
    return cached

def _is_allowed_by_robots(session, url, user_agent):
    parsed = urlparse(url)
    return _get_robot_parser(session, parsed)["parser"].can_fetch(user_agent, url)

def _get_crawl_delay(session, url):
    return _get_robot_parser(session, urlparse(url)).get("crawl_delay")

def _apply_domain_delay(url, delay_seconds):
    if delay_seconds is None:
        delay_seconds = CRAWL_DELAY_DEFAULT
    if delay_seconds <= 0:
        return
    key = urlparse(url).netloc
    last = DOMAIN_LAST_ACCESS.get(key)
    now  = time.time()
    if last is not None:
        wait = delay_seconds - (now - last)
        if wait > 0:
            time.sleep(wait)
    DOMAIN_LAST_ACCESS[key] = time.time()

def _create_session():
    if not TOR_PROXY or not TOR_PROXY.startswith("socks5h://"):
        raise RuntimeError("TOR_PROXY must be socks5h:// to avoid DNS leaks.")
    session = requests.Session()
    session.proxies = PROXIES
    session.trust_env = False
    retry = Retry(
        total=RETRY_TOTAL,
        backoff_factor=RETRY_BACKOFF,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session

def write_log(message):
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(LOG_FILE, "a") as f:
            f.write(f"[{ts}] {message}\n")
    except PermissionError:
        print(f"CRITICAL: Cannot write log to {LOG_FILE}")

def get_current_ip(session):
    for _ in range(3):
        try:
            return session.get("https://ident.me", timeout=20).text.strip()
        except Exception:
            time.sleep(5)
    return "UNKNOWN"

def rotate_ip(session):
    delay = random.uniform(15, 45)
    print(f"\n--- Cooldown {delay:.1f}s before IP rotation ---")
    time.sleep(delay)
    for i in range(5):
        try:
            with Controller.from_port(port=CONTROL_PORT) as ctrl:
                _authenticate_controller(ctrl)
                ctrl.signal(Signal.NEWNYM)
                time.sleep(ctrl.get_newnym_wait() + 2)
                new_ip = get_current_ip(session)
                print(f"IP rotated → {new_ip}")
                return new_ip
        except Exception as e:
            print(f"Rotation attempt {i+1} failed: {e}")
            write_log(f"ROTATION ATTEMPT {i+1} FAILED: {e}")
            time.sleep(10)
    return get_current_ip(session)

def _fetch_html(session, url, user_agent, retries=3):
    """Fetch a URL and return a BeautifulSoup object, or None on failure."""
    _apply_domain_delay(url, _get_crawl_delay(session, url))
    headers = {
        "User-Agent": user_agent,
        "Accept-Language": "en-IN,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Cache-Control": "max-age=0",
    }
    for attempt in range(1, retries + 1):
        try:
            r = session.get(url, timeout=REQUEST_TIMEOUT, headers=headers)
            r.raise_for_status()
            page_lower = r.text.lower()
            if (
                "captchacharacters" in page_lower
                or "verify you are not a robot" in page_lower
                or "automated access" in page_lower
                or 'name="captchacharacters"' in page_lower
            ):
                write_log(f"BLOCKED (attempt {attempt}): {url}")
                if attempt < retries:
                    time.sleep(random.uniform(10, 20))
                continue
            return BeautifulSoup(r.content, "lxml")
        except Exception as e:
            write_log(f"FETCH FAILED (attempt {attempt}): {url} | {e}")
            if attempt < retries:
                time.sleep(random.uniform(5, 10))
    return None

# ── Parse helpers ─────────────────────────────────────────────────────────────

def _parse_price(raw: str) -> float:
    cleaned = re.sub(r"[^\d.]", "", raw or "")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0

def _parse_rating(raw: str) -> float:
    m = re.search(r"(\d+\.?\d*)", raw or "")
    return float(m.group(1)) if m else 0.0

def _parse_int(raw: str) -> int:
    cleaned = re.sub(r"[^\d]", "", raw or "")
    return int(cleaned) if cleaned else 0

def _brand_from_url(url: str) -> str:
    """Extract brand name from the search query in the URL."""
    qs = parse_qs(urlparse(url).query)
    k  = qs.get("k", [""])[0]
    # e.g. "Safari+luggage+trolley+bag" → "Safari"
    return k.split("+")[0].replace("%20", " ").strip()

# ── Product parsing ───────────────────────────────────────────────────────────

def parse_search_page(soup: BeautifulSoup, brand: str) -> list[dict]:
    products = []
    cards = soup.select("div[data-component-type='s-search-result']")
    for card in cards:
        try:
            asin = card.get("data-asin", "").strip()
            if not asin:
                continue

            # Title – prefer the longer span inside h2 anchor
            title = ""
            for sel in [
                "h2 a.a-link-normal span.a-text-normal",
                "h2 span.a-text-normal",
                "h2 a span",
                "h2 span",
            ]:
                el = card.select_one(sel)
                if el and len(el.get_text(strip=True)) > 10:
                    title = el.get_text(strip=True)
                    break
            if not title:
                continue

            # URL
            link_el = card.select_one("h2 a")
            link = urljoin("https://www.amazon.in", link_el["href"]) if link_el else f"https://www.amazon.in/dp/{asin}"
            link = link.split("?")[0]

            # Selling price
            selling_price = 0.0
            for sel in ["span.a-price-whole", "span.a-price span.a-offscreen"]:
                el = card.select_one(sel)
                if el:
                    selling_price = _parse_price(el.get_text())
                    if selling_price:
                        break

            # MRP
            list_price = selling_price
            el = card.select_one("span.a-price.a-text-price span.a-offscreen")
            if el:
                lp = _parse_price(el.get_text())
                if lp:
                    list_price = lp

            # Discount
            discount_pct = 0.0
            if list_price > selling_price > 0:
                discount_pct = round((list_price - selling_price) / list_price * 100, 1)

            # Rating
            rating = 0.0
            el = card.select_one("span.a-icon-alt")
            if el:
                rating = _parse_rating(el.get_text())

            # Review count
            review_count = 0
            for sel in ["span.a-size-base.s-underline-text", "a span.a-size-base"]:
                els = card.select(sel)
                for e in els:
                    txt = e.get_text(strip=True)
                    if txt and any(c.isdigit() for c in txt):
                        review_count = _parse_int(txt)
                        break
                if review_count:
                    break

            products.append({
                "brand":         brand,
                "asin":          asin,
                "title":         title,
                "url":           link,
                "selling_price": selling_price,
                "list_price":    list_price,
                "discount_pct":  discount_pct,
                "rating":        rating,
                "review_count":  review_count,
                "scraped_at":    datetime.datetime.now().isoformat(),
            })
        except Exception as e:
            write_log(f"WARN: product card parse error: {e}")
    return products

# ── Review parsing ────────────────────────────────────────────────────────────

def _extract_reviews_from_json(soup: BeautifulSoup, brand: str, asin: str, product_title: str) -> list[dict]:
    """
    Amazon embeds review data as JSON inside <script> tags.
    Try to extract it from window.__INITIAL_STATE__ or similar patterns.
    """
    reviews = []
    for script in soup.find_all("script", type="text/javascript"):
        text = script.string or ""
        # Look for review JSON blobs
        matches = re.findall(
            r'"reviewText"\s*:\s*\{"displayValue"\s*:\s*"(.*?)"',
            text, re.DOTALL
        )
        if matches:
            for body in matches[:REVIEWS_PER_PRODUCT]:
                body = body.replace("\\n", " ").replace('\\"', '"').strip()
                if body:
                    reviews.append({
                        "brand": brand, "asin": asin, "product_title": product_title,
                        "review_rating": 0.0, "review_title": "", "review_body": body,
                        "review_date": "", "verified_purchase": False, "helpful_votes": "",
                        "scraped_at": datetime.datetime.now().isoformat(),
                    })
    return reviews


def parse_review_page(soup: BeautifulSoup, brand: str, asin: str, product_title: str) -> list[dict]:
    reviews = []

    # ── Strategy 1: standard data-hook cards (works on /product-reviews/ pages) ──
    cards = soup.select("div[data-hook='review']")
    for card in cards:
        try:
            r_score = 0.0
            for sel in [
                "i[data-hook='review-star-rating'] span.a-icon-alt",
                "i[data-hook='cmps-review-star-rating'] span.a-icon-alt",
                "span[data-hook='review-star-rating'] span.a-icon-alt",
                "i.a-icon-star span.a-icon-alt",
            ]:
                el = card.select_one(sel)
                if el:
                    r_score = _parse_rating(el.get_text())
                    if r_score:
                        break

            r_title = ""
            for sel in [
                "a[data-hook='review-title'] span:last-child",
                "span[data-hook='review-title']",
                "a[data-hook='review-title']",
            ]:
                el = card.select_one(sel)
                if el and el.get_text(strip=True):
                    r_title = el.get_text(strip=True)
                    break

            r_body = ""
            for sel in [
                "span[data-hook='review-body'] span",
                "div[data-hook='review-collapsed'] span",
                "span[data-hook='review-body']",
            ]:
                el = card.select_one(sel)
                if el and el.get_text(strip=True):
                    r_body = el.get_text(strip=True)
                    break

            r_date = ""
            el = card.select_one("span[data-hook='review-date']")
            if el:
                r_date = el.get_text(strip=True)

            verified = bool(card.select_one("span[data-hook='avp-badge']"))

            helpful = ""
            el = card.select_one("span[data-hook='helpful-vote-statement']")
            if el:
                helpful = el.get_text(strip=True)

            if r_body:
                reviews.append({
                    "brand": brand, "asin": asin, "product_title": product_title,
                    "review_rating": r_score, "review_title": r_title,
                    "review_body": r_body, "review_date": r_date,
                    "verified_purchase": verified, "helpful_votes": helpful,
                    "scraped_at": datetime.datetime.now().isoformat(),
                })
        except Exception as e:
            write_log(f"WARN: review card parse error: {e}")

    # ── Strategy 2: mobile Amazon layout (m.amazon.in) ──
    if not reviews:
        # Mobile uses different class names and structure
        for card in soup.select("div.review, div[id^='customer_review']"):
            try:
                r_body = ""
                for sel in [
                    "span.review-text-content span",
                    "span.review-text",
                    "div.review-data span",
                    "span[data-hook='review-body'] span",
                    "span[data-hook='review-body']",
                ]:
                    el = card.select_one(sel)
                    if el and el.get_text(strip=True):
                        r_body = el.get_text(strip=True)
                        break
                if not r_body:
                    continue

                r_score = 0.0
                for sel in ["span.a-icon-alt", "i.a-icon-star span.a-icon-alt"]:
                    el = card.select_one(sel)
                    if el:
                        r_score = _parse_rating(el.get_text())
                        if r_score:
                            break

                r_title = ""
                for sel in ["a.review-title span", "span.review-title", "a[data-hook='review-title'] span"]:
                    el = card.select_one(sel)
                    if el and el.get_text(strip=True):
                        r_title = el.get_text(strip=True)
                        break

                r_date = ""
                for sel in ["span.review-date", "span[data-hook='review-date']"]:
                    el = card.select_one(sel)
                    if el:
                        r_date = el.get_text(strip=True)
                        break

                verified = bool(card.select_one("span[data-hook='avp-badge'], span.avp-badge"))

                reviews.append({
                    "brand": brand, "asin": asin, "product_title": product_title,
                    "review_rating": r_score, "review_title": r_title,
                    "review_body": r_body, "review_date": r_date,
                    "verified_purchase": verified, "helpful_votes": "",
                    "scraped_at": datetime.datetime.now().isoformat(),
                })
            except Exception as e:
                write_log(f"WARN: mobile review card parse error: {e}")

    # ── Strategy 3: JSON embedded in page scripts ──
    if not reviews:
        reviews = _extract_reviews_from_json(soup, brand, asin, product_title)

    return reviews

# ── CSV output ────────────────────────────────────────────────────────────────

PRODUCTS_FILE = os.path.join(DATA_DIR, "products.csv")
REVIEWS_FILE  = os.path.join(DATA_DIR, "reviews.csv")

PRODUCT_FIELDS = ["brand","asin","title","url","selling_price","list_price","discount_pct","rating","review_count","scraped_at"]
REVIEW_FIELDS  = ["brand","asin","product_title","review_rating","review_title","review_body","review_date","verified_purchase","helpful_votes","scraped_at"]

def _ensure_csv_headers():
    os.makedirs(DATA_DIR, exist_ok=True)
    for fpath, fields in [(PRODUCTS_FILE, PRODUCT_FIELDS), (REVIEWS_FILE, REVIEW_FIELDS)]:
        if not os.path.exists(fpath):
            with open(fpath, "w", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=fields).writeheader()

def _append_rows(filepath: str, rows: list[dict], fields: list[str]):
    if not rows:
        return
    with open(filepath, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writerows(rows)
    print(f"  [saved] {len(rows)} rows → {os.path.basename(filepath)}")

# ── Core scrape logic ─────────────────────────────────────────────────────────

def scrape_brand(session, search_url: str, user_agent: str):
    """Scrape one brand: search page → products → reviews."""
    brand = _brand_from_url(search_url)
    print(f"\n{'='*55}\n  Brand: {brand}\n{'='*55}")

    # ── 1. Collect products across search pages ──
    all_products, seen_asins, page = [], set(), 1
    while len(all_products) < PRODUCTS_PER_BRAND and page <= 3:
        url = f"{search_url}&page={page}" if page > 1 else search_url
        print(f"  [search p{page}] {url[:80]}")
        soup = _fetch_html(session, url, user_agent)
        if soup is None:
            write_log(f"BLOCKED/FAILED search page: {url}")
            break
        batch = parse_search_page(soup, brand)
        for p in batch:
            if p["asin"] not in seen_asins:
                seen_asins.add(p["asin"])
                all_products.append(p)
        page += 1
        time.sleep(random.uniform(2, 5))

    all_products = all_products[:PRODUCTS_PER_BRAND]
    print(f"  → {len(all_products)} products found")
    _append_rows(PRODUCTS_FILE, all_products, PRODUCT_FIELDS)

    # Rotate IP before hitting review pages — Amazon flags search IPs for review blocks
    print("  [rotating IP before reviews...]")
    current_ip = rotate_ip(session)
    user_agent = random.choice(_load_user_agents())

    # ── 2. Scrape reviews for each product ──
    for i, product in enumerate(all_products):
        asin  = product["asin"]
        title = product["title"]
        if not asin:
            continue
        print(f"\n  [{i+1}/{len(all_products)}] {title[:65]}")

        all_reviews, seen_keys = [], set()

        # Strategy: try multiple URL patterns in order of least-blocked to most-blocked
        # m.amazon.in (mobile) is far less aggressively protected than www
        review_urls_to_try = [
            # Mobile product page – embeds top reviews in static HTML
            f"https://m.amazon.in/dp/{asin}",
            # Mobile all-reviews page
            f"https://m.amazon.in/product-reviews/{asin}?sortBy=recent",
            # Desktop product page
            f"https://www.amazon.in/dp/{asin}",
        ]

        for rev_url in review_urls_to_try:
            if len(all_reviews) >= REVIEWS_PER_PRODUCT:
                break
            print(f"    [try] {rev_url[:80]}")
            soup = _fetch_html(session, rev_url, user_agent)
            if soup is None:
                write_log(f"BLOCKED/FAILED: {rev_url}")
                time.sleep(random.uniform(8, 15))
                continue

            batch = parse_review_page(soup, brand, asin, title)
            added = 0
            for r in batch:
                key = (r["review_title"], r["review_body"][:60])
                if key not in seen_keys:
                    seen_keys.add(key)
                    all_reviews.append(r)
                    added += 1
            if added:
                print(f"    → +{added} reviews (total {len(all_reviews)})")
            time.sleep(random.uniform(3, 6))

        # If mobile pages worked, try paginating mobile reviews for more
        if all_reviews and len(all_reviews) < REVIEWS_PER_PRODUCT:
            for rev_page in range(2, 4):
                rev_url = f"https://m.amazon.in/product-reviews/{asin}?sortBy=recent&pageNumber={rev_page}"
                print(f"    [mobile reviews p{rev_page}] {rev_url[:80]}")
                soup = _fetch_html(session, rev_url, user_agent)
                if soup is None:
                    break
                batch = parse_review_page(soup, brand, asin, title)
                if not batch:
                    break
                added = 0
                for r in batch:
                    key = (r["review_title"], r["review_body"][:60])
                    if key not in seen_keys:
                        seen_keys.add(key)
                        all_reviews.append(r)
                        added += 1
                print(f"    → +{added} reviews (total {len(all_reviews)})")
                if len(all_reviews) >= REVIEWS_PER_PRODUCT:
                    break
                time.sleep(random.uniform(3, 6))

        _append_rows(REVIEWS_FILE, all_reviews, REVIEW_FIELDS)
        write_log(f"REVIEWS: {len(all_reviews)} for ASIN {asin} ({brand})")
        time.sleep(random.uniform(5, 10))

# ── Original GIFT infrastructure (unchanged) ─────────────────────────────────

def _read_urls():
    urls, seen = [], set()
    if os.path.exists(INPUT_FILE):
        with open(INPUT_FILE, "r") as f:
            for row in csv.reader(f):
                if not row:
                    continue
                url = _normalize_url(row[0])
                if url and url not in seen:
                    seen.add(url)
                    urls.append(url)
    else:
        print(f"ERROR: {INPUT_FILE} not found.")
    return urls

def wait_for_tor():
    for i in range(20):
        try:
            with Controller.from_port(port=CONTROL_PORT) as ctrl:
                _authenticate_controller(ctrl)
                status = ctrl.get_info("status/bootstrap-phase")
                if "PROGRESS=100" in status:
                    print("Tor is ready.")
                    return True
        except Exception as e:
            print(f"Wait for Tor ({i+1}/20): {e}")
        time.sleep(3)
    print("WARNING: Tor did not fully bootstrap; proceeding anyway.")
    return False

# ── Main ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("Starting Tor control monitoring...")
    wait_for_tor()

    try:
        session = _create_session()
    except Exception as e:
        print(f"CRITICAL: {e}")
        write_log(f"CRITICAL: {e}")
        raise SystemExit(1)

    user_agents = _load_user_agents()
    current_ua  = random.choice(user_agents)
    current_ip  = get_current_ip(session)
    print(f"\nReady. Starting IP: {current_ip}\n")

    _ensure_csv_headers()
    urls = _read_urls()
    if not urls:
        raise SystemExit(0)

    count        = 0
    rotate_after = random.randint(ROTATE_MIN, ROTATE_MAX)

    for search_url in urls:
        scrape_brand(session, search_url, current_ua)
        count += 1
        if count >= rotate_after:
            current_ip   = rotate_ip(session)
            current_ua   = random.choice(user_agents)
            count        = 0
            rotate_after = random.randint(ROTATE_MIN, ROTATE_MAX)
        else:
            time.sleep(random.uniform(5, 15))

    print("\nAll brands scraped.")
    print(f"  Products → {PRODUCTS_FILE}")
    print(f"  Reviews  → {REVIEWS_FILE}")
