"""Add one PDF book to the index, then check it.

python add_book.py "<file.pdf>" --id <id> --title "<title>" [--project "<label>"] [--page-offset N] [--overwrite]

An existing id is refused unless --overwrite.

The book is first built and health-checked in a staging folder (books/_staging/). The live index and the catalog
are changed only after every check has passed. With --overwrite the old index is also copied to books/_archive/
(verified by sha256). If installing the new index, saving the catalog or the final health check fails, the old
index and the catalog are put back exactly as they were and the command exits with an error.
"""
import argparse, datetime, hashlib, json, os, re, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib

HERE = os.path.dirname(os.path.abspath(__file__))


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(script, *args, home, quiet=False):
    """Run one of the scripts against the data folder `home`."""
    env = dict(os.environ, BOOK_INDEX_HOME=home)
    return subprocess.run([sys.executable, os.path.join(HERE, script), *args], env=env,
                          capture_output=quiet, text=True, encoding="utf-8")


def build(a, home):
    cmd = [a.file, "--id", a.id, "--title", a.title, "--project", a.project]
    if a.page_offset is not None:
        cmd += ["--page-offset", str(a.page_offset)]
    return run("index_book.py", *cmd, home=home)


def check(book_id, home, quiet=False):
    return run("check_book.py", "--id", book_id, home=home, quiet=quiet)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("file"); ap.add_argument("--id", required=True); ap.add_argument("--title", required=True)
    ap.add_argument("--project", default="-", help="optional label shown in the catalog")
    ap.add_argument("--page-offset", type=int)
    ap.add_argument("--overwrite", action="store_true")
    a = ap.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9-]+", a.id):
        sys.exit("STOP: id may contain only letters, digits and hyphen")
    ext = os.path.splitext(a.file)[1].lower()
    if ext != ".pdf":
        sys.exit(f"STOP: unsupported file type '{ext}'. Only .pdf can be indexed.")
    if not os.path.isfile(a.file):
        sys.exit("STOP: file not found")
    a.file = os.path.abspath(a.file)
    books = os.path.realpath(lib.BOOKS)
    existing = next((e for e in lib.load_catalog() if e["id"] == a.id), None)
    if existing:
        if os.path.dirname(os.path.realpath(lib.db_path(existing))) != books:
            sys.exit(f"STOP: '{a.id}' is in the catalog with an index file outside the books folder; never replaced from here")
        if not a.overwrite:
            sys.exit(f"STOP: '{a.id}' is already in the catalog. Use --overwrite to replace it (the old index is archived first).")
    live = os.path.join(books, a.id + ".db")
    if os.path.exists(live) and not a.overwrite:
        sys.exit(f"STOP: {live} exists. Use --overwrite to replace it (the old index is archived first).")

    stage = os.path.join(books, "_staging", f"{a.id}-{os.getpid()}")
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    try:
        # 1. build and check in the staging folder; nothing live is touched yet
        if build(a, stage).returncode != 0:
            sys.exit("STOP: indexing failed; any existing index and the catalog are unchanged")
        c = check(a.id, stage, quiet=True)
        if c.returncode != 0:
            print(c.stdout or "", c.stderr or "")
            sys.exit("STOP: the new index failed its health check; any existing index and the catalog are unchanged")
        staged = os.path.join(stage, "books", a.id + ".db")
        with open(os.path.join(stage, "catalog.json"), encoding="utf-8") as f:
            entry = next(e for e in json.load(f) if e["id"] == a.id)

        # 2. install: swap the index in, update the catalog, check once more; roll everything back on any failure
        had_old = os.path.exists(live)
        if had_old:
            arch = os.path.join(books, "_archive")
            os.makedirs(arch, exist_ok=True)
            dest = os.path.join(arch, f"{a.id}-{datetime.datetime.now():%Y%m%d-%H%M%S}.db")
            shutil.copy2(live, dest)
            if sha(dest) != sha(live):
                sys.exit(f"STOP: archive copy {dest} does not match the old index; nothing replaced")
            print(f"archived old index -> {dest} (sha256 verified)")
        snap = lib.snapshot_catalog()
        old = live + ".old"
        if had_old:
            os.replace(live, old)
        try:
            os.replace(staged, live)
            lib.save_catalog([e for e in lib.load_catalog() if e["id"] != a.id] + [entry])
            if check(a.id, lib.HOME).returncode != 0:
                raise RuntimeError("the installed index failed its health check")
        except BaseException as ex:
            if os.path.exists(live):
                os.remove(live)
            if had_old:
                os.replace(old, live)
            lib.restore_catalog(snap)
            what = "the previous index and catalog were put back unchanged" if had_old else \
                   "the new index was removed and the catalog was put back unchanged"
            sys.exit(f"STOP: adding '{a.id}' failed ({type(ex).__name__}: {ex}); {what}")
        if had_old:
            os.remove(old)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
        try:
            os.rmdir(os.path.dirname(stage))
        except OSError:
            pass


if __name__ == "__main__":
    main()
