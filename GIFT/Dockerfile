# Use a lightweight Python base image
FROM python:3.9-slim

# 1. Install Tor and procps
RUN apt-get update && apt-get install -y \
    tor \
    procps \
    && rm -rf /var/lib/apt/lists/*

# 2. Install Python dependencies
RUN pip install --no-cache-dir \
    requests[socks] \
    beautifulsoup4 \
    stem

# 3. Configure Tor and create the non-root user environment
# We use the existing 'debian-tor' user created by the apt install
RUN echo "SocksPort 127.0.0.1:9050" >> /etc/tor/torrc && \
    echo "ControlPort 9051" >> /etc/tor/torrc && \
    echo "CookieAuthentication 1" >> /etc/tor/torrc && \
    echo "CookieAuthFile /var/lib/tor/control_auth_cookie" >> /etc/tor/torrc && \
    echo "CookieAuthFileGroupReadable 1" >> /etc/tor/torrc && \
    # Ensure Tor can write to its data and log directories
    chown -R debian-tor:debian-tor /var/lib/tor /var/log/tor /etc/tor

# 4. Set up working directory
WORKDIR /app

# 5. Create data directory and fix permissions for the app
RUN mkdir -p /app/data && chown -R debian-tor:debian-tor /app

# 6. Switch to the non-root user
USER debian-tor

# Start Tor and the script
CMD ["sh", "-c", "tor & python scraper.py"]