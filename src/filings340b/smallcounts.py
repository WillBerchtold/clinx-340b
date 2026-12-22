"""The small-number rule for published claim counts.

A detail row whose claim count is 1 to 5 is not republished, and neither is a fraction above
0 and below 6 (a workbook cell can store one): its claim fields are
left empty in the published files and ``claims_withheld`` says why. The same cells
are empty in the working files; ``sealing.py`` keeps the counts in a private file, and
the checks and the tie-out rules work on them when that file is there.

The limits are set here and nowhere else.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from decimal import Decimal

from filings340b.errors import DataError
from filings340b.model import Row, RowKind
from filings340b.money import parse_workbook_amount

# A whole count from SMALL_LOWEST to SMALL_HIGHEST (both included) is small. So is any other
# value above zero and below SMALL_LIMIT: a workbook cell can store a fraction of a count.
SMALL_LOWEST = 1
SMALL_HIGHEST = 5
SMALL_LIMIT = SMALL_HIGHEST + 1

# Values of the ``claims_withheld`` column.
FEWER_THAN = f"fewer_than_{SMALL_LIMIT}"
BESIDE_SMALL = "beside_small"
# A percentage (Ohio's) that, with the counts printed beside it, would give a small count away.
REVEALS_SMALL = "reveals_small"

RowKey = tuple[str, str, str]


def is_small(count: int | Decimal | None) -> bool:
    """Say whether a claim count is one the rule withholds: above zero and below six."""
    return count is not None and 0 < count < SMALL_LIMIT


def count_of(row: Row) -> Decimal | None:
    """Return the number a row's claim cell holds, a fraction included, or None.

    ``Row.claims`` holds whole counts only. A workbook cell that stores a fraction has its
    text in ``claims_as_filed`` and no ``claims``; the rule has to see that number too.
    """
    if row.claims is not None:
        return Decimal(row.claims)
    return parse_workbook_amount(row.claims_as_filed)


def _line_order(line: str) -> tuple[int, int, str]:
    """Order line numbers as a reader does: 2 before 10, numbered lines before the rest."""
    match = re.match(r"(\d+)(.*)", line)
    if match:
        return (0, int(match.group(1)), match.group(2))
    return (1, 0, line)


def withheld_rows(  # noqa: PLR0912
    rows: Iterable[Row],
    *,
    lenient: bool = False,
    apart: Callable[[str], bool] | None = None,
    block: Callable[[str], str] | None = None,
) -> dict[RowKey, str]:
    """Return (filing, schedule, line) -> reason for every row whose count is not published.

    Stops with a DataError, naming the filing and schedule, when a total or
    below-threshold row has a small count, or when the subtraction guard needs a
    neighbouring row and the schedule has none.

    ``lenient`` is for a state whose filers fill in the totals themselves (Ohio's):
    a small count on a total row is withheld like any other, and where the guard has no
    neighbouring row to withhold the printed total is withheld in its place. Nothing stops.
    ``apart`` says which lines are not part of the schedule's total (Ohio's "indeterminate"
    column, and a cell a filer typed beside the template's columns): a small count there is
    withheld by itself and takes no part in the guard. ``block`` names the part of the schedule
    a line belongs to, when a schedule has several parts with a total each (the contract
    pharmacies one Ohio workbook lists one by one); the rule then works on each part.
    """
    outside = apart or (lambda _line: False)
    part_of = block or (lambda _line: "")
    groups: dict[tuple[str, str, str], list[Row]] = {}
    for row in rows:
        groups.setdefault((row.filing_id, row.schedule, part_of(row.line)), []).append(row)
    out: dict[RowKey, str] = {}
    for (filing_id, schedule, _), group in groups.items():
        where = f"{filing_id} schedule {schedule}"
        for row in group:
            if row.row_kind is not RowKind.DETAIL and is_small(count_of(row)):
                if not lenient:
                    raise DataError(
                        f"{where}: a {row.row_kind.value} row has a claim count the small-number "
                        "rule covers; a person must decide how to publish it"
                    )
                out[(filing_id, schedule, row.line)] = FEWER_THAN
        for row in group:
            if outside(row.line) and is_small(count_of(row)):
                out[(filing_id, schedule, row.line)] = FEWER_THAN
        parts = [r for r in group if not outside(r.line)]
        small = [r for r in parts if r.row_kind is RowKind.DETAIL and is_small(count_of(r))]
        if not small:
            continue
        for row in small:
            out[(filing_id, schedule, row.line)] = FEWER_THAN
        k = len(small)
        total = sum(count_of(r) or 0 for r in small)
        # One small row is always the printed total minus the others; several are
        # when each one is 1 or each one is 5.
        if k == 1 or total == k * SMALL_LOWEST or total == k * SMALL_HIGHEST:
            printed = [
                r
                for r in parts
                if r.row_kind is RowKind.TOTAL
                and count_of(r) is not None
                and (filing_id, schedule, r.line) not in out
            ]
            if lenient and not printed:
                # No total is published, so nothing can be subtracted from it.
                continue
            neighbours = [
                r
                for r in parts
                if r.row_kind is RowKind.DETAIL and (count_of(r) or 0) >= SMALL_LIMIT
            ]
            if neighbours:
                chosen = min(neighbours, key=lambda r: (count_of(r) or 0, _line_order(r.line)))
                out[(filing_id, schedule, chosen.line)] = BESIDE_SMALL
            elif lenient:
                for row in printed:
                    out[(filing_id, schedule, row.line)] = BESIDE_SMALL
            else:
                raise DataError(
                    f"{where}: the withheld counts could be worked out from the printed total "
                    "and no other row can be withheld beside them; a person must decide"
                )
    return out
