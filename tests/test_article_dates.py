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

    def test_arabic_visible_date(self):
        html = '<div class="post-date">14 دجنبر 2026 - 12:30</div>'
        self.assertEqual(
            extract_published_at_from_html(html),
            "2026-12-14T12:30:00",
        )

    def test_arabic_digits_and_month_alias(self):
        html = '<time>١٤ ديسمبر ٢٠٢٦</time>'
        self.assertEqual(
            extract_published_at_from_html(html),
            "2026-12-14T00:00:00",
        )

    def test_date_created_is_not_mistaken_for_publication_date(self):
        html = '''<script type="application/ld+json">
        {"@type":"NewsArticle","dateCreated":"2026-12-09T11:15:00Z"}
        </script>'''
        self.assertIsNone(extract_published_at_from_html(html))

    def test_no_publication_date_returns_none(self):
        html = '<meta name="description" content="خبر صحفي">'
        self.assertIsNone(extract_published_at_from_html(html))

    def test_json_ld_graph_publication_date(self):
        html = '''<script type="application/ld+json">
        {"@graph":[{"@type":"NewsArticle","datePublished":"2026-12-11T09:00:00+01:00"}]}
        </script>'''
        self.assertEqual(
            extract_published_at_from_html(html),
            "2026-12-11T09:00:00+01:00",
        )

    def test_modified_time_is_not_used_as_publication_date(self):
        html = '<meta property="article:modified_time" content="2026-12-14T12:00:00Z">'
        self.assertIsNone(extract_published_at_from_html(html))

    def test_visible_article_date_class(self):
        html = '<span class="article-date">12 دجنبر 2026 - 08:45</span>'
        self.assertEqual(
            extract_published_at_from_html(html),
            "2026-12-12T08:45:00",
        )

    def test_visible_arabic_time_without_datetime(self):
        html = '<time>١٤ ديسمبر ٢٠٢٦</time>'
        self.assertEqual(
            extract_published_at_from_html(html),
            "2026-12-14T00:00:00",
        )




class ArticleTitleExtractionTests(unittest.TestCase):
    def test_prefers_article_h1_over_body_text(self):
        from article_dates import extract_article_title_from_html

        html = """
        <article>
          <h1>عنوان المقال الصحيح</h1>
          <p>هذا نص طويل من متن المقال وليس عنوانا له.</p>
        </article>
        """
        self.assertEqual(extract_article_title_from_html(html), "عنوان المقال الصحيح")

    def test_uses_open_graph_title_when_h1_missing(self):
        from article_dates import extract_article_title_from_html

        html = '<meta property="og:title" content="عنوان من بيانات الناشر">'
        self.assertEqual(
            extract_article_title_from_html(html),
            "عنوان من بيانات الناشر",
        )

    def test_uses_json_ld_headline_as_last_fallback(self):
        from article_dates import extract_article_title_from_html

        html = '<script type="application/ld+json">{"@type":"NewsArticle","headline":"عنوان من البيانات المنظمة"}</script>'
        self.assertEqual(
            extract_article_title_from_html(html),
            "عنوان من البيانات المنظمة",
        )

    def test_detects_body_excerpt_copied_into_title(self):
        from article_dates import is_suspicious_article_title

        title = "أ" * 220
        summary = title + " وبقية نص الخبر"
        self.assertTrue(is_suspicious_article_title(title, summary))

    def test_does_not_flag_normal_short_headline(self):
        from article_dates import is_suspicious_article_title

        self.assertFalse(
            is_suspicious_article_title("عنوان صحفي قصير", "ملخص مختلف للمقال")
        )
    def test_preserves_repaired_title_against_stale_listing_excerpt(self):
        from article_dates import should_preserve_official_title

        stale_title = "أ" * 220
        stale_summary = stale_title + " بقية النص"
        self.assertTrue(
            should_preserve_official_title(
                "hespress_article_h1_or_metadata", stale_title, stale_summary
            )
        )

    def test_does_not_preserve_when_no_official_title_was_saved(self):
        from article_dates import should_preserve_official_title

        stale_title = "أ" * 220
        stale_summary = stale_title + " بقية النص"
        self.assertFalse(should_preserve_official_title(None, stale_title, stale_summary))

if __name__ == "__main__":
    unittest.main()
