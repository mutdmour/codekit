import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from build_guide import build, page_height, slice_offsets  # noqa: E402

SECTION = """
<h2 id="s{n}">{n}. Section {n}</h2>
<div class="box short"><b>In short</b><ul><li>Point</li></ul></div>
<div class="box ex"><b>Example</b> one</div>
"""
QUIZ = '<h2 id="quiz" data-nolint>Quiz</h2><ol class="quiz">' + "<li>Q<details><summary>Answer</summary>A</details></li>" * 10 + "</ol>"


def build_html(body):
    with tempfile.TemporaryDirectory() as tmp:
        content = os.path.join(tmp, "content.html")
        with open(content, "w") as f:
            f.write(body)
        out = os.path.join(tmp, "guide.html")
        warnings = build(content, out, "My topic", "Written today")
        with open(out) as f:
            return f.read(), warnings


class BuildTest(unittest.TestCase):
    def test_toc_lists_every_section_with_a_checkbox(self):
        html, _ = build_html(SECTION.format(n=0) + SECTION.format(n=1) + QUIZ)
        self.assertIn('<input type="checkbox" data-s="s0"><a href="#s0">0. Section 0</a>', html)
        self.assertIn('<a href="#s1">1. Section 1</a>', html)
        self.assertIn('<a href="#quiz">Quiz</a>', html)
        self.assertIn("Progress: 0/3 sections", html)

    def test_title_subtitle_and_body_are_filled_in(self):
        html, _ = build_html(SECTION.format(n=0) + QUIZ)
        self.assertIn("<title>My topic</title>", html)
        self.assertIn("Written today", html)
        self.assertIn("Section 0", html)
        self.assertNotIn("{{", html)

    def test_clean_content_has_no_warnings(self):
        _, warnings = build_html(SECTION.format(n=0) + QUIZ)
        self.assertEqual(warnings, [])

    def test_missing_image_is_reported(self):
        _, warnings = build_html(SECTION.format(n=0) + '<figure><img src="img/nope.png" alt="x"></figure>' + QUIZ)
        self.assertIn("missing image: img/nope.png", warnings)

    def test_section_without_in_short_box_is_reported(self):
        _, warnings = build_html('<h2 id="s9">9. Bare</h2><p>text</p>' + QUIZ)
        self.assertIn("section 's9' has no 'In short' box", warnings)

    def test_section_without_example_is_reported(self):
        body = '<h2 id="s9">9. No example</h2><div class="box short"><b>In short</b></div>' + QUIZ
        _, warnings = build_html(body)
        self.assertIn("section 's9' has no example box", warnings)

    def test_nolint_section_is_not_checked(self):
        _, warnings = build_html('<h2 id="map" data-nolint>Code map</h2><table></table>' + QUIZ)
        self.assertEqual(warnings, [])

    def test_short_quiz_is_reported(self):
        quiz = '<h2 id="quiz" data-nolint>Quiz</h2><ol class="quiz"><li>Q</li></ol>'
        _, warnings = build_html(SECTION.format(n=0) + quiz)
        self.assertIn("quiz has 1 questions, expected 10-12", warnings)

    def test_headings_inside_comments_are_ignored(self):
        html, warnings = build_html('<!-- each starts with <h2 id="...">Title</h2> -->' + SECTION.format(n=0) + QUIZ)
        self.assertNotIn('href="#..."', html)
        self.assertEqual(warnings, [])

    def test_unclosed_tag_is_reported(self):
        _, warnings = build_html(SECTION.format(n=0) + "<div class='box gap'><ul><li>x</ul>" + QUIZ)
        self.assertTrue(any(w.startswith("unbalanced tag") for w in warnings))


class ScreenshotHelpersTest(unittest.TestCase):
    def test_page_height_is_read_from_the_dumped_dom(self):
        self.assertEqual(page_height('<html data-page-height="17852"><body></body></html>'), 17852)

    def test_page_height_is_none_when_missing(self):
        self.assertIsNone(page_height("<html></html>"))

    def test_slices_cover_the_whole_page(self):
        self.assertEqual(slice_offsets(5000, 2400), [0, 2400, 4800])

    def test_template_reports_height_after_load_and_supports_top_offset(self):
        html, _ = build_html(SECTION.format(n=0) + QUIZ)
        self.assertIn("data-page-height", html)
        self.assertIn("addEventListener('load', measure)", html)
        self.assertIn("get('top')", html)


if __name__ == "__main__":
    unittest.main()
