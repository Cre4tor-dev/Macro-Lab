import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scraper"))

import renderer


class RendererTests(unittest.TestCase):
    def test_statistics_use_publication_time_and_exclude_future_dates(self):
        now = datetime(2027, 1, 2, 12, tzinfo=timezone.utc)
        articles = [
            {"published_date": "2027-01-02T12:00:00Z", "source": "A", "themes": ["recession"], "sentiment_label": "Extreme Negative"},
            {"published_date": "2027-01-01T12:00:00Z", "source": "A", "themes": ["recession"], "sentiment_label": "Positive"},
            {"published_date": "2026-12-31T12:00:00Z", "source": "B", "themes": ["recession"]},
            {"published_date": "2027-01-02T12:00:01Z", "source": "B"},
            {"published_date": "invalid", "source": "B"},
        ]
        stats = renderer._build_statistics(articles, now)
        self.assertEqual(len(stats["recent"]), 2)
        self.assertEqual(len(stats["previous"]), 1)
        self.assertEqual(stats["themes_recent"]["recession"], 2)
        self.assertEqual(stats["themes_previous"]["recession"], 1)
        self.assertEqual(stats["sentiments"], {"negative": 1, "positive": 1, "neutral": 3})
        self.assertEqual(stats["sources"], {"A": 2, "B": 3})

    def test_publication_day_supports_iso_and_rss_dates(self):
        self.assertEqual(renderer._parse_pub_day("2027-01-02"), "2027-01-02")
        self.assertEqual(renderer._parse_pub_day("2027-01-02T01:00:00.123+02:00"), "2027-01-01")
        self.assertEqual(renderer._parse_pub_day("Sat, 02 Jan 2027 12:00:00 +0000"), "2027-01-02")
        self.assertEqual(renderer._parse_pub_day("not a date"), "")

    def test_theme_history_counts_each_article_once_per_theme_and_utc_day(self):
        days = ["2026-12-31", "2027-01-01", "2027-01-02"]
        articles = [
            {"published_date": "2027-01-01T01:00:00+02:00", "themes": ["war_conflict", "recession", "recession"]},
            {"published_date": "2027-01-02T12:00:00Z", "themes": ["war_conflict"]},
            {"published_date": "2026-12-30", "themes": ["recession"]},
            {"published_date": "invalid", "themes": ["inflation"]},
        ]
        self.assertEqual(
            renderer._build_theme_history(articles, days),
            {"war_conflict": [1, 0, 1], "recession": [1, 0, 0]},
        )
        self.assertEqual(renderer._build_theme_history([], days), {})

    def test_cards_escape_article_text_and_provide_filter_data(self):
        card = renderer._build_card({
            "title": 'A "quoted" <headline>',
            "content": 'text "quoted"',
            "source": 'A "source"',
            "link": "https://example.com/?a=1&b=2",
            "published_date": "2027-01-02T12:00:00Z",
        })
        self.assertIn("A &quot;quoted&quot; &lt;headline&gt;", card)
        self.assertIn('data-source="A &quot;source&quot;"', card)
        self.assertIn('data-published="2027-01-02T12:00:00+00:00"', card)
        self.assertIn("02/01/2027 · 12:00 UTC", card)
        self.assertIn("a=1&amp;b=2", card)
        self.assertIn('<details class="card-detail" open>', card)

    def test_article_importance_uses_existing_threshold_and_themes(self):
        article = {"title": "Title", "score_normalized": 4, "alert_threshold": 5, "themes": []}
        self.assertNotIn("Important</span>", renderer._build_card(article))
        article["themes"] = ["recession"]
        self.assertIn("Important</span>", renderer._build_card(article))
        article["themes"] = []
        article["score_normalized"] = 5
        self.assertIn("Important</span>", renderer._build_card(article))

    def test_sparkline_is_only_generated_for_available_data(self):
        self.assertEqual(renderer._sparkline([]), "")
        self.assertIn('aria-label="Évolution quotidienne des articles"', renderer._sparkline([0, 0, 0]))

    def test_empty_page_contains_filter_and_statistics_controls(self):
        html = renderer.render_html([], [])
        for expected in ('id="sourceSelect"', 'id="cards-top-24"', 'id="top24Btn"', "Sentiment des articles", "Aucune source disponible."):
            self.assertIn(expected, html)
        self.assertIn('id="emptyState" class="empty-state" hidden', html)
        self.assertEqual(html.count('class="chart-loading"'), 3)

    def test_dashboard_uses_one_update_label_and_clear_time_windows(self):
        html = renderer.render_html([], [])
        self.assertEqual(html.count("Mis à jour :"), 1)
        self.assertNotIn("Page générée", html)
        self.assertNotIn("Macro intelligence center", html)
        self.assertNotIn("pas un indicateur de marché", html)
        self.assertIn("Les 7 derniers jours, sauf indication contraire.", html)
        self.assertIn("Activité · 24 h", html)
        self.assertIn("Thèmes dominants · 24 h", html)

    def test_removed_dashboard_labels_are_absent(self):
        html = renderer.render_html([], []).casefold()
        for label in ("données du dernier cycle", "collecte programmée", "veille économique", "espace d'analyse"):
            self.assertNotIn(label, html)
        self.assertNotIn('<h1><span>Intelligence</span>', html)

    def test_header_shows_product_name_without_source_badges(self):
        html = renderer.render_html([], [])
        self.assertIn('<div class="header-product"><strong>MacroLab</strong> <span>-</span> Market Intelligence</div>', html)
        self.assertNotIn("Sources suivies", html)
        self.assertNotIn('class="tracked-source"', html)
        self.assertNotIn("<strong>Macro Lab</strong>", html)
        self.assertNotIn('class="brand-icon"', html)


if __name__ == "__main__":
    unittest.main()
