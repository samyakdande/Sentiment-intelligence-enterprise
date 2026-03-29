#!/bin/bash

# 1. Create project folder structure
mkdir -p my-tor-scraper/data
cd my-tor-scraper

# 2. Create the Dockerfile
cat <<EOF > Dockerfile
FROM python:3.9-slim
RUN apt-get update && apt-get install -y tor procps && rm -rf /var/lib/apt/lists/*
RUN pip install requests[socks] beautifulsoup4 stem
# Config Tor ControlPort (9051) with password 'password'
RUN echo "SocksPort 0.0.0.0:9050" >> /etc/tor/torrc && \
    echo "ControlPort 9051" >> /etc/tor/torrc && \
    echo "HashedControlPassword 16:872860B642C5695856A203858F10D5A144E230B00331AC320601449F35" >> /etc/tor/torrc
WORKDIR /app
CMD tor & python scraper.py
EOF

# 3. Create the Python Scraper (scraper.py)
cat <<EOF > scraper.py
import os, csv, time, datetime, requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse
from stem import Signal
from stem.control import Controller

# Config
INPUT_FILE, DATA_DIR, LOG_FILE = '/app/urls.csv', '/app/data', '/app/scraper.log'
ROTATE_EVERY, PROXIES = 5, {'http': 'socks5h://127.0.0.1:9050', 'https': 'socks5h://127.0.0.1:9050'}

def log(msg):
    with open(LOG_FILE, 'a') as f: f.write(f"[{datetime.datetime.now()}] {msg}\n")

def get_ip():
    try: return requests.get("https://ident.me", proxies=PROXIES, timeout=10).text.strip()
    except: return "UNKNOWN"

def rotate():
    try:
        with Controller.from_port(port=9051) as c:
            c.authenticate(password="password")
            c.signal(Signal.NEWNYM)
            time.sleep(c.get_newnym_wait())
            new_ip = get_ip()
            log(f"IP ROTATED: {new_ip}"); print(f"New IP: {new_ip}")
            return new_ip
    except Exception as e: log(f"ROTATE ERROR: {e}"); return None

def scrape(url, ip):
    fname = "".join(c for c in urlparse(url).path if c.isalnum()) or "index"
    fpath = os.path.join(DATA_DIR, f"{fname}.html")
    if os.path.exists(fpath): return False
    try:
        res = requests.get(url, proxies=PROXIES, timeout=30, headers={'User-Agent': 'Mozilla/5.0'})
        with open(fpath, 'w') as f: f.write(BeautifulSoup(res.content, 'html.parser').prettify())
        log(f"SUCCESS: {url} | IP: {ip}"); return True
    except Exception as e: log(f"FAILED: {url} | Error: {e}"); return False

if __name__ == "__main__":
    ip = get_ip(); log(f"STARTING IP: {ip}"); count = 0
    if os.path.exists(INPUT_FILE):
        with open(INPUT_FILE, 'r') as f:
            for row in csv.reader(f):
                if row and scrape(row[0], ip):
                    count += 1
                    if count >= ROTATE_EVERY: ip = rotate(); count = 0
EOF

# 4. Create sample urls.csv
echo "https://check.torproject.org" > urls.csv
echo "https://api.ipify.org" >> urls.csv

echo "Project structure created in /my-tor-scraper. Run 'docker build -t tor-scraper .' to begin."
