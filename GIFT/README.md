# Luggage Brand Intelligence — Amazon India

Competitive intelligence platform for Amazon India luggage brands (Safari, Skybags, American Tourister, VIP, Aristocrat, Nasher Miles).

## Project Structure

```
├── GIFT/                        # Scraper infrastructure (Dockerised, Tor-based)
│   ├── scraper.py               # Main scraper — products + search pages via Tor
│   ├── review_scraper.py        # Dedicated review scraper (direct /dp/ pages)
│   ├── Dockerfile               # Main scraper image (with Tor)
│   ├── Dockerfile.reviews       # Review scraper image (lightweight, no Tor)
│   ├── entrypoint.sh            # Docker entrypoint — waits for Tor, runs scraper
│   ├── urls.csv                 # Input brand search URLs
│   ├── User_Agents.json         # Rotating user agents
│   ├── Docker_Commands.md       # All docker build/run commands
│   └── data/                   # Output — gitignored, regenerate by running scrapers
│       ├── products.csv
│       └── reviews.csv
│
└── MoonShot/                    # Analysis & dashboard
    ├── analysis/
    │   └── sentiment.py         # VADER-based sentiment analysis pipeline
    ├── dashboard/
    │   ├── app.py               # Streamlit dashboard (4-page, filter-driven)
    │   ├── _pricing_page.py     # Pricing & discounts page module
    │   ├── _competitive_page.py # Competitive analysis page module
    │   └── requirements.txt
    └── scraper/
        └── amazon_scraper.py    # Selenium-based scraper (reference implementation)
```

## Quickstart

### 1. Scrape products (Docker + Tor)
```bash
cd GIFT
docker build -t gift-scraper .
docker run --rm --name scraper -v "${PWD}/data:/app/data" gift-scraper
```

### 2. Scrape reviews (Docker, no Tor needed)
```bash
cd GIFT
docker build -f Dockerfile.reviews -t gift-review-scraper .
docker run --rm --name review-scraper -v "${PWD}/data:/app/data" gift-review-scraper
```

Or run locally (faster):
```bash
cd GIFT
pip install requests beautifulsoup4 lxml
python review_scraper.py
```

### 3. Run the dashboard
```bash
pip install streamlit plotly pandas vaderSentiment
cd MoonShot/dashboard
streamlit run app.py
```

Open **http://localhost:8501**

## Dashboard Pages

| Page | What it answers |
|------|----------------|
| 📊 Overview | Market snapshot — sentiment vs price bubble, radar, breakdown |
| 💬 Sentiment | VADER scores, theme heatmap, per-brand praise/complaint drilldown |
| 💰 Pricing & Discounts | Price bands, MRP inflation, discount strategy quadrants |
| ⚔️ Competitive Analysis | Side-by-side radar, benchmark table, composite winner ranking |

## Sentiment Methodology

- **VADER** compound score on review text (designed for informal/short text)
- Blended score = `0.6 × VADER compound + 0.4 × normalised star rating`
- Themes extracted via keyword matching across 16 categories (8 praise, 8 complaint)

## Environment Variables (review_scraper.py)

| Variable | Default | Description |
|----------|---------|-------------|
| `PRODUCTS_CSV` | `/app/data/products.csv` | Input |
| `REVIEWS_CSV` | `/app/data/reviews.csv` | Output |
| `DELAY_MIN` | `4` | Min seconds between requests |
| `DELAY_MAX` | `9` | Max seconds between requests |
| `RESUME` | `1` | Skip already-scraped ASINs |
| `MAX_PRODUCTS` | `0` (all) | Cap products to scrape |
