"""Make the committed files for the other filled sheets of Ohio's workbooks.

A filing's rows come from one sheet of its workbook, the template sheet. Eleven workbooks fill in
14 more sheets, which ``reference/oh-other-sheets.csv`` lists. For each, this tool reads the
workbook twice, as the template sheets are read (``src/filings340b/workbook.py`` and LibreOffice),
and writes:

* ``transcriptions/oh/2025/<filing id>.sheet-<n>.csv``: one row per filled cell;
* ``verification/oh/2025/<filing id>.sheet-<n>.file-read.csv``: the second read of those rows;
* the sheet's cells, after the template sheet's, in ``sources/oh/2025/cells/<name>.csv``.

Contact cells, e-mail addresses and telephone numbers are masked. The small-number rule is applied
before anything is written, so a withheld count is in none of these files, not even for a moment;
the workbook is the only place that holds it. The tool stops if a reader of the published files
could work a withheld count out, or if the two reads differ.

Usage:
    python tools/oh_other_sheets.py <originals folder> <work folder> [--root <repository>]

The work folder is a new, empty folder for LibreOffice's profile and output. Run this last, after
``filings340b seal``; running it again changes nothing.
"""

from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import oh_second_read as second

from filings340b.errors import DataError
from filings340b.forms import NO_FIGURE, OH_FORM, form_of, oh_unit
from filings340b.imageread import SEALED_READ_COLUMNS, same_cell
from filings340b.load import SEALED_WORKBOOK_COLUMNS, load_filings, make_row, sha256_of
from filings340b.model import Filing
from filings340b.ohio_sheets import (
    PART,
    OtherSheet,
    SheetCell,
    possible_counts,
    read_sheet,
    sheet_contacts,
    with_withheld,
    withheld_in,
)
from filings340b.ohio_template import CONTACT_MARKER
from filings340b.ohio_transcribe import column_of, scrub, transcribe
from filings340b.other_sheets import filled_sheets, read_reference, sheet_file
from filings340b.seal import withheld_marker
from filings340b.textcheck import cells_file, read_cells
from filings340b.workbook import read_workbook

Rows = list[dict[str, str]]
FIGURES = ("amount", "claims", "answer")


def _write(path: Path, header: tuple[str, ...], rows: Rows) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _second_read(
    sheet: OtherSheet, grid: dict[str, str], contacts: list[str]
) -> tuple[Rows, list[str]]:
    """Compare every cell and row of a sheet with LibreOffice's read; mark the rows that agree."""
    problems = []
    for ref, value in sheet.cells:
        if ref in sheet.contact_refs:
            continue
        seen = scrub(second.as_stored(value, grid.get(ref, "")), contacts)
        if not same_cell(value, seen) and ref not in sheet.formulas:
            problems.append(f"cell {ref}: the two reads differ")
    known = {ref for ref, _ in sheet.cells}
    problems += [f"cell {ref}: only the second read has it" for ref in grid if ref not in known]
    read: Rows = []
    for row in sheet.rows:
        figure = f"{column_of(row['schedule'], oh_unit(row['schedule'], row['line']) or NO_FIGURE)}"
        stored, ref = row[f"{figure}_as_filed"], row["source_cell"]
        seen = scrub(second.as_stored(stored, grid.get(ref, "")), contacts)
        record = dict.fromkeys(SEALED_READ_COLUMNS, "")
        record.update(page=row["page"], schedule=row["schedule"], line=row["line"])
        record[figure] = seen
        read.append(record)
        if same_cell(stored, seen):
            row["verification"] = "two_file_reads"
        elif ref in sheet.formulas:
            row["verification"] = "adjudicated"
            row["note"] = f"{row['note']} {second.RECALCULATED}".strip()
        else:
            problems.append(f"row {row['schedule']}/{row['line']}: the two reads differ")
    return read, problems


def _seal(sheet: OtherSheet, read: Rows, withheld: dict[SheetCell, str]) -> dict[str, str]:
    """Empty the withheld figures of a sheet's rows and second read; return cell -> reason."""
    refs = {}
    for row, record in zip(sheet.rows, read, strict=True):
        reason = withheld.get((sheet.number, row["schedule"], row["line"]), "")
        row["claims_withheld"] = record["claims_withheld"] = reason
        if reason:
            refs[row["source_cell"]] = reason
            for name in FIGURES:
                row[f"{name}_as_filed"] = record[name] = ""
    return refs


def _check_reader(
    filing: Filing, sheets: list[OtherSheet], parts: frozenset[int]
) -> dict[SheetCell, str]:
    """Work out what to withhold, and stop when a reader could still find a withheld count."""
    form = form_of(OH_FORM)
    whole = tuple(
        make_row(filing.meta.filing_id, number, row, sheet.number, form)
        for sheet in sheets
        for number, row in enumerate(sheet.rows, start=2)
    )
    withheld = withheld_in(whole, parts)
    true = {(r.page, r.schedule, r.line): r.claims for r in whole}
    open_values = possible_counts(filing.rows, with_withheld(whole, withheld), parts)
    for cell, values in open_values.items():
        if len(values) < 2 or true[cell] not in values:
            raise DataError(f"{filing.meta.filing_id}: sheet {cell[0]} {cell[1]} {cell[2]} shows")
    return withheld


def _one_workbook(  # noqa: PLR0913, PLR0917
    root: Path, originals: Path, work: Path, filing: Filing, records: Rows, soffice: str
) -> tuple[int, int]:
    """Make the files of one workbook's further sheets; return the rows and cells withheld."""
    name = filing.source.file_name
    path = originals / name
    if sha256_of(path) != filing.source.sha256:
        raise DataError(f"{name}: the file is not the one the manifest records")
    book, stem = read_workbook(path), path.stem
    kinds = {int(r["sheet_number"]): r["kind"] for r in records}
    contacts = list(transcribe(stem, book).contacts)
    for number, kind in kinds.items():
        contacts += sheet_contacts(stem, number, book.sheets[number - 1], kind)
    contacts = sorted(set(contacts), key=lambda text: (-len(text), text))
    sheets, reads = [], {}
    for number, kind in sorted(kinds.items()):
        sheet = read_sheet(stem, number, book.sheets[number - 1], kind, contacts)
        folder = work / str(number)
        (folder / "out").mkdir(parents=True, exist_ok=True)
        second.convert(soffice, folder, [path], number)
        grid = second.read_grid(second.output_for(folder, stem, sheet.name))
        reads[number], problems = _second_read(sheet, grid, contacts)
        if problems:
            raise DataError(f"{name} sheet {number}: " + "; ".join(problems[:10]))
        sheets.append(sheet)
    parts = frozenset(int(r["sheet_number"]) for r in records if r["relation"] == PART)
    withheld = _check_reader(filing, sheets, parts)
    cells = cells_file(root, filing)
    held = read_cells(cells)
    first = next(iter(held))
    lines = [{"sheet": first, "cell": c, "value": v} for c, v in held[first].items()]
    for sheet in sheets:
        refs = _seal(sheet, reads[sheet.number], withheld)
        fid = filing.meta.filing_id
        target = sheet_file(root, "transcriptions", fid, sheet.number)
        _write(target, SEALED_WORKBOOK_COLUMNS, list(sheet.rows))
        target = sheet_file(root, "verification", fid, sheet.number)
        _write(target, SEALED_READ_COLUMNS, reads[sheet.number])
        lines += [
            {
                "sheet": sheet.name,
                "cell": ref,
                "value": withheld_marker(refs[ref])
                if ref in refs and value != CONTACT_MARKER
                else value,
            }
            for ref, value in sheet.cells
        ]
    _write(cells, ("sheet", "cell", "value"), lines)
    return sum(len(s.rows) for s in sheets), len(withheld)


def main() -> int:
    """Run from the command line."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("originals", type=Path)
    parser.add_argument("work", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--soffice", default="soffice")
    args = parser.parse_args()
    records = read_reference(args.root)
    filings = {f.meta.filing_id: f for f in load_filings(args.root)}
    by_filing: dict[str, Rows] = {}
    for record in records:
        by_filing.setdefault(record["filing_id"], []).append(record)
    if len(records) != len(filled_sheets(args.root)):
        raise DataError("the reference file and workbook-contents.csv list different sheets")
    rows = withheld = 0
    for filing_id, own in by_filing.items():
        work = args.work / filing_id
        made = _one_workbook(args.root, args.originals, work, filings[filing_id], own, args.soffice)
        rows, withheld = rows + made[0], withheld + made[1]
    print(f"{len(records)} sheets of {len(by_filing)} workbooks, {rows} rows, {withheld} withheld")
    return 0


if __name__ == "__main__":
    sys.exit(main())
