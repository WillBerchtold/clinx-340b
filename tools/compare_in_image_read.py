"""Compare Indiana's transcription with an independent read of the page images.

Usage:
    python tools/compare_in_image_read.py <cells.csv> --text RUNNING-TEXT.md [--apply]

The second reader sees only the page pictures and writes one line per printed table cell:
``page,block,row,column,value`` (``block`` is the table's number, ``row`` the row's label
and ``column`` the column heading). The reader also types out the running text of the pages
into a second file, under a line ``## Page N`` for each page. This tool

* finds, for every table row of the transcription, the reader's cell in the same table with
  the same row label and column heading, and compares the two exactly as printed;
* finds every figure the report gives in a sentence, with the words printed beside it, in
  the reader's text of the same page, and every ``page_note`` sentence word for word;
* stores a normalised copy in ``verification/in/<year>/`` in the layout the other image
  reads use (``page,schedule,line,amount,claims,answer``);
* reports every cell the reader typed that no row carries;
* with ``--apply``, marks the rows that agree as ``text_and_image``. A row that differs is
  left ``unverified`` and listed. No figure in a transcription is ever changed.

One printed cell, ``35 (representing 5 hospital systems)``, is two rows of the transcription;
each agrees when the reader's cell holds its number in its place.
"""

from __future__ import annotations

import argparse
import csv
import re
from pathlib import Path

from filings340b.forms import (
    IN_CELLS,
    IN_FORM,
    IN_NOTE_SCHEDULE,
    IN_STATEWIDE_SCHEDULE,
    IN_SYSTEMS_LINE,
)
from filings340b.imageread import READ_COLUMNS, image_read_file
from filings340b.load import ROW_COLUMNS, load_filings
from filings340b.model import Filing, Row, Verification

READER_COLUMNS = ("page", "block", "row", "column", "value")
_REPORTS_AND_SYSTEMS = re.compile(r"^(\d+) \(representing (\d+) hospital systems\)$")

Key = tuple[str, str]
Cells = dict[tuple[str, str, str, str], str]


def _words(text: str) -> str:
    return " ".join(text.split())


def _reader_cells(path: Path) -> Cells:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != READER_COLUMNS:
            raise SystemExit(f"columns must be exactly {', '.join(READER_COLUMNS)}")
        cells: Cells = {}
        for line in reader:
            key = (line["page"], line["block"], _words(line["row"]), _words(line["column"]))
            if key in cells:
                raise SystemExit(f"the reader typed this cell twice: {key}")
            cells[key] = _words(line["value"])
    return cells


def _reader_pages(path: Path) -> dict[int, str]:
    parts = re.split(r"^## Page (\d+)\s*$", path.read_text(encoding="utf-8"), flags=re.MULTILINE)
    return {
        int(number): _words(text) for number, text in zip(parts[1::2], parts[2::2], strict=True)
    }


def _in_sentence(row: Row, text: str) -> bool:
    """Say whether the reader's text has the figure with the row's words directly beside it."""
    figure, words = row.amount_as_filed, _words(row.label_as_filed)
    return any(
        re.search(rf"(?<![\d$,]){re.escape(phrase)}(?!\d|[,.]\d)", text)
        for phrase in (f"{figure} {words}", f"{words} {figure}")
    )


def _table_cells(filing: Filing, cells: Cells) -> tuple[dict[Key, str], set[object]]:
    """Return what the reader typed for each table row, and the reader's cells that were used."""
    pages = {(r.schedule, r.line): str(r.page) for r in filing.rows}
    seen: dict[Key, str] = {}
    used: set[object] = set()
    for schedule, line, label, heading, _, _ in IN_CELLS:
        block = schedule.removeprefix("table_").replace("_", ".")
        place = (pages.get((schedule, line), ""), block, label, heading)
        if place not in cells:
            continue
        used.add(place)
        both = _REPORTS_AND_SYSTEMS.match(cells[place])
        seen[(schedule, line)] = (
            both.group(2 if line == IN_SYSTEMS_LINE else 1) if both else cells[place]
        )
    return seen, used


def _compare(
    filing: Filing, cells: Cells, pages: dict[int, str]
) -> tuple[dict[Key, str], set[Key], int]:
    """Return the second read of each figure, the rows that agree and the number of differences."""
    fid = filing.meta.filing_id
    seen, used = _table_cells(filing, cells)
    agreed: set[Key] = set()
    problems = 0
    for row in filing.rows:
        key = (row.schedule, row.line)
        text = pages.get(row.page, "")
        if row.schedule == IN_NOTE_SCHEDULE:
            same, other = _words(row.label_as_filed) in text, "no such sentence"
        elif row.schedule == IN_STATEWIDE_SCHEDULE:
            same, other = _in_sentence(row, text), "no such figure beside those words"
            if same:
                seen[key] = row.amount_as_filed
        else:
            other = seen.get(key, "no such cell")
            same = other == row.amount_as_filed
        if same:
            agreed.add(key)
        else:
            problems += 1
            print(f"DIFF {fid} {row.schedule}.{row.line}: {row.amount_as_filed!r}, read: {other!r}")
    for place in cells.keys() - used:
        problems += 1
        print(f"DIFF {fid}: only in the image read: {place} = {cells[place]!r}")
    return seen, agreed, problems


def _store_read(root: Path, filing: Filing, seen: dict[Key, str]) -> None:
    """Write the normalised copy of the image read (figures only; the sentences are text)."""
    path = image_read_file(root, filing)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(READ_COLUMNS)
        for row in filing.rows:
            value = seen.get((row.schedule, row.line), "")
            if value:
                writer.writerow([row.page, row.schedule, row.line, value.replace("$", ""), "", ""])


def _mark(root: Path, filing: Filing, agreed: set[Key]) -> None:
    """Mark the unverified rows that agree; change nothing else."""
    folder = root / "transcriptions" / filing.meta.state.lower() / str(filing.meta.reporting_year)
    path = folder / f"{filing.meta.filing_id}.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        stored = list(csv.DictReader(handle))
    for record in stored:
        key = (record["schedule"], record["line"])
        if record["verification"] == Verification.UNVERIFIED.value and key in agreed:
            record["verification"] = Verification.TEXT_AND_IMAGE.value
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(ROW_COLUMNS), lineterminator="\n")
        writer.writeheader()
        writer.writerows(stored)


def main() -> int:
    """Run from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image_read", type=Path)
    parser.add_argument("--text", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--filing", default=None, help="one filing id; default every one")
    args = parser.parse_args()
    cells, pages = _reader_cells(args.image_read), _reader_pages(args.text)
    problems = 0
    for filing in load_filings(args.root, only=args.filing):
        if filing.meta.form != IN_FORM:
            continue
        seen, agreed, gaps = _compare(filing, cells, pages)
        problems += gaps
        print(f"{filing.meta.filing_id}: {len(agreed)} of {len(filing.rows)} rows agree")
        _store_read(args.root, filing, seen)
        if args.apply:
            _mark(args.root, filing, agreed)
    print(f"{problems} differences")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
