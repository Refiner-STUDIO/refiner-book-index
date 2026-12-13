"""Reproduce the README benchmark table on the sample book.

python benchmark/benchmark.py [--query "<words>"]

The search must succeed and return real passages that contain the query words. If it does not, the script stops
with an error and prints no table, so a failed search can never show up as a large saving.

Token counts need the optional tiktoken package (pip install -r benchmark/requirements-benchmark.txt). Without it the two token rows and the
context reduction are printed as "Pending". Both counts always use the same tokenizer.
"""
import argparse, os, platform, re, shutil, statistics, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, ROOT)
import demo_book

QUERY = "Heaven"
TOKENIZER = "o200k_base"
RESULT_LINE = re.compile(r"^\[([A-Za-z0-9-]+)\] pdf p\.(\d+) / printed p\.(\d+|-) / passage (\d+): (\S.*)$")


def validate(proc, query):
    """Result lines of a search run. Exits with an error unless the search clearly worked."""
    if proc.returncode != 0:
        sys.exit(f"BENCHMARK FAILED: search exited with status {proc.returncode}: {(proc.stderr or proc.stdout).strip()[:300]}")
    lines = [l for l in proc.stdout.splitlines() if l.strip() and not l.startswith("(+")]
    if not lines or lines == ["no results"]:
        sys.exit(f"BENCHMARK FAILED: the search for {query!r} returned no results; token savings would be meaningless")
    words = [w.lower() for w in re.findall(r"\w+", query)]
    for l in lines:
        m = RESULT_LINE.match(l)
        if not m or m.group(1) != demo_book.BOOK_ID:
            sys.exit(f"BENCHMARK FAILED: unexpected search output line: {l[:200]!r}")
        if not all(w in m.group(5).lower() for w in words):
            sys.exit(f"BENCHMARK FAILED: a result does not contain the query words: {l[:200]!r}")
    return lines


def run(script, *args, env):
    return subprocess.run([sys.executable, os.path.join(ROOT, script), *args], capture_output=True, text=True,
                          encoding="utf-8", env=env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", default=QUERY)
    query = ap.parse_args().query
    try:
        pdf = demo_book.fetch()
    except demo_book.Unavailable as e:
        sys.exit(f"cannot run the benchmark: {e}")
    home = tempfile.mkdtemp(prefix="book-index-bench-")
    env = dict(os.environ, BOOK_INDEX_HOME=home)
    try:
        index_s = []
        for _ in range(3):
            t0 = time.perf_counter()
            r = run("index_book.py", pdf, "--id", demo_book.BOOK_ID, "--title", demo_book.TITLE, "--overwrite", env=env)
            index_s.append(time.perf_counter() - t0)
            if r.returncode:
                sys.exit(f"BENCHMARK FAILED: indexing exited with status {r.returncode}: {(r.stderr or r.stdout).strip()[:300]}")
        search_s, out, hits = [], "", []
        for _ in range(10):
            t0 = time.perf_counter()
            r = run("search.py", query, "--book", demo_book.BOOK_ID, env=env)
            search_s.append(time.perf_counter() - t0)
            hits = validate(r, query)
            out = r.stdout
        os.environ["BOOK_INDEX_HOME"] = home
        import lib
        lib.set_home(home)
        con = lib.open_ro(os.path.join(home, "books", demo_book.BOOK_ID + ".db"))
        pages = [t for (t,) in con.execute("select text from source_pages order by pdf_page")]
        query_s = []
        for _ in range(10):
            t0 = time.perf_counter()
            con.execute("select rowid from passages_fts where passages_fts match ? order by rank limit 5", (" ".join(f'"{w}"' for w in re.findall(r"\w+", query)),)).fetchall()
            query_s.append(time.perf_counter() - t0)
        con.close()
        full = "\n".join(pages)
        try:
            import tiktoken
            enc = tiktoken.get_encoding(TOKENIZER)
            full_t, got_t = len(enc.encode(full)), len(enc.encode(out))
            tok = [f"{full_t:,}", f"{got_t:,}", f"{(1 - got_t / full_t) * 100:.2f}%"]
            tok_name = f"tiktoken {TOKENIZER}"
        except ImportError:
            tok = ["Pending", "Pending", "Pending"]
            tok_name = f"none installed (pip install tiktoken, then rerun; encoding {TOKENIZER})"
        print(f"Sample book: {demo_book.URL}")
        print(f"Query: search.py \"{query}\" --book {demo_book.BOOK_ID}  (default limit 5, 1,900 characters); {len(hits)} passages returned, all checked")
        print(f"Computer: {platform.processor() or platform.machine()}; {platform.system()} {platform.release()}; Python {platform.python_version()}")
        print(f"Tokenizer: {tok_name}")
        print(f"Characters: full document {len(full):,}; retrieved passages {len(out):,}")
        print()
        print("| Measure | Result |")
        print("|---|---|")
        print(f"| Total PDF pages | {len(pages)} |")
        print(f"| Indexing time | {statistics.median(index_s):.2f} s (median of 3, whole command) |")
        print(f"| Search time | {statistics.median(search_s) * 1000:.0f} ms (median of 10, whole command); {statistics.median(query_s) * 1000:.2f} ms for the index query alone |")
        print(f"| Full document tokens | {tok[0]} |")
        print(f"| Retrieved passage tokens | {tok[1]} |")
        print(f"| Context reduction (%) | {tok[2]} |")
    finally:
        shutil.rmtree(home, ignore_errors=True)


if __name__ == "__main__":
    main()
