"""Read-only health check for one indexed book. Exit 1 on any failure.

python check_book.py --id <id>

These checks prove the index is consistent with itself. They do not prove the text was extracted well:
run the tests in tests/ for that.
"""
import argparse, hashlib, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib

HERE = os.path.dirname(os.path.abspath(__file__))
TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9]*[\s>/]")
ENT = re.compile(r"&(#\d+|#x[0-9A-Fa-f]+|[A-Za-z][A-Za-z0-9]+);")
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(("PASS " if ok else "FAIL ") + name + ("" if ok or not detail else f"  <- {detail}"))


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def run(script, *args):
    r = subprocess.run([sys.executable, os.path.join(HERE, script), *args], capture_output=True, text=True, encoding="utf-8")
    return r.returncode, r.stdout, r.stderr


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--id", required=True)
    a = ap.parse_args()
    e = next((x for x in lib.load_catalog() if x["id"] == a.id), None)
    if not e:
        sys.exit(f"FAIL unknown book '{a.id}' (not in catalog)")
    dbp = lib.db_path(e)
    if not os.path.isfile(dbp):
        sys.exit(f"FAIL index file missing: {dbp}")
    con = lib.open_ro(dbp)
    src = e["pdf_path"]
    if os.path.isfile(src):
        check("source file hash equals catalog", sha(src) == e["source_sha256"], "source file changed or differs")
    else:
        check("source file hash equals catalog", False, f"source not found: {src}")
    n_src = con.execute("select count(*) from source_pages").fetchone()[0]
    n_pas = con.execute("select count(*) from passages").fetchone()[0]
    low = [r[0] for r in con.execute("select pdf_page from source_pages where incomplete=1 order by 1")]
    check("catalog pages = index pages", e["pages"] == n_src, f"{e['pages']} vs {n_src}")
    check("catalog incomplete_pages = index incomplete pages", sorted(e["incomplete_pages"]) == low, f"{e['incomplete_pages']} vs {low}")
    check("catalog passages = index passages", e["passages"] == n_pas, f"{e['passages']} vs {n_pas}")
    n_fts = con.execute("select count(*) from passages_fts").fetchone()[0]
    orphan = con.execute("select count(*) from passages where id not in (select rowid from passages_fts)").fetchone()[0]
    check("search rows = passages", n_fts == n_pas and orphan == 0, f"search rows {n_fts}, passages {n_pas}, passages without a search row {orphan}")
    bad_fffd = bad_tag = bad_ent = 0
    for (t,) in con.execute("select text from passages_fts"):
        bad_fffd += "�" in t; bad_tag += bool(TAG.search(t)); bad_ent += bool(ENT.search(t))
    check("no U+FFFD in indexed text", bad_fffd == 0, f"{bad_fffd} passages")
    check("no leftover <tag in indexed text", bad_tag == 0, f"{bad_tag} passages")
    check("no leftover &entity; in indexed text", bad_ent == 0, f"{bad_ent} passages")
    # search on 3 words taken from headings (or from any text when the book has too few headings)
    words = []
    for (t,) in con.execute("select f.text from passages p join passages_fts f on f.rowid=p.id where p.kind='heading' order by p.id"):
        for w in re.findall(r"[^\W\d_]{4,}", t):
            if w.lower() not in words:
                words.append(w.lower())
        if len(words) >= 40:
            break
    if len(words) < 3:
        for (t,) in con.execute("select text from passages_fts limit 200"):
            for w in re.findall(r"[^\W\d_]{5,}", t):
                if w.lower() not in words:
                    words.append(w.lower())
    pick = [words[i * len(words) // 3] for i in range(3)] if len(words) >= 3 else words
    check("3 words available for search test", len(pick) == 3, f"found {len(words)}")
    for w in pick:
        rc, out, err = run("search.py", w, "--book", a.id, "--limit", "3")
        check(f"search '{w}' returns hits", rc == 0 and out.strip() != "no results" and f"[{a.id}]" in out, (err or out)[:120])
    # one get round trip
    row = con.execute("select id from passages order by id limit 1 offset ?", (n_pas // 2,)).fetchone()
    if row:
        pid = row[0]
        text = lib.passage_text(con, pid)[0]
        rc, out, err = run("get.py", "--book", a.id, "--passage", str(pid))
        check(f"get --passage {pid} round trip", rc == 0 and text.strip() in out, (err or "text not in output")[:120])
    else:
        check("get round trip", False, "no passages")
    print("--- summary ---")
    print(f"pages {n_src}; passages {n_pas}; incomplete pages (little/no text): {low if low else 'none'}")
    print(f"verification: {e['verification_status']}")
    con.close()
    bad = results.count(False)
    print(f"{len(results) - bad}/{len(results)} checks passed")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
