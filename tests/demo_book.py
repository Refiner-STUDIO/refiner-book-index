"""The public-domain sample book used by the tests and the benchmark. It is downloaded, never bundled.

The Art of War by Sun Tzu, translated by Lionel Giles (1910), Project Gutenberg edition, 96 pages.
"""
import hashlib, os, urllib.request

URL = "https://www.utoledo.edu/rotc/pdfs/the_art_of_war.pdf"
SHA256 = "077406d7cca48e7b85ff1108dfcd6e969f7065315f3bcef7e21da1b0ccc4cd49"
BOOK_ID = "art-of-war"
TITLE = "The Art of War (Giles)"
CACHE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")
PATH = os.path.join(CACHE, "the_art_of_war.pdf")


class Unavailable(Exception):
    """The sample book could not be fetched (offline) or did not match its checksum."""


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def fetch():
    """Path of the sample PDF, downloading it into tests/.cache on first use. Raises Unavailable."""
    if os.path.isfile(PATH) and _sha(PATH) == SHA256:
        return PATH
    os.makedirs(CACHE, exist_ok=True)
    tmp = PATH + ".part"
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "refiner-book-index-tests"})
        with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
            f.write(r.read())
    except Exception as e:  # offline, blocked, moved
        if os.path.exists(tmp):
            os.remove(tmp)
        raise Unavailable(f"could not download the sample book ({type(e).__name__}: {e})")
    got = _sha(tmp)
    if got != SHA256:
        os.remove(tmp)
        raise Unavailable(f"downloaded file has sha256 {got}, expected {SHA256}")
    os.replace(tmp, PATH)
    return PATH
