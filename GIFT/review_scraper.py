"""
review_scraper.py
=================
Dedicated review scraper for Amazon India luggage brands.

Strategy (confirmed working via direct testing):
  - GET /dp/{ASIN} — the product page embeds up to 8 "top reviews" in static HTML
  - Selector: div[id^="customer_review"]  (NOT data-hook="review" — absent on /dp/ pages)
  - No Tor needed for /dp/ pages; direct requests work fine
  - Rotates user-agents and adds human-like delays between requests

Reads:  data/products.csv  (ASINs + brand names)
Writes: data/reviews.csv

Environment variables:
  PRODUCTS_CSV   path to products.csv   (default: /app/data/products.csv)
  REVIEWS_CSV    path to reviews.csv    (default: /app/data/reviews.csv)
  UA_FILE        path to User_Agents.json (default: /app/User_Agents.json)
  DELAY_MIN      min seconds between requests (default: 4)
  DELAY_MAX      max seconds between requests (default: 9)
  MAX_PRODUCTS   cap number of products to scrape, 0 = all (default: 0)
  RESUME         1 = skip already-scraped ASINs, 0 = rescrape all (default: 1)
"""

import os, csv, re, time, random, datetime, json, requests
from bs4 import BeautifulSoup
from urllib3.util.retry import Retry
from requests.adapters import HTTPAdapter

# ── Config ────────────────────────────────────────────────────────────────────
PRODUCTS_CSV  = os.getenv("PRODUCTS_CSV",  "/app/data/products.csv")
REVIEWS_CSV   = os.getenv("REVIEWS_CSV",   "/app/data/reviews.csv")
UA_FILE       = os.getenv("UA_FILE",       "/app/User_Agents.json")
DELAY_MIN     = float(os.getenv("DELAY_MIN",     "4"))
DELAY_MAX     = float(os.getenv("DELAY_MAX",     "9"))
MAX_PRODUCTS  = int(os.getenv("MAX_PRODUCTS",    "0"))
RESUME        = os.getenv("RESUME", "1") == "1"

REVIEW_FIELDS = [
    "brand", "asin", "product_title",
    "review_rating", "review_title", "review_body",
    "review_date", "verified_purchase", "helpful_votes",
    "scraped_at",
]

# ── User agents ───────────────────────────────────────────────────────────────
_DEFAULT_UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:125.0) Gecko/20100101 Firefox/125.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4.1 Safari/605.1.15",
]

def _load_uas():
    try:
        with open(UA_FILE, encoding="utf-8") as f:
            data = json.load(f)
        uas = data if isinstance(data, list) else data.get("user_agents", [])
        return [u.strip() for u in uas if u.strip()] or _DEFAULT_UAS
    except Exception:
        return _DEFAULT_UAS

USER_AGENTS = _load_uas()

# ── Session ───────────────────────────────────────────────────────────────────
def _make_session() -> requests.Session:
    s = requests.Session()
    retry = Retry(total=3, backoff_factor=1.5, status_forcelist=[429, 500, 502, 503, 504])
    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://",  HTTPAdapter(max_retries=retry))
    return s

SESSION = _make_session()

# ── Helpers ───────────────────────────────────────────────────────────────────
def _clean_brand(raw: str) -> str:
    for suffix in [" luggage trolley bag", " luggage", " trolley bag"]:
        raw = raw.replace(suffix, "")
    return raw.strip()

def _parse_rating(text: str) -> float:
    m = re.search(r"(\d+\.?\d*)", text or "")
    return float(m.group(1)) if m else 0.0

def _fetch(url: str, ua: str) -> BeautifulSoup | None:
    headers = {
        "User-Agent": ua,
        "Accept-Language": "en-IN,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive",
        "Upgrade-Insecure-Requests": "1",
        "Cache-Control": "max-age=0",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
    }
    try:
        r = SESSION.get(url, headers=headers, timeout=30)
        r.raise_for_status()
        low = r.text.lower()
        if "captchacharacters" in low or 'name="captchacharacters"' in low:
            print(f"  [captcha] {url[:70]}")
            return None
        return BeautifulSoup(r.content, "lxml")
    except Exception as e:
        print(f"  [error] {url[:70]} — {e}")
        return None

# ── Parse reviews from a product page ────────────────────────────────────────
def _parse_reviews(soup: BeautifulSoup, brand: str, asin: str, title: str) -> list[dict]:
    reviews = []

    # Primary selector confirmed working on amazon.in product pages
    cards = soup.select('div[id^="customer_review"]')

    # Fallback: data-hook="review" (used on /product-reviews/ pages)
    if not cards:
        cards = soup.select('div[data-hook="review"]')

    for card in cards:
        try:
            # ── Body ──
            r_body = ""
            for sel in [
                'span[data-hook="review-body"] span',
                'span[data-hook="review-body"]',
                'span.review-text-content span',
                'span.review-text-content',
            ]:
                el = card.select_one(sel)
                if el:
                    txt = el.get_text(separator=" ", strip=True)
                    # Skip media-only cards
                    if txt and txt not in ("The media could not be loaded.", "Read more"):
                        r_body = txt
                        break
            if not r_body:
                continue

            # ── Rating ──
            r_rating = 0.0
            for sel in [
                'i[data-hook="review-star-rating"] span.a-icon-alt',
                'i[data-hook="cmps-review-star-rating"] span.a-icon-alt',
                'span[data-hook="review-star-rating"] span.a-icon-alt',
                'i.a-icon-star span.a-icon-alt',
                'span.a-icon-alt',
            ]:
                el = card.select_one(sel)
                if el:
                    r_rating = _parse_rating(el.get_text())
                    if r_rating:
                        break

            # ── Title — skip the star-text span, grab the actual title ──
            r_title = ""
            for sel in [
                'a[data-hook="review-title"] span:not(.a-icon-alt):last-child',
                'span[data-hook="review-title"]',
                'a[data-hook="review-title"]',
            ]:
                els = card.select(sel)
                for el in els:
                    txt = el.get_text(strip=True)
                    # Reject if it's just the star rating text
                    if txt and "out of 5 stars" not in txt and len(txt) > 2:
                        r_title = txt
                        break
                if r_title:
                    break

            # ── Date ──
            r_date = ""
            el = card.select_one('span[data-hook="review-date"]')
            if el:
                r_date = el.get_text(strip=True)

            # ── Verified purchase ──
            verified = bool(card.select_one('span[data-hook="avp-badge"]'))

            # ── Helpful votes ──
            helpful = ""
            el = card.select_one('span[data-hook="helpful-vote-statement"]')
            if el:
                helpful = el.get_text(strip=True)

            reviews.append({
                "brand":             brand,
                "asin":              asin,
                "product_title":     title,
                "review_rating":     r_rating,
                "review_title":      r_title,
                "review_body":       r_body,
                "review_date":       r_date,
                "verified_purchase": verified,
                "helpful_votes":     helpful,
                "scraped_at":        datetime.datetime.now().isoformat(),
            })
        except Exception as e:
            print(f"  [parse warn] {e}")

    return reviews

# ── CSV helpers ───────────────────────────────────────────────────────────────
def _init_csv():
    os.makedirs(os.path.dirname(REVIEWS_CSV), exist_ok=True)
    if not os.path.exists(REVIEWS_CSV):
        with open(REVIEWS_CSV, "w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=REVIEW_FIELDS).writeheader()

def _append(rows: list[dict]):
    if not rows:
        return
    with open(REVIEWS_CSV, "a", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=REVIEW_FIELDS, extrasaction="ignore").writerows(rows)

def _already_scraped() -> set:
    """Return set of ASINs already in reviews.csv."""
    seen = set()
    if os.path.exists(REVIEWS_CSV):
        with open(REVIEWS_CSV, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                if row.get("asin"):
                    seen.add(row["asin"])
    return seen

# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    if not os.path.exists(PRODUCTS_CSV):
        print(f"ERROR: {PRODUCTS_CSV} not found. Run the main scraper first.")
        return

    # Load products
    products = []
    with open(PRODUCTS_CSV, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            asin = row.get("asin", "").strip()
            if asin:
                products.append({
                    "asin":  asin,
                    "brand": _clean_brand(row.get("brand", "")),
                    "title": row.get("title", ""),
                })

    # Deduplicate ASINs (products.csv has duplicates across brand runs)
    seen_asin = set()
    unique_products = []
    for p in products:
        if p["asin"] not in seen_asin:
            seen_asin.add(p["asin"])
            unique_products.append(p)

    print(f"Loaded {len(unique_products)} unique ASINs from products.csv")

    # Skip already-scraped if RESUME=1
    already = _already_scraped() if RESUME else set()
    todo = [p for p in unique_products if p["asin"] not in already]
    print(f"Already scraped: {len(already)}  |  To scrape: {len(todo)}  |  Resume={RESUME}")

    if MAX_PRODUCTS > 0:
        todo = todo[:MAX_PRODUCTS]
        print(f"Capped at {MAX_PRODUCTS} products")

    _init_csv()

    total_reviews = 0
    for i, product in enumerate(todo):
        asin  = product["asin"]
        brand = product["brand"]
        title = product["title"]
        ua    = random.choice(USER_AGENTS)

        print(f"\n[{i+1}/{len(todo)}] {brand} — {title[:55]} ({asin})")

        url  = f"https://www.amazon.in/dp/{asin}"
        soup = _fetch(url, ua)

        if soup is None:
            print(f"  → skipped (blocked/error)")
            time.sleep(random.uniform(10, 20))
            continue

        reviews = _parse_reviews(soup, brand, asin, title)
        _append(reviews)
        total_reviews += len(reviews)
        print(f"  → {len(reviews)} reviews saved (running total: {total_reviews})")

        # Human-like delay
        delay = random.uniform(DELAY_MIN, DELAY_MAX)
        print(f"  → sleeping {delay:.1f}s")
        time.sleep(delay)

    print(f"\nDone. {total_reviews} reviews written to {REVIEWS_CSV}")

if __name__ == "__main__":
    main()
