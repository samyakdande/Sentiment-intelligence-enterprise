#!/bin/bash
# Start Tor in the background
tor &

# Wait for Tor readiness before running the scraper (compatible with older stem)
python - <<'PY'
import time
from stem.control import Controller

def is_bootstrapped(ctrl):
	try:
		status = ctrl.get_info("status/bootstrap-phase")
		return "PROGRESS=100" in status
	except Exception:
		return False

for attempt in range(1, 21):
	try:
		with Controller.from_port(port=9051) as controller:
			controller.authenticate()
			if is_bootstrapped(controller):
				print("Tor is ready.")
				break
		print(f"Waiting for Tor ({attempt}/20): not bootstrapped yet")
	except Exception as e:
		print(f"Waiting for Tor ({attempt}/20): {e}")
	time.sleep(3)
else:
	raise SystemExit("Tor did not become ready in time.")
PY

# Start Python in the foreground (so the container stays alive)
exec python scraper.py
