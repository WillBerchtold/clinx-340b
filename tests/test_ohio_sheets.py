"""Checks on the further filled sheets of Ohio's workbooks (``other_sheets.csv`` and its cells).

Eleven workbooks fill in 14 sheets beside the one their filing is read from. These tests ask
that each is held in full, that none of its figures is a line item, that what the notes say about
the sums is what the cells give, and that no withheld count can be worked out from the parts.
"""

from __future__ import annotations

import csv
import dataclasses
import shutil
from decimal import Decimal
from pathlib import Path

import pytest

from filings340b.errors import DataError
from filings340b.load import ORIGINALS, load_filings
from filings340b.model import Filing, Row, RowKind, Verification
from filings340b.money import parse_workbook_amount
from filings340b.ohio_sheets import (
    COPY,
    INCOME,
    PART,
    WORDS,
    lost_cells,
    possible_counts,
    read_sheet,
    sheet_contacts,
    with_withheld,
    withheld_in,
)
from filings340b.ohio_template import CONTACT_MARKER
from filings340b.ohio_transcribe import STAFF_NAMED_SHEETS, title_of
from filings340b.other_sheets import (
    FurtherSheet,
    check_other_sheet,
    filled_sheets,
    load_other_sheets,
    part_numbers,
)
from filings340b.seal import _mask_cells
from filings340b.textcheck import cells_file, read_cells, template_cells
from filings340b.workbook import Cell, Sheet, read_workbook

ROOT = Path(__file__).resolve().parents[1]
PAYERS = ("commercial", "medicare", "medicaid", "other_third_party", "uninsured")


@pytest.fixture(scope="module")
def filings() -> tuple[Filing, ...]:
    return load_filings(ROOT)


@pytest.fixture(scope="module")
def sheets(filings: tuple[Filing, ...]) -> tuple[FurtherSheet, ...]:
    return load_other_sheets(ROOT, filings)


def _table(name: str) -> list[dict[str, str]]:
    with (ROOT / "data" / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _one(sheets: tuple[FurtherSheet, ...], filing_id: str, name: str) -> FurtherSheet:
    (found,) = [s for s in sheets if s.filing.meta.filing_id == filing_id and s.name == name]
    return found


def _figures(rows: tuple[Row, ...]) -> dict[tuple[str, str], Decimal]:
    """Return the figures of a sheet's rows by line, percentages and withheld cells left out."""
    out = {}
    for row in rows:
        value = row.amount if row.claims is None else Decimal(row.claims)
        if value is not None and not row.schedule.endswith("_rx_pct"):
            out[(row.schedule, row.line)] = value
    return out


# --- The published tables --------------------------------------------------------------------


def test_every_filled_sheet_beside_a_template_sheet_is_held(
    sheets: tuple[FurtherSheet, ...],
) -> None:
    assert len(sheets) == 14
    held = {(s.filing.source.file_name, s.number) for s in sheets}
    assert held == filled_sheets(ROOT).keys()
    assert len({name for name, _ in held}) == 11
    assert [s.kind for s in sheets].count(COPY) == 6
    assert [s.kind for s in sheets].count(WORDS) == 7
    assert [s.kind for s in sheets].count(INCOME) == 1


def test_the_cells_the_rows_and_the_second_read_of_each_sheet_agree(
    sheets: tuple[FurtherSheet, ...],
) -> None:
    for sheet in sheets:
        assert check_other_sheet(ROOT, sheet) == []


def test_the_check_sees_a_row_that_is_missing_or_changed(
    sheets: tuple[FurtherSheet, ...],
) -> None:
    sheet = _one(sheets, "oh-2025-ch052900", "Omnicell")
    fewer = dataclasses.replace(sheet, rows=tuple(r for r in sheet.rows if r.source_cell != "I35"))
    details = [p.detail for p in check_other_sheet(ROOT, fewer)]
    assert "cell I35 is filled in but no row carries it" in details
    rows = tuple(
        dataclasses.replace(r, amount_as_filed="1") if r.source_cell == "I35" else r
        for r in sheet.rows
    )
    problems = check_other_sheet(ROOT, dataclasses.replace(sheet, rows=rows))
    assert len(problems) == 2
    assert all(p.fatal and "administered_acquisition_cost" in p.detail for p in problems)


def test_no_further_sheet_is_in_the_line_items(sheets: tuple[FurtherSheet, ...]) -> None:
    """A filing's line items name cells of its template sheet, one row for each cell."""
    items: dict[str, list[dict[str, str]]] = {}
    for item in _table("line_items.csv"):
        items.setdefault(item["filing_id"], []).append(item)
    for filing in {s.filing.meta.filing_id: s.filing for s in sheets}.values():
        rows = items[filing.meta.filing_id]
        cells = template_cells(cells_file(ROOT, filing))
        assert {r["page"] for r in rows} == {"1"}
        assert len({r["source_cell"] for r in rows}) == len(rows)
        for row in rows:
            figure = row["amount_as_filed"] or row["claims_as_filed"] or row["answer_as_filed"]
            assert cells[row["source_cell"]] == (
                f"[withheld: {row['claims_withheld']}]" if row["claims_withheld"] else figure
            )


def test_the_two_tables_go_together() -> None:
    rows = _table("other_sheet_cells.csv")
    count: dict[tuple[str, str], int] = {}
    for row in rows:
        key = (row["filing_id"], row["sheet_number"])
        count[key] = count.get(key, 0) + 1
    listed = {
        (s["filing_id"], s["sheet_number"]): int(s["row_count"]) for s in _table("other_sheets.csv")
    }
    assert count == listed
    assert len(rows) == 1027
    assert {r["verification"] for r in rows} == {"two_file_reads", "adjudicated"}
    # The one place the two programs differ: a formula whose reference no longer leads anywhere.
    odd = [r for r in rows if r["verification"] == "adjudicated"]
    assert len(odd) == 35
    assert {r["amount_as_filed"] or r["claims_as_filed"] for r in odd} == {"#REF!"}


# --- What the notes say ----------------------------------------------------------------------


def _differences(
    sheets: tuple[FurtherSheet, ...], filing_id: str
) -> dict[tuple[str, str], tuple[Decimal, Decimal]]:
    """Return line -> (the parts added, the filed sheet) where the two are not the same."""
    parts = [s for s in sheets if s.filing.meta.filing_id == filing_id and s.relation == PART]
    filed = _figures(parts[0].filing.rows)
    figures = [_figures(s.rows) for s in parts]
    hidden = {(r.schedule, r.line) for s in parts for r in s.rows if r.claims_withheld}
    out = {}
    for line, value in filed.items():
        found = [f[line] for f in figures if line in f]
        if line not in hidden and found and abs(sum(found) - value) > Decimal("0.001"):
            out[line] = (round(sum(found, Decimal(0)), 2), round(value, 2))
    return out


def test_two_sites_add_up_to_the_filed_sheet_but_for_four_cells(
    sheets: tuple[FurtherSheet, ...],
) -> None:
    assert _differences(sheets, "oh-2025-chc2268110") == {
        ("in_house_acquisition_cost", "medicaid"): (Decimal("5845380.38"), Decimal("6295362.38")),
        ("in_house_acquisition_cost", "total"): (Decimal("11333663.03"), Decimal("11783645.03")),
        ("administered_payments_actual", "commercial"): (
            Decimal("1832928.40"),
            Decimal("559927.40"),
        ),
        ("administered_payments_actual", "total"): (Decimal("13547070.73"), Decimal("12274069.73")),
    }


def test_three_parts_differ_from_the_filed_sheet_where_the_notes_say(
    sheets: tuple[FurtherSheet, ...],
) -> None:
    found = _differences(sheets, "oh-2025-ch052900")
    assert found.pop(("costs", "contract_pharmacies")) == (
        Decimal("401479.71"),
        Decimal("411151.37"),
    )
    # Everything else is the administered drugs table, which only one part fills in.
    assert {schedule.partition("_")[0] for schedule, _ in found} == {"administered"}
    assert all(filed == 0 for _, filed in found.values())
    assert found[("administered_acquisition_cost", "total")][0] == Decimal("6345098.30")
    assert found[("administered_payments_total", "total")][0] == Decimal("13090630.88")
    assert found[("administered_rx_340b", "total")][0] == 55850
    omnicell = _figures(_one(sheets, "oh-2025-ch052900", "Omnicell").rows)
    filed = _figures(_one(sheets, "oh-2025-ch052900", "Omnicell").filing.rows)
    same = [line for line in filed if line[0].startswith("in_house")]
    assert len(same) == 24
    assert all(omnicell[line] == filed[line] for line in same)
    pairs = (
        ("administered_acquisition_cost", "in_house_acquisition_cost"),
        ("administered_payments_actual", "in_house_payments_received"),
        ("administered_rx_all", "in_house_rx_all"),
        ("administered_rx_340b", "in_house_rx_340b"),
    )
    unlike = {
        (there, payer): (omnicell[(there, payer)], omnicell[(here, payer)])
        for there, here in pairs
        for payer in PAYERS
        if omnicell[(there, payer)] != omnicell[(here, payer)]
    }
    assert {k: (round(a, 2), round(b, 2)) for k, (a, b) in unlike.items()} == {
        ("administered_acquisition_cost", "commercial"): (
            Decimal("1130203.60"),
            Decimal("11302023.60"),
        ),
        ("administered_payments_actual", "uninsured"): (
            Decimal("132757.38"),
            Decimal("132757.37"),
        ),
    }
    pillr = _figures(_one(sheets, "oh-2025-ch052900", "Pillr").rows)
    wp = _figures(_one(sheets, "oh-2025-ch052900", "WP").rows)
    contract, administrators = (
        ("costs", "contract_pharmacies"),
        ("costs", "third_party_administrators"),
    )
    assert pillr[contract] + wp[administrators] == filed[contract]


def test_the_income_sheet_repeats_the_filed_figures_and_adds_three_sums(
    sheets: tuple[FurtherSheet, ...],
) -> None:
    sheet = _one(sheets, "oh-2025-cah361309", "Use of 340B Funds")
    held = {r.source_cell: r for r in sheet.rows if r.amount is not None}
    filed = _figures(sheet.filing.rows)
    same = {
        "F5": ("contract_payments_received", "total"),
        "F6": ("administered_payments_total", "total"),
        "F10": ("administered_acquisition_cost", "total"),
        "F11": ("contract_acquisition_cost", "total"),
        "F12": ("costs", "contract_pharmacies"),
        "F13": ("costs", "third_party_administrators"),
        "F14": ("costs", "consultants"),
        "F15": ("costs", "staffing"),
    }
    assert held.keys() == same.keys() | {"F8", "F17", "F19"}
    value = {cell: round(row.amount or Decimal(0), 2) for cell, row in held.items()}
    assert all(value[cell] == round(filed[line], 2) for cell, line in same.items())
    assert value["F8"] == value["F5"] + value["F6"] == Decimal("3080154.43")
    costs = sum(value[c] for c in ("F10", "F11", "F12", "F13", "F14", "F15"))
    assert value["F17"] == costs == Decimal("1793756.40")
    assert value["F19"] == value["F8"] - value["F17"] == Decimal("1286398.03")
    assert held["F19"].label_as_filed == "NET TO BE USED"


def test_the_sheet_for_another_id_is_not_a_part(sheets: tuple[FurtherSheet, ...]) -> None:
    sheet = _one(sheets, "oh-2025-std44857", "FP448570.xlsx")
    assert sheet.relation == "other_340b_id"
    assert part_numbers(sheets, "oh-2025-std44857") == frozenset()
    answers = {r.line: r.answer_as_filed for r in sheet.rows if r.schedule == "identity"}
    filed = {r.line: r.answer_as_filed for r in sheet.filing.rows if r.schedule == "identity"}
    assert answers["hrsa_id"] == "FP448570"
    assert answers["npi_1"] == filed["npi_1"]
    assert not [r for r in sheet.rows if r.schedule.startswith("in_house")]
    assert not [r for r in sheet.rows if r.amount and not r.schedule.endswith("_rx_pct")]


def test_two_filings_carry_the_same_history_text(sheets: tuple[FurtherSheet, ...]) -> None:
    first, second = (
        [r.answer_as_filed for r in _one(sheets, f"oh-2025-{one}", "Narrative").rows]
        for one in ("std42304", "std44118")
    )
    assert first == second
    assert len(first) == 2


# --- The small-number rule -------------------------------------------------------------------


def test_no_withheld_count_of_a_part_can_be_worked_out(sheets: tuple[FurtherSheet, ...]) -> None:
    """Use everything published: the filed sheet, the parts, and the sums of both."""
    checked = 0
    for filing_id in sorted({s.filing.meta.filing_id for s in sheets}):
        own = [s for s in sheets if s.filing.meta.filing_id == filing_id]
        rows = [r for s in own for r in s.rows]
        found = possible_counts(own[0].filing.rows, rows, part_numbers(sheets, filing_id))
        assert all(len(values) >= 2 for values in found.values()), filing_id
        checked += len(found)
    assert checked == 20


def test_a_withheld_figure_is_empty_with_its_reason() -> None:
    marked = [r for r in _table("other_sheet_cells.csv") if r["claims_withheld"]]
    assert len(marked) == 30
    reasons = [r["claims_withheld"] for r in marked]
    assert {why: reasons.count(why) for why in set(reasons)} == {
        "fewer_than_6": 9,
        "beside_small": 11,
        "reveals_small": 10,
    }
    columns = ("amount_as_filed", "amount", "claims_as_filed", "claims", "answer_as_filed")
    assert all(r[c] == "" for r in marked for c in columns)


def _count(sheet: int, line: str, text: str, schedule: str = "contract_rx_all") -> Row:
    number = parse_workbook_amount(text)
    percent = schedule.endswith("_pct")
    return Row(
        filing_id="oh-zz",
        schedule=schedule,
        line=line,
        row_kind=RowKind.TOTAL if line == "total" else RowKind.DETAIL,
        label_as_filed="",
        name_as_filed="",
        description_as_filed="",
        ndc_as_filed="",
        amount_as_filed=text if percent else "",
        amount=number if percent else None,
        claims_as_filed="" if percent else text,
        claims=None if percent or number is None else int(number),
        answer_as_filed="",
        page=sheet,
        verification=Verification.TWO_FILE_READS,
        note="",
    )


def _parts() -> tuple[list[Row], list[Row]]:
    """Return a filed sheet and its two parts; one part has a count of 3 (made up)."""
    first = dict(zip(PAYERS, ("40", "30", "20", "0", "3"), strict=True)) | {"total": "93"}
    second = dict(zip(PAYERS, ("10", "10", "10", "0", "50"), strict=True)) | {"total": "80"}
    filed = [_count(1, k, str(int(first[k]) + int(second[k]))) for k in first]
    rows = [_count(2, k, v) for k, v in first.items()]
    rows += [_count(3, k, v) for k, v in second.items()]
    rows += [_count(2, k, "50", "contract_rx_pct") for k in first]
    return filed, rows


def test_a_small_count_of_one_part_withholds_the_cell_and_the_total_of_every_part() -> None:
    filed, rows = _parts()
    parts = frozenset({2, 3})
    found = withheld_in(rows, parts)
    assert found == {
        (2, "contract_rx_all", "uninsured"): "fewer_than_6",
        (2, "contract_rx_all", "total"): "beside_small",
        (3, "contract_rx_all", "uninsured"): "beside_small",
        (3, "contract_rx_all", "total"): "beside_small",
        (2, "contract_rx_pct", "uninsured"): "reveals_small",
        (2, "contract_rx_pct", "total"): "reveals_small",
    }
    left = possible_counts(filed, with_withheld(rows, found), parts)
    assert left[(2, "contract_rx_all", "uninsured")] == frozenset({1, 2, 3, 4, 5})
    assert left[(3, "contract_rx_all", "total")] == frozenset({78, 79, 80, 81, 82})


@pytest.mark.parametrize(
    "shown", [(3, "contract_rx_all", "uninsured"), (3, "contract_rx_all", "total")]
)
def test_the_other_part_would_give_the_count_away(shown: tuple[int, str, str]) -> None:
    """Leave one cell of the other part visible: the filed sheet less that cell is the count."""
    filed, rows = _parts()
    parts = frozenset({2, 3})
    found = withheld_in(rows, parts)
    del found[shown]
    left = possible_counts(filed, with_withheld(rows, found), parts)
    assert left[(2, "contract_rx_all", "uninsured")] == frozenset({3})


def test_a_small_count_outside_the_payer_columns_stops_the_parts() -> None:
    with pytest.raises(DataError, match="a person must decide"):
        withheld_in([_count(2, "indeterminate", "4")], frozenset({2}))


def test_no_contact_cell_of_a_further_sheet_is_published_when_the_originals_are_here(
    sheets: tuple[FurtherSheet, ...],
) -> None:
    folder = ROOT / "sources" / "oh" / "2025" / ORIGINALS
    if not folder.exists():
        pytest.skip("the original workbooks are not on this machine")
    published = [ROOT / "data" / n for n in ("other_sheets.csv", "other_sheet_cells.csv")]
    published.append(ROOT / "reference" / "oh-other-sheets.csv")
    for kind in ("transcriptions", "verification"):
        published += sorted((ROOT / kind / "oh" / "2025").glob("*.sheet-*.csv"))
    texts = [path.read_text(encoding="utf-8") for path in published]
    for sheet in sheets:
        cells = read_cells(cells_file(ROOT, sheet.filing))[sheet.name]
        texts.append("\n".join(cells.values()))
    text = " ".join(" ".join(texts).split()).lower()
    checked = 0
    for sheet in sheets:
        name = sheet.filing.source.file_name
        original = read_workbook(folder / name).sheets[sheet.number - 1]
        stem = name.removesuffix(".xlsx")
        for value in sheet_contacts(stem, sheet.number, original, sheet.kind):
            words = " ".join(value.split()).lower()
            if len(words) >= 4:
                checked += 1
                # The cell itself is not named: a failure must not print what it holds.
                assert (words in text) is False, f"{name} sheet {sheet.number}"
    assert checked > 0


# --- Reading a sheet -------------------------------------------------------------------------


def _sheet(cells: dict[str, str], numbers: frozenset[str] = frozenset()) -> Sheet:
    return Sheet(
        "S",
        "visible",
        tuple(
            Cell(ref, value, "number" if ref in numbers else "text", False, False)
            for ref, value in cells.items()
        ),
    )


def test_a_sheet_of_words_gives_a_row_for_every_cell_but_the_contact_cells() -> None:
    sheet = _sheet(
        {
            "A4": "Primary Contact Name:",
            "B4": "Ada Example",
            "A5": "Email:",
            "B5": "ada@example.org",
            "A8": "NPI1",
            "B8": "1234567890",
            "A14": "Ask Ada Example or call 614-555-0100.",
            "A15": " ",
        },
        frozenset({"B8"}),
    )
    contacts = sheet_contacts("ZZ1", 2, sheet, WORDS)
    done = read_sheet("ZZ1", 2, sheet, WORDS, contacts)
    assert {r["source_cell"]: r["answer_as_filed"] for r in done.rows} == {
        "B8": "1234567890",
        "A14": f"Ask {CONTACT_MARKER} or call [phone number in the workbook].",
    }
    assert {r["label_as_filed"] for r in done.rows} == {"NPI1", ""}
    assert dict(done.cells)["B4"] == dict(done.cells)["B5"] == CONTACT_MARKER
    assert "Ada" not in str(done)
    assert lost_cells(dict(done.cells), {"B8"}) == ["A14"]


def test_a_figure_on_an_income_sheet_is_an_amount_with_its_label() -> None:
    sheet = _sheet({"D8": "8. Column I", "E8": "TOTAL", "F8": "12.5"}, frozenset({"F8"}))
    (note, figure) = read_sheet("ZZ1", 1, sheet, INCOME, []).rows
    assert (note["schedule"], note["answer_as_filed"]) == ("other_cells", "8. Column I")
    assert (figure["schedule"], figure["line"]) == ("income_and_expenses", "cell_F8")
    assert (figure["amount_as_filed"], figure["label_as_filed"]) == ("12.5", "TOTAL")
    assert figure["description_as_filed"] == "8. Column I"


def test_sealing_leaves_the_same_address_on_a_further_sheet_alone(tmp_path: Path) -> None:
    path = tmp_path / "ZZ1.csv"
    path.write_text("sheet,cell,value\nMain,C19,4\nMain,C20,70\nPart,C19,900\n", "utf-8")
    assert _mask_cells(path, {"C19": "fewer_than_6"}) == 1
    assert read_cells(path) == {
        "Main": {"C19": "[withheld: fewer_than_6]", "C20": "70"},
        "Part": {"C19": "900"},
    }
    assert list(template_cells(path)) == ["C19", "C20"]


def test_a_filled_sheet_with_no_row_in_the_reference_file_stops_the_build(
    tmp_path: Path, filings: tuple[Filing, ...]
) -> None:
    for part in ("reference/oh-other-sheets.csv", "sources/oh/2025/workbook-contents.csv"):
        (tmp_path / part).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / part, tmp_path / part)
    folder = tmp_path / "transcriptions" / "oh" / "2025"
    folder.mkdir(parents=True)
    for path in (ROOT / "transcriptions" / "oh" / "2025").glob("*.sheet-*.csv"):
        shutil.copy(path, folder / path.name)
    assert len(load_other_sheets(tmp_path, filings)) == 14
    listed = tmp_path / "reference" / "oh-other-sheets.csv"
    lines = listed.read_text("utf-8").splitlines(keepends=True)
    listed.write_text("".join(lines[:-1]), "utf-8")
    with pytest.raises(DataError, match=r"no row for sheet 2 of STD44857\.xlsx"):
        load_other_sheets(tmp_path, filings)


def test_a_sheet_named_after_a_member_of_staff_keeps_no_name() -> None:
    for (stem, number), title in STAFF_NAMED_SHEETS.items():
        assert title_of(stem, number, "Any name at all", []) == title
        with (ROOT / "sources/oh/2025/workbook-contents.csv").open(encoding="utf-8") as handle:
            held = [
                r["sheet_name"]
                for r in csv.DictReader(handle)
                if (r["file_name"], r["sheet_number"]) == (f"{stem}.xlsx", str(number))
            ]
        assert held == [title]
        with (ROOT / f"sources/oh/2025/cells/{stem}.csv").open(encoding="utf-8") as handle:
            assert title in {r["sheet"] for r in csv.DictReader(handle)}
