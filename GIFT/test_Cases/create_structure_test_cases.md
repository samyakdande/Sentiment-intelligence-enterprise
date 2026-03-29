# create_structure.sh Test Cases

Scope: create_structure.sh

## Functional

### TC-STR-001: Script creates project structure
- **Steps:** Run create_structure.sh in an empty directory
- **Expected:** my-tor-scraper folder created with Dockerfile, scraper.py, and urls.csv

### TC-STR-002: Script idempotency
- **Steps:** Run create_structure.sh twice
- **Expected:** Existing files overwritten without errors

### TC-STR-003: Dockerfile contents
- **Steps:** Run script and open generated Dockerfile
- **Expected:** Tor, procps, and Python deps are specified; torrc configured

### TC-STR-004: Sample URLs generated
- **Steps:** Run script and open urls.csv
- **Expected:** Contains the two sample URLs

## Edge

### TC-STR-005: No write permission in CWD
- **Steps:** Run create_structure.sh in read-only directory
- **Expected:** Script fails with clear permission errors

### TC-STR-006: Path with spaces
- **Steps:** Run create_structure.sh in a path containing spaces
- **Expected:** Commands succeed; files created in expected folder

### TC-STR-007: Non-Linux shell
- **Steps:** Run create_structure.sh in a non-Linux shell (e.g., Windows PowerShell)
- **Expected:** Script fails with clear message or documentation indicates Linux shell is required
