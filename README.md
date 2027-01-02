# Macro Lab — Personal Macro Intelligence System

> Automated market & geopolitical intelligence. Scrapes hourly, scores intelligently, deploys to static HTML.

## Architecture

```
GitHub Repository
  └── .github/workflows/scrape.yml   ← Cron: every hour
        │
        ▼
  GitHub Actions Runner (ubuntu, ~100MB RAM peak)
        │
        ▼
  scraper/main.py
    ├── sources.py       → Fetch RSS + full article content
    ├── scoring.py       → BM25 keyword scoring + dynamic normalization
    ├── storage.py       → 7-day sliding window, dedup, persist
    ├── alerts.py        → Telegram / Email / Webhook
    └── renderer.py      → Generate index.html
        │
        ▼
  data.json  +  index.html
        │
        ▼ git commit + push (only if changed)
        │
        ▼
  Vercel (auto-deploy on push) → https://your-domain.vercel.app
```

## Scoring Pipeline

```
Raw text (title × 3 + content)
  → Financial sentiment and BM25-style keyword relevance
  → Critical theme detection adds to relevance
  → Combined score = 0.4 × absolute sentiment + 0.6 × relevance
  → Temporary fixed alert threshold of 5.0
  → Relevant if score ≥ 5.0; themes can also trigger an alert
```

The scorer currently computes percentile normalization and an adaptive threshold,
but replaces them with the combined raw score and a fixed threshold before
display and alerts. Scores shown in the dashboard are therefore not percentages.

## Dashboard

The dashboard offers Top 20 views for the last 24 hours or the full seven-day
corpus, plus filters for date, source, themes and search. Statistics include
articles from the last 24 hours versus the preceding 24 hours, sentiment and
source distribution over the corpus, and leading themes in the last 24 hours.
The theme trend chart shows daily article counts in UTC; use its legend to
show or hide individual themes.
Time windows are evaluated when the page is generated, using article publication
dates; articles without a valid date are excluded from time-window counts.
Sentiment is a lexical classification of articles, not a market indicator.
The centered header displays the MacroLab product name and the latest page
generation time.
Dashboard styles are maintained in `scraper/dashboard.css` and embedded in
the generated HTML; Chart.js remains the only external UI library. On phone-sized
screens, the view switcher and compact-mode toggle stay sticky while scrolling, chart headings and
legends are centered, secondary chart annotations are hidden, and tooltips show
the nearest theme rather than every theme at once.

## Setup

### 1. Create GitHub repository and push code

```bash
git init
git remote add origin https://github.com/yourusername/macro-lab
git add .
git commit -m "init: macro lab"
git push -u origin main
```

### 2. Connect Vercel

- Go to https://vercel.com → New Project → Import from GitHub
- Framework: Other (static)
- Root directory: `/`
- No build command needed
- Vercel auto-deploys on every push

### 3. Enable GitHub Actions

The workflow is in `.github/workflows/scrape.yml`. It runs automatically at `0 * * * *`.

Manual trigger: GitHub → Actions → "Macro Lab Hourly Scrape" → Run workflow

### 4. Configure Alerts (optional)

Set these in **GitHub → Settings → Secrets → Actions**:

| Secret | Description |
|--------|-------------|
| `TELEGRAM_BOT_TOKEN` | From @BotFather |
| `TELEGRAM_CHAT_ID` | Your chat or channel ID |
| `SMTP_HOST` | e.g. `smtp.gmail.com` |
| `SMTP_PORT` | `587` |
| `SMTP_USER` | Your email |
| `SMTP_PASSWORD` | App password |
| `ALERT_EMAIL` | Destination email |
| `WEBHOOK_URL` | Slack/Discord webhook |

### 5. Local testing

```bash
pip install -r requirements.txt
python scraper/main.py
```

## Adding New Sources

Yahoo Finance uses its official per-asset headline feeds for the S&P 500,
Nasdaq, crude oil, gold, EUR/USD and US Treasury yields. The retired general
Yahoo Finance RSS endpoints are not used. Each cycle reads at most five
headlines per asset to keep source volume balanced.

In `scraper/sources.py`, implement the source class pattern:

```python
class BloombergSource:
    NAME = "Bloomberg"
    FEEDS = ["https://feeds.bloomberg.com/markets/news.rss"]

    def fetch(self) -> list[dict]:
        articles = []
        feed = feedparser.parse(self.FEEDS[0])
        for entry in feed.entries[:15]:
            articles.append(make_article(
                source=self.NAME,
                title=entry.get("title", ""),
                link=entry.get("link", ""),
                published_date=entry.get("published", ""),
                content=entry.get("summary", ""),
            ))
        return articles

# Register:
ACTIVE_SOURCES = [NYTimesSource(), ReutersSource(), BloombergSource()]
```

## Project Structure

```
macro-lab/
├── .github/
│   └── workflows/
│       └── scrape.yml          ← Hourly cron job
├── scraper/
│   ├── main.py                 ← Orchestrator
│   ├── sources.py              ← Multi-source scraper
│   ├── scoring.py              ← BM25 + dynamic normalization
│   ├── storage.py              ← Sliding window persistence
│   ├── alerts.py               ← Telegram / Email / Webhooks
│   ├── renderer.py             ← Static HTML generator
│   └── dashboard.css           ← Dashboard styles embedded in HTML
├── data.json                   ← 7-day rolling corpus
├── index.html                  ← Auto-generated dashboard
├── vercel.json                 ← Vercel deployment config
├── requirements.txt
└── .gitignore
```

## Resource Footprint

| Metric | Estimate |
|--------|----------|
| RAM peak (GitHub Actions) | ~80–120 MB |
| CPU time per run | 2–5 min |
| GitHub Actions minutes/month | ~50–70 (within free tier) |
| Repo size growth | Stable: 7-day purge keeps data.json ~1–3 MB |
| Vercel bandwidth | Negligible (static HTML) |

## Evolution Roadmap

### 3-Month Plan
- [ ] Add Reuters, Bloomberg (via RSS), FT sources
- [ ] Telegram alert integration (env vars are ready)
- [ ] Per-source score weighting configuration (YAML config file)
- [ ] Add Chart.js sparkline of hourly score evolution to dashboard
- [ ] Score history JSON (`score_history.json`) for trend visualization

### 6-Month Plan
- [ ] Lightweight semantic embeddings via `sentence-transformers` (distilbert, ~80MB, runs fine on Actions)
- [ ] Macro regime detection: classify each run as Risk-On / Risk-Off / Crisis
- [ ] Synthetic macro index: weighted composite of top-10 article scores
- [ ] Multi-language sources (Le Monde, Nikkei English, Handelsblatt)
- [ ] Weekly digest email with top articles + score chart
- [ ] Optional: Supabase free tier for historical score series (replacing JSON once needed)

### Longer Term (Quant Lab)
- [ ] Factor signals extracted from article themes (geopolitical risk index, policy uncertainty index)
- [ ] Correlation analysis: article score spikes vs VIX, SPX, DXY next-day moves
- [ ] Backtest framework: did high scores predict next-day vol expansion?
- [ ] Python Jupyter notebook connected to data.json for ad-hoc analysis
