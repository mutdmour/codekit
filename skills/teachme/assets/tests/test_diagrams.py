import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from diagrams import Diagram, sequence_diagram  # noqa: E402


class LintTest(unittest.TestCase):
    def test_clean_diagram_has_no_warnings(self):
        d = Diagram(600, 300, "Clean")
        d.box("a", 40, 100, 160, 60, "A")
        d.box("b", 400, 100, 160, 60, "B")
        d.arrow("a", "b", "calls")
        self.assertEqual(d.lint(), [])

    def test_arrow_through_another_box_is_reported(self):
        d = Diagram(800, 300)
        d.box("a", 40, 100, 120, 60, "A")
        d.box("mid", 330, 100, 120, 60, "Middle")
        d.box("b", 640, 100, 120, 60, "B")
        d.arrow("a", "b")
        warnings = d.lint()
        self.assertEqual(len(warnings), 1)
        self.assertIn("a→b crosses box 'mid'", warnings[0])

    def test_arrow_routed_around_a_box_is_clean(self):
        d = Diagram(800, 400)
        d.box("a", 40, 100, 120, 60, "A")
        d.box("mid", 330, 100, 120, 60, "Middle")
        d.box("b", 640, 100, 120, 60, "B")
        d.arrow("a", "b", start=(100, 160), via=[(100, 260), (700, 260)], end=(700, 160))
        self.assertEqual(d.lint(), [])

    def test_label_on_top_of_a_box_is_reported(self):
        d = Diagram(600, 300)
        d.box("a", 40, 100, 160, 60, "A")
        d.box("b", 220, 100, 160, 60, "B")
        d.arrow("a", "b", "a long label here")
        self.assertTrue(any("label 'a long label here' overlaps box" in w for w in d.lint()))

    def test_overlapping_labels_are_reported(self):
        d = Diagram(600, 400)
        d.box("a", 40, 100, 100, 60, "A")
        d.box("b", 460, 100, 100, 60, "B")
        d.box("c", 40, 110, 100, 60, "C")
        d.box("e", 460, 110, 100, 60, "E")
        d.arrow("a", "b", "first label")
        d.arrow("c", "e", "second label")
        self.assertTrue(any("labels 'first label' and 'second label' overlap" in w for w in d.lint()))

    def test_text_wider_than_its_box_is_reported(self):
        d = Diagram(600, 300)
        d.box("a", 40, 100, 80, 60, "A very long box label")
        self.assertTrue(any("text overflows box 'a'" in w for w in d.lint()))

    def test_arrow_through_the_title_band_is_reported(self):
        d = Diagram(600, 300, "A title")
        d.box("a", 40, 100, 100, 60, "A")
        d.box("b", 400, 100, 100, 60, "B")
        d.arrow("a", "b", start=(90, 100), via=[(90, 30), (450, 30)], end=(450, 100))
        self.assertTrue(any("a→b runs through the title" in w for w in d.lint()))

    def test_arrow_through_a_group_label_is_reported(self):
        d = Diagram(600, 400)
        d.group(20, 60, 560, 300, "Private Linux VM")
        d.box("a", 60, 260, 100, 60, "A")
        d.box("top", 60, 10, 100, 40, "Top")
        d.arrow("top", "a", start=(110, 50), end=(110, 260))
        self.assertTrue(any("crosses group label 'Private Linux VM'" in w for w in d.lint()))


class SequenceTest(unittest.TestCase):
    def test_sequence_diagram_has_one_lane_box_per_lane(self):
        d = sequence_diagram("Flow", [("u", "User", "accent"), ("s", "Server", "server")],
                             [("u", "s", "hello"), ("s", "u", "hi", "back")])
        self.assertEqual(sorted(d.boxes), ["s", "u"])
        self.assertIn("1. hello", d.svg())
        self.assertIn("2. hi", d.svg())


class SaveTest(unittest.TestCase):
    def test_save_writes_svg_and_returns_lint_warnings(self):
        d = Diagram(400, 200)
        d.box("a", 20, 20, 40, 40, "Too long for this box")
        with tempfile.TemporaryDirectory() as tmp:
            warnings = d.save("demo", svg_dir=tmp, png_dir=tmp, png=False)
            self.assertTrue(os.path.exists(os.path.join(tmp, "demo.svg")))
        self.assertTrue(warnings)


if __name__ == "__main__":
    unittest.main()
