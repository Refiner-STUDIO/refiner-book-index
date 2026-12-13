"""Index one PDF into books/<id>.db. The source PDF is only read, never changed. No OCR.

python index_book.py "<pdf>" --id <id> --title "<title>" [--project "<label>"] [--page-offset N] [--overwrite]
"""
import argparse, datetime, hashlib, os, re, sqlite3, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib

LOW_TEXT = 50  # stripped characters; below this a page is marked incomplete

SCHEMA = """
CREATE TABLE books (id INTEGER PRIMARY KEY, title TEXT NOT NULL, edition TEXT, file_name TEXT NOT NULL,
  sha256 TEXT NOT NULL, page_offset INTEGER NOT NULL, size_bytes INTEGER, source_path TEXT, project TEXT);
CREATE TABLE source_pages (id INTEGER PRIMARY KEY, book_id INTEGER NOT NULL REFERENCES books(id),
  pdf_page INTEGER NOT NULL, printed_page INTEGER, text TEXT NOT NULL, incomplete INTEGER NOT NULL DEFAULT 0,
  UNIQUE (book_id, pdf_page));
CREATE TRIGGER source_pages_no_update BEFORE UPDATE ON source_pages BEGIN SELECT RAISE(ABORT,'source_pages is read-only'); END;
CREATE TABLE passages (id INTEGER PRIMARY KEY, page_id INTEGER NOT NULL REFERENCES source_pages(id),
  start_char INTEGER NOT NULL, end_char INTEGER NOT NULL, chapter TEXT,
  kind TEXT NOT NULL CHECK (kind IN ('heading','sentence','caption','table','explanation')));
CREATE VIRTUAL TABLE passages_fts USING fts5(text, tokenize='unicode61 remove_diacritics 2');
CREATE TABLE terms (passage_id INTEGER NOT NULL REFERENCES passages(id), term_type TEXT NOT NULL, value TEXT NOT NULL,
  PRIMARY KEY (passage_id, term_type, value));
"""

CAPTION_RE = re.compile(r"^\s*(Fig\.?|Figure|Chart|Table)\b", re.I)
ABBREV = {"mr", "mrs", "dr", "st", "no", "sri", "smt", "pl", "vs", "etc", "i.e", "e.g", "sl", "dt", "prof", "fig"}
SENT_END = re.compile(r"([.!?][\"'”’)]*)(\s+)(?=[\"'“‘(]?[A-Z0-9])")
BLOCK_END = set(".!?:;\"'”’)]")   # a line ending in one of these closes a sentence or block
WRAPPED = 0.6                     # a line at least this share of the page's widest line counts as a wrapped line
MAX_HEADING_LINES = 2


def extract_pages(path):
    """Text of every page, in order (pypdf, plain extraction mode)."""
    from pypdf import PdfReader
    return [(p.extract_text() or "") for p in PdfReader(path).pages]


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sentences(text, lo, hi):
    seg, pos = text[lo:hi], 0
    for m in SENT_END.finditer(seg):
        before = seg[pos:m.start() + 1].split()
        w = before[-1].rstrip(".!?\"'”’)").lower() if before else ""
        if m.group(1).startswith(".") and (len(w) == 1 or w in ABBREV):
            continue
        yield lo + pos, lo + m.start() + len(m.group(1))
        pos = m.end()
    if seg[pos:].strip():
        yield lo + pos, hi


def trim(text, s, e):
    while s < e and text[s].isspace(): s += 1
    while e > s and text[e - 1].isspace(): e -= 1
    return s, e


def split_page(text):
    """[(start,end,kind)] over the page text.

    Headings are lines in capital letters. To keep capitals inside running text from being taken as headings,
    a run of capital lines is a heading only when all of these hold:
      - it starts with a letter or a digit (not a decoration such as "***" or "_");
      - it is at most MAX_HEADING_LINES lines long (longer runs are paragraphs set in capitals);
      - the line before it does not look like a wrapped sentence that is still going on
        (a full-width line that does not end in closing punctuation).
    Tables are runs of at least four short lines. Everything else is prose, split into sentences.
    """
    lines, pos = [], 0
    for ln in text.splitlines(keepends=True):
        c = ln.rstrip("\r\n")
        lines.append((pos, pos + len(c), c))
        pos += len(ln)
    out, prose, i, n = [], [], 0, len(lines)
    width = max((len(c.strip()) for _, _, c in lines), default=0)

    def flush():
        if prose:
            for s, e in sentences(text, prose[0][0], prose[-1][1]):
                s, e = trim(text, s, e)
                if e > s: out.append((s, e, "sentence"))
            prose.clear()

    def is_caps(t):
        t = t.strip(); L = [c for c in t if c.isalpha()]
        return len(L) >= 3 and t == t.upper() and len(t) <= 120 and not t.isdigit()

    def mid_sentence(k):
        """True when line k is a wrapped line of running text that has not ended."""
        if k < 0:
            return False
        p = lines[k][2].strip()
        return bool(p) and len(p) >= WRAPPED * width and p[-1] not in BLOCK_END

    def short_run(a):
        b = a
        while b < n and lines[b][2].strip() and len(lines[b][2].strip()) <= 14: b += 1
        return b

    while i < n:
        s, e, ln = lines[i]; st = ln.strip()
        if not st:
            flush(); i += 1; continue
        if is_caps(ln):
            j = i
            while j + 1 < n and is_caps(lines[j + 1][2]): j += 1
            if st[0].isalnum() and j - i < MAX_HEADING_LINES and not mid_sentence(i - 1):
                flush(); out.append((s, lines[j][1], "heading")); i = j + 1; continue
            if short_run(i) - i >= 4:               # capitals in a column of short cells
                b = short_run(i)
                flush(); out.append((s, lines[b - 1][1], "table")); i = b; continue
            prose.extend((lines[k][0], lines[k][1]) for k in range(i, j + 1))   # capitals inside running text
            i = j + 1; continue
        if CAPTION_RE.match(ln):
            flush(); out.append((s, e, "caption")); i += 1; continue
        j = short_run(i)
        if j - i >= 4:
            flush(); out.append((s, lines[j - 1][1], "table")); i = j; continue
        prose.append((s, e)); i += 1
    flush()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf"); ap.add_argument("--id", required=True); ap.add_argument("--title", required=True)
    ap.add_argument("--project", default="-", help="optional label shown in the catalog")
    ap.add_argument("--page-offset", type=int, default=0,
                    help="pages before printed page 1 (printed page = PDF page - offset)")
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+", a.id):
        sys.exit("STOP: id may contain only letters, digits and hyphen")
    out = os.path.abspath(os.path.join(lib.BOOKS, a.id + ".db"))
    if os.path.dirname(out) != os.path.abspath(lib.BOOKS):
        sys.exit("STOP: output path must be inside the books folder")
    if os.path.exists(out) and not a.overwrite:
        sys.exit(f"STOP: {out} exists. Use --overwrite to replace it.")
    if not os.path.isfile(a.pdf):
        sys.exit("STOP: PDF not found")
    t0 = time.time()
    h0 = sha256(a.pdf); size = os.path.getsize(a.pdf)
    try:
        pages = extract_pages(a.pdf)
    except Exception as ex:
        sys.exit(f"STOP: could not read the PDF ({type(ex).__name__}: {ex}). Nothing written.")
    low = [i + 1 for i, t in enumerate(pages) if len(t.strip()) < LOW_TEXT]
    if len(low) == len(pages):
        sys.exit("STOP: no text layer in any page (OCR is out of scope). Nothing written.")
    os.makedirs(lib.BOOKS, exist_ok=True)
    tmp = out + ".tmp"
    if os.path.exists(tmp): os.remove(tmp)
    con = sqlite3.connect(tmp)
    con.executescript(SCHEMA)
    con.execute("INSERT INTO books VALUES (1,?,?,?,?,?,?,?,?)",
                (a.title, None, os.path.basename(a.pdf), h0, a.page_offset, size, os.path.abspath(a.pdf), a.project))
    pid, chapter = 0, None
    for i, text in enumerate(pages):
        pg = i + 1
        printed = pg - a.page_offset if pg > a.page_offset else None
        con.execute("INSERT INTO source_pages VALUES (?,?,?,?,?,?)", (pg, 1, pg, printed, text, 1 if pg in low else 0))
        for s, e, kind in split_page(text):
            pid += 1
            raw = text[s:e]
            if kind == "heading": chapter = lib.one_line(raw)
            con.execute("INSERT INTO passages VALUES (?,?,?,?,?,?)", (pid, pg, s, e, chapter, kind))
            con.execute("INSERT INTO passages_fts(rowid,text) VALUES (?,?)", (pid, lib.one_line(raw)))
    con.commit(); con.execute("VACUUM"); con.close()
    if sha256(a.pdf) != h0:
        os.remove(tmp); sys.exit("STOP: PDF hash changed during indexing (should be impossible)")
    entries = [e for e in lib.load_catalog() if e["id"] != a.id]
    entries.append({
        "id": a.id, "title": a.title, "project": a.project, "pdf_path": os.path.abspath(a.pdf),
        "db_path": os.path.join("books", a.id + ".db"), "page_offset": a.page_offset, "source_sha256": h0,
        "pages": len(pages), "passages": pid, "incomplete_pages": low,
        "indexed_date": datetime.date.today().isoformat(), "schema_version": lib.SCHEMA_VERSION,
        "verification_status": "unverified", "unverified_pages": "all"})
    # Swap the new index in and update the catalog as one step: if anything fails, put both back as they were.
    snap = lib.snapshot_catalog()
    old = out + ".old"
    had_old = os.path.exists(out)
    if had_old:
        os.replace(out, old)
    try:
        os.replace(tmp, out)
        lib.save_catalog(entries)
    except BaseException as ex:
        for p in (out, tmp):
            if os.path.exists(p): os.remove(p)
        if had_old:
            os.replace(old, out)
        lib.restore_catalog(snap)
        sys.exit(f"STOP: could not save the new index ({type(ex).__name__}: {ex}). "
                 "The previous index and catalog were put back unchanged.")
    if had_old:
        os.remove(old)
    print(f"indexed {a.id}: {len(pages)} pages, {pid} passages in {time.time()-t0:.1f}s; pdf sha256 unchanged {h0[:16]}")
    print("incomplete pages (little/no text, no OCR):", low if low else "none")


if __name__ == "__main__":
    main()
