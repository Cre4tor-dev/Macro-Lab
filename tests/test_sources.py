import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scraper"))

import feedparser
import sources


class YahooFinanceSourceTests(unittest.TestCase):
    @patch("sources.feedparser.parse")
    def test_fetches_official_headline_feeds_with_balanced_volume(self, parse):
        entries = [
            feedparser.FeedParserDict(
                title=f"Headline {index}",
                link=f"https://example.com/{index}",
                published="Sat, 02 Jan 2027 12:00:00 +0000",
                updated="Sat, 02 Jan 2027 12:00:00 +0000",
                summary="Summary",
            )
            for index in range(7)
        ]
        parse.return_value = feedparser.FeedParserDict(status=200, bozo=False, entries=entries)
        source = sources.YahooFinanceSource()

        articles = source.fetch()

        self.assertEqual(len(articles), len(source.FEEDS) * source.MAX_PER_FEED)
        self.assertEqual(parse.call_count, len(source.FEEDS))
        for call in parse.call_args_list:
            self.assertTrue(call.args[0].startswith("https://feeds.finance.yahoo.com/rss/2.0/headline?"))
        self.assertEqual(articles[0]["source"], "Yahoo Finance")
        self.assertEqual(articles[0]["title"], "Headline 0")
        self.assertEqual(articles[0]["content"], "Summary")

    @patch("sources.feedparser.parse")
    def test_http_error_is_logged_and_skipped(self, parse):
        parse.return_value = feedparser.FeedParserDict(status=404, bozo=True, entries=[])
        source = sources.YahooFinanceSource()
        source.FEEDS = source.FEEDS[:1]

        with self.assertLogs("sources", level="ERROR") as logs:
            articles = source.fetch()

        self.assertEqual(articles, [])
        self.assertIn("HTTP 404", "\n".join(logs.output))


if __name__ == "__main__":
    unittest.main()
