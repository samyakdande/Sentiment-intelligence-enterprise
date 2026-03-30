# GIFT Scraper – Docker Commands

## Build
```bash
docker build -t gift-scraper .
```

## Run (mounts local data/ and log for output)
```bash
docker rm -f scraper-run
docker run -it --name scraper-run \
  -v "$(pwd)/data:/app/data" \
  -v "$(pwd)/scraper.log:/app/scraper.log" \
  gift-scraper
```

## On Windows (PowerShell)
```powershell
docker rm -f scraper-run
docker run -it --name scraper-run `
  -v "${PWD}/data:/app/data" `
  -v "${PWD}/scraper.log:/app/scraper.log" `
  gift-scraper
```

## View logs while running
```bash
docker logs -f scraper-run
```

## Output files
- `data/products.csv` – product listings (brand, ASIN, title, price, rating, etc.)
- `data/reviews.csv`  – customer reviews (rating, title, body, date, verified)
- `scraper.log`       – full execution log with IPs and errors

---

## Review Scraper (Dockerfile.reviews — no Tor required)

### Build
```bash
docker build -f Dockerfile.reviews -t gift-review-scraper .
```

### Run (mounts local data/ so it reads products.csv and writes reviews.csv)
```powershell
docker run --rm --name review-scraper `
  -v "${PWD}/data:/app/data" `
  gift-review-scraper
```

### Resume after interruption (default — skips already-scraped ASINs)
```powershell
docker run --rm --name review-scraper `
  -v "${PWD}/data:/app/data" `
  -e RESUME=1 `
  gift-review-scraper
```

### Re-scrape everything from scratch
```powershell
docker run --rm --name review-scraper `
  -v "${PWD}/data:/app/data" `
  -e RESUME=0 `
  gift-review-scraper
```

### Env vars
| Variable     | Default                | Description                      |
|--------------|------------------------|----------------------------------|
| PRODUCTS_CSV | /app/data/products.csv | Input products file              |
| REVIEWS_CSV  | /app/data/reviews.csv  | Output reviews file              |
| DELAY_MIN    | 4                      | Min seconds between requests     |
| DELAY_MAX    | 9                      | Max seconds between requests     |
| MAX_PRODUCTS | 0 (all)                | Cap number of products to scrape |
| RESUME       | 1                      | Skip already-scraped ASINs       |
