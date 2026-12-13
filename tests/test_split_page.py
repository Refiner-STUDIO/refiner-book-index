"""Offline tests of the passage splitter and its heading rule, on made-up text (no book needed)."""
import os, sys, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import index_book

FULL = "The kettle should be warmed before the leaves go in, and the water must be just off the boil"   # a full-width line


def kinds(text):
    return [(text[s:e], k) for s, e, k in index_book.split_page(text)]


def headings(text):
    return [t for t, k in kinds(text) if k == "heading"]


class HeadingRule(unittest.TestCase):
    def test_capital_line_after_a_finished_sentence_is_a_heading(self):
        text = FULL + ".\nCHAPTER TWO\nGreen tea wants cooler water. Steep it for two minutes.\n"
        self.assertEqual(headings(text), ["CHAPTER TWO"])

    def test_heading_at_the_top_of_a_page(self):
        self.assertEqual(headings("BREWING BASICS\n" + FULL + ".\n"), ["BREWING BASICS"])

    def test_heading_after_a_short_line_without_punctuation(self):
        # a short line (page header, name, address) is not a wrapped sentence
        self.assertEqual(headings(FULL + ".\nA Guide to Tea 12\nWATER AND HEAT\n" + FULL + ".\n"), ["WATER AND HEAT"])

    def test_two_line_heading_is_kept_whole(self):
        self.assertEqual(headings(FULL + ".\nPART ONE\nTHE LEAF\n" + FULL + ".\n"), ["PART ONE\nTHE LEAF"])

    def test_capitals_that_finish_a_wrapped_sentence_are_not_a_heading(self):
        text = FULL + "\nTEA.\n" + FULL + ".\n"
        self.assertEqual(headings(text), [])
        self.assertIn("TEA.", " ".join(t for t, k in kinds(text) if k == "sentence"))

    def test_decorated_marker_lines_are_not_headings(self):
        self.assertEqual(headings(FULL + ".\n*** END OF THE SAMPLE ***\n_WATERMARK\n" + FULL + ".\n"), [])

    def test_a_paragraph_in_capitals_is_not_a_heading(self):
        caps = "THIS GUIDE IS PROVIDED AS IS, WITHOUT ANY PROMISE THAT THE TEA WILL TASTE GOOD\n" * 3
        self.assertEqual(headings(FULL + ".\n" + caps + FULL + ".\n"), [])

    def test_no_text_is_lost_when_capitals_are_treated_as_prose(self):
        text = FULL + "\nTEA.\n*** NOTE ***\n" + FULL + ".\n"
        joined = " ".join(t for t, _ in kinds(text))
        for word in ("kettle", "TEA.", "NOTE", "boil"):
            self.assertIn(word, joined)


class Splitter(unittest.TestCase):
    def test_passages_are_exact_slices_in_order(self):
        text = "KINDS OF TEA\nBlack tea is fully oxidised. Green tea is not.\nFigure 1 shows the leaf.\n"
        spans = index_book.split_page(text)
        self.assertEqual([k for _, _, k in spans], ["heading", "sentence", "sentence", "caption"])
        self.assertEqual(spans, sorted(spans))
        self.assertEqual(text[spans[1][0]:spans[1][1]], "Black tea is fully oxidised.")

    def test_abbreviation_does_not_end_a_sentence(self):
        got = [t for t, k in kinds("Dr. Okakura wrote about tea. It was 1906.\n") if k == "sentence"]
        self.assertEqual(got, ["Dr. Okakura wrote about tea.", "It was 1906."])

    def test_column_of_short_cells_is_a_table(self):
        self.assertEqual([k for _, k in kinds("Black\n95 C\n4 min\nGreen\n80 C\n2 min\n")], ["table"])


if __name__ == "__main__":
    unittest.main()
