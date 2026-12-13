---
name: refiner-book-index
description: Use when a task needs content from a PDF book the user has indexed with refiner-book-index, or when the user asks to add a PDF book to the index. Searches locally and answers with page citations.
---

# Book library

Search the user's indexed PDF books instead of reading whole PDFs. Everything runs locally with plain `python`.

## Where the tool is

The scripts are in the folder named by the `BOOK_INDEX_DIR` environment variable. If it is not set, use
`~/refiner-book-index`. If neither exists, ask the user where they put refiner-book-index. Below, `<dir>` means
that folder.

## Use it

1. See what is indexed: `python <dir>/list_books.py`
2. Search: `python <dir>/search.py "<words>" --book <id> --limit 5`
   - Every word in the query must appear in a passage. There is no phrase search and no matching by meaning,
     so start with one or two distinctive words and add more only to narrow down.
   - `--book all` searches every book. `--max-chars N` raises the output cap (default 1,900 characters).
3. Read more around a hit (the passage number comes from the search output):
   - `python <dir>/get.py --book <id> --passage <n> --around 2`
   - `python <dir>/get.py --book <id> --page <pdf page> --pages-around 1`
4. Cite every claim with the page shown in the output, for example "PDF p.23 / printed p.23". A search hit can be
   a bare heading; read the neighbouring passages before answering.

## Add a book

Only when the user asks, and only PDF:

`python <dir>/add_book.py "<file.pdf>" --id <id> --title "<title>" [--page-offset N]`

- `<id>`: letters, digits and hyphens only.
- `--page-offset N`: the number of PDF pages before printed page 1 (printed page = PDF page - N).
- The command ends with a health check. Report the page count, the passage count and any pages listed as
  incomplete. Any `FAIL` line means stop and tell the user.
- A scanned PDF with no text layer is refused: it needs OCR first, which this tool does not do.

## Rules

- Never move, rename or edit the user's PDFs.
- Do not paste long stretches of a book into the conversation; quote the passages that answer the question.
