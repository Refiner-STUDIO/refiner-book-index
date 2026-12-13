"""Print full passages or pages.
python get.py --book <id> --passage <n> [--around N]
python get.py --book <id> --page P [--pages-around N]"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib

ap = argparse.ArgumentParser()
ap.add_argument("--book", required=True); ap.add_argument("--passage", type=int)
ap.add_argument("--around", type=int, default=0)
ap.add_argument("--page", type=int); ap.add_argument("--pages-around", type=int, default=0)
a = ap.parse_args()
e = next((x for x in lib.load_catalog() if x["id"] == a.book), None)
if not e:
    sys.exit(f"unknown book '{a.book}'. Run list_books.py")
con = lib.open_ro(lib.db_path(e))

if a.passage is not None:
    for pid in range(a.passage - a.around, a.passage + a.around + 1):
        r = lib.passage_text(con, pid)
        if not r: continue
        text, pdf, printed, kind = r
        mark = ">>" if pid == a.passage else "  "
        print(f"{mark} [{a.book}] passage {pid} ({kind}) pdf p.{pdf} / printed p.{printed if printed is not None else '-'}")
        print(text, "\n")
elif a.page is not None:
    for pg in range(a.page - a.pages_around, a.page + a.pages_around + 1):
        r = con.execute("select pdf_page,printed_page,text from source_pages where pdf_page=?", (pg,)).fetchone()
        if r:
            print(f"=== [{a.book}] pdf p.{r[0]} / printed p.{r[1] if r[1] is not None else '-'} ===\n{r[2]}")
else:
    sys.exit("give --passage or --page")
