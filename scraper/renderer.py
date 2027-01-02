"""
renderer.py - Generates index.html from scored articles.

Features:
  - Toggle Top20 / Full 7-day history
  - Date filter (dropdown per day)
  - Multi-theme filter (combinable, OR logic)
  - Keyword search bar
  - Score tooltip and visual indication for important articles
  - Mini dashboard: articles/day, theme distribution and daily theme trends
  - Compact / detailed mode toggle
  - Paywall: first 3 articles free, rest blurred
  - Access via secret URL param ?access=AK4753ikZS3m
"""

import json
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from html import escape, unescape
from pathlib import Path

from storage import _parse_date

OUTPUT_FILE = Path(__file__).parent.parent / "index.html"
TOP_N = 20
FREE_LIMIT = 3
ACCESS_SECRET = "AK4753ikZS3m"
# Remplace ce placeholder par ton vrai lien Lemon Squeezy une fois validé
LEMON_SQUEEZY_URL = "https://macro-lab.lemonsqueezy.com/checkout/buy/e3f887da-09da-4209-bb0f-516c0a179aca"

THEME_LABELS = {
    "war_conflict":        "War / Conflict",
    "market_crash":        "Market Crash",
    "monetary_emergency":  "Fed Emergency",
    "sovereign_default":   "Default",
    "banking_crisis":      "Banking Crisis",
    "sanctions_major":     "Sanctions",
    "geopolitical_shock":  "Geopolitical Shock",
    "recession":           "Recession",
    "inflation":           "Inflation",
    "oil_energy":          "Oil / Energy",
    "market_volatility":   "Volatility",
    "central_bank":        "Central Bank",
}

THEME_COLORS = dict(zip(THEME_LABELS, [
    "#77c8d4", "#87a9d8", "#c89da6", "#87bfac", "#cbb58d", "#8d9fca",
    "#b79abb", "#6ea6b4", "#c5a18e", "#a6b990", "#a49dbd", "#8ab2aa",
]))

# Lucide and Feather icon license notices are included in dashboard.css.
ICONS = {
    "grid": '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
    "news": '<path d="M15 18h-5"/><path d="M18 14h-8"/><path d="M18 10h-8"/><path d="M5 18V5a1 1 0 0 1 1-1h14a1 1 0 0 1 1 1v13a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-7"/><path d="M10 6h8"/>',
    "activity": '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    "file": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/>',
    "alert": '<path d="m10.3 3.9-8.5 14.8A2 2 0 0 0 3.5 21h17a2 2 0 0 0 1.7-2.3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4M12 17h.01"/>',
    "chart": '<path d="M3 3v18h18"/><path d="m19 9-5 5-4-4-3 3"/>',
    "search": '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    "calendar": '<path d="M8 2v4M16 2v4"/><rect width="18" height="18" x="3" y="4" rx="2"/><path d="M3 10h18"/>',
    "sliders": '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M2 14h4M10 8h4M18 16h4"/>',
}


def _icon(name: str) -> str:
    return (
        '<svg class="icon" width="18" height="18" viewBox="0 0 24 24" fill="none" '
        'stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>'
    )


def _sparkline(values: list[int]) -> str:
    if not values:
        return ""
    low, high = min(values), max(values)
    span = high - low
    points = " ".join(
        f"{i * 100 / max(len(values) - 1, 1):.1f},{26 - ((value - low) * 20 / span if span else 10):.1f}"
        for i, value in enumerate(values)
    )
    return (
        '<svg class="sparkline" viewBox="0 0 100 32" role="img" '
        'aria-label="Évolution quotidienne des articles">'
        f'<polyline points="{points}" fill="none" vector-effect="non-scaling-stroke"/></svg>'
    )


def _parse_pub_day(date_str: str) -> str:
    """Return YYYY-MM-DD or empty string."""
    dt = _article_date({"published_date": date_str})
    return dt.strftime("%Y-%m-%d") if dt else ""


def _article_date(article: dict):
    value = article.get("published_date", "")
    dt = _parse_date(value)
    if dt is None and value:
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _build_statistics(articles: list, now: datetime) -> dict:
    recent = []
    previous = []
    sentiments = Counter()
    sources = Counter()
    themes_recent = Counter()
    themes_previous = Counter()
    for article in articles:
        sources[article.get("source") or "Inconnue"] += 1
        label = article.get("sentiment_label", "Neutral")
        sentiment = "positive" if "Positive" in label else "negative" if "Negative" in label else "neutral"
        sentiments[sentiment] += 1
        published = _article_date(article)
        if published is None or published > now:
            continue
        if published >= now - timedelta(hours=24):
            recent.append(article)
            themes_recent.update(article.get("themes", []))
        elif published >= now - timedelta(hours=48):
            previous.append(article)
            themes_previous.update(article.get("themes", []))
    return {
        "recent": recent,
        "previous": previous,
        "sentiments": sentiments,
        "sources": sources,
        "themes_recent": themes_recent,
        "themes_previous": themes_previous,
    }


def _build_chart_data(all_articles: list) -> tuple:
    today = datetime.now(timezone.utc).date()
    days = [(today - timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    per_day = {d: 0 for d in days}
    per_theme = defaultdict(int)

    for a in all_articles:
        d = _parse_pub_day(a.get("published_date", ""))
        if d in per_day:
            per_day[d] += 1
        for t in a.get("themes", []):
            per_theme[t] += 1

    return per_day, dict(per_theme)


def _build_theme_history(articles: list, days: list[str]) -> dict[str, list[int]]:
    day_indexes = {day: index for index, day in enumerate(days)}
    history = {}
    for article in articles:
        day = _parse_pub_day(article.get("published_date", ""))
        if day not in day_indexes:
            continue
        for theme in set(article.get("themes", [])):
            if theme not in history:
                history[theme] = [0] * len(days)
            history[theme][day_indexes[day]] += 1
    return dict(sorted(history.items(), key=lambda item: (-sum(item[1]), item[0])))


def _build_card(article: dict) -> str:
    raw_title = article.get("title", "No title")
    title = escape(raw_title)
    link = escape(article.get("link", "#"), quote=True)
    source = escape(article.get("source", "Unknown"))
    pub_raw = article.get("published_date", "")
    pub_day = _parse_pub_day(pub_raw)
    score = article.get("score_normalized", 0.0)
    themes = article.get("themes", [])
    keywords = article.get("matched_keywords", [])
    threshold = article.get("alert_threshold", 75.0)
    is_alert = (score >= threshold) or len(themes) > 0

    theme_html = "".join(
        f'<span class="theme-tag">{escape(THEME_LABELS.get(t, t))}</span>'
        for t in themes
    )

    content = article.get("content", "")
    preview = escape(unescape(content[:300]))
    if len(content) > 300:
        preview += "&#8230;"

    kw_display = ", ".join(keywords[:8]) if keywords else "—"
    tooltip = f"Score: {score:.2f} | Seuil: {threshold:.1f} | Sentiment: {article.get('sentiment_label','?')}| Mots-cles: {kw_display}"

    searchable = escape((raw_title + " " + unescape(content[:600])).lower().replace("\n", " "), quote=True)
    published = _article_date(article)
    published_iso = published.isoformat() if published else ""
    published_display = published.strftime("%d/%m/%Y · %H:%M UTC") if published else "Date inconnue"

    alert_cls = " card-alert" if is_alert else ""
    alert_badge = '<span class="alert-badge">Important</span>' if is_alert else ""
    kw_hint = f'<span class="kw-hint">{escape(", ".join(keywords[:5]))}</span>' if keywords else ""
    summary = (
        f'<details class="card-detail" open><summary>Résumé</summary><p class="preview">{preview}</p></details>'
        if content else '<p class="preview card-detail">Résumé indisponible.</p>'
    )

    return (
        f'<article class="card{alert_cls}" '
        f'data-score="{score:.2f}" data-date="{pub_day}" '
        f'data-themes="{escape(",".join(themes), quote=True)}" data-text="{searchable}" '
        f'data-source="{source}" data-published="{published_iso}">\n'
        f'  <div class="card-header"><span class="source-badge">{source}</span>'
        f'<time datetime="{published_iso}" title="{escape(pub_raw, quote=True)}">{published_display}</time>'
        f'<span class="relative-time" data-relative="{published_iso}"></span>'
        f'<span class="card-header-spacer"></span>{alert_badge}</div>\n'
        f'  <h3 class="card-title"><a href="{link}" target="_blank" rel="noopener">{title}</a></h3>\n'
        f'  {summary}\n'
        f'  <div class="card-footer">{theme_html}'
        f'<span class="score-pill" title="{escape(tooltip, quote=True)}">Score {score:.1f}</span>{kw_hint}</div>\n'
        f'</article>'
    )


def _build_card_blurred(article: dict) -> str:
    """Carte floutée pour les non-abonnés."""
    inner = _build_card(article)
    return (
        f'<div class="blurred-wrapper" onclick="showPaywall()">'
        f'<div class="blurred-inner">{inner}</div>'
        f'</div>'
    )


def render_html(all_articles: list, top_articles: list) -> str:
    now_dt = datetime.now(timezone.utc)
    now = now_dt.strftime("%Y-%m-%d %H:%M UTC")
    stats = _build_statistics(all_articles, now_dt)
    threshold_val = top_articles[0].get("alert_threshold", 75.0) if top_articles else 75.0
    threshold_display = f"{threshold_val:.1f}" if isinstance(threshold_val, float) else str(threshold_val)

    alert_count = sum(
        1 for a in all_articles
        if a.get("themes") or a.get("score_normalized", 0) >= threshold_val
    )
    avg_score = round(
        sum(a.get("score_normalized", 0) for a in all_articles) / max(len(all_articles), 1), 1
    )

    per_day, per_theme = _build_chart_data(all_articles)
    chart_days_labels = json.dumps([d[5:] for d in per_day.keys()])
    chart_days_values = json.dumps(list(per_day.values()))
    chart_theme_labels = json.dumps([THEME_LABELS.get(k, k) for k in per_theme.keys()]).replace("<", "\\u003c")
    chart_theme_values = json.dumps(list(per_theme.values()))
    chart_theme_colors = json.dumps([THEME_COLORS.get(k, "#a3b5bc") for k in per_theme])
    theme_history = _build_theme_history(all_articles, list(per_day))
    chart_history_datasets = json.dumps([
        {
            "label": THEME_LABELS.get(theme, theme),
            "data": counts,
            "borderColor": THEME_COLORS.get(theme, "#a3b5bc"),
            "backgroundColor": THEME_COLORS.get(theme, "#a3b5bc"),
        }
        for theme, counts in theme_history.items()
    ]).replace("<", "\\u003c")
    article_sparkline = _sparkline(list(per_day.values()))
    dashboard_css = (Path(__file__).parent / "dashboard.css").read_text(encoding="utf-8")

    today = datetime.now(timezone.utc).date()
    date_options = "\n".join(
        f'<option value="{(today - timedelta(days=i)).isoformat()}">'
        f'{(today - timedelta(days=i)).strftime("%a %d %b")}</option>'
        for i in range(7)
    )

    # TOP CARDS : FREE_LIMIT gratuites, reste flouté
    top_cards = "\n".join(
        _build_card(a) if i < FREE_LIMIT else _build_card_blurred(a)
        for i, a in enumerate(top_articles)
    )

    all_cards = "\n".join(_build_card(a) for a in sorted(
        all_articles, key=lambda x: x.get("score_normalized", 0), reverse=True
    ))
    top_recent = sorted(stats["recent"], key=lambda a: a.get("score_normalized", 0), reverse=True)[:TOP_N]
    recent_cards = "\n".join(
        _build_card(a) if i < FREE_LIMIT else _build_card_blurred(a)
        for i, a in enumerate(top_recent)
    )
    source_options = "\n".join(
        f'<option value="{escape(source, quote=True)}">{escape(source)}</option>'
        for source in sorted(stats["sources"])
    )
    source_rows = "".join(
        f'<div class="insight-row"><span>{escape(source)}</span><strong>{count} <small>· {count / len(all_articles) * 100:.0f}%</small></strong></div>'
        for source, count in stats["sources"].most_common()
    ) or '<p class="empty-note">Aucune source disponible.</p>'
    theme_rows = "".join(
        f'<div class="insight-row"><span>{THEME_LABELS.get(theme, escape(theme))}</span>'
        f'<strong>{count} <small>({count - stats["themes_previous"][theme]:+d} vs période préc.)</small></strong></div>'
        for theme, count in stats["themes_recent"].most_common(5)
    ) or '<p class="empty-note">Aucun thème détecté.</p>'
    sentiment_total = sum(stats["sentiments"].values())
    sentiment_rows = "".join(
        f'<div class="sentiment-item"><span class="sentiment-dot {key}"></span><span>{label}</span>'
        f'<strong>{stats["sentiments"][key]}</strong><small>{stats["sentiments"][key] / sentiment_total * 100 if sentiment_total else 0:.0f}%</small></div>'
        for key, label in (("positive", "Positif"), ("neutral", "Neutre"), ("negative", "Négatif"))
    )
    activity_delta = len(stats["recent"]) - len(stats["previous"])

    theme_filter_btns = "\n".join(
        f'<button class="filter-btn" data-theme="{k}" onclick="toggleTheme(this)">'
        f'{THEME_LABELS[k]}</button>'
        for k in THEME_LABELS.keys()
    )

    js_block = f"""
// ── ACCÈS SECRET ──
// Si URL contient ?access=AK4753ikZS3m → débloque tout + sauvegarde localStorage
const ACCESS_SECRET = "{ACCESS_SECRET}";

function checkAccess() {{
  const params = new URLSearchParams(window.location.search);
  const token = params.get('access');
  if (token === ACCESS_SECRET) {{
    localStorage.setItem('ml_access', ACCESS_SECRET);
    window.history.replaceState({{}}, '', window.location.pathname);
  }}
  return localStorage.getItem('ml_access') === ACCESS_SECRET;
}}

function applyAccess() {{
  if (checkAccess()) {{
    document.querySelectorAll('.blurred-wrapper').forEach(el => {{
      el.classList.add('unlocked');
    }});
  }}
}}

function showPaywall() {{
  if (checkAccess()) return;
  document.getElementById('paywall-modal').classList.add('show');
}}

function closePaywall() {{
  document.getElementById('paywall-modal').classList.remove('show');
}}

// ── VUE & FILTRES ──
let currentView = 'top';
let activeThemes = new Set();
let isCompact = false;
let topPeriod = '7d';

function setView(v) {{
  currentView = v;
  document.getElementById('view-top').classList.toggle('active', v === 'top');
  document.getElementById('view-all').classList.toggle('active', v === 'all');
  document.querySelectorAll('.side-view[data-view]').forEach(btn => {{
    const active = btn.dataset.view === v;
    btn.classList.toggle('active', active);
    if (active) btn.setAttribute('aria-current', 'page');
    else btn.removeAttribute('aria-current');
  }});
  applyFilters();
}}

function setTopPeriod(period) {{
  topPeriod = period;
  document.getElementById('top7Btn').classList.toggle('on', period === '7d');
  document.getElementById('top24Btn').classList.toggle('on', period === '24h');
  document.getElementById('cards-top').classList.toggle('hidden', period !== '7d');
  document.getElementById('cards-top-24').classList.toggle('hidden', period !== '24h');
  applyFilters();
}}

function toggleCompact() {{
  isCompact = !isCompact;
  document.body.classList.toggle('compact-mode', isCompact);
  document.querySelectorAll('.compact-toggle').forEach(btn => {{
    btn.classList.toggle('on', isCompact);
    btn.querySelector('.btn-label').textContent = isCompact ? 'Détails' : 'Compact';
    btn.setAttribute('aria-pressed', String(isCompact));
  }});
}}

function toggleTheme(btn) {{
  const theme = btn.dataset.theme;
  if (activeThemes.has(theme)) {{
    activeThemes.delete(theme);
    btn.classList.remove('on');
  }} else {{
    activeThemes.add(theme);
    btn.classList.add('on');
  }}
  document.getElementById('themeAll').classList.toggle('on', activeThemes.size === 0);
  applyFilters();
}}

function clearThemes() {{
  activeThemes.clear();
  document.querySelectorAll('.filter-btn[data-theme]').forEach(b => b.classList.remove('on'));
  document.getElementById('themeAll').classList.add('on');
  applyFilters();
}}

function resetFilters() {{
  document.getElementById('searchInput').value = '';
  document.getElementById('dateSelect').value = '';
  document.getElementById('sourceSelect').value = '';
  clearThemes();
}}

function applyFilters() {{
  const query   = document.getElementById('searchInput').value.toLowerCase().trim();
  const dateVal = document.getElementById('dateSelect').value;
  const sourceVal = document.getElementById('sourceSelect').value;
  const cid = currentView === 'top' ? (topPeriod === '24h' ? 'cards-top-24' : 'cards-top') : 'cards-all';
  const cards = document.getElementById(cid).children;

  let visible = 0;
  Array.from(cards).forEach(item => {{
    const card = item.matches('.card') ? item : item.querySelector('.card');
    if (!card) return;
    const text = card.dataset.text || '';
    const date = card.dataset.date || '';
    const themes = (card.dataset.themes || '').split(',');

    const matchSearch = !query    || text.includes(query);
    const matchDate   = !dateVal  || date === dateVal;
    const matchSource = !sourceVal || card.dataset.source === sourceVal;
    const matchTheme  = activeThemes.size === 0 || [...activeThemes].some(t => themes.includes(t));

    const show = matchSearch && matchDate && matchSource && matchTheme;
    item.classList.toggle('hidden', !show);
    if (show) visible++;
  }});

  const rc = document.getElementById('resultCount');
  if (rc) rc.textContent = visible + ' article' + (visible !== 1 ? 's' : '') + ' affiché' + (visible !== 1 ? 's' : '');
  document.getElementById('emptyState').hidden = visible !== 0;
}}

function updateRelativeTimes() {{
  document.querySelectorAll('.relative-time[data-relative]').forEach(time => {{
    if (!time.dataset.relative) return;
    const date = new Date(time.dataset.relative);
    if (Number.isNaN(date.getTime())) return;
    const minutes = Math.floor((Date.now() - date.getTime()) / 60000);
    if (minutes < 0) return;
    time.textContent = minutes < 60 ? `il y a ${{minutes}} min` :
      minutes < 1440 ? `il y a ${{Math.floor(minutes / 60)}} h` :
      `il y a ${{Math.floor(minutes / 1440)}} j`;
  }});
}}

// ── CHARTS ──
function initCharts() {{
const compactCharts = window.matchMedia('(max-width: 650px)').matches;
const gridColor = 'rgba(156, 179, 196, 0.09)';
const tickColor = '#91a5b4';
const axisOpts = {{ grid: {{ color: gridColor, drawTicks: false }}, border: {{ display: false }}, ticks: {{ color: tickColor, padding: compactCharts ? 6 : 9, font: {{ size: compactCharts ? 10 : 11 }} }} }};
const countTicks = compactCharts
  ? {{ ...axisOpts.ticks, precision: 0, maxTicksLimit: 4 }}
  : {{ ...axisOpts.ticks, stepSize: 1, maxTicksLimit: 7 }};
document.querySelectorAll('.chart-loading').forEach(el => el.remove());
document.querySelectorAll('[data-chart-container]').forEach(el => el.setAttribute('aria-busy', 'false'));

if (typeof Chart !== 'undefined') {{
Chart.defaults.font.family = 'Inter, system-ui, sans-serif';
Chart.defaults.color = tickColor;
Chart.defaults.animation.duration = window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 350;
Object.assign(Chart.defaults.plugins.tooltip, {{
  backgroundColor: '#192432', titleColor: '#eef5f8', bodyColor: '#c4d2da',
  borderColor: 'rgba(162,185,201,.18)', borderWidth: 1, padding: 10, cornerRadius: 8,
  displayColors: true, boxPadding: 4
}});
new Chart(document.getElementById('chartDays'), {{
  type: 'bar',
  data: {{
    labels: {chart_days_labels},
    datasets: [{{
      data: {chart_days_values},
      backgroundColor: 'rgba(105,185,202,0.52)',
      borderColor: '#7ac2ce',
      borderWidth: 0,
      borderRadius: 3,
      maxBarThickness: 30
    }}]
  }},
  options: {{
    responsive: true, maintainAspectRatio: false,
    plugins: {{ legend: {{ display: false }} }},
    scales: {{ x: {{ ...axisOpts, grid: {{ display: false }} }}, y: {{ ...axisOpts, beginAtZero: true, ticks: countTicks }} }}
  }}
}});

const themeValues = {chart_theme_values};
if (themeValues.length > 0 && themeValues.some(v => v > 0)) {{
  new Chart(document.getElementById('chartThemes'), {{
    type: 'doughnut',
    data: {{
      labels: {chart_theme_labels},
      datasets: [{{
        data: themeValues,
        backgroundColor: {chart_theme_colors},
        borderWidth: 0
      }}]
    }},
    options: {{
      responsive: true, maintainAspectRatio: false, cutout: '72%',
      plugins: {{ legend: {{ display: true, position: compactCharts ? 'bottom' : 'right',
        labels: {{ color: '#aabcc5', font: {{ size: compactCharts ? 11 : 10 }}, boxWidth: compactCharts ? 7 : 12, boxHeight: compactCharts ? 7 : 12, padding: compactCharts ? 10 : 6, usePointStyle: compactCharts }}
      }} }}
    }}
  }});
}} else {{
  document.getElementById('chartThemes').parentElement.innerHTML +=
    '<p style="color:#8b949e;font-size:12px;text-align:center;margin-top:30px">Aucun thème critique détecté</p>';
}}

const historyDatasets = {chart_history_datasets};
if (historyDatasets.length) {{
  const historyChart = new Chart(document.getElementById('chartThemeHistory'), {{
    type: 'line',
    data: {{
      labels: {chart_days_labels},
      datasets: historyDatasets.map(dataset => ({{
        ...dataset, borderWidth: 2, pointRadius: compactCharts ? 0 : 2, pointHoverRadius: 5, tension: 0.3
      }}))
    }},
    options: {{
      responsive: true, maintainAspectRatio: false,
      interaction: {{ mode: compactCharts ? 'nearest' : 'index', intersect: false }},
      plugins: {{ legend: {{ display: false }} }},
      scales: {{ x: {{ ...axisOpts, grid: {{ display: false }} }}, y: {{ ...axisOpts, beginAtZero: true, ticks: countTicks }} }}
    }}
  }});
  const legend = document.getElementById('themeHistoryLegend');
  historyChart.data.datasets.forEach((dataset, index) => {{
    const button = document.createElement('button');
    const dot = document.createElement('span');
    button.type = 'button';
    button.className = 'history-legend-btn';
    button.setAttribute('aria-pressed', 'true');
    dot.className = 'history-legend-dot';
    dot.style.backgroundColor = dataset.borderColor;
    button.append(dot, document.createTextNode(dataset.label));
    button.addEventListener('click', () => {{
      const visible = !historyChart.isDatasetVisible(index);
      historyChart.setDatasetVisibility(index, visible);
      button.setAttribute('aria-pressed', String(visible));
      historyChart.update();
    }});
    legend.appendChild(button);
  }});
}} else {{
  document.getElementById('chartThemeHistory').parentElement.insertAdjacentHTML(
    'afterend', '<p class="empty-note">Aucun thème détecté sur cette période.</p>'
  );
}}
}} else {{
  document.querySelectorAll('.chart-box canvas').forEach(canvas => {{
    canvas.insertAdjacentHTML('afterend', '<p class="chart-error" role="status">Graphique indisponible. Vérifiez votre connexion, puis actualisez la page.</p>');
  }});
}}
}}

applyAccess();
applyFilters();
updateRelativeTimes();
let chartsInitialized = false;
let chartFailureShown = false;
function startCharts() {{
  if (typeof Chart !== 'undefined') {{
    if (chartsInitialized) return;
    document.querySelectorAll('.chart-error').forEach(el => el.remove());
    chartsInitialized = true;
    initCharts();
  }} else if (!chartFailureShown) {{
    chartFailureShown = true;
    initCharts();
  }}
}}
window.addEventListener('DOMContentLoaded', startCharts);
window.setTimeout(startCharts, 8000);
"""

    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Macro Lab — {now}</title>
  <script defer src="https://cdn.jsdelivr.net/npm/chart.js@4.4.0/dist/chart.umd.min.js"></script>
  <style>
    :root {{
      --bg:#0d1117; --surface:#161b22; --surface2:#1c2128;
      --border:#30363d; --text:#c9d1d9; --muted:#8b949e;
      --accent:#58a6ff; --green:#3fb950; --yellow:#d29922;
      --red:#f85149; --tag-bg:#1f2937; --alert:#ff7b72;
    }}
    *{{box-sizing:border-box;margin:0;padding:0}}
    body{{background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-size:14px;line-height:1.6}}
    header{{background:var(--surface);border-bottom:1px solid var(--border);padding:12px 20px;display:flex;align-items:center;gap:10px;position:sticky;top:0;z-index:200;flex-wrap:wrap}}
    header h1{{font-size:17px;font-weight:700;color:var(--accent);white-space:nowrap}}
    .header-meta{{color:var(--muted);font-size:11px;margin-left:auto;text-align:right;line-height:1.5}}
    .btn{{background:var(--tag-bg);color:var(--text);border:1px solid var(--border);padding:5px 12px;border-radius:6px;cursor:pointer;font-size:12px;transition:all .15s;white-space:nowrap}}
    .btn:hover{{background:var(--border)}}
    .btn.on{{background:var(--accent);color:#000;border-color:var(--accent)}}
    main{{max-width:980px;margin:0 auto;padding:20px 16px}}
    .dashboard{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin-bottom:14px}}
    .stat-card{{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:11px 14px}}
    .stat-label{{font-size:10px;text-transform:uppercase;color:var(--muted);letter-spacing:.05em}}
    .stat-value{{font-size:22px;font-weight:700;color:var(--accent);margin-top:2px}}
    .charts-row{{display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:14px}}
    @media(max-width:600px){{.charts-row{{grid-template-columns:1fr}}}}
    .chart-box{{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:14px}}
    .chart-title{{font-size:10px;text-transform:uppercase;color:var(--muted);margin-bottom:10px;letter-spacing:.06em}}
    .chart-box canvas{{max-height:155px}}
    .toolbar{{background:var(--surface2);border:1px solid var(--border);border-radius:8px;padding:12px 14px;margin-bottom:14px;display:flex;flex-direction:column;gap:9px}}
    .toolbar-row{{display:flex;gap:8px;align-items:center;flex-wrap:wrap}}
    .toolbar-label{{font-size:11px;color:var(--muted);white-space:nowrap;min-width:64px}}
    .search-input{{background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:6px;padding:5px 10px;font-size:13px;flex:1;min-width:160px;outline:none}}
    .search-input:focus{{border-color:var(--accent)}}
    .date-select{{background:var(--bg);color:var(--text);border:1px solid var(--border);border-radius:6px;padding:5px 8px;font-size:12px;cursor:pointer;outline:none}}
    .result-count{{font-size:11px;color:var(--muted);margin-left:auto}}
    .filter-btn{{background:var(--tag-bg);color:var(--muted);border:1px solid var(--border);padding:3px 10px;border-radius:20px;cursor:pointer;font-size:11px;transition:all .15s}}
    .filter-btn:hover{{border-color:var(--accent);color:var(--text)}}
    .filter-btn.on{{background:rgba(248,81,73,.18);color:var(--red);border-color:rgba(248,81,73,.5)}}
    .section-title{{font-size:11px;text-transform:uppercase;color:var(--muted);letter-spacing:.08em;margin-bottom:10px;padding-bottom:6px;border-bottom:1px solid var(--border)}}
    .card{{background:var(--surface);border:1px solid var(--border);border-radius:8px;padding:14px;margin-bottom:10px;transition:border-color .15s;position:relative}}
    .card:hover{{border-color:var(--accent)}}
    .card-alert{{border-color:rgba(255,123,114,.45)!important;animation:pulse 2.5s ease-in-out infinite}}
    @keyframes pulse{{0%,100%{{box-shadow:0 0 0 1px rgba(255,123,114,.15)}}50%{{box-shadow:0 0 0 3px rgba(255,123,114,.35)}}}}
    .card-header{{display:flex;align-items:center;gap:7px;margin-bottom:7px;flex-wrap:wrap}}
    .source-badge{{background:var(--tag-bg);color:var(--muted);font-size:10px;padding:2px 7px;border-radius:4px;border:1px solid var(--border)}}
    .score-pill{{font-size:11px;font-weight:700;padding:2px 8px;border-radius:4px;border:1px solid;cursor:help;position:relative}}
    .score-pill:hover::after{{content:attr(title);position:absolute;bottom:calc(100% + 6px);left:0;background:var(--surface2);border:1px solid var(--border);color:var(--text);padding:7px 10px;border-radius:6px;font-size:11px;white-space:pre-wrap;max-width:300px;z-index:999;pointer-events:none;line-height:1.5;font-weight:400}}
    .theme-tag{{font-size:10px;background:rgba(248,81,73,.12);color:var(--red);padding:2px 7px;border-radius:4px;border:1px solid rgba(248,81,73,.25)}}
    .alert-badge{{font-size:10px;background:rgba(255,123,114,.2);color:var(--alert);padding:2px 7px;border-radius:4px;border:1px solid rgba(255,123,114,.4);font-weight:700}}
    .card-title{{font-size:14px;margin-bottom:5px;line-height:1.4}}
    .card-title a{{color:var(--text);text-decoration:none}}
    .card-title a:hover{{color:var(--accent)}}
    .preview{{color:var(--muted);font-size:12px;margin-bottom:7px;line-height:1.5}}
    .card-footer{{font-size:11px;color:var(--muted);display:flex;gap:12px;flex-wrap:wrap}}
    .kw-hint{{color:#58a6ff77;font-size:10px}}
    .compact-mode .card-detail{{display:none!important}}
    .compact-mode .card{{padding:9px 14px;margin-bottom:6px}}
    .hidden{{display:none!important}}
    .view{{display:none}}.view.active{{display:block}}
    /* ── PAYWALL ── */
    .blurred-wrapper{{position:relative;cursor:pointer;margin-bottom:10px;border-radius:8px;overflow:hidden}}
    .blurred-inner{{filter:blur(4px);pointer-events:none;user-select:none}}
    .blurred-wrapper::after{{
      content:'🔒 Contenu Premium — Cliquez pour accéder';
      position:absolute;top:50%;left:50%;
      transform:translate(-50%,-50%);
      background:var(--accent);color:#000;
      padding:8px 18px;border-radius:8px;
      font-size:13px;font-weight:700;
      white-space:nowrap;pointer-events:none;
      box-shadow:0 4px 20px rgba(88,166,255,0.4)
    }}
    .blurred-wrapper.unlocked .blurred-inner{{filter:none;pointer-events:auto;user-select:auto}}
    .blurred-wrapper.unlocked{{cursor:default}}
    .blurred-wrapper.unlocked::after{{display:none}}
    #paywall-modal{{
      display:none;position:fixed;inset:0;
      background:rgba(0,0,0,0.8);z-index:9999;
      align-items:center;justify-content:center
    }}
    #paywall-modal.show{{display:flex}}
    .paywall-box{{
      background:var(--surface);border:1px solid var(--border);
      border-radius:12px;padding:36px;max-width:420px;width:90%;
      text-align:center
    }}
    .paywall-box h2{{color:var(--accent);margin-bottom:12px;font-size:22px}}
    .paywall-box p{{color:var(--muted);margin-bottom:20px;font-size:14px;line-height:1.7}}
    .paywall-features{{text-align:left;margin-bottom:24px;color:var(--text);font-size:13px;line-height:2}}
    .paywall-btn{{
      background:var(--accent);color:#000;border:none;
      padding:13px 28px;border-radius:8px;font-size:15px;
      font-weight:700;cursor:pointer;width:100%;margin-bottom:10px;
      text-decoration:none;display:block
    }}
    .paywall-btn:hover{{opacity:0.9}}
    .paywall-close{{
      background:transparent;color:var(--muted);
      border:1px solid var(--border);padding:8px 20px;
      border-radius:8px;cursor:pointer;font-size:13px;width:100%
    }}
    :root{{--bg:#070b11;--surface:#0d131c;--surface2:#101923;--border:rgba(180,209,221,.13);--text:#eaf3f5;--muted:#a3b5bc;--accent:#60d4e4;--tag-bg:#12202b;--alert:#f29aa4}}
    body{{font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;font-size:13px}}
    .shell{{min-height:100vh;display:flex}}
    .sidebar{{width:228px;flex:0 0 228px;background:#090e15;border-right:1px solid var(--border);padding:24px 14px;position:sticky;top:0;height:100vh}}
    .brand{{display:flex;align-items:center;gap:10px;padding:0 8px 25px}}
    .brand-icon{{display:grid;place-items:center;width:34px;height:34px;border:1px solid rgba(96,212,228,.32);border-radius:9px;color:#60d4e4;background:rgba(96,212,228,.08);font-size:18px}}
    .brand strong{{display:block;font-size:14px;line-height:1.2}}
    .brand small,.eyebrow,.side-label{{font-family:ui-monospace,monospace;text-transform:uppercase;letter-spacing:.13em;color:#84969e;font-size:9px}}
    .workspace{{border:1px solid var(--border);border-radius:10px;padding:11px;color:var(--text);margin-bottom:26px}}
    .workspace small{{display:block;color:#84969e;font-size:10px}}
    .side-label{{padding:0 10px 8px}}
    .side-view{{width:100%;display:flex;gap:10px;text-align:left;background:transparent;border:0;border-radius:8px;color:var(--muted);padding:11px;cursor:pointer}}
    .side-view:hover,.side-view.active{{background:rgba(96,212,228,.12);color:#abedf4}}
    .content-shell{{min-width:0;flex:1}}
    header{{min-height:72px;height:auto;background:rgba(7,11,17,.95);padding:12px 30px;border-color:var(--border);flex-wrap:wrap}}
    header h1{{font-size:12px;color:var(--muted);font-weight:500;flex:0 0 auto}}
    .header-sources{{display:flex;align-items:center;justify-content:center;flex:1 1 260px;flex-wrap:wrap;gap:6px;min-width:0;max-width:100%}}
    .tracked-source-label{{font-size:10px;color:var(--muted);margin-right:3px}}
    .tracked-source{{border:1px solid rgba(96,212,228,.22);border-radius:6px;background:rgba(96,212,228,.08);color:#c6eff4;padding:4px 8px;font-size:11px;overflow-wrap:anywhere;max-width:100%}}
    .tracked-source-empty{{font-size:11px;color:var(--muted)}}
    .header-meta{{margin-left:0;font-size:13px;font-weight:600;color:#d4e9ec;white-space:nowrap}}
    main{{max-width:1800px;padding:28px 30px 50px}}
    .page-heading{{display:flex;justify-content:space-between;align-items:end;gap:15px;margin-bottom:20px}}
    .page-heading h2{{font-size:22px;letter-spacing:-.04em;margin-top:3px}}
    .page-heading p{{color:#93a5ac;font-size:11px;margin-top:4px}}
    .dashboard{{grid-template-columns:repeat(4,minmax(0,1fr));gap:10px}}
    .stat-card,.chart-box,.toolbar{{border-radius:12px;background:var(--surface);border-color:var(--border)}}
    .stat-card{{min-height:100px;padding:15px;border-top:2px solid #60d4e4;background:linear-gradient(145deg,rgba(96,212,228,.08),transparent 65%),var(--surface)}}
    .stat-card:nth-child(2){{border-top-color:#67dcb3;background:linear-gradient(145deg,rgba(103,220,179,.08),transparent 65%),var(--surface)}}
    .stat-card:nth-child(3){{border-top-color:#f29aa4;background:linear-gradient(145deg,rgba(242,154,164,.08),transparent 65%),var(--surface)}}
    .stat-card:nth-child(4){{border-top-color:#a78bfa;background:linear-gradient(145deg,rgba(167,139,250,.08),transparent 65%),var(--surface)}}
    .stat-label{{font-size:10px;text-transform:none;letter-spacing:0}}
    .stat-value{{font-size:22px;color:var(--text);letter-spacing:-.03em}}
    .stat-detail{{font-size:10px;color:#93a5ac;margin-top:3px}}
    .stat-card:nth-child(1) .stat-value{{color:#8ce4ed}}
    .stat-card:nth-child(2) .stat-value{{color:#8ee8c8}}
    .stat-card:nth-child(3) .stat-value{{color:#f5aab2}}
    .stat-card:nth-child(4) .stat-value{{color:#c6b5ff}}
    .charts-row{{grid-template-columns:1.4fr 1fr;gap:10px}}
    .chart-box{{padding:16px;min-width:0}}
    .chart-title{{font-family:ui-monospace,monospace;font-size:9px;color:#a0b7bf}}
    .chart-box canvas{{max-height:160px}}
    .theme-history{{margin-bottom:14px}}
    .theme-history-chart{{height:240px;position:relative}}
    .theme-history .theme-history-chart canvas{{max-height:none}}
    .theme-history-note{{font-size:10px;color:#93a5ac;margin:-4px 0 12px}}
    .history-legend{{display:flex;flex-wrap:wrap;gap:7px;margin-top:12px}}
    .history-legend-btn{{display:flex;align-items:center;gap:6px;border:1px solid var(--border);border-radius:7px;background:#0b141c;color:var(--text);padding:5px 8px;cursor:pointer;font:inherit;font-size:10px}}
    .history-legend-btn[aria-pressed="false"]{{opacity:.45}}
    .history-legend-dot{{width:8px;height:8px;flex:0 0 8px;border-radius:50%}}
    .insights{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-bottom:14px}}
    .insight-row,.sentiment-item{{display:flex;align-items:center;gap:8px;padding:9px 0;border-bottom:1px solid var(--border);font-size:11px}}
    .insight-row:last-child,.sentiment-item:last-child{{border-bottom:0}}
    .insight-row span,.sentiment-item span:nth-child(2){{flex:1;color:var(--muted)}}
    .insight-row small,.sentiment-item small{{color:#93a5ac;font-weight:400;font-size:10px}}
    .sentiment-dot{{width:7px;height:7px;border-radius:50%;background:#8dafff}}
    .sentiment-dot.positive{{background:#67dcb3}}.sentiment-dot.negative{{background:#f29aa4}}
    .empty-note{{color:#93a5ac;font-size:11px;padding:10px 0}}
    .toolbar{{padding:15px;margin-top:22px}}
    .toolbar-row{{gap:8px}}
    .toolbar-label{{min-width:0}}
    .search-input,.date-select,.btn,.filter-btn{{background:#0b141c;border-color:var(--border);color:var(--muted);border-radius:7px}}
    .search-input{{padding:9px 12px}}
    .date-select,.btn{{padding:8px 10px}}
    .btn.on,.filter-btn.on{{background:rgba(96,212,228,.16);border-color:#60d4e4;color:#dbfaff}}
    .btn:hover,.filter-btn:hover{{background:#142833;color:var(--text)}}
    .result-count{{white-space:nowrap}}
    .list-heading{{display:flex;align-items:center;gap:10px;margin:20px 0 10px}}
    .section-title{{flex:1;border:0;margin:0;padding:0;color:var(--text);font-size:12px;letter-spacing:0;text-transform:none;font-weight:600}}
    .card{{background:var(--surface);border-color:var(--border);border-radius:10px;padding:16px 18px}}
    .card-alert{{border-color:var(--border)!important;animation:none}}
    .card:hover{{border-color:rgba(96,212,228,.55)}}
    .card-title{{font-size:14px;font-weight:600;margin:9px 0}}
    .card-title a:hover{{color:#8ce4ed}}
    .preview{{font-size:12px;color:#a3b5bc}}
    .card details{{margin:7px 0;color:#82dbe7;font-size:11px}}
    .card summary{{cursor:pointer;width:max-content}}
    .card details .preview{{margin:8px 0}}
    .theme-tag{{background:rgba(167,139,250,.12);border-color:rgba(167,139,250,.25);color:#cbbaff}}
    .alert-badge{{background:rgba(242,154,164,.12);border-color:rgba(242,154,164,.28);color:#f5aab2}}
    .kw-hint{{color:#82bbc4}}
    .blurred-wrapper::after{{background:#60d4e4;box-shadow:none}}
    button:focus-visible,input:focus-visible,select:focus-visible,a:focus-visible{{outline:2px solid #60d4e4;outline-offset:2px}}
    @media(max-width:900px){{.sidebar{{width:170px;flex-basis:170px}}.dashboard{{grid-template-columns:repeat(2,minmax(0,1fr))}}.insights{{grid-template-columns:1fr 1fr}}}}
    @media(max-width:650px){{.shell{{display:block}}.sidebar{{position:static;width:auto;height:auto;padding:12px 16px;display:flex;align-items:center;gap:8px;overflow:auto;border-right:0;border-bottom:1px solid var(--border)}}.brand{{padding:0;margin-right:auto}}.brand small,.workspace,.side-label{{display:none}}.side-view{{width:auto;white-space:nowrap}}header{{height:auto;min-height:55px;padding:10px 16px;flex-wrap:wrap}}header h1{{flex:1 1 auto}}.header-sources{{order:4;flex:1 0 100%;justify-content:flex-start}}.header-meta{{margin-left:auto;font-size:12px}}main{{padding:20px 14px 40px}}.charts-row,.insights{{grid-template-columns:1fr}}.page-heading{{align-items:start;flex-direction:column}}.result-count{{margin-left:0}}}}
  </style>
  <style>{dashboard_css}</style>
</head>
<body>

<!-- MODAL PAYWALL -->
<div id="paywall-modal">
  <div class="paywall-box">
    <h2>Macro Lab Premium</h2>
    <p>Accède aux <strong>20 meilleures alertes macro</strong> en temps réel, triées par score d'impact.</p>
    <div class="paywall-features">
      Top 20 articles scorés en temps réel<br>
      Alertes Telegram &amp; Discord<br>
      Historique 7 jours complet<br>
      Filtres thèmes &amp; recherche avancée
    </div>
    <a class="paywall-btn" href="{LEMON_SQUEEZY_URL}" target="_blank">
      Accès complet — 9€/mois
    </a>
    <button class="paywall-close" onclick="closePaywall()">Continuer en gratuit (3 articles)</button>
  </div>
</div>

<div class="shell">
<aside class="sidebar">
  <div class="side-label">Explorer</div>
  <nav aria-label="Navigation principale">
    <button class="side-view active" data-view="top" aria-current="page" onclick="setView('top')">{_icon("grid")}<span>À la une</span></button>
    <button class="side-view" data-view="all" onclick="setView('all')">{_icon("news")}<span>Tous les articles</span></button>
    <button class="side-view compact-toggle mobile-compact-btn" id="mobileCompactBtn" aria-pressed="false" onclick="toggleCompact()">{_icon("sliders")}<span class="btn-label">Compact</span></button>
  </nav>
  <button class="btn compact-toggle sidebar-compact" id="compactBtn" aria-pressed="false" onclick="toggleCompact()">{_icon("sliders")}<span class="btn-label">Compact</span></button>
</aside>
<div class="content-shell">
<header>
  <div class="header-product"><strong>MacroLab</strong> <span>-</span> Market Intelligence</div>
  <div class="header-meta">Mis à jour : {now}</div>
</header>

<main>
  <div class="page-heading"><div><h2>Vue d’ensemble</h2><p>Les 7 derniers jours, sauf indication contraire.</p></div></div>
  <div class="dashboard">
    <div class="stat-card"><div class="stat-top"><div class="stat-label">Articles</div>{_icon("file")}</div><div class="stat-body"><div><div class="stat-value">{len(all_articles)}</div><div class="stat-detail">Dans le corpus</div></div>{article_sparkline}</div></div>
    <div class="stat-card"><div class="stat-top"><div class="stat-label">Activité · 24 h</div>{_icon("activity")}</div><div class="stat-value">{len(stats["recent"])}</div><div class="stat-detail"><span class="delta">{activity_delta:+d}</span> vs période précédente</div></div>
    <div class="stat-card"><div class="stat-top"><div class="stat-label">Articles en alerte</div>{_icon("alert")}</div><div class="stat-value">{alert_count}</div><div class="stat-detail">Seuil actuel : {threshold_display}</div></div>
    <div class="stat-card"><div class="stat-top"><div class="stat-label">Score moyen</div>{_icon("chart")}</div><div class="stat-value">{avg_score}</div><div class="stat-detail">Score combiné du corpus</div></div>
  </div>

  <div class="workspace-grid">
  <div class="chart-box theme-history">
    <div class="panel-heading"><div><div class="panel-eyebrow">DYNAMIQUE</div><h3 class="chart-title">Évolution des thèmes</h3></div>{_icon("activity")}</div>
    <p class="theme-history-note">Articles par jour · UTC</p>
    <div class="theme-history-chart" data-chart-container aria-busy="true"><div class="chart-loading" aria-hidden="true"></div><canvas id="chartThemeHistory" role="img" aria-label="Évolution quotidienne des articles par thème"></canvas></div>
    <div class="history-legend" id="themeHistoryLegend" aria-label="Afficher ou masquer les thèmes"></div>
    <p class="legend-note">Sélectionnez un thème pour afficher ou masquer sa courbe.</p>
  </div>

  <div class="charts-row">
    <div class="chart-box volume-chart">
      <div class="panel-heading"><div><div class="panel-eyebrow">VOLUME</div><h3 class="chart-title">Articles par jour</h3></div>{_icon("chart")}</div>
      <div class="chart-body" data-chart-container aria-busy="true"><div class="chart-loading" aria-hidden="true"></div><canvas id="chartDays" role="img" aria-label="Nombre d’articles par jour"></canvas></div>
    </div>
    <div class="chart-box distribution-chart">
      <div class="panel-heading"><div><div class="panel-eyebrow">RÉPARTITION</div><h3 class="chart-title">Thèmes détectés</h3></div>{_icon("grid")}</div>
      <div class="chart-body" data-chart-container aria-busy="true"><div class="chart-loading" aria-hidden="true"></div><canvas id="chartThemes" role="img" aria-label="Répartition des thèmes détectés"></canvas></div>
    </div>
  </div>

  <aside class="insights" aria-label="Analyse complémentaire">
    <div class="chart-box"><div class="panel-eyebrow">ANALYSE</div><h3 class="chart-title">Sentiment des articles</h3>{sentiment_rows}<p class="empty-note methodology-note">Analyse lexicale.</p></div>
    <div class="chart-box"><div class="panel-eyebrow">À SUIVRE</div><h3 class="chart-title">Thèmes dominants · 24 h</h3>{theme_rows}</div>
    <div class="chart-box"><div class="panel-eyebrow">COUVERTURE</div><h3 class="chart-title">Répartition par source</h3>{source_rows}</div>
  </aside>

  <section class="feed-section" aria-label="Actualités">
  <div class="feed-heading"><div><div class="panel-eyebrow">FLUX D'ACTUALITÉS</div><h2>Articles</h2></div><span class="result-count" id="resultCount" aria-live="polite"></span></div>
  <div class="toolbar">
    <div class="toolbar-row">
      <label class="search-control">{_icon("search")}<input class="search-input" id="searchInput" type="text" aria-label="Rechercher un article" placeholder="Rechercher un article..." oninput="applyFilters()"></label>
      <label class="sr-only" for="dateSelect">Jour</label>
      <select class="date-select" id="dateSelect" onchange="applyFilters()">
        <option value="">Tous les jours</option>
        {date_options}
      </select>
      <label for="sourceSelect" class="sr-only">Source</label>
      <select class="date-select" id="sourceSelect" onchange="applyFilters()"><option value="">Toutes les sources</option>{source_options}</select>
      <button class="btn" onclick="resetFilters()">Réinitialiser</button>
    </div>
    <div class="toolbar-row">
      <span class="toolbar-label">Thèmes</span>
      <button class="filter-btn on" id="themeAll" onclick="clearThemes()">Tous</button>
      {theme_filter_btns}
    </div>
  </div>

  <div class="view active" id="view-top">
    <div class="list-heading"><div class="section-title">Articles à la une</div><button class="btn" id="top24Btn" onclick="setTopPeriod('24h')">24 h</button><button class="btn on" id="top7Btn" onclick="setTopPeriod('7d')">7 jours</button></div>
    <div id="cards-top">{top_cards}</div>
    <div id="cards-top-24" class="hidden">{recent_cards}</div>
  </div>

  <div class="view" id="view-all">
    <div class="list-heading"><div class="section-title">Historique complet ({len(all_articles)} articles)</div></div>
    <div id="cards-all">{all_cards}</div>
  </div>
  <div id="emptyState" class="empty-state" hidden>{_icon("search")}<strong>Aucun article trouvé</strong><p>Essayez de modifier ou de réinitialiser vos filtres.</p><button class="btn" onclick="resetFilters()">Réinitialiser les filtres</button></div>
  </section>
  </div>
</main>
</div>
</div>

<script>
{js_block}
</script>
</body>
</html>"""


def generate(all_articles: list, top_articles: list) -> None:
    html = render_html(all_articles, top_articles)
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Generated {OUTPUT_FILE} ({len(html):,} bytes, {len(all_articles)} articles)")