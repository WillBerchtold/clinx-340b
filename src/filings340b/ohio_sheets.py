"""Read the other filled sheets of an Ohio workbook, beside the sheet the filing is read from.

Eleven workbooks fill in more than one sheet. The filing's rows come from one of them, the
template sheet. This module turns each of the others into rows of its own, kept apart from the
filing's: a further filled copy of the template is read by the same code as the template sheet,
and a sheet of the filer's own words or figures gives one row for every filled cell.

It also applies the small-number rule to them. A further copy can be a part of the filed sheet
(one of two sites, say). The filed sheet's figure less the other part's would then give a
withheld count away, so a count that is small on one part is withheld on every part, and so is
the total beside it. ``possible_counts`` plays a reader who tries every value that is left.

Nothing here writes a file or keeps a withheld count: ``tools/oh_other_sheets.py`` does the
writing, with the withheld cells already empty.
"""

from __future__ import annotations

import dataclasses
import itertools
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from filings340b.errors import DataError
from filings340b.forms import (
    COUNT,
    OH_COUNT_SCHEDULES,
    OH_EXTRA_PREFIX,
    OH_INCOME_SCHEDULE,
    OH_OTHER_SCHEDULE,
    OH_PAYERS,
    OH_TABLE_UNITS,
    OH_TOTAL,
)
from filings340b.model import Row, RowKind, Verification
from filings340b.ohio_template import (
    CONTACT_LABELS,
    CONTACT_MARKER,
    map_sheet,
    structural,
)
from filings340b.ohio_transcribe import NO_RESULT_NOTE, ROW_FIELDS, contact_values, row_of, scrub
from filings340b.sealing import derived_percentages, workbook_withheld
from filings340b.smallcounts import (
    BESIDE_SMALL,
    FEWER_THAN,
    SMALL_HIGHEST,
    SMALL_LIMIT,
    SMALL_LOWEST,
    RowKey,
    count_of,
    is_small,
)
from filings340b.workbook import Cell, Sheet, column_number, row_number

# What a sheet is. ``words``: the filer's own text. ``income_and_expenses``: dollar figures the
# filer set out in a sheet of its own. ``template_copy``: the template, filled in once more.
WORDS = "words"
INCOME = "income_and_expenses"
COPY = "template_copy"
KINDS = frozenset({WORDS, INCOME, COPY})
# What a sheet is to the filing's own rows. ``adds_words``: text and no figure.
# ``restates_figures``: figures the template sheet holds too. ``part_of_filed_sheet``: a site or a
# pharmacy arrangement whose figures go into the template sheet's. ``other_340b_id``: a report
# made out to another 340B ID.
PART = "part_of_filed_sheet"
RELATIONS = {
    WORDS: frozenset({"adds_words"}),
    INCOME: frozenset({"restates_figures"}),
    COPY: frozenset({PART, "other_340b_id"}),
}
# Cells of these sheets, outside the contact rows, that name a member of staff: (workbook, sheet
# number) -> cells. They are withheld like a contact cell. The list never names the person.
STAFF_NAME_CELLS: dict[tuple[str, int], frozenset[str]] = {("CAH361309", 1): frozenset({"D3"})}

PAYERS = tuple(key for key, _ in OH_PAYERS)
# (sheet number, schedule, line)
SheetCell = tuple[int, str, str]


@dataclass(frozen=True, slots=True)
class OtherSheet:
    """One further sheet of a workbook, read into rows."""

    number: int
    name: str
    kind: str
    # Every filled cell in file order, with contact cells replaced by the marker.
    cells: tuple[tuple[str, str], ...]
    rows: tuple[dict[str, str], ...]
    formulas: frozenset[str]
    contact_refs: frozenset[str]


def contact_refs(stem: str, number: int, sheet: Sheet, kind: str) -> frozenset[str]:
    """Return the cells of a sheet that hold a staff member's name or contact details."""
    named = STAFF_NAME_CELLS.get((stem, number), frozenset())
    if kind == COPY:
        return map_sheet(sheet).contact_refs | named
    # A sheet of the filer's own may repeat the template's heading rows, one column to the left.
    labelled = {
        row_number(cell.ref): column_number(cell.ref)
        for cell in sheet.cells
        if row_number(cell.ref) <= 12
        and column_number(cell.ref) <= 2
        and cell.value.strip().casefold().startswith(CONTACT_LABELS)
    }
    beside = {
        cell.ref
        for cell in sheet.cells
        if column_number(cell.ref) > labelled.get(row_number(cell.ref), 1 << 20)
    }
    return frozenset(beside) | named


def sheet_contacts(stem: str, number: int, sheet: Sheet, kind: str) -> list[str]:
    """Return the text of a sheet's contact cells; it is only used to find copies of it."""
    refs = contact_refs(stem, number, sheet, kind)
    return contact_values({cell.ref: cell.value for cell in sheet.cells}, refs)


def _free_rows(
    sheet: Sheet, number: int, kind: str, skip: frozenset[str], contacts: list[str]
) -> list[dict[str, str]]:
    """Give every filled cell of a sheet of the filer's own a row.

    A figure on an income sheet is an amount, with the text to its left as its label. Every
    other cell is kept as text. The template's own words need no row.
    """
    template = structural({cell.ref: cell.value for cell in sheet.cells})
    rows = []
    for cell in sheet.cells:
        if cell.ref in skip or cell.ref in template:
            continue
        if cell.value.strip() in ("", "-") and not cell.formula:
            continue
        left = _left_of(sheet, cell)
        figure = kind == INCOME and cell.kind == "number"
        row = dict.fromkeys(ROW_FIELDS, "")
        row.update(
            schedule=OH_INCOME_SCHEDULE if figure else OH_OTHER_SCHEDULE,
            line=f"{OH_EXTRA_PREFIX}{cell.ref}",
            row_kind=RowKind.DETAIL.value,
            page=str(number),
            verification=Verification.UNVERIFIED.value,
            note=NO_RESULT_NOTE if cell.no_result else "",
            source_cell=cell.ref,
        )
        if figure:
            words = [scrub(c.value, contacts) for c in left]
            row["label_as_filed"] = words[0] if words else ""
            row["description_as_filed"] = words[1] if len(words) > 1 else ""
        elif left and left[0].ref in template:
            row["label_as_filed"] = left[0].value
        row["amount_as_filed" if figure else "answer_as_filed"] = scrub(cell.value, contacts)
        rows.append(row)
    return rows


def _left_of(sheet: Sheet, cell: Cell) -> list[Cell]:
    """Return the filled cells to the left of a cell on its row, the nearest first."""
    row, column = row_number(cell.ref), column_number(cell.ref)
    beside = [c for c in sheet.cells if row_number(c.ref) == row and column_number(c.ref) < column]
    return sorted(beside, key=lambda c: -column_number(c.ref))


def read_sheet(stem: str, number: int, sheet: Sheet, kind: str, contacts: list[str]) -> OtherSheet:
    """Read one further sheet into rows. The counts in them are not withheld yet.

    ``contacts`` is the text of the contact cells of every sheet of the workbook.
    """
    if kind not in KINDS:
        raise DataError(f"{stem} sheet {number}: {kind!r} is not a kind of sheet")
    refs = contact_refs(stem, number, sheet, kind)
    if kind == COPY:
        rows = [row_of(line, contacts) | {"page": str(number)} for line in map_sheet(sheet).lines]
    else:
        rows = _free_rows(sheet, number, kind, refs, contacts)
    cells = tuple(
        (cell.ref, CONTACT_MARKER if cell.ref in refs else scrub(cell.value, contacts))
        for cell in sheet.cells
    )
    formulas = frozenset(cell.ref for cell in sheet.cells if cell.formula)
    return OtherSheet(number, sheet.name, kind, cells, tuple(rows), formulas, refs)


def lost_cells(cells: Mapping[str, str], cited: Iterable[str]) -> list[str]:
    """List the filled cells of a further sheet that no row carries.

    The template's own words, a contact cell, and a cell of only a blank or a dash need no row.
    """
    known = structural(dict(cells)) | set(cited)
    return [
        ref
        for ref, value in cells.items()
        if ref not in known and value != CONTACT_MARKER and value.strip() not in ("", "-")
    ]


def withheld_in(rows: Iterable[Row], parts: frozenset[int]) -> dict[SheetCell, str]:
    """Apply the small-number rule to a filing's further sheets.

    A row's ``page`` is its sheet number. ``parts`` are the sheets whose counts add up to the
    template sheet's: there a small count withholds the same cell and the row's total on every
    part. A sheet that is not a part is treated as a filing by itself.
    """
    by_sheet: dict[int, list[Row]] = {}
    for row in rows:
        by_sheet.setdefault(row.page, []).append(row)
    out: dict[SheetCell, str] = {}
    counts: dict[SheetCell, Row] = {}
    for number, own in by_sheet.items():
        if number not in parts:
            alone = workbook_withheld(tuple(own))
            out.update({(number, s, line): why for (_, s, line), why in alone.items()})
            continue
        for row in own:
            if row.schedule in OH_COUNT_SCHEDULES and count_of(row) is not None:
                counts[(number, row.schedule, row.line)] = row
    small = {(s, line) for (_, s, line), row in counts.items() if is_small(count_of(row))}
    if any(line not in (*PAYERS, OH_TOTAL) for _, line in small):
        raise DataError("a small count stands outside the payer columns; a person must decide")
    wanted = small | {(schedule, OH_TOTAL) for schedule, _ in small}
    for (number, schedule, line), row in counts.items():
        if (schedule, line) in wanted:
            why = FEWER_THAN if is_small(count_of(row)) else BESIDE_SMALL
            out[(number, schedule, line)] = why
    for number in parts:
        own = by_sheet.get(number, [])
        marks: dict[RowKey, str] = {
            (row.filing_id, row.schedule, row.line): out[(number, row.schedule, row.line)]
            for row in own
            if (number, row.schedule, row.line) in out
        }
        for (_, schedule, line), why in derived_percentages(own, marks).items():
            out[(number, schedule, line)] = why
    return out


def _settle(
    sums: list[tuple[list[SheetCell], SheetCell | int]], known: dict[SheetCell, int]
) -> bool:
    """Fill in every cell a sum gives; return False when a sum cannot hold."""
    changed = True
    while changed:
        changed = False
        for cells, total in sums:
            grand = total if isinstance(total, int) else known.get(total)
            open_cells = [c for c in cells if c not in known]
            shown = sum(known[c] for c in cells if c in known)
            if not open_cells:
                if grand is None and not isinstance(total, int):
                    known[total], changed = shown, True
                elif grand != shown:
                    return False
            elif len(open_cells) == 1 and grand is not None:
                known[open_cells[0]], changed = grand - shown, True
    return True


def _allowed(reason: str, value: int) -> bool:
    if reason == FEWER_THAN:
        return SMALL_LOWEST <= value <= SMALL_HIGHEST
    return value == 0 or value >= SMALL_LIMIT


def possible_counts(
    filed: Iterable[Row], rows: Iterable[Row], parts: frozenset[int]
) -> dict[SheetCell, frozenset[int]]:
    """Return, for each withheld count of the further sheets, the values a reader cannot rule out.

    The reader has everything published: the filing's own rows (``filed``), the rows of the
    further sheets, the template's sums, the sums of the parts, and the fact that no payer has more
    340B prescriptions than prescriptions. Every value of the small counts is tried, and a trial
    that breaks a sum or a reason is dropped. A cell the trials leave open is a DataError.
    """
    published = {
        (r.schedule, r.line): r.claims
        for r in filed
        if not r.claims_withheld and r.claims is not None
    }
    rows = [r for r in rows if r.schedule in OH_COUNT_SCHEDULES]
    hidden = {(r.page, r.schedule, r.line): r.claims_withheld for r in rows if r.claims_withheld}
    shown = {(r.page, r.schedule, r.line): r.claims for r in rows if r.claims is not None}
    cells = hidden.keys() | shown.keys()
    sums: list[tuple[list[SheetCell], SheetCell | int]] = []
    for number, schedule in sorted({(n, s) for n, s, _ in hidden}):
        payers = [(number, schedule, p) for p in PAYERS if (number, schedule, p) in cells]
        if (number, schedule, OH_TOTAL) in cells:
            sums.append((payers, (number, schedule, OH_TOTAL)))
    for schedule, line in sorted({(s, x) for n, s, x in hidden if n in parts}):
        alike = [(n, schedule, line) for n in sorted(parts) if (n, schedule, line) in cells]
        if (schedule, line) in published:
            sums.append((alike, published[(schedule, line)]))
    trial = sorted(c for c, why in hidden.items() if why == FEWER_THAN)
    found: dict[SheetCell, set[int]] = {c: set() for c in hidden}
    for values in itertools.product(range(SMALL_LOWEST, SMALL_HIGHEST + 1), repeat=len(trial)):
        known = shown | dict(zip(trial, values, strict=True))
        if not _settle(sums, known):
            continue
        if any(c not in known for c in hidden):
            raise DataError("a withheld count of a further sheet is in no sum")
        if any(not _allowed(why, known[c]) for c, why in hidden.items()):
            continue
        if any(
            known[(n, s, x)] > known.get((n, s.replace("_rx_340b", "_rx_all"), x), 1 << 60)
            for n, s, x in known
            if s.endswith("_rx_340b")
        ):
            continue
        for cell in hidden:
            found[cell].add(known[cell])
    return {cell: frozenset(values) for cell, values in found.items()}


def with_withheld(rows: Iterable[Row], withheld: Mapping[SheetCell, str]) -> tuple[Row, ...]:
    """Return the rows as they are published: a withheld figure is empty and its reason is there."""
    out = []
    for row in rows:
        reason = withheld.get((row.page, row.schedule, row.line), "")
        if reason and OH_TABLE_UNITS[row.schedule] == COUNT:
            row = dataclasses.replace(row, claims=None, claims_as_filed="", claims_withheld=reason)  # noqa: PLW2901
        elif reason:
            row = dataclasses.replace(row, amount=None, amount_as_filed="", claims_withheld=reason)  # noqa: PLW2901
        out.append(row)
    return tuple(out)
