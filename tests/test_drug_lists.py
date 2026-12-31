"""The drug lists one filing added behind its Schedule G.

The counts in the made-up lists are made up. A test on the real lists never puts a withheld
count in an assertion message: it compares line numbers, sums or booleans.
"""

from __future__ import annotations

import csv
import io
import json
import shutil
from collections import Counter
from collections.abc import Iterable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from filings340b.build import build_outputs
from filings340b.druglists import (
    DRUG,
    NDC,
    TOTAL,
    DrugLine,
    check_text,
    groups,
    lists_file,
    load_lists,
    parse_pages,
    printed_lines,
    read_differences,
    read_file,
    recoverable,
    sealed,
    sums_of,
    withheld_lines,
)
from filings340b.errors import DataError
from filings340b.load import load_filings
from filings340b.model import Filing, Verification
from filings340b.money import parse_workbook_amount
from filings340b.smallcounts import BESIDE_SMALL, FEWER_THAN, is_small
from filings340b.textcheck import text_file_for

ROOT = Path(__file__).resolve().parents[1]
WELLONE = "ri-2025-wellone"


@pytest.fixture(scope="module")
def filing() -> Filing:
    (found,) = load_filings(ROOT, only=WELLONE)
    return found


@pytest.fixture(scope="module")
def committed(filing: Filing) -> tuple[DrugLine, ...]:
    return load_lists(ROOT, filing)


@pytest.fixture(scope="module")
def printed(filing: Filing) -> tuple[DrugLine, ...]:
    return printed_lines(ROOT, filing)


@pytest.fixture(scope="module")
def outputs() -> dict[str, bytes]:
    return build_outputs(ROOT)


def _rows(content: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(content.decode("utf-8"))))


# --- The real lists ---------------------------------------------------------------------


def test_no_small_count_from_the_lists_stands_in_a_table_file(
    filing: Filing, outputs: dict[str, bytes]
) -> None:
    files = {
        "published": outputs["drug_lists.csv"],
        "committed copy": (ROOT / "data" / "drug_lists.csv").read_bytes(),
        "first read": lists_file(ROOT, filing).read_bytes(),
        "second read": read_file(ROOT, filing).read_bytes(),
    }
    for name, content in files.items():
        rows = _rows(content)
        assert len(rows) == 3207, name
        columns = [c for c in rows[0] if c in ("claims", "claims_as_filed")]
        assert columns, name
        shown = [
            (r["list"], r["line"])
            for r in rows
            if any(is_small(parse_workbook_amount(r[c])) for c in columns)
            or (r["claims_withheld"] and any(r[c] for c in columns))
        ]
        assert shown == [], name


def test_every_small_count_the_pages_print_is_marked(
    printed: tuple[DrugLine, ...], committed: tuple[DrugLine, ...]
) -> None:
    small = {x.key for x in printed if is_small(x.claims)}
    marked = {x.key for x in committed if x.claims_withheld == FEWER_THAN}
    assert small == marked
    assert Counter(x.claims_withheld for x in committed if x.claims_withheld) == {
        FEWER_THAN: 2076,
        BESIDE_SMALL: 167,
    }


def test_no_withheld_count_can_be_worked_out(committed: tuple[DrugLine, ...]) -> None:
    assert recoverable(committed) == []


def test_every_line_is_as_the_pages_print_it(filing: Filing) -> None:
    assert [p.detail for p in check_text(ROOT, filing)] == []


def test_the_lists_have_their_lines_on_their_pages(committed: tuple[DrugLine, ...]) -> None:
    assert Counter((x.list_key, x.row_kind) for x in committed) == {
        ("walgreens", DRUG): 513,
        ("walgreens", NDC): 667,
        ("walgreens", TOTAL): 3,
        ("wellpartner", DRUG): 879,
        ("wellpartner", NDC): 1144,
        ("wellpartner", TOTAL): 1,
    }
    for name, first, last in (("walgreens", 9, 35), ("wellpartner", 36, 80)):
        pages = {x.page for x in committed if x.list_key == name}
        assert pages == set(range(first, last + 1))


def test_the_second_read_agrees(filing: Filing, committed: tuple[DrugLine, ...]) -> None:
    differing, names = read_differences(ROOT, filing)
    assert differing == []
    assert len(names) == 53
    settled = [x for x in committed if x.verification == Verification.ADJUDICATED]
    assert [x.label_as_filed for x in settled] == ["65862-0721-30", "69238-1421-03"]
    assert all(x.note for x in settled)
    others = {x.verification for x in committed} - {Verification.ADJUDICATED.value}
    assert others == {Verification.TEXT_AND_IMAGE.value}


def test_the_sums_are_the_ones_the_methods_give(
    filing: Filing, printed: tuple[DrugLine, ...]
) -> None:
    walgreens, wellpartner = sums_of(printed, "walgreens"), sums_of(printed, "wellpartner")
    assert (walgreens.drug_cost, walgreens.ndc_cost) == (
        Decimal("-273031.19"),
        Decimal("-273031.31"),
    )
    assert wellpartner.drug_cost == wellpartner.ndc_cost == Decimal("3379841.85")
    assert walgreens.drug_claims == walgreens.ndc_claims == 2536
    assert wellpartner.drug_claims == wellpartner.ndc_claims == 15194
    totals = [(x.label_as_filed, x.amount, x.claims) for x in printed if x.row_kind == TOTAL]
    assert totals == [
        ("Grand Total - Walgreens", Decimal("-273031.25"), 2536),
        ("Grand Total - Wellpartner (see next tab)", Decimal("3379841.85"), 15194),
        ("Grand Total - all contracts", Decimal("3652873.10"), 17730),
        ("Grand Total", Decimal("3379841.85"), 15194),
    ]
    # Schedule G prints the same totals in whole dollars, all without parentheses.
    schedule_g = [(r.amount, r.claims) for r in filing.schedule("G")]
    assert schedule_g == [
        (Decimal(273031), 2536),
        (Decimal(3379842), 15194),
        (Decimal(3652873), 17730),
    ]
    cents = [
        abs((drug.amount or Decimal(0)) - sum((n.amount or Decimal(0) for n in under), Decimal(0)))
        for drug, under in groups(printed)
    ]
    assert Counter(c for c in cents if c) == {Decimal("0.01"): 28}
    unsigned = [
        x.row_kind
        for x in printed
        if x.list_key == "walgreens" and x.row_kind != TOTAL and (x.amount or 0) > 0
    ]
    assert Counter(unsigned) == {DRUG: 1, NDC: 2}


def test_the_lists_are_not_counted_with_the_filings_rows(outputs: dict[str, bytes]) -> None:
    items = [r for r in _rows(outputs["line_items.csv"]) if r["filing_id"] == WELLONE]
    assert [r["line"] for r in items if r["schedule"] == "G"] == ["1", "2", "total"]
    assert not [r for r in items if 9 <= int(r["page"]) <= 80]
    assert "drug_lists" not in json.loads(outputs["340b-state-filings.json"])


def test_the_attachment_names_the_file_that_holds_it(outputs: dict[str, bytes]) -> None:
    named = [r for r in _rows(outputs["attachments.csv"]) if r["transcribed_in"]]
    assert [(r["filing_id"], r["first_page"], r["last_page"]) for r in named] == [
        (WELLONE, "9", "80")
    ]
    assert named[0]["transcribed_in"] == "drug_lists.csv"
    assert "drug_lists.csv" in outputs


def test_each_ndc_line_carries_the_name_of_its_drug(outputs: dict[str, bytes]) -> None:
    name = ""
    for row in _rows(outputs["drug_lists.csv"]):
        if row["row_kind"] == DRUG:
            name = row["label_as_filed"]
        assert row["drug_name_as_filed"] == ("" if row["row_kind"] == TOTAL else name)


# --- Made-up lists ----------------------------------------------------------------------


def made_up(counts: Iterable[tuple[str, int]], total: int | None = None) -> list[DrugLine]:
    """Return a list of (row kind, count) lines, with a grand total when one is given."""
    pairs = [*counts, *([(TOTAL, total)] if total is not None else [])]
    return [
        DrugLine(
            "walgreens", at, kind, "Grand Total" if kind == TOTAL else "X", "1.00", str(count), 9
        )
        for at, (kind, count) in enumerate(pairs, start=1)
    ]


def test_a_drug_is_withheld_whenever_an_ndc_under_it_is() -> None:
    lines = made_up(
        [(DRUG, 30), (NDC, 28), (NDC, 2), (DRUG, 3), (NDC, 3), (DRUG, 40), (NDC, 20), (NDC, 20)]
    )
    assert withheld_lines(lines) == {
        ("walgreens", 1): BESIDE_SMALL,
        ("walgreens", 3): FEWER_THAN,
        ("walgreens", 4): FEWER_THAN,
        ("walgreens", 5): FEWER_THAN,
    }


def test_the_reader_finds_a_count_left_open_by_a_drug_line() -> None:
    lines = made_up([(DRUG, 30), (NDC, 28), (NDC, 2)])
    published = [lines[0], lines[1], replace(lines[2], claims_as_filed="", claims_withheld="x")]
    assert recoverable(published) == [("walgreens", 3)]


def test_the_reader_finds_a_count_left_open_by_the_grand_total() -> None:
    lines = made_up([(DRUG, 30), (NDC, 28), (NDC, 2), (DRUG, 50), (NDC, 50)], total=80)
    assert recoverable(sealed(lines)) == [("walgreens", 3)]
    more = made_up([(DRUG, 30), (NDC, 28), (NDC, 2), (DRUG, 4), (NDC, 4)], total=34)
    assert recoverable(sealed(more)) == []


def test_the_reader_finds_a_small_drug_with_five_ndc_lines() -> None:
    lines = made_up([(DRUG, 5), *[(NDC, 1)] * 5])
    assert len(recoverable(sealed(lines))) == 6


PAGE = """WellOne Primary Medical and Dental Care
Tab G Supplemental Detail (Walgreens Contract)
   Prescription Drug Name/NDIC Number      Drug Cost     Claim Count
MADE UP 5MG $ TABLETS          $         (1,234.50)            40
 00000000001                   $         (1,234.50)            40
(blank)
 (blank)
 Grand Total - Walgreens       $         (1,234.50)            40
"""


def test_the_page_text_is_read_line_by_line() -> None:
    lines = parse_pages([PAGE], 1, 1, "WellOne Primary Medical and Dental Care")
    assert [(x.line, x.row_kind, x.label_as_filed) for x in lines] == [
        (1, DRUG, "MADE UP 5MG $ TABLETS"),
        (2, NDC, "00000000001"),
        (3, DRUG, "(blank)"),
        (4, NDC, "(blank)"),
        (5, TOTAL, "Grand Total - Walgreens"),
    ]
    assert [x.amount for x in lines[:3]] == [Decimal("-1234.50"), Decimal("-1234.50"), None]


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("(blank)\n (blank)", "a stray line 3"),
        ("Walgreens Contract", "Walgreens Agreement"),
        ("Claim Count", "Claims"),
    ],
)
def test_a_line_that_does_not_fit_stops_the_read(old: str, new: str) -> None:
    with pytest.raises(DataError, match="page 1") as stop:
        parse_pages([PAGE.replace(old, new)], 1, 1, "WellOne Primary Medical and Dental Care")
    assert "stray" not in str(stop.value)


# --- The committed file, changed --------------------------------------------------------


@pytest.fixture
def copy(tmp_path: Path, filing: Filing) -> Path:
    """Return a folder with the list files and page text of the filing, to change at will."""
    for path in (
        lists_file(ROOT, filing),
        read_file(ROOT, filing),
        text_file_for(ROOT, filing),
    ):
        target = tmp_path / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, target)
    return tmp_path


def _edit(root: Path, filing: Filing, line: int, **cells: str) -> None:
    path = lists_file(root, filing)
    rows = _rows(path.read_bytes())
    rows[line - 1].update(cells)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def test_a_count_put_back_in_the_file_stops_the_load(copy: Path, filing: Filing) -> None:
    _edit(copy, filing, 1, claims_as_filed="4", claims_withheld="")
    with pytest.raises(DataError, match="walgreens line 1") as stop:
        load_lists(copy, filing)
    assert "4" not in str(stop.value).replace("ri-2025-wellone", "")


def test_a_mark_taken_off_a_drug_line_stops_the_load(copy: Path, filing: Filing) -> None:
    _edit(copy, filing, 1, claims_as_filed="60", claims_withheld="")
    with pytest.raises(DataError, match="a drug line is withheld when"):
        load_lists(copy, filing)


@pytest.mark.parametrize(
    ("line", "cells", "column"),
    [
        (1, {"amount_as_filed": "(15.08)"}, "amount_as_filed"),
        (1, {"label_as_filed": "ACAMPROSATE"}, "label_as_filed"),
        (1, {"page": "10"}, "page"),
        # A line whose count is published.
        (13, {"claims_as_filed": "11"}, "claims_as_filed"),
    ],
)
def test_the_text_check_finds_a_changed_cell(
    copy: Path, filing: Filing, line: int, cells: dict[str, str], column: str
) -> None:
    _edit(copy, filing, line, **cells)
    (problem,) = check_text(copy, filing)
    assert problem.fatal
    assert problem.detail == f"walgreens line {line}: {column} not as printed"


def test_a_changed_cost_is_a_difference_from_the_second_read(copy: Path, filing: Filing) -> None:
    _edit(copy, filing, 1, amount_as_filed="(15.08)")
    differing, _ = read_differences(copy, filing)
    assert differing == ["walgreens line 1: the second read differs"]


def test_an_unverified_line_cannot_be_published(copy: Path, filing: Filing) -> None:
    _edit(copy, filing, 1, verification="unverified")
    with pytest.raises(DataError, match="not verified"):
        load_lists(copy, filing)
