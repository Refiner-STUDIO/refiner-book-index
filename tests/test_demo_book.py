"""Extraction-quality tests on the sample book (downloaded on first run, skipped when offline).

check_book.py only proves an index is consistent with itself: an extractor that drops words or scrambles the
reading order still passes it. These tests compare the index with known facts about the book instead.

Self-check: set BOOK_INDEX_TEST_EXTRACTION to run the same tests against a deliberately worse extractor and
watch them fail:
    layout  - pypdf's layout mode (changes line structure)
    lossy   - blanks every fifth page and drops every twentieth word
"""
import os, re, shutil, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import demo_book

WORDS = 59767            # words (\w+) in the whole PDF
WORD_TOLERANCE = 0.005   # 0.5 %
CHAPTERS = [             # (heading text, PDF page). In this edition the printed page equals the PDF page.
    ("I. LAYING PLANS", 22), ("II. WAGING WAR", 25), ("III. ATTACK BY STRATAGEM", 28),
    ("IV. TACTICAL DISPOSITIONS", 32), ("V. ENERGY", 35), ("VI. WEAK POINTS AND STRONG", 38),
    ("VII. MANEUVERING", 43), ("VIII. VARIATION IN TACTICS", 49), ("IX. THE ARMY ON THE MARCH", 53),
    ("X. TERRAIN", 60), ("XI. THE NINE SITUATIONS", 65), ("XII. THE ATTACK BY FIRE", 80),
    ("XIII. THE USE OF SPIES", 84)]
IN_ORDER = [             # phrases that must appear in the text in this order
    "Sun Tzu said: The art of war is of vital importance to the State",
    "All warfare is based on deception",
    "supreme excellence consists in breaking the enemy's resistance without fighting",
    "Whoever is first in the field and awaits the coming of the enemy",
    "The art of war recognizes nine varieties of ground",
    "There are five ways of attacking with fire",
    "Hence the use of spies, of whom there are five classes"]

home = None
con = None
skip = None


def _one_line(s):
    return re.sub(r"\s+", " ", s).strip()


def setUpModule():
    global home, con, skip
    try:
        pdf = demo_book.fetch()
    except demo_book.Unavailable as e:
        skip = str(e)
        return
    home = tempfile.mkdtemp(prefix="book-index-test-")
    os.environ["BOOK_INDEX_HOME"] = home
    sys.path.insert(0, ROOT)
    import index_book, lib
    lib.set_home(home)   # lib may already be imported by another test module
    mode = os.environ.get("BOOK_INDEX_TEST_EXTRACTION", "")
    if mode == "layout":
        from pypdf import PdfReader
        index_book.extract_pages = lambda p: [(x.extract_text(extraction_mode="layout") or "") for x in PdfReader(p).pages]
    elif mode == "lossy":
        good = index_book.extract_pages
        def lossy(p):
            out = []
            for i, t in enumerate(good(p)):
                out.append("" if i % 5 == 4 else re.sub(r"((?:\S+\s+){19})\S+", r"\1", t))
            return out
        index_book.extract_pages = lossy
    argv = sys.argv
    sys.argv = ["index_book.py", pdf, "--id", demo_book.BOOK_ID, "--title", demo_book.TITLE]
    try:
        index_book.main()
    finally:
        sys.argv = argv
    con = lib.open_ro(os.path.join(home, "books", demo_book.BOOK_ID + ".db"))


def tearDownModule():
    if con is not None:
        con.close()
    if home:
        shutil.rmtree(home, ignore_errors=True)


def search(query, limit=5):
    env = dict(os.environ, BOOK_INDEX_HOME=home)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "search.py"), query, "--book", demo_book.BOOK_ID,
                        "--limit", str(limit)], capture_output=True, text=True, encoding="utf-8", env=env)
    return r.stdout.strip().splitlines()


class DemoBook(unittest.TestCase):
    def setUp(self):
        if skip:
            self.skipTest(skip)

    def pages(self):
        return [t for (t,) in con.execute("select text from source_pages order by pdf_page")]

    def test_page_count(self):
        self.assertEqual(len(self.pages()), 96)

    def test_no_near_blank_pages(self):
        low = [i + 1 for i, t in enumerate(self.pages()) if len(t.strip()) < 50]
        self.assertEqual(low, [], "pages with almost no text")
        flagged = con.execute("select count(*) from source_pages where incomplete=1").fetchone()[0]
        self.assertEqual(flagged, 0)

    def test_total_words_within_tolerance(self):
        n = sum(len(re.findall(r"\w+", t)) for t in self.pages())
        self.assertLessEqual(abs(n - WORDS), WORDS * WORD_TOLERANCE, f"{n} words, expected about {WORDS}")

    def test_reading_order(self):
        text = _one_line(" ".join(self.pages()))
        at = [text.find(p) for p in IN_ORDER]
        self.assertNotIn(-1, at, f"phrase not found: {[p for p, a in zip(IN_ORDER, at) if a < 0]}")
        self.assertEqual(at, sorted(at), "phrases are out of order")

    def test_lines_are_not_padded_or_merged(self):
        # a page of running text keeps short lines; layout-style extraction pads or joins them
        longest = max(len(l) for t in self.pages() for l in t.split("\n"))
        self.assertLess(longest, 200, "a line is far wider than the page")
        runs = sum(len(re.findall(r" {4,}", t)) for t in self.pages())
        self.assertLess(runs, 50, "many long runs of spaces inside the text")

    def test_all_13_chapter_headings_on_known_pages(self):
        got = {_one_line(t): pg for pg, t in con.execute(
            """select sp.pdf_page, substr(sp.text, p.start_char+1, p.end_char-p.start_char) from passages p
               join source_pages sp on sp.id=p.page_id where p.kind='heading'""")}
        for title, page in CHAPTERS:
            self.assertEqual(got.get(title), page, f"heading {title!r}")

    def test_passages_carry_their_chapter(self):
        for title, _ in CHAPTERS:
            n = con.execute("select count(*) from passages where chapter=?", (title,)).fetchone()[0]
            self.assertGreater(n, 20, f"few passages labelled {title!r}")

    def test_chapter_title_search_ranks_the_heading_first(self):
        for title, page in CHAPTERS:
            words = title.split(". ", 1)[1].lower()
            out = search(words, limit=1)
            self.assertTrue(out and out[0].startswith(f"[{demo_book.BOOK_ID}] pdf p.{page} / printed p.{page} /"),
                            f"{words!r} -> {out[:1]}")
            self.assertTrue(out[0].endswith(": " + title), f"{words!r} -> {out[:1]}")

    def test_heaven_first_on_page_23(self):
        first = con.execute("""select sp.pdf_page, sp.printed_page from passages_fts f join passages p on p.id=f.rowid
                               join source_pages sp on sp.id=p.page_id where passages_fts match 'heaven'
                               order by p.id limit 1""").fetchone()
        self.assertEqual(first, (23, 23))
        out = search("Heaven")
        self.assertTrue(out[0].startswith(f"[{demo_book.BOOK_ID}] pdf p.23 / printed p.23 /"), out[:1])
        self.assertEqual(con.execute("select count(*) from passages_fts where passages_fts match 'heaven'").fetchone()[0], 14)


if __name__ == "__main__":
    unittest.main()
