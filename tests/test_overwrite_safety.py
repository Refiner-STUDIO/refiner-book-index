"""Offline tests: a failed add or overwrite must leave the old index and catalog byte-for-byte unchanged,
and must exit with an error. Uses a tiny PDF written by the test itself (no download)."""
import hashlib, io, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import add_book, index_book, lib


def make_pdf(path, lines):
    """Write a one-page text PDF."""
    text = "BT /F1 12 Tf 14 TL 72 720 Td " + " ".join(f"({l}) Tj T*" for l in lines) + " ET"
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
            b"/Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d >>\nstream\n%s\nendstream" % (len(text), text.encode("ascii")),
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, offsets = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (i, o)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    with open(path, "wb") as f:
        f.write(out)


FIRST = ["BREWING BASICS", "The kettle should be warmed before the leaves go in.",
         "Water for black tea must be just off the boil.", "Steep the leaves for four minutes and pour."]
SECOND = ["GREEN TEA", "Green tea wants cooler water than black tea does.",
          "Steep the leaves for two minutes only.", "Longer steeping makes the liquor bitter."]


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class OverwriteSafety(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="book-index-safety-")
        self.old_home, self.old_env = lib.HOME, os.environ.get("BOOK_INDEX_HOME")
        lib.set_home(self.home)
        os.environ["BOOK_INDEX_HOME"] = self.home
        self.pdf1, self.pdf2 = os.path.join(self.home, "one.pdf"), os.path.join(self.home, "two.pdf")
        make_pdf(self.pdf1, FIRST)
        make_pdf(self.pdf2, SECOND)
        self.db = os.path.join(self.home, "books", "tea.db")
        self.saved = (lib.save_catalog, add_book.check, sys.argv)

    def tearDown(self):
        lib.save_catalog, add_book.check, sys.argv = self.saved
        lib.set_home(self.old_home)
        if self.old_env is None:
            os.environ.pop("BOOK_INDEX_HOME", None)
        else:
            os.environ["BOOK_INDEX_HOME"] = self.old_env
        shutil.rmtree(self.home, ignore_errors=True)

    def call(self, module, *argv):
        """Run a script's main() in-process. Returns its exit code (0 = success)."""
        sys.argv = [module.__name__ + ".py", *argv]
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                module.main()
        except SystemExit as e:
            return e.code if e.code is not None else 0
        return 0

    def state(self):
        return (digest(self.db), lib.snapshot_catalog())

    def leftovers(self):
        return [n for n in os.listdir(os.path.join(self.home, "books")) if n not in ("tea.db", "_archive")] + \
               [n for n in os.listdir(self.home) if n.endswith(".tmp")]

    def add_first(self):
        self.assertEqual(self.call(add_book, self.pdf1, "--id", "tea", "--title", "Tea"), 0)

    def break_catalog_save(self):
        def boom(entries):
            raise OSError("disk full (simulated)")
        lib.save_catalog = boom

    def break_final_check(self):
        real = add_book.check
        def failing(book_id, home, quiet=False):
            r = real(book_id, home, quiet=True)
            if os.path.abspath(home) == os.path.abspath(self.home):
                r.returncode = 1
            return r
        add_book.check = failing

    def test_good_add_and_overwrite_work(self):
        self.add_first()
        before = digest(self.db)
        self.assertEqual(self.call(add_book, self.pdf2, "--id", "tea", "--title", "Tea 2", "--overwrite"), 0)
        self.assertNotEqual(digest(self.db), before)
        self.assertEqual([e["title"] for e in lib.load_catalog()], ["Tea 2"])
        self.assertEqual(len(os.listdir(os.path.join(self.home, "books", "_archive"))), 1)
        self.assertEqual(self.leftovers(), [])

    def test_overwrite_refused_without_flag(self):
        self.add_first()
        before = self.state()
        self.assertNotEqual(self.call(add_book, self.pdf2, "--id", "tea", "--title", "Tea 2"), 0)
        self.assertEqual(self.state(), before)

    def test_overwrite_rolls_back_when_catalog_save_fails(self):
        self.add_first()
        before = self.state()
        self.break_catalog_save()
        code = self.call(add_book, self.pdf2, "--id", "tea", "--title", "Tea 2", "--overwrite")
        self.assertIn("STOP", str(code))
        self.assertEqual(self.state(), before)
        self.assertEqual(self.leftovers(), [])

    def test_overwrite_rolls_back_when_final_health_check_fails(self):
        self.add_first()
        before = self.state()
        self.break_final_check()
        code = self.call(add_book, self.pdf2, "--id", "tea", "--title", "Tea 2", "--overwrite")
        self.assertIn("STOP", str(code))
        self.assertEqual(self.state(), before)
        self.assertEqual(self.leftovers(), [])

    def test_overwrite_with_unreadable_pdf_changes_nothing(self):
        self.add_first()
        before = self.state()
        bad = os.path.join(self.home, "bad.pdf")
        with open(bad, "wb") as f:
            f.write(b"this is not a pdf")
        self.assertNotEqual(self.call(add_book, bad, "--id", "tea", "--title", "Bad", "--overwrite"), 0)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.leftovers(), [])

    def test_failed_first_add_leaves_nothing_behind(self):
        for breaker in (self.break_catalog_save, self.break_final_check):
            breaker()
            code = self.call(add_book, self.pdf1, "--id", "tea", "--title", "Tea")
            self.assertIn("STOP", str(code))
            self.assertFalse(os.path.exists(self.db))
            self.assertEqual(lib.load_catalog(), [])
            self.assertEqual(self.leftovers(), [])
            lib.save_catalog, add_book.check = self.saved[0], self.saved[1]

    def test_index_book_alone_rolls_back_when_catalog_save_fails(self):
        self.assertEqual(self.call(index_book, self.pdf1, "--id", "tea", "--title", "Tea"), 0)
        before = self.state()
        self.break_catalog_save()
        code = self.call(index_book, self.pdf2, "--id", "tea", "--title", "Tea 2", "--overwrite")
        self.assertIn("STOP", str(code))
        self.assertEqual(self.state(), before)
        self.assertEqual(self.leftovers(), [])


if __name__ == "__main__":
    unittest.main()
