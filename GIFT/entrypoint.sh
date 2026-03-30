#!/bin/bash
set -e

# Start Tor in the background
tor &

# Wait for Tor to bootstrap (scraper.py also checks, but let's give it a head start)
echo "Waiting for Tor to bootstrap..."
for i in $(seq 1 20); do
    if python3 -c "
from stem.control import Controller
try:
    with Controller.from_port(port=9051) as c:
        c.authenticate()
        s = c.get_info('status/bootstrap-phase')
        exit(0 if 'PROGRESS=100' in s else 1)
except:
    exit(1)
" 2>/dev/null; then
        echo "Tor is ready."
        break
    fi
    echo "Waiting for Tor ($i/20)..."
    sleep 3
done

# Run the scraper
exec python3 /app/scraper.py
