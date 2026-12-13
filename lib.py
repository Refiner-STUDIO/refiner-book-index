"""Shared helpers for refiner-book-index. Standard library only; pypdf is used only in index_book.py.

Data location: the index (books/ and catalog.*) is stored next to these scripts, or in the folder named by the
BOOK_INDEX_HOME environment variable when it is set.
"""
import json, os, re, sqlite3, sys

ROOT = os.path.dirname(os.path.abspath(__file__))
SCHEMA_VERSION = "1"


def set_home(path):
    """Point the index at a data folder (books/ and catalog.* live inside it)."""
    global HOME, BOOKS, CATALOG, CATALOG_MD
    HOME = os.path.abspath(path)
    BOOKS = os.path.join(HOME, "books")
    CATALOG = os.path.join(HOME, "catalog.json")
    CATALOG_MD = os.path.join(HOME, "catalog.md")


set_home(os.environ.get("BOOK_INDEX_HOME") or ROOT)

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def open_ro(path):
    """Every reader opens databases read-only."""
    p = os.path.abspath(path).replace("\\", "/")
    return sqlite3.connect(f"file:{p}?mode=ro", uri=True)


def load_catalog():
    if not os.path.exists(CATALOG):
        return []
    with open(CATALOG, encoding="utf-8") as f:
        return json.load(f)


def db_path(entry):
    p = entry["db_path"]
    return p if os.path.isabs(p) else os.path.join(HOME, p)


def save_catalog(entries):
    entries = sorted(entries, key=lambda e: e["id"])
    os.makedirs(HOME, exist_ok=True)
    with open(CATALOG + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        json.dump(entries, f, indent=2, ensure_ascii=False, sort_keys=True)
        f.write("\n")
    rows = ["# Book catalog", "", "Generated from catalog.json. Do not edit by hand.", ""]
    for e in entries:
        inc = e["incomplete_pages"]
        unv = e["unverified_pages"]
        rows += [
            f"## {e['id']} - {e['title']}",
            f"- project: {e['project']}",
            f"- pdf: {e['pdf_path']}",
            f"- db: {e['db_path']}",
            f"- page offset: {e['page_offset']} (printed = PDF - offset)",
            f"- source sha256: {e['source_sha256']}",
            f"- pages: {e['pages']}; passages: {e['passages']}",
            f"- incomplete pages: {', '.join(map(str, inc)) if inc else 'none'}",
            f"- unverified pages: {unv if isinstance(unv, str) else (', '.join(map(str, unv)) if unv else 'none')}",
            f"- indexed: {e['indexed_date']}; schema version: {e['schema_version']}",
            f"- verification: {e['verification_status']}",
            "",
        ]
    with open(CATALOG_MD + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(rows))
    os.replace(CATALOG + ".tmp", CATALOG)      # both files are complete before either one is swapped in
    os.replace(CATALOG_MD + ".tmp", CATALOG_MD)


def snapshot_catalog():
    """Bytes of both catalog files (None when a file does not exist), for restore_catalog."""
    snap = {}
    for p in (CATALOG, CATALOG_MD):
        snap[p] = None
        if os.path.exists(p):
            with open(p, "rb") as f:
                snap[p] = f.read()
    return snap


def restore_catalog(snap):
    """Put both catalog files back exactly as snapshot_catalog saw them."""
    for p, data in snap.items():
        if os.path.exists(p + ".tmp"):
            os.remove(p + ".tmp")
        if data is None:
            if os.path.exists(p):
                os.remove(p)
        else:
            with open(p, "wb") as f:
                f.write(data)


def passage_text(con, pid):
    """Faithful source text of a passage, cut from source_pages by offsets."""
    r = con.execute("""select substr(sp.text, p.start_char+1, p.end_char-p.start_char), sp.pdf_page, sp.printed_page, p.kind
                       from passages p join source_pages sp on sp.id=p.page_id where p.id=?""", (pid,)).fetchone()
    return r


def one_line(s):
    return re.sub(r"\s+", " ", s).strip()
