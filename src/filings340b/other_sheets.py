"""Load, check and publish the further sheets of Ohio's workbooks.

``ohio_sheets.py`` reads them from the workbooks; this module works from the committed files:

* ``reference/oh-other-sheets.csv``: one row per sheet, with its kind, its relation to the
  filing's own rows and a note that says what the figures show;
* ``transcriptions/oh/2025/<filing id>.sheet-<n>.csv`` and the second read of it,
  ``verification/oh/2025/<filing id>.sheet-<n>.file-read.csv``, in the layouts a filing has,
  where ``page`` is the sheet's number in the workbook;
* ``sources/oh/2025/cells/<name>.csv``, which lists the cells of the template sheet first and
  then those of each further sheet.

They are published in two tables of their own, ``other_sheets.csv`` and
``other_sheet_cells.csv``. No figure of theirs is a line item, so none is in a filing's totals.
"""

from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from filings340b.errors import DataError
from filings340b.forms import OH_FORM, form_of
from filings340b.imageread import read_image_read, row_differences
from filings340b.load import read_rows
from filings340b.model import PUBLISHABLE, Filing, Row
from filings340b.money import plain
from filings340b.ohio_sheets import PART, RELATIONS, lost_cells
from filings340b.textcheck import Problem, cells_file, read_cells

REFERENCE = Path("reference") / "oh-other-sheets.csv"
REFERENCE_COLUMNS = ("filing_id", "sheet_number", "kind", "relation", "note")

SHEET_COLUMNS = [
    "filing_id",
    "sheet_number",
    "sheet_name",
    "kind",
    "relation",
    "filled_cells",
    "row_count",
    "note",
]
CELL_COLUMNS = [
    "filing_id",
    "sheet_number",
    "schedule",
    "line",
    "row_kind",
    "label_as_filed",
    "description_as_filed",
    "amount_as_filed",
    "amount",
    "unit",
    "claims_as_filed",
    "claims",
    "claims_withheld",
    "answer_as_filed",
    "verification",
    "note",
    "source_cell",
]


@dataclass(frozen=True, slots=True)
class FurtherSheet:
    """One further sheet as the committed files hold it."""

    filing: Filing
    number: int
    name: str
    kind: str
    relation: str
    filled_cells: int
    note: str
    rows: tuple[Row, ...]


def sheet_file(root: Path, folder: str, filing_id: str, number: int) -> Path:
    """Return where a further sheet's transcription or second read is kept."""
    ending = "file-read.csv" if folder == "verification" else "csv"
    return root / folder / "oh" / "2025" / f"{filing_id}.sheet-{number}.{ending}"


def filled_sheets(root: Path) -> dict[tuple[str, int], tuple[str, int]]:
    """Return (workbook, sheet number) -> (name, filled cells) of every filled further sheet."""
    path = root / "sources" / "oh" / "2025" / "workbook-contents.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        return {
            (r["file_name"], int(r["sheet_number"])): (r["sheet_name"], int(r["filled_cells"]))
            for r in csv.DictReader(handle)
            if r["template_sheet"] == "false" and int(r["filled_cells"]) > 0
        }


def read_reference(root: Path) -> list[dict[str, str]]:
    """Read the hand-kept list of the further sheets; a missing file has none."""
    path = root / REFERENCE
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != REFERENCE_COLUMNS:
            raise DataError(f"{path.name}: columns must be exactly {', '.join(REFERENCE_COLUMNS)}")
        records = list(reader)
    for record in records:
        if record["relation"] not in RELATIONS.get(record["kind"], frozenset()):
            raise DataError(
                f"{path.name}: {record['filing_id']} sheet {record['sheet_number']}: "
                f"{record['kind']!r} cannot be {record['relation']!r}"
            )
    return records


def load_other_sheets(root: Path, filings: Iterable[Filing]) -> tuple[FurtherSheet, ...]:
    """Load every further sheet, in the order of the filings and of the sheets.

    Every filled sheet that ``workbook-contents.csv`` lists beside a template sheet must be in the
    reference file, and the other way round, so that a filled sheet cannot be left out unseen.
    """
    records = read_reference(root)
    if not records:
        return ()
    by_id = {f.meta.filing_id: f for f in filings if f.meta.form == OH_FORM}
    filled = filled_sheets(root)
    out = []
    listed = set()
    for record in records:
        where = f"{record['filing_id']} sheet {record['sheet_number']}"
        if record["filing_id"] not in by_id:
            raise DataError(f"{REFERENCE.name}: {where}: there is no such filing")
        filing, number = by_id[record["filing_id"]], int(record["sheet_number"])
        key = (filing.source.file_name, number)
        if key not in filled or key in listed:
            raise DataError(f"{REFERENCE.name}: {where} is not a filled further sheet, or is twice")
        listed.add(key)
        name, count = filled[key]
        path = sheet_file(root, "transcriptions", filing.meta.filing_id, number)
        rows = read_rows(path, filing.meta.filing_id, number, form_of(OH_FORM))
        for row in rows:
            if row.page != number:
                raise DataError(f"{path.name}: a row says it is of sheet {row.page}")
            if row.verification not in PUBLISHABLE:
                raise DataError(f"{path.name}: {row.schedule} {row.line} is not verified")
        kind, relation = record["kind"], record["relation"]
        out.append(FurtherSheet(filing, number, name, kind, relation, count, record["note"], rows))
    missing = sorted(filled.keys() - listed)
    if missing:
        raise DataError(f"{REFERENCE.name}: no row for sheet {missing[0][1]} of {missing[0][0]}")
    return tuple(sorted(out, key=lambda s: (s.filing.meta.filing_id, s.number)))


def part_numbers(sheets: Iterable[FurtherSheet], filing_id: str) -> frozenset[int]:
    """Return the numbers of the sheets that are parts of a filing's template sheet."""
    return frozenset(
        s.number for s in sheets if s.filing.meta.filing_id == filing_id and s.relation == PART
    )


def sheets_table(sheets: Iterable[FurtherSheet]) -> list[dict[str, str]]:
    """Return ``other_sheets.csv``: one row per sheet."""
    return [
        {
            "filing_id": s.filing.meta.filing_id,
            "sheet_number": str(s.number),
            "sheet_name": s.name,
            "kind": s.kind,
            "relation": s.relation,
            "filled_cells": str(s.filled_cells),
            "row_count": str(len(s.rows)),
            "note": s.note,
        }
        for s in sheets
    ]


def cells_table(sheets: Iterable[FurtherSheet]) -> list[dict[str, str]]:
    """Return ``other_sheet_cells.csv``: one row per cell, in the columns of the line items."""
    return [
        {
            "filing_id": row.filing_id,
            "sheet_number": str(s.number),
            "schedule": row.schedule,
            "line": row.line,
            "row_kind": row.row_kind.value,
            "label_as_filed": row.label_as_filed,
            "description_as_filed": row.description_as_filed,
            "amount_as_filed": row.amount_as_filed,
            "amount": plain(row.amount),
            "unit": form_of(OH_FORM).unit_of(row.schedule, row.line),
            "claims_as_filed": row.claims_as_filed,
            "claims": "" if row.claims is None else str(row.claims),
            "claims_withheld": row.claims_withheld,
            "answer_as_filed": row.answer_as_filed,
            "verification": row.verification.value,
            "note": row.note,
            "source_cell": row.source_cell,
        }
        for s in sheets
        for row in s.rows
    ]


def check_other_sheet(root: Path, sheet: FurtherSheet) -> list[Problem]:
    """Compare a further sheet's rows with its cells and with the second read, all ways."""
    fid = sheet.filing.meta.filing_id
    held = read_cells(cells_file(root, sheet.filing)).get(sheet.name, {})
    details = []
    if len(held) != sheet.filled_cells:
        details.append(f"{len(held)} cells are kept and the workbook fills {sheet.filled_cells}")
    read = read_image_read(sheet_file(root, "verification", fid, sheet.number))
    for row in sheet.rows:
        where = f"schedule {row.schedule} line {row.line}: "
        value = held.get(row.source_cell)
        figure = row.amount_as_filed or row.claims_as_filed or row.answer_as_filed
        wanted = f"[withheld: {row.claims_withheld}]" if row.claims_withheld else figure
        if value != wanted:
            details.append(f"{where}cell {row.source_cell} holds a different value")
        if row.verification.value == "two_file_reads":
            seen = read.get((row.schedule, row.line))
            details.extend(where + d for d in row_differences(row, seen, workbook=True))
    if len(read) != len(sheet.rows):
        details.append("the second read has a different number of rows")
    cited = {row.source_cell for row in sheet.rows}
    details.extend(f"cell {r} is filled in but no row carries it" for r in lost_cells(held, cited))
    return [Problem(fid, sheet.number, True, detail) for detail in details]
