"""Try to work out Ohio's withheld prescription counts from what the dataset publishes.

The small-number rule uses this to decide what else to withhold, and ``tests/test_ohio.py``
uses it to check the published files. It plays a reader who has the published line items of
one filing and the template's own arithmetic (a total is the sum of the payer cells, a
percentage is the 340B prescriptions over all prescriptions). A workbook that lists its
contract pharmacies one by one has those sums for each pharmacy. For each withheld count it
keeps the set of whole numbers the published figures still allow, and narrows the sets by
each rule until nothing changes. A count whose set has shrunk to one number, or to one of the
small numbers 1 to 5 alone, has been recovered.

A rule that the filing itself does not satisfy is left out: a reader cannot rely on it.

Where a row prints a fraction of a count, a reader cannot take the withheld counts beside it
to be whole numbers, so the sets do not apply. There a withheld count is worked out in one
way: it is the only cell of its sum that is not printed.
"""

from __future__ import annotations

import itertools
from collections.abc import Iterable
from decimal import Decimal

from filings340b.forms import OH_FRACTION_NOTE, OH_PAYERS, OH_TOTAL, oh_block
from filings340b.model import Row
from filings340b.money import parse_workbook_amount

PAYERS = tuple(key for key, _ in OH_PAYERS)
SMALL = frozenset(range(1, 6))
MAX_COMBINATIONS = 6000
LARGE_LIMIT = 60
MARK = "claims_withheld"

Cell = tuple[str, str]
# A domain is the set of values a cell may still hold; None means any count of 0 or 6 or more.
Domain = frozenset[int] | None
# What a reader can work out about a withheld count; the one value may be a fraction.
Finding = frozenset[int] | frozenset[Decimal] | None


def _allowed(reason: str, value: int) -> bool:
    if reason == "fewer_than_6":
        return value in SMALL
    return value >= 0 and value not in SMALL


def _with_fractions(rows: list[dict[str, str]]) -> set[str]:
    """Name the count schedules that print a count that is not a whole number."""
    out = set()
    for row in rows:
        if row["schedule"].endswith(("_rx_all", "_rx_340b")):
            value = parse_workbook_amount(row["claims_as_filed"])
            if value is not None and value != value.to_integral_value():
                out.add(row["schedule"])
    return out


def start_domains(rows: list[dict[str, str]]) -> dict[Cell, Domain]:
    """Return what each prescription count cell may hold, as a reader sees it.

    A schedule that prints a fraction has no sets of whole numbers and is left out.
    """
    out: dict[Cell, Domain] = {}
    apart = _with_fractions(rows)
    for row in rows:
        if not row["schedule"].endswith(("_rx_all", "_rx_340b")) or row["schedule"] in apart:
            continue
        cell = (row["schedule"], row["line"])
        if row["claims_withheld"] == "fewer_than_6":
            out[cell] = SMALL
        elif row["claims_withheld"] == "beside_small":
            out[cell] = None
        elif row["claims"] != "":
            out[cell] = frozenset({int(row["claims"])})
    return out


def _sum_equations(
    domains: dict[Cell, Domain],
) -> list[tuple[list[Cell], Cell]]:
    out = []
    for schedule, block in _sums(domains):
        parts = [(schedule, block + key) for key in PAYERS]
        total = (schedule, block + OH_TOTAL)
        if total in domains and all(p in domains for p in parts):
            out.append((parts, total))
    return out


def _sums(cells: Iterable[Cell]) -> list[tuple[str, str]]:
    """Name every sum of a set of cells: its schedule, and its pharmacy's block when it has one."""
    return sorted({(schedule, oh_block(line)[0]) for schedule, line in cells})


def _combinations(domains: list[Domain]) -> list[tuple[int, ...]] | None:
    if any(d is None for d in domains):
        return None
    sizes = 1
    for d in domains:
        sizes *= len(d or ())
    if sizes > MAX_COMBINATIONS:
        return None
    return list(itertools.product(*(sorted(d or ()) for d in domains)))


def _narrow(old: Domain, implied: set[int]) -> Domain:
    """Keep what the rule allows; a large cell becomes a set only when the rule pins it down."""
    implied = {v for v in implied if v >= 0}
    if old is None:
        kept = {v for v in implied if v not in SMALL}
        return frozenset(kept) if len(kept) <= LARGE_LIMIT else None
    kept = implied & set(old)
    return frozenset(kept)


def _apply_sum(
    domains: dict[Cell, Domain], parts: list[Cell], total: Cell
) -> dict[Cell, Domain] | None:
    cells = [*parts, total]
    narrowed: dict[Cell, Domain] = {}
    for cell in cells:
        others = [c for c in cells if c != cell]
        combos = _combinations([domains[c] for c in others])
        if combos is None:
            continue
        implied: set[int] = set()
        for combo in combos:
            values = dict(zip(others, combo, strict=True))
            if cell == total:
                implied.add(sum(values[p] for p in parts))
            else:
                implied.add(values[total] - sum(values[p] for p in parts if p != cell))
        result = _narrow(domains[cell], implied)
        if result is not None and not result:
            return None
        narrowed[cell] = result
    return narrowed


def _close(n: int, d: int, pct: Decimal, scale: int) -> bool:
    return abs(Decimal(n) * scale - pct * d) <= Decimal("0.000001") * max(1, d)


def _ratio_equations(
    rows: list[dict[str, str]],
) -> list[tuple[Cell, Cell, Decimal, int]]:
    out = []
    for row in rows:
        if not row["schedule"].endswith("_rx_pct") or row["amount"] == "":
            continue
        if row["claims_withheld"]:
            continue
        place = row["schedule"].removesuffix("_rx_pct")
        scale = 1 if OH_FRACTION_NOTE in row["note"] else 100
        out.append(
            (
                (f"{place}_rx_340b", row["line"]),
                (f"{place}_rx_all", row["line"]),
                Decimal(row["amount"]),
                scale,
            )
        )
    return out


def _apply_ratio(
    domains: dict[Cell, Domain], numerator: Cell, denominator: Cell, pct: Decimal, scale: int
) -> dict[Cell, Domain] | None:
    top, bottom = domains.get(numerator), domains.get(denominator)
    if numerator not in domains or denominator not in domains:
        return {}
    narrowed: dict[Cell, Domain] = {}
    if bottom is not None and len(bottom) <= LARGE_LIMIT:
        implied = {n for d in bottom for n in _near(pct * d / scale) if _close(n, d, pct, scale)}
        result = _narrow(top, implied)
        if result is not None and not result:
            return None
        narrowed[numerator] = result
    if top is not None and pct != 0 and len(top) <= LARGE_LIMIT:
        implied = {
            d for n in top for d in _near(Decimal(n) * scale / pct) if _close(n, d, pct, scale)
        }
        result = _narrow(bottom, implied)
        if result is not None and not result:
            return None
        narrowed[denominator] = result
    return narrowed


def _near(value: Decimal) -> list[int]:
    base = int(value)
    return [base - 1, base, base + 1, base + 2]


def _found_beside_fractions(rows: list[dict[str, str]]) -> dict[Cell, Finding]:
    """Return the withheld counts of the schedules that print a fraction.

    A count is worked out when it is the only cell of its sum that is not printed. Otherwise
    any value is still possible, which is None.
    """
    cells = {(row["schedule"], row["line"]): row for row in rows}
    out: dict[Cell, Finding] = {}
    apart = _with_fractions(rows)
    out.update({cell: None for cell, row in cells.items() if cell[0] in apart and row[MARK]})
    for schedule, block in _sums(cell for cell in cells if cell[0] in apart):
        grand = block + OH_TOTAL
        lines = [line for key in (*PAYERS, OH_TOTAL) if (schedule, line := block + key) in cells]
        hidden = [key for key in lines if cells[(schedule, key)][MARK]]
        if len(hidden) != 1 or grand not in lines:
            continue
        payers, total = Decimal(0), Decimal(0)
        for key in lines:
            value = parse_workbook_amount(cells[(schedule, key)]["claims_as_filed"])
            if value is None and key not in hidden:
                # A cell in words breaks the sum.
                break
            if key == grand:
                total = value or total
            else:
                payers += value or 0
        else:
            found = payers if hidden == [grand] else total - payers
            out[(schedule, hidden[0])] = frozenset({found})
    return out


def recover(rows: list[dict[str, str]]) -> dict[Cell, Finding]:
    """Return, for each withheld count cell, the values a reader cannot yet rule out."""
    domains = start_domains(rows)
    sums = _sum_equations(domains)
    ratios = _ratio_equations(rows)
    for _ in range(12):
        changed = False
        for parts, total in sums:
            narrowed = _apply_sum(domains, parts, total)
            if narrowed is None:
                continue
            for cell, domain in narrowed.items():
                if domain != domains[cell]:
                    domains[cell], changed = domain, True
        for numerator, denominator, pct, scale in ratios:
            narrowed = _apply_ratio(domains, numerator, denominator, pct, scale)
            if narrowed is None:
                continue
            for cell, domain in narrowed.items():
                if domain != domains[cell]:
                    domains[cell], changed = domain, True
        if not changed:
            break
    withheld = {
        (row["schedule"], row["line"])
        for row in rows
        if row["claims_withheld"] in {"fewer_than_6", "beside_small"}
    }
    found: dict[Cell, Finding] = {cell: domains[cell] for cell in withheld if cell in domains}
    return found | _found_beside_fractions(rows)


def published_view(
    rows: Iterable[Row], withheld: dict[tuple[str, str, str], str]
) -> list[dict[str, str]]:
    """Return the rows as the published line items show them, given what is withheld."""
    out = []
    for row in rows:
        reason = withheld.get((row.filing_id, row.schedule, row.line), "")
        hidden_figure = reason == "reveals_small"
        out.append(
            {
                "schedule": row.schedule,
                "line": row.line,
                "claims": "" if reason or row.claims is None else str(row.claims),
                "claims_as_filed": "" if reason else row.claims_as_filed,
                "claims_withheld": reason,
                "amount": "" if hidden_figure or row.amount is None else format(row.amount, "f"),
                "note": row.note,
            }
        )
    return out


def too_few(rows: list[dict[str, str]]) -> list[Cell]:
    """List the withheld counts that a reader can narrow down to a single number."""
    return sorted(
        cell for cell, domain in recover(rows).items() if domain is not None and len(domain) < 2
    )
