# 📊 Sentiment Intelligence Enterprise

A full-stack AI-powered sentiment analysis platform that scrapes YouTube comments and product reviews, then runs them through fast LLMs (via Cerebras) to generate structured sentiment reports — all inside a clean Streamlit dashboard.

---

## ✨ Features

- 🎬 **YouTube Comment Scraper** — Selenium-based scraper that auto-scrolls and extracts all comments + video metadata
- 🕸️ **GIFT Web Scraper** — Tor-routed, robots.txt-respecting multi-site scraper for product reviews (Amazon, Flipkart, Trustpilot, etc.)
- 🧠 **LLM Sentiment Analysis** — Powered by Cerebras inference API (llama3.1, llama3.3-70b, qwen-3-32b)
- 📊 **Interactive Dashboard** — Streamlit UI with KPI cards, pie charts, latency graphs, multi-video comparison
- 📄 **PDF Export** — One-click sentiment report download
- 🔄 **Model Selector** — Switch between models at runtime

---

## 🏗️ Architecture

```mermaid
flowchart TD
    User(["👤 User"])

    subgraph Dashboard["🖥️ Streamlit Dashboard (app.py)"]
        UI["URL Input + Model Selector"]
        KPI["KPI Cards\n(Comments · Latency · Tokens)"]
        Charts["Charts\n(Pie · Line · Bar)"]
        Export["PDF Export"]
    end

    subgraph Scraper["🎬 YouTube Scraper (yt_comment_scraper/)"]
        Selenium["Selenium Chrome Driver"]
        Scroll["Auto-Scroll Engine"]
        MetaExtract["Metadata Extractor\n(title · channel · views)"]
        CommentExtract["Comment Extractor"]
        Pydantic["Pydantic Validation\n(VideoMetadata)"]
    end

    subgraph GIFT["🕸️ GIFT Web Scraper (GIFT/)"]
        TorProxy["Tor SOCKS5h Proxy"]
        IPRotate["IP Rotation\n(stem + NEWNYM)"]
        RobotsCheck["robots.txt Checker"]
        UARotate["User-Agent Rotation"]
        HTMLStore["HTML Storage\n(domain/path/file.html)"]
    end

    subgraph LLM["🧠 LLM Layer (cerebras_client.py)"]
        CerebrasAPI["Cerebras Inference API"]
        Models["Models:\nllama3.1-8b\nllama3.3-70b\nqwen-3-32b"]
        Prompt["Structured Prompt\n(sentiment · themes · insights)"]
    end

    subgraph Outputs["💾 Outputs"]
        CommentsJSON["comments.json"]
        MetaJSON["video_metadata.json"]
        HTMLFiles["HTML Files"]
        PDFReport["sentiment_report.pdf"]
    end

    User -->|"Paste YouTube URL"| UI
    UI --> Selenium
    Selenium --> Scroll --> CommentExtract
    Selenium --> MetaExtract --> Pydantic
    CommentExtract --> CommentsJSON
    Pydantic --> MetaJSON

    CommentsJSON --> Prompt
    MetaJSON --> Prompt
    Prompt --> CerebrasAPI
    CerebrasAPI --> Models
    Models -->|"Structured Analysis"| KPI
    Models --> Charts
    Models --> Export --> PDFReport

    GIFT --> TorProxy --> IPRotate
    TorProxy --> RobotsCheck --> UARotate --> HTMLStore --> HTMLFiles
```

---

## 🗂️ Project Structure

```
├── app.py                      # Streamlit dashboard (main entry point)
├── cerebras_client.py          # Cerebras API wrapper
├── text_analyzer.py            # Ollama-based local analysis (optional)
├── html_file_cleaner.py        # HTML preprocessing utilities
├── html_parser_cleaner.py      # HTML parsing + cleaning
│
├── yt_comment_scraper/         # YouTube comment scraping module
│   ├── scraper.py              # Selenium scraper + Pydantic models
│   ├── __init__.py
│   └── requirements.txt
│
├── GIFT/                       # General-purpose web scraper
│   ├── scraper.py              # Tor-routed multi-site scraper
│   ├── urls.csv                # Input URLs
│   ├── User_Agents.json        # UA pool
│   ├── Dockerfile              # Container setup
│   ├── entrypoint.sh           # Docker entrypoint
│   └── test_Cases/             # Test case documentation
│
├── outputs/                    # Runtime outputs (gitignored)
├── requirements.txt
├── pyproject.toml
└── .env                        # API keys (gitignored)
```

---

## 🚀 Quick Start

### 1. Clone & install

```bash
git clone https://github.com/your-username/sentiment-intelligence-enterprise.git
cd sentiment-intelligence-enterprise
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux
pip install -r requirements.txt
```

### 2. Set up environment

```bash
cp .env.example .env
```

Edit `.env`:

```env
CEREBRAS_API_KEY=your_cerebras_api_key_here
```

> Get your free API key at [cerebras.ai](https://cerebras.ai)

### 3. Run the dashboard

```bash
streamlit run app.py
```

---

## 🐳 GIFT Scraper (Docker)

The GIFT scraper runs inside Docker with Tor for anonymous scraping.

```bash
cd GIFT
docker build -t gift-scraper .
docker run --rm \
  -e VIDEO_URL="https://example.com" \
  -v $(pwd)/data:/app/data \
  gift-scraper
```

Add your target URLs to `GIFT/urls.csv` before running.

---

## 🧠 Supported Models

| Model | Speed | Quality |
|---|---|---|
| `llama3.1-8b` | ⚡ Fastest | Good |
| `llama3.1-8b-instruct` | ⚡ Fast | Better |
| `llama3.1-34b` | 🔄 Medium | Great |
| `llama-3.3-70b` | 🐢 Slower | Best |
| `qwen-3-32b` | 🔄 Medium | Great |

All models run at `temperature=0.0` for deterministic, reproducible results.

---

## 📸 Dashboard Preview

| Section | Description |
|---|---|
| KPI Cards | Total comments, latency, token usage, active model |
| Overview Tab | Sentiment verdict + pie chart breakdown |
| Analytics Tab | Latency history, token usage, multi-video comparison |
| Raw Output Tab | Full LLM response text |
| Metadata Tab | Video title, channel, views, description |

---

## ⚙️ Configuration

| Variable | Default | Description |
|---|---|---|
| `CEREBRAS_API_KEY` | — | Required. Cerebras inference API key |
| `TOR_PROXY` | `socks5h://127.0.0.1:9050` | Tor proxy for GIFT scraper |
| `TOR_CONTROL_PORT` | `9051` | Tor control port |
| `WORKERS` | `1` | Parallel scraping workers |
| `ROTATE_MIN` / `ROTATE_MAX` | `5` / `7` | IP rotation frequency |

---

## 🛡️ Privacy & Ethics

- The GIFT scraper respects `robots.txt` by default
- All requests are routed through Tor to protect your IP
- User-agent rotation mimics real browser traffic
- Crawl delays are respected per domain

---

## 📦 Dependencies

- [Streamlit](https://streamlit.io) — Dashboard UI
- [Selenium](https://selenium.dev) — YouTube scraping
- [Cerebras Cloud SDK](https://cerebras.ai) — LLM inference
- [BeautifulSoup4](https://www.crummy.com/software/BeautifulSoup/) — HTML parsing
- [stem](https://stem.torproject.org/) — Tor control
- [Pydantic](https://docs.pydantic.dev) — Data validation
- [matplotlib](https://matplotlib.org) — Charts

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.
