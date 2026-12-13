"""Print the book catalog (catalog.md)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lib

p = lib.CATALOG_MD
print(open(p, encoding="utf-8").read() if os.path.exists(p) else "no books indexed yet")
