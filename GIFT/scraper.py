import os
import csv
import time
import datetime
import requests
import random
import re
import hashlib
import json
import urllib.robotparser
import multiprocessing as mp
from bs4 import BeautifulSoup
from urllib.parse import urlparse
from stem import Signal
from stem.control import Controller
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Configuration
INPUT_FILE = os.getenv('INPUT_FILE', '/app/urls.csv')
DATA_DIR = os.getenv('DATA_DIR', '/app/data')
LOG_FILE = os.getenv('LOG_FILE', '/app/scraper.log')
ROTATE_MIN = int(os.getenv('ROTATE_MIN', '5'))
ROTATE_MAX = int(os.getenv('ROTATE_MAX', '7'))
REQUEST_TIMEOUT = int(os.getenv('REQUEST_TIMEOUT', '60'))
MAX_HTML_BYTES = int(os.getenv('MAX_HTML_BYTES', str(5 * 1024 * 1024)))
RETRY_TOTAL = int(os.getenv('RETRY_TOTAL', '3'))
RETRY_BACKOFF = float(os.getenv('RETRY_BACKOFF', '0.5'))
TOR_PROXY = os.getenv('TOR_PROXY', 'socks5h://127.0.0.1:9050')
CONTROL_PORT = int(os.getenv('TOR_CONTROL_PORT', '9051'))
CONTROL_PASSWORD = os.getenv('TOR_CONTROL_PASSWORD', '')
ALLOWED_SCHEMES = {'http', 'https'}
USER_AGENTS_FILE = os.getenv('USER_AGENTS_FILE', '/app/User_Agents.json')
ROBOTS_TTL = int(os.getenv('ROBOTS_TTL', '3600'))
CRAWL_DELAY_DEFAULT = float(os.getenv('CRAWL_DELAY_DEFAULT', '0'))
CRAWL_DELAY_RESPECT_ROBOTS = os.getenv('CRAWL_DELAY_RESPECT_ROBOTS', '1') == '1'
WORKERS = int(os.getenv('WORKERS', '1'))

# Using socks5h for remote DNS resolution to prevent leaks
PROXIES = {
    'http': TOR_PROXY,
    'https': TOR_PROXY
}

DEFAULT_USER_AGENTS = [
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36',
    'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36',
    'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/117.0.0.0 Safari/537.36'
]

ROBOTS_CACHE = {}
DOMAIN_LAST_ACCESS = {}
DOMAIN_LOCK = None

def _load_user_agents():
    try:
        with open(USER_AGENTS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        if isinstance(data, list) and data:
            return [str(ua).strip() for ua in data if str(ua).strip()]
        if isinstance(data, dict) and data.get('user_agents'):
            return [str(ua).strip() for ua in data['user_agents'] if str(ua).strip()]
    except Exception as e:
        write_log(f"WARN: Failed to load user agents from {USER_AGENTS_FILE}: {e}")
    return DEFAULT_USER_AGENTS

def _authenticate_controller(controller):
    if CONTROL_PASSWORD:
        controller.authenticate(password=CONTROL_PASSWORD)
    else:
        controller.authenticate()

def _sanitize_component(value, max_len=80):
    safe = re.sub(r'[^a-zA-Z0-9._-]+', '_', value)
    return safe[:max_len] if safe else 'index'

def _build_unique_suffix(parsed):
    signature = f"{parsed.path}|{parsed.query}|{parsed.fragment}"
    return hashlib.sha256(signature.encode('utf-8')).hexdigest()[:8]

def _normalize_url(raw_url):
    if raw_url is None:
        return None
    url = raw_url.strip()
    if not url or url.startswith('#'):
        return None
    parsed = urlparse(url)
    if parsed.scheme not in ALLOWED_SCHEMES or not parsed.netloc:
        return None
    return url

def _get_robots_url(parsed):
    return f"{parsed.scheme}://{parsed.netloc}/robots.txt"

def _get_robot_parser(session, parsed):
    cache_key = parsed.netloc
    cached = ROBOTS_CACHE.get(cache_key)
    if cached and (time.time() - cached['fetched_at'] <= ROBOTS_TTL):
        return cached

    robots_url = _get_robots_url(parsed)
    rp = urllib.robotparser.RobotFileParser()
    rp.set_url(robots_url)
    crawl_delay = None
    try:
        response = session.get(robots_url, timeout=REQUEST_TIMEOUT)
        if response.status_code == 200:
            rp.parse(response.text.splitlines())
            if CRAWL_DELAY_RESPECT_ROBOTS:
                try:
                    crawl_delay = rp.crawl_delay('*')
                except Exception:
                    crawl_delay = None
        else:
            rp.allow_all = True
    except Exception:
        rp.allow_all = True

    cached = {
        'parser': rp,
        'fetched_at': time.time(),
        'crawl_delay': crawl_delay
    }
    ROBOTS_CACHE[cache_key] = cached
    return cached

def _is_allowed_by_robots(session, url, user_agent):
    parsed = urlparse(url)
    cached = _get_robot_parser(session, parsed)
    return cached['parser'].can_fetch(user_agent, url)

def _get_crawl_delay(session, url):
    parsed = urlparse(url)
    cached = _get_robot_parser(session, parsed)
    return cached.get('crawl_delay')

def _apply_domain_delay(url, delay_seconds):
    if delay_seconds is None:
        delay_seconds = CRAWL_DELAY_DEFAULT
    if delay_seconds <= 0:
        return
    parsed = urlparse(url)
    key = parsed.netloc
    if DOMAIN_LOCK:
        with DOMAIN_LOCK:
            last = DOMAIN_LAST_ACCESS.get(key)
            now = time.time()
            if last is not None:
                wait = delay_seconds - (now - last)
                if wait > 0:
                    time.sleep(wait)
            DOMAIN_LAST_ACCESS[key] = time.time()
    else:
        last = DOMAIN_LAST_ACCESS.get(key)
        now = time.time()
        if last is not None:
            wait = delay_seconds - (now - last)
            if wait > 0:
                time.sleep(wait)
        DOMAIN_LAST_ACCESS[key] = time.time()

def _create_session():
    if not TOR_PROXY:
        raise RuntimeError("TOR_PROXY is not set. Aborting to prevent IP leakage.")
    if not TOR_PROXY.startswith('socks5h://'):
        raise RuntimeError("TOR_PROXY must use socks5h:// to avoid DNS leaks.")
    session = requests.Session()
    session.proxies = PROXIES
    session.trust_env = False
    retry = Retry(
        total=RETRY_TOTAL,
        backoff_factor=RETRY_BACKOFF,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"]
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount('http://', adapter)
    session.mount('https://', adapter)
    return session

def write_log(message):
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(LOG_FILE, 'a') as f:
            f.write(f"[{timestamp}] {message}\n")
    except PermissionError:
        print(f"CRITICAL: Permission denied writing to {LOG_FILE}. Check host file permissions.")

def get_current_ip(session):
    """Fetches the current Tor exit IP with retries."""
    for _ in range(3):
        try:
            return session.get("https://ident.me", timeout=20).text.strip()
        except Exception:
            time.sleep(5)
    return "STALE_IP"

def rotate_ip(session):
    """Signals Tor for a new circuit with exponential backoff on failure."""
    delay = random.uniform(15, 45)
    print(f"\n--- Cooldown: {delay:.2f}s before IP rotation ---")
    time.sleep(delay)

    for i in range(5):
        try:
            with Controller.from_port(port=CONTROL_PORT) as controller:
                _authenticate_controller(controller)
                controller.signal(Signal.NEWNYM)
                # Wait for Tor to actually rotate circuits
                time.sleep(controller.get_newnym_wait() + 2)
                new_ip = get_current_ip(session)
                print(f"✅ IP Rotated Successfully to: {new_ip}\n")
                return new_ip
        except Exception as e:
            print(f"⚠️ Rotation attempt {i+1} failed: {e}. Retrying in 10s...")
            write_log(f"ROTATION ATTEMPT {i+1} FAILED: {e}")
            time.sleep(10)
    
    return get_current_ip(session)

def get_storage_path(url):
    parsed = urlparse(url)
    host = parsed.netloc.split(':')[0]
    domain_folder = _sanitize_component(host.replace('.', '_'))
    path_parts = [_sanitize_component(p) for p in parsed.path.split('/') if p]
    
    if not path_parts:
        target_dir = os.path.join(DATA_DIR, domain_folder)
        filename = "index.html"
    else:
        filename = _sanitize_component(path_parts[-1])
        if not filename.endswith(".html"):
            filename += ".html"
        subfolders = path_parts[:-1]
        target_dir = os.path.join(DATA_DIR, domain_folder, *subfolders)

    if parsed.query or parsed.fragment:
        base, ext = os.path.splitext(filename)
        filename = f"{base}_{_build_unique_suffix(parsed)}{ext or '.html'}"
    
    os.makedirs(target_dir, exist_ok=True)
    return os.path.join(target_dir, filename)

def scrape_url(session, url, current_ip, user_agent):
    normalized = _normalize_url(url)
    if not normalized:
        write_log(f"SKIPPED: Invalid or unsupported URL: {url}")
        print(f"Skipping invalid URL: {url}")
        return False

    filepath = get_storage_path(normalized)
    if os.path.exists(filepath):
        print(f"Skipping (Exists): {normalized}")
        return False

    try:
        if not _is_allowed_by_robots(session, normalized, user_agent):
            write_log(f"SKIPPED: Disallowed by robots.txt: {normalized}")
            print(f"Skipping (robots.txt): {normalized}")
            return False
    except Exception as e:
        write_log(f"WARN: robots.txt check failed for {normalized}: {e}")

    try:
        crawl_delay = _get_crawl_delay(session, normalized)
        _apply_domain_delay(normalized, crawl_delay)
        headers = {'User-Agent': user_agent}
        response = session.get(normalized, timeout=REQUEST_TIMEOUT, headers=headers, stream=True)
        response.raise_for_status()

        content_type = response.headers.get('content-type', '').lower()
        is_html = 'text/html' in content_type or 'application/xhtml' in content_type
        content_length = response.headers.get('content-length')
        try:
            content_length = int(content_length) if content_length else None
        except ValueError:
            content_length = None

        if is_html and (content_length is None or content_length <= MAX_HTML_BYTES):
            content = response.content
            soup = BeautifulSoup(content, 'html.parser')
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(soup.prettify())
        else:
            with open(filepath, 'wb') as f:
                for chunk in response.iter_content(chunk_size=1024 * 64):
                    if chunk:
                        f.write(chunk)

        write_log(f"SUCCESS: {normalized} | IP: {current_ip} | UA: {user_agent}")
        print(f"Scraped: {normalized}")
        return True
    except Exception as e:
        write_log(f"FAILED: {normalized} | Error: {e} | UA: {user_agent}")
        print(f"Failed: {normalized} | Error: {str(e)[:50]}...")
        return False

def _process_success(session, state, state_lock, user_agents):
    with state_lock:
        state['success_count'] += 1
        if state['success_count'] < state['rotate_after']:
            return False
        state['success_count'] = 0

    new_ip = rotate_ip(session)
    with state_lock:
        state['current_ip'] = new_ip
        state['rotate_after'] = random.randint(ROTATE_MIN, ROTATE_MAX)
        state['current_user_agent'] = random.choice(user_agents)
    return True

def _worker_loop(queue, state, state_lock, user_agents):
    session = _create_session()
    while True:
        url = queue.get()
        if url is None:
            queue.task_done()
            break
        user_agent = state['current_user_agent']
        current_ip = state['current_ip']
        if scrape_url(session, url, current_ip, user_agent):
            rotated = _process_success(session, state, state_lock, user_agents)
            if not rotated:
                time.sleep(random.uniform(5, 15))
        queue.task_done()

def _read_urls():
    urls = []
    seen = set()
    if os.path.exists(INPUT_FILE):
        with open(INPUT_FILE, 'r') as f:
            for row in csv.reader(f):
                if not row:
                    continue
                url = _normalize_url(row[0])
                if not url:
                    continue
                if url in seen:
                    continue
                seen.add(url)
                urls.append(url)
    else:
        print(f"ERROR: Input file {INPUT_FILE} not found.")
    return urls

def wait_for_tor():
    controller = None
    for i in range(15):
        try:
            controller = Controller.from_port(port=CONTROL_PORT)
            _authenticate_controller(controller)
            break
        except Exception:
            print(f"Wait for Tor (Attempt {i+1}/15)...")
            time.sleep(3)

    if controller:
        try:
            print("Waiting for Tor bootstrap...")
            controller.wait_for_bootstrap(timeout=120)
        except Exception as e:
            print(f"Monitor log: {e}")
        finally:
            controller.close()
        return True
    return False

if __name__ == "__main__":
    print("Starting Tor Control monitoring...")
    wait_for_tor()

    try:
        session = _create_session()
    except Exception as e:
        print(f"CRITICAL: {e}")
        write_log(f"CRITICAL: {e}")
        raise SystemExit(1)

    user_agents = _load_user_agents()
    current_user_agent = random.choice(user_agents)
    current_ip = get_current_ip(session)
    print(f"\n✅ Ready. Starting IP: {current_ip}\n")

    urls = _read_urls()
    if not urls:
        raise SystemExit(0)

    if WORKERS <= 1:
        count = 0
        rotate_after = random.randint(ROTATE_MIN, ROTATE_MAX)
        for url in urls:
            if scrape_url(session, url, current_ip, current_user_agent):
                count += 1
                if count < rotate_after:
                    time.sleep(random.uniform(5, 15))
                else:
                    current_ip = rotate_ip(session)
                    current_user_agent = random.choice(user_agents)
                    count = 0
                    rotate_after = random.randint(ROTATE_MIN, ROTATE_MAX)
        raise SystemExit(0)

    manager = mp.Manager()
    state = manager.dict()
    state_lock = manager.Lock()
    state['success_count'] = 0
    state['rotate_after'] = random.randint(ROTATE_MIN, ROTATE_MAX)
    state['current_ip'] = current_ip
    state['current_user_agent'] = current_user_agent

    DOMAIN_LAST_ACCESS = manager.dict()
    DOMAIN_LOCK = manager.Lock()

    queue = mp.JoinableQueue()
    for url in urls:
        queue.put(url)
    for _ in range(WORKERS):
        queue.put(None)

    workers = []
    for _ in range(WORKERS):
        p = mp.Process(target=_worker_loop, args=(queue, state, state_lock, user_agents))
        p.start()
        workers.append(p)

    for p in workers:
        p.join()
