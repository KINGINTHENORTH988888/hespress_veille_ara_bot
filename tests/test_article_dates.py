import unittest

from article_dates import extract_published_at_from_html


class ArticleDateExtractionTests(unittest.TestCase):
    def test_open_graph_publication_date(self):
        html = '<meta property="article:published_time" content="2026-12-10T08:30:00+01:00">'
        self.assertEqual(
            extract_published_at_from_html(html),
            "2026-12-10T08:30:00+01:00",
        )

    def test_json_ld_publication_date(self):
        html = '''<script type="application/ld+json">
        {"@type":"NewsArticle","datePublished":"2026-12-09T11:15:00Z"}
        </script>'''
        self.assertEqual(
            extract_published_at_from_html(html),
            "2026-12-09T11:15:00+00:00",
        )

    def test_time_datetime_fallback(self):
        html = '<time datetime="2026-12-08">8 ديسمبر 2026</time>'
        self.assertEqual(extract_published_at_from_html(html), "2026-12-08T00:00:00")

    def test_no_publication_date_returns_none(self):
        html = '<meta name="description" content="خبر صحفي">'
        self.assertIsNone(extract_published_at_from_html(html))


if __name__ == "__main__":
    unittest.main()
