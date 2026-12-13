# refiner-book-index

> Give Claude Code and Codex local PDF search with precise page citations, without loading entire books into context.

Status: v1 · MIT

## What it is

refiner-book-index builds a searchable index of the PDF books on your computer. Your AI coding assistant, such as Claude Code or Codex, asks it a question and gets back only the passages that match, each with the book and page number.

## Why use it

- **Saves context and tokens.** The AI reads a few short passages instead of a whole 300-page book.
- **Page citations.** Every result points to an exact page, so you can check the source yourself.
- **Your books stay on your computer.** The PDFs and the index are stored locally. Note: the AI assistant you use may still send the passages it reads to its own online service.
- **Works with tools you already use.** No new app to learn.

## Features (v1)

- Index one PDF per command. There is no whole-folder command yet; run the command once per book.
- Search one book or all indexed books at once.
- Results show the book id, the PDF page, the printed page and the passage text. `list_books.py` shows each book's title.
- Read the passages around a hit, or whole pages.
- A Claude Code skill, `refiner-book-index`.
- Setup notes for Codex.

## Quick example

1. Download a public-domain PDF: *The Art of War* by Sun Tzu (Lionel Giles translation, Project Gutenberg edition), 96 pages.
   - Link: <https://www.utoledo.edu/rotc/pdfs/the_art_of_war.pdf>
   - SHA-256: `077406d7cca48e7b85ff1108dfcd6e969f7065315f3bcef7e21da1b0ccc4cd49`

2. Index it. You choose the id; here it is `art-of-war`.

   ```
   python add_book.py the_art_of_war.pdf --id art-of-war --title "The Art of War"
   ```

   ```
   indexed art-of-war: 96 pages, 2477 passages in 0.3s; pdf sha256 unchanged 077406d7cca48e7b
   incomplete pages (little/no text, no OCR): none
   ...
   13/13 checks passed
   ```

   In this PDF the printed page numbers match the PDF page numbers, so no `--page-offset` is needed.

3. Search it. Use the id you chose; `python list_books.py` lists the ids of every indexed book.

   ```
   python search.py "Heaven" --book art-of-war
   ```

4. The first hit is on page 23, the first page of the book where the word appears:

   ```
   [art-of-war] pdf p.23 / printed p.23 / passage 785: (3) With whom lie the advantages derived from Heaven and Earth? [See ss.
   [art-of-war] pdf p.23 / printed p.23 / passage 773: Meng Shih refers to "the hard and the soft, waxing and waning" of Heaven.
   [art-of-war] pdf p.64 / printed p.64 / passage 1685: Chang Yu also quote the saying: "Decrees from the Son of Heaven do not penetrate the walls of a camp."] 24.
   [art-of-war] pdf p.43 / printed p.43 / passage 1196: He who can modify his tactics in relation to his opponent and thereby succeed in winning, may be called a heaven- born captain.
   [art-of-war] pdf p.39 / printed p.39 / passage 1118: Chang Yu, therefore, seems to come nearer the mark in saying: "He who is skilled in attack flashes forth from the topmost heights of heaven [see IV. ss.
   ```

   To read around a hit: `python get.py --book art-of-war --passage 773 --around 2`.

Or just ask Claude Code in plain words: "Use the refiner-book-index skill. What does The Art of War say about Heaven? Cite the pages."

## Benchmark

Measured on the sample book, for one search. Both token counts use the same tokenizer.

- Tokenizer: tiktoken 0.14.0, encoding `o200k_base`.
- Test computer: AMD Ryzen 9 7950X, 64 GB RAM, Windows 11, Python 3.11.9.
- Query: `search.py "Heaven" --book art-of-war` with the default limits (5 results, 1,900 characters).

| Measure | Result |
|---|---|
| Total PDF pages | 96 |
| Indexing time | 0.39 s (median of 3, whole command) |
| Search time | 47 ms (median of 10, whole command) |
| Full document tokens | 78,881 |
| Retrieved passage tokens | 227 |
| Context reduction (%) | 99.71% |

Context reduction = (1 minus retrieved passage tokens divided by full document tokens) x 100.

This is one measured example, not a promise: one query on one 96-page book, with the default limit of 5 results. Other queries, other limits and other books give different numbers; a shorter book or a higher limit gives a smaller reduction. In characters, the full document is 327,408 and the retrieved passages are 799. Timings vary from run to run (search took 41 to 49 ms across runs on the test computer).

Reproduce the table with `python benchmark/benchmark.py`. The token rows need tiktoken, which is used only by the benchmark and is not needed to use the tool: `pip install -r benchmark/requirements-benchmark.txt`, ideally in a separate virtual environment. Without it, those rows print as "Pending". The script stops with an error, and prints no table, if the search fails or returns no real passages.

## Install

Requirements:

- Python 3.11 (the only version tested), with the SQLite FTS5 module that standard Python builds include.
- One dependency: [pypdf](https://pypi.org/project/pypdf/) 7.3.1 (BSD-3-Clause).

Steps:

```
git clone https://github.com/Refiner-STUDIO/refiner-book-index.git
cd refiner-book-index
pip install -r requirements.txt
```

There is nothing else to set up. The index is stored in this folder, in `books/` and `catalog.json`. To keep it somewhere else, set the `BOOK_INDEX_HOME` environment variable to that folder.

Commands:

| Command | What it does |
|---|---|
| `python add_book.py "<file.pdf>" --id <id> --title "<title>" [--page-offset N] [--overwrite]` | Index a PDF and check it. The book is built and checked in a staging folder first; if anything fails, the existing index and catalog are left as they were |
| `python search.py "<words>" [--book <id>\|all] [--limit 5] [--max-chars 1900]` | Search; every word must appear |
| `python get.py --book <id> --passage <n> [--around N]` | Read a passage and its neighbours |
| `python get.py --book <id> --page <P> [--pages-around N]` | Read whole pages |
| `python list_books.py` | List indexed books |
| `python check_book.py --id <id>` | Re-run the index health check |

## Use with Claude Code

The skill is called `refiner-book-index`.

1. Copy the skill folder from this repo, `skills/refiner-book-index`, into `~/.claude/skills/`.
2. Tell the skill where this repo is: set the `BOOK_INDEX_DIR` environment variable to the repo folder, or put the repo at `~/refiner-book-index`.
3. Start a new Claude Code session.
4. Ask a question about one of your indexed books. Claude searches the index and answers with page citations.

## Use with Codex

Codex reads skills from `~/.agents/skills/`. Copy the same skill folder there and set `BOOK_INDEX_DIR` the same way.

This has not been tested: the Codex CLI was not installed on the test computer. This repo also has an `AGENTS.md` that points Codex to the skill when it runs inside the repo folder.

## How it works

1. Reads the text of each PDF page using pypdf.
2. Splits the text into passages (headings, sentences, captions, tables) and records the book and page for each one.
3. Saves everything in a local index, one SQLite file per book, searched with SQLite FTS5 (`unicode61` tokenizer).
4. A search returns the best matching passages with their page numbers.

**PDF pages and printed pages.** The PDF page is the page's position in the file. The printed page is the number printed on the page, which is often lower because of a cover, a title page and a contents list. If printed page 1 is the 4th page of the file, index the book with `--page-offset 3`; the tool then reports printed page = PDF page - 3. Pages before printed page 1 show `-`. The offset is one number for the whole book; the tool does not read page labels stored in the PDF.

## Limits

- PDF only in v1.
- Scanned PDFs with no text layer can't be searched yet; they need OCR first. A PDF with no text is refused; pages with almost no text are listed as incomplete.
- Search is keyword-based. Every word in the query must appear in the passage; there is no phrase search and no stemming, so "heaven" does not match "heavens".
- Text quality depends on the PDF. Some PDFs store headings in fonts that no extractor reads correctly; those headings come out garbled and can't be searched.
- Chapter labels are a best guess: a heading is a short line in capital letters. Books that set headings another way get few or no chapter labels, and a title line in capitals is labelled like a chapter. Page numbers do not depend on this.
- Words split by a hyphen at the end of a line stay split.
- No books are included.
- Only index books you have the right to use.

## Roadmap

Candidates for a future public release:

- EPUB support.

Ideas, not yet decided:

- OCR for scanned PDFs.
- Meaning-based search.
- Support for more AI assistants.

## Contributing

Issues and pull requests are welcome. For bigger changes, please open an issue first so we can talk it through.

Run the tests before you send a change:

```
python -m unittest discover -s tests
```

The tests download the sample book once into `tests/.cache/` and verify its SHA-256. Offline, the tests that need it are skipped and the rest still run. They check the extracted text itself (word count, reading order, chapter headings, search ranking), because the built-in health check only proves an index is consistent with itself.

## License

MIT. See the [LICENSE](LICENSE) file.

Copyright (c) 2026 Refiner STUDIO

## Credits

Made by Refiner STUDIO: <https://refiner.studio/>
