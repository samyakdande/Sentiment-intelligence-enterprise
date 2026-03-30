FROM python:3.9-slim

# 1. Install Tor, procps, and lxml deps
RUN apt-get update && apt-get install -y \
    tor \
    procps \
    libxml2-dev \
    libxslt1-dev \
    && rm -rf /var/lib/apt/lists/*

# 2. Install Python dependencies
RUN pip install --no-cache-dir \
    requests[socks] \
    beautifulsoup4 \
    lxml \
    stem

# 3. Configure Tor
RUN echo "SocksPort 127.0.0.1:9050" >> /etc/tor/torrc && \
    echo "ControlPort 9051" >> /etc/tor/torrc && \
    echo "CookieAuthentication 1" >> /etc/tor/torrc && \
    echo "CookieAuthFile /var/lib/tor/control_auth_cookie" >> /etc/tor/torrc && \
    echo "CookieAuthFileGroupReadable 1" >> /etc/tor/torrc && \
    chown -R debian-tor:debian-tor /var/lib/tor /var/log/tor /etc/tor

# 4. Working directory
WORKDIR /app

# 5. Copy application files
COPY scraper.py       /app/scraper.py
COPY entrypoint.sh    /app/entrypoint.sh
COPY urls.csv         /app/urls.csv
COPY User_Agents.json /app/User_Agents.json

# 6. Create data/log dirs and fix permissions
RUN mkdir -p /app/data && \
    touch /app/scraper.log && \
    chown -R debian-tor:debian-tor /app

# 7. Make entrypoint executable
RUN chmod +x /app/entrypoint.sh

# 8. Non-root user
USER debian-tor

CMD ["/bin/bash", "/app/entrypoint.sh"]
