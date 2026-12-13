"""Search indexed books.  python search.py "<query>" [--book <id>|all] [--limit 5] [--max-chars 1900]
All words in the query must appear in a passage. Whole results only: if the next result would pass the
character cap it is dropped, never cut in half."""
import argparse, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib

ap = argparse.ArgumentParser()
ap.add_argument("query"); ap.add_argument("--book", default="all")
ap.add_argument("--limit", type=int, default=5); ap.add_argument("--max-chars", type=int, default=1900)
a = ap.parse_args()

words = re.findall(r"\w+", a.query)
if not words:
    sys.exit("empty query")
fts = " ".join('"' + w + '"' for w in words)  # all words must appear
cat = lib.load_catalog()
sel = cat if a.book == "all" else [e for e in cat if e["id"] == a.book]
if not sel:
    sys.exit(f"unknown book '{a.book}'. Run list_books.py")

found = []
for e in sel:
    con = lib.open_ro(lib.db_path(e))
    rows = con.execute("select rowid, rank from passages_fts where passages_fts match ? order by rank limit ?", (fts, a.limit)).fetchall()
    for pid, rank in rows:
        text, pdf, printed, kind = lib.passage_text(con, pid)
        found.append((rank, e["id"], pid, pdf, printed, lib.one_line(text)))
    con.close()
found.sort(key=lambda r: r[0])
found = found[:a.limit]

lines, used = [], 0
for rank, bid, pid, pdf, printed, text in found:
    snip = text if len(text) <= 300 else text[:299].rstrip() + "…"
    line = f"[{bid}] pdf p.{pdf} / printed p.{printed if printed is not None else '-'} / passage {pid}: {snip}"
    if used + len(line) + 1 > a.max_chars - 60:
        break
    lines.append(line); used += len(line) + 1
hidden = len(found) - len(lines)
out = "\n".join(lines) if lines else "no results"
if hidden > 0:
    out += f"\n(+{hidden} more results not shown; use --limit/--max-chars)"
print(out)
