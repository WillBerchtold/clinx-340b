"""Checks on Ohio's workbook filings: what is published, what is withheld, what is private.

Ohio's covered entities file Excel workbooks. These tests cover the reader, the small pieces
(file-name IDs, masking, comparing two reads), and the committed files: no contact detail, no
small count that can be worked out, two reads for every row, no filled cell that no row carries,
and names kept apart from HRSA's.
"""

from __future__ import annotations

import csv
import dataclasses
import importlib.util
import json
import re
import zipfile
from decimal import Decimal
from pathlib import Path

import pytest

from filings340b.build import _json_bytes, _json_rows_bytes
from filings340b.errors import DataError
from filings340b.forms import OH_CONTRACT_ROWS, OH_FORM, OH_FRACTION_NOTE, form_of, oh_unit
from filings340b.imageread import same_cell
from filings340b.load import ORIGINALS, load_filings
from filings340b.masking import EMAIL, PHONE, mask
from filings340b.model import Filing, Row, RowKind, Verification
from filings340b.money import parse_workbook_amount, parse_workbook_count
from filings340b.ohio import PERCENT_TOLERANCE, _percent_tolerance, checks, note_text
from filings340b.ohio_recovery import recover, too_few
from filings340b.ohio_template import map_sheet, template_sheet, unread_cells
from filings340b.ohio_transcribe import (
    column_of,
    entity_id_of,
    filing_id_of,
    hrsa_index,
    ids_in_file_name,
    match_hrsa,
)
from filings340b.sealing import _workbook_withheld, read_private
from filings340b.textcheck import check_filing, text_file_for
from filings340b.workbook import Cell, Sheet, read_workbook

ROOT = Path(__file__).resolve().parents[1]
OHIO = ROOT / "sources" / "oh" / "2025"


def _published() -> list[Path]:
    return [
        *sorted((OHIO / "cells").glob("*.csv")),
        OHIO / "manifest.csv",
        OHIO / "workbook-contents.csv",
        OHIO / "workbook-objects.csv",
        *sorted((ROOT / "transcriptions" / "oh").glob("*/*")),
        *sorted((ROOT / "verification" / "oh").glob("*/*")),
        ROOT / "reference" / "hrsa-oh-extract.csv",
        ROOT / "reference" / "discrepancy_notes.csv",
        *(ROOT / "data" / n for n in ("line_items.csv", "entities.csv", "filings.csv")),
        ROOT / "data" / "discrepancies.csv",
        ROOT / "data" / "340b-state-filings.json",
    ]


@pytest.fixture(scope="module")
def ohio() -> tuple[Filing, ...]:
    return tuple(f for f in load_filings(ROOT) if f.meta.form == OH_FORM)


def _rows(name: str) -> list[dict[str, str]]:
    with (ROOT / "data" / name).open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _ohio_line_items() -> dict[str, list[dict[str, str]]]:
    out: dict[str, list[dict[str, str]]] = {}
    for record in _rows("line_items.csv"):
        if record["filing_id"].startswith("oh-"):
            out.setdefault(record["filing_id"], []).append(record)
    return out


def _minimal_workbook(path: Path) -> None:
    """Write a tiny workbook: text, a number, a formula with no result, an error, a percent."""
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    parts = {
        "xl/workbook.xml": (
            f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>'
            '<sheet name="One" sheetId="1" r:id="rId1"/>'
            '<sheet name="Two" sheetId="2" state="hidden" r:id="rId2"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/>'
            '<Relationship Id="rId2" Target="worksheets/sheet2.xml"/></Relationships>'
        ),
        "xl/sharedStrings.xml": f'<sst xmlns="{main}"><si><t>Hello</t></si></sst>',
        "xl/styles.xml": (
            f'<styleSheet xmlns="{main}"><cellXfs><xf numFmtId="0"/><xf numFmtId="9"/></cellXfs>'
            "</styleSheet>"
        ),
        "xl/worksheets/sheet1.xml": (
            f'<worksheet xmlns="{main}"><sheetData><row r="1">'
            '<c r="A1" t="s"><v>0</v></c><c r="B1"><v>602.56000000000006</v></c>'
            '<c r="C1"><f>SUM(B1)</f></c><c r="D1" t="e"><v>#DIV/0!</v></c>'
            '<c r="E1" s="1"><v>0.25</v></c></row></sheetData></worksheet>'
        ),
        "xl/worksheets/sheet2.xml": f'<worksheet xmlns="{main}"><sheetData/></worksheet>',
        "xl/media/image1.png": "not a picture",
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, text in parts.items():
            archive.writestr(name, text)


def test_the_reader_keeps_values_as_stored(tmp_path: Path) -> None:
    path = tmp_path / "small.xlsx"
    _minimal_workbook(path)
    book = read_workbook(path)
    assert [(s.name, s.state, len(s.cells)) for s in book.sheets] == [
        ("One", "visible", 5),
        ("Two", "hidden", 0),
    ]
    cells = {c.ref: c for c in book.sheets[0].cells}
    assert cells["A1"].value == "Hello"
    assert cells["B1"].value == "602.56000000000006"
    assert cells["C1"].formula and cells["C1"].no_result
    assert cells["D1"].kind == "error" and cells["D1"].value == "#DIV/0!"
    assert cells["E1"].percent_format and not cells["B1"].percent_format
    assert book.objects == (("xl/media/image1.png", "picture"),)


def test_a_file_name_names_its_340b_ids() -> None:
    assert ids_in_file_name("CAH361302") == ("CAH361302",)
    assert ids_in_file_name("CAH361315-00") == ("CAH361315-00",)
    assert ids_in_file_name("DSH360059_and_FQHCLA415") == ("DSH360059", "FQHCLA415")
    assert ids_in_file_name("TB452022STD452191") == ("TB452022", "STD452191")
    assert ids_in_file_name("CH05157BC") == ("CH05157BC",)
    assert filing_id_of("CAH361315-00") == "oh-2025-cah361315-00"


def test_hrsa_spellings_that_differ_by_a_00_ending_match() -> None:
    index = hrsa_index([{"id_340b": "CAH361300-00", "name": "A"}, {"id_340b": "FP1", "name": "B"}])
    assert match_hrsa("CAH36130000", index, {}).how == "exact"
    assert match_hrsa("CAH361300", index, {}).how == "with or without the 00 ending"
    missing = match_hrsa("XX9", index, {})
    assert missing.entity is None
    assert missing.how == "not in HRSA's list"


def test_an_id_the_ohio_part_does_not_hold_is_looked_for_in_the_whole_list() -> None:
    ohio = hrsa_index([{"id_340b": "FP1-00", "name": "In Ohio"}])
    elsewhere = hrsa_index(
        [{"id_340b": "CHC2-00", "name": "Next door"}, {"id_340b": "FP1", "name": "Far away"}]
    )
    found = match_hrsa("CHC200", ohio, elsewhere)
    assert found.how == "in HRSA's list, outside Ohio"
    assert found.entity == {"id_340b": "CHC2-00", "name": "Next door"}
    # The entity keeps the id it had before it was found, in the file name's spelling.
    assert entity_id_of(found, ("CHC200",)) == "oh-chc200"
    # The Ohio part comes first, even when the other part has the closer spelling.
    near = match_hrsa("FP1", ohio, elsewhere)
    assert (near.how, near.entity) == (
        "with or without the 00 ending",
        {"id_340b": "FP1-00", "name": "In Ohio"},
    )
    assert entity_id_of(near, ("FP1",)) == "oh-fp1-00"
    assert match_hrsa("XX9", ohio, elsewhere).how == "not in HRSA's list"


def test_two_reads_agree_when_numbers_match_to_fifteen_digits() -> None:
    assert same_cell("602.56000000000006", "602.56")
    assert same_cell("#DIV/0!", "#DIV/0!")
    assert not same_cell("602.56", "602.57")
    assert not same_cell("Yes", "yes")
    assert not same_cell("1", "")


def test_a_cell_with_words_has_no_amount_and_a_count_is_whole() -> None:
    assert parse_workbook_amount("N/A") is None
    assert parse_workbook_amount("#DIV/0!") is None
    assert parse_workbook_amount("-") is None
    assert parse_workbook_amount("1,234.50") == Decimal("1234.50")
    assert parse_workbook_amount("602.56000000000006") == Decimal("602.56000000000006")
    assert parse_workbook_count("8.0") == 8
    assert parse_workbook_count("8.5") is None


def test_the_pharmacy_count_is_not_a_claim_count() -> None:
    assert column_of("contract_pharmacies", "count") == "amount"
    assert column_of("in_house_rx_all", "count") == "claims"
    assert column_of("identity", "none") == "answer"
    assert oh_unit("in_house_rx_all", "total") == "count"
    assert oh_unit("in_house_rx_all", "cell_J") == "count"
    assert oh_unit("in_house_rx_all", "nonsense") is None
    assert oh_unit("contract_rx_all", "pharmacy_3_medicare") == "count"
    assert oh_unit("contract_pharmacies", "pharmacy_3_name") == "none"
    assert oh_unit("contract_rx_all", "pharmacy_3_indeterminate") is None
    assert oh_unit("in_house_rx_all", "pharmacy_3_medicare") is None


def test_masking_uses_the_patterns_of_the_text_extractor() -> None:
    path = ROOT / "tools" / "extract_text.py"
    spec = importlib.util.spec_from_file_location("extract_text", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert (EMAIL.pattern, PHONE.pattern) == (module.EMAIL.pattern, module.PHONE.pattern)
    assert mask("write to a.b@example.org or call 614-555-0100") == (
        "write to [email address in the workbook] or call [phone number in the workbook]"
    )


def test_ohio_has_a_filing_for_every_workbook(ohio: tuple[Filing, ...]) -> None:
    assert len(ohio) == 241
    assert form_of(OH_FORM).workbook
    assert all(f.meta.record_kind == "filing" and f.source.page_count == 1 for f in ohio)
    assert len({f.source.file_name for f in ohio}) == 241
    entities = {r["entity_id"] for r in _rows("entities.csv") if r["state"] == "OH"}
    assert len(entities) == 242


def test_a_workbook_that_names_two_ids_is_one_filing_for_both(ohio: tuple[Filing, ...]) -> None:
    (both,) = [f for f in ohio if f.source.file_name == "DSH360059_and_FQHCLA415.xlsx"]
    assert both.meta.entity_id == "oh-dsh360059"
    assert both.meta.other_entity_ids == ("oh-fqhcla415",)
    ids = {r["entity_id"] for r in _rows("entities.csv")}
    assert {"oh-dsh360059", "oh-fqhcla415"} <= ids


def test_names_come_from_hrsa_and_are_kept_apart_from_the_filing() -> None:
    entities = [r for r in _rows("entities.csv") if r["state"] == "OH"]
    assert all(r["name_as_filed"] == "" for r in entities)
    unnamed = [r for r in entities if not r["hrsa_name"]]
    assert [r["entity_id"] for r in unnamed] == ["oh-ch05166", "oh-ch053086", "oh-fp44857"]
    assert all(r["hrsa_match"] == "not in HRSA's list" for r in unnamed)
    (outside,) = [r for r in entities if r["hrsa_match"] == "in HRSA's list, outside Ohio"]
    assert outside["entity_id"] == "oh-chc0823800"
    assert outside["hrsa_id_spelling"] == "CHC08238-00"
    assert outside["hrsa_name"].startswith("CHANGE, INC (")
    assert all(r["hrsa_list_date"] == "2026-11-11" for r in entities)
    others = [r for r in _rows("entities.csv") if r["state"] != "OH"]
    assert all(
        not (r["hrsa_name"] or r["hrsa_id_spelling"] or r["hrsa_list_date"] or r["hrsa_match"])
        for r in others
    )


def test_every_row_has_two_reads(ohio: tuple[Filing, ...]) -> None:
    ok = {Verification.TWO_FILE_READS, Verification.ADJUDICATED}
    assert all(r.verification in ok for f in ohio for r in f.rows)
    adjudicated = [r for f in ohio for r in f.rows if r.verification is Verification.ADJUDICATED]
    assert adjudicated
    assert all(r.note for r in adjudicated)
    for f in ohio:
        path = ROOT / "verification" / "oh" / "2025" / f"{f.meta.filing_id}.file-read.csv"
        assert path.exists()


def test_no_committed_ohio_file_holds_an_email_address_or_a_phone_number() -> None:
    for path in _published():
        text = path.read_text(encoding="utf-8")
        assert not EMAIL.search(text), path.name
        assert not PHONE.search(text), path.name


def test_no_committed_ohio_file_holds_a_contact_cell_when_the_originals_are_here() -> None:
    folder = OHIO / ORIGINALS
    originals = sorted(folder.glob("*.xlsx")) if folder.exists() else []
    if not originals:
        pytest.skip("the original workbooks are not on this machine")
    text = "\n".join(path.read_text(encoding="utf-8") for path in _published())
    text = " ".join(text.split()).lower()
    for original in originals:
        book = read_workbook(original)
        position = template_sheet(book.sheets)
        assert position is not None
        sheet = book.sheets[position - 1]
        layout = map_sheet(sheet)
        for cell in sheet.cells:
            if cell.ref in layout.contact_refs:
                value = " ".join(cell.value.split()).lower()
                if len(value) >= 4:
                    assert value not in text, f"{original.name} {cell.ref}"


def test_the_published_files_do_not_give_a_withheld_count_away() -> None:
    withheld = 0
    for filing_id, rows in _ohio_line_items().items():
        for record in rows:
            if record["claims_withheld"]:
                withheld += 1
                assert record["claims"] == ""
                assert record["claims_as_filed"] == ""
                if record["claims_withheld"] == "reveals_small":
                    assert record["amount"] == ""
                    assert record["amount_as_filed"] == ""
        assert too_few(rows) == [], filing_id
    assert withheld > 0


def test_every_withheld_count_is_still_one_of_several_values_for_a_reader() -> None:
    held = read_private(ROOT)
    if held is None:
        pytest.skip("the private small counts are not on this machine")
    checked = 0
    for filing_id, rows in _ohio_line_items().items():
        for (schedule, line), domain in recover(rows).items():
            true = Decimal(held[(filing_id, schedule, line)].claims_as_filed)
            assert domain is None or true in domain, (filing_id, schedule, line)
            assert domain is None or len(domain) >= 2, (filing_id, schedule, line)
            checked += 1
    assert checked > 100


def test_a_withheld_cell_is_a_marker_in_the_cells_file() -> None:
    held = read_private(ROOT)
    if held is None:
        pytest.skip("the private small counts are not on this machine")
    marker = re.compile(r"^\[withheld: (fewer_than_6|beside_small|reveals_small)\]$")
    names = {r["filing_id"]: r["source_file"] for r in _rows("filings.csv")}
    sources = {
        (r["filing_id"], r["schedule"], r["line"]): r["source_cell"]
        for r in _rows("line_items.csv")
        if r["filing_id"].startswith("oh-")
    }
    checked = 0
    for filing_id, schedule, line in held:
        if not filing_id.startswith("oh-"):
            continue
        stem = names[filing_id].removesuffix(".xlsx")
        with (OHIO / "cells" / f"{stem}.csv").open(newline="", encoding="utf-8") as handle:
            cells = {r["cell"]: r["value"] for r in csv.DictReader(handle)}
        assert marker.match(cells[sources[(filing_id, schedule, line)]]), (filing_id, line)
        checked += 1
    assert checked > 100


def _cells(source_file: str) -> dict[str, str]:
    path = OHIO / "cells" / f"{source_file.removesuffix('.xlsx')}.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        return {r["cell"]: r["value"] for r in csv.DictReader(handle)}


def test_no_filled_cell_is_lost(ohio: tuple[Filing, ...]) -> None:
    """Every filled cell is carried by a row, or is a contact cell or the template's own text."""
    for filing in ohio:
        cited = {r.source_cell for r in filing.rows}
        lost = unread_cells(_cells(filing.source.file_name), cited)
        assert lost == [], f"{filing.source.file_name}: no row carries {lost}"


def test_the_lost_cell_check_sees_a_row_that_is_missing(ohio: tuple[Filing, ...]) -> None:
    """Take rows away from a filing: the check names their cells, and the text check fails."""
    (filing,) = [f for f in ohio if f.meta.filing_id == "oh-2025-dsh360003"]
    cells = _cells(filing.source.file_name)
    for gone in ("C108", "B130", "I24", "D7", "B24", "C18", "G36"):
        rows = tuple(r for r in filing.rows if r.source_cell != gone)
        assert unread_cells(cells, {r.source_cell for r in rows}) == [gone]
    fewer = dataclasses.replace(
        filing, rows=tuple(r for r in filing.rows if not r.schedule.startswith("contract_"))
    )
    problems = check_filing(fewer, text_file_for(ROOT, filing))
    assert len(problems) == 11 * 30 + 12
    assert all(p.fatal and "no row carries it" in p.detail for p in problems)


def test_a_blank_a_dash_and_the_template_are_not_lost_cells() -> None:
    cells = {
        "B2": "ORC 3701.88 340B Covered Entity Reporting Template",
        "A8": "1",
        "B8": "HRSA 340B ID:",
        "C5": "[contact detail withheld]",
        "C80": " ",
        "J32": "-",
        "D12": "NPI2",
        "D59": "2",
        "B90": "One more thing",
    }
    assert unread_cells(cells, set()) == ["D59", "B90"]
    assert unread_cells(cells, {"D59"}) == ["B90"]


def test_other_sheets_that_hold_something_are_the_ones_the_methods_name() -> None:
    """A workbook's other sheets are not copied, so each filled one is named in METHODS.md."""
    with (OHIO / "workbook-contents.csv").open(newline="", encoding="utf-8") as handle:
        sheets = [
            (r["file_name"].removesuffix(".xlsx"), r["sheet_name"])
            for r in csv.DictReader(handle)
            if r["template_sheet"] == "false" and int(r["filled_cells"]) > 0
        ]
    methods = (ROOT / "METHODS.md").read_text(encoding="utf-8")
    assert len(sheets) == 14
    for stem, sheet in sheets:
        assert re.search(rf"`{stem}` \([^)]*\"{re.escape(sheet)}\"", methods), (stem, sheet)


def test_the_parser_gives_every_cells_file_the_lines_of_its_transcription(
    ohio: tuple[Filing, ...],
) -> None:
    for filing in ohio:
        cells = _cells(filing.source.file_name)
        sheet = Sheet(
            "S", "visible", tuple(Cell(k, v, "text", False, False) for k, v in cells.items())
        )
        given = {(ln.schedule, ln.line, ln.ref) for ln in map_sheet(sheet).lines}
        kept = {(r.schedule, r.line, r.source_cell) for r in filing.rows}
        assert given <= kept
        # A cells file does not say which cells are formulas; one that gives a blank has a row.
        assert all(cells[ref].strip() in {"", "-"} for _, _, ref in kept - given)


def test_a_workbook_that_lists_its_pharmacies_is_loaded_in_full(ohio: tuple[Filing, ...]) -> None:
    (filing,) = [f for f in ohio if f.meta.filing_id == "oh-2025-dsh360003"]
    index = {(r.schedule, r.line): r for r in filing.rows}
    for schedule, _, _ in OH_CONTRACT_ROWS:
        rows = filing.schedule(schedule)
        assert len(rows) == 66
        assert sum(1 for r in rows if r.row_kind is RowKind.TOTAL) == 11
        assert all(r.name_as_filed for r in rows)
    totals = {
        schedule: sum(r.amount or 0 for r in filing.schedule(schedule) if r.line.endswith("_total"))
        for schedule in ("contract_acquisition_cost", "contract_payments_received")
    }
    assert {k: round(v, 2) for k, v in totals.items()} == {
        "contract_acquisition_cost": Decimal("30083080.88"),
        "contract_payments_received": Decimal("57522575.33"),
    }
    names = [r for r in filing.schedule("contract_pharmacies") if r.line != "count"]
    assert len(names) == 11
    assert names[-1].answer_as_filed == "All Other Contract Pharmacies"
    assert all(re.search(r"\b\d{10}\b", r.answer_as_filed) for r in names[:-1])
    assert index[("contract_pharmacies", "count")].amount == 134
    assert index[("uses", "alternative_narrative")].answer_as_filed
    assert index[("identity", "id_number")].answer_as_filed == "360003"
    percentages = [r for r in filing.rows if r.schedule.endswith("_rx_pct")]
    assert len(percentages) == 78
    assert all(OH_FRACTION_NOTE in r.note for r in percentages)


def _sheet_with(change: dict[str, str]) -> Sheet:
    """Return the sheet that lists its pharmacies, with some cells changed (blank: taken out)."""
    cells = _cells("DSH360003.xlsx") | change
    return Sheet(
        "S", "visible", tuple(Cell(k, v, "text", False, False) for k, v in cells.items() if v)
    )


@pytest.mark.parametrize("change", [{"C31": "A new label"}, {"C31": ""}, {"J31": "12"}])
def test_the_parser_stops_at_a_pharmacy_block_it_does_not_know(change: dict[str, str]) -> None:
    assert map_sheet(_sheet_with({})).earlier
    with pytest.raises(DataError, match="the earlier layout"):
        map_sheet(_sheet_with(change))


def test_an_explanation_is_never_the_label_that_asks_for_it(ohio: tuple[Filing, ...]) -> None:
    rows = [r for f in ohio for r in f.schedule("contract_pharmacy_notes")]
    assert rows
    assert not [r.filing_id for r in rows if "used above) Explanation" in r.answer_as_filed]


def _view(schedule: str, cells: dict[str, str]) -> list[dict[str, str]]:
    """Return one schedule as published; a cell that starts with ``?`` is withheld."""
    out = []
    for line, text in cells.items():
        shown = "" if text.startswith("?") else text
        out.append(
            {
                "schedule": schedule,
                "line": line,
                "claims": shown if shown.isdigit() else "",
                "claims_as_filed": shown,
                "claims_withheld": text.removeprefix("?") if not shown else "",
                "amount": "",
                "note": "",
            }
        )
    return out


def test_a_reader_works_out_the_one_withheld_cell_of_a_sum_with_fractions() -> None:
    cells = {
        "commercial": "40",
        "medicare": "8.25",
        "medicaid": "20.5",
        "other_third_party": "0",
        "uninsured": "?fewer_than_6",
        "total": "71.25",
    }
    schedule = "administered_rx_all"
    assert recover(_view(schedule, cells)) == {(schedule, "uninsured"): frozenset({Decimal("2.5")})}
    assert too_few(_view(schedule, cells)) == [(schedule, "uninsured")]
    # A second withheld cell in the same sum leaves the first one open.
    cells["medicare"] = "?beside_small"
    assert recover(_view(schedule, cells)) == {
        (schedule, "medicare"): None,
        (schedule, "uninsured"): None,
    }
    assert too_few(_view(schedule, cells)) == []
    # A withheld total is the payers added when every payer is printed.
    cells |= {"medicare": "8.25", "uninsured": "2.5", "total": "?beside_small"}
    assert recover(_view(schedule, cells)) == {(schedule, "total"): frozenset({Decimal("71.25")})}


def test_a_reader_adds_up_each_pharmacy_of_a_list() -> None:
    schedule = "contract_rx_all"
    first = {"commercial": "40", "medicare": "30", "medicaid": "0", "other_third_party": "0"}
    first |= {"uninsured": "?fewer_than_6", "total": "73"}
    second = dict.fromkeys(first, "7") | {"total": "35"}
    cells = {f"pharmacy_1_{k}": v for k, v in first.items()}
    cells |= {f"pharmacy_2_{k}": v for k, v in second.items()}
    assert too_few(_view(schedule, cells)) == [(schedule, "pharmacy_1_uninsured")]
    # A pharmacy whose counts print a fraction: the one withheld cell is still worked out.
    cells |= {"pharmacy_1_medicare": "30.5", "pharmacy_1_total": "73"}
    assert recover(_view(schedule, cells)) == {
        (schedule, "pharmacy_1_uninsured"): frozenset({Decimal("2.5")})
    }


def _workbook_row(schedule: str, line: str, text: str) -> Row:
    number = parse_workbook_amount(text)
    counted = column_of(schedule, oh_unit(schedule, line) or "") == "claims"
    return Row(
        filing_id="oh-zz",
        schedule=schedule,
        line=line,
        row_kind=RowKind.TOTAL if line.endswith("total") else RowKind.DETAIL,
        label_as_filed="",
        name_as_filed="",
        description_as_filed="",
        ndc_as_filed="",
        amount_as_filed="" if counted else text,
        amount=None if counted else number,
        claims_as_filed=text if counted else "",
        claims=parse_workbook_count(text) if counted else None,
        answer_as_filed="",
        page=1,
        verification=Verification.TWO_FILE_READS,
        note="",
    )


@pytest.mark.parametrize(
    ("count", "small"), [("3", True), ("2.5", True), ("0", False), ("7.5", False)]
)
def test_a_pharmacy_with_a_small_count_has_all_its_counts_withheld(count: str, small: bool) -> None:
    rows = []
    for pharmacy, medicare in ((1, count), (2, "90")):
        for column, value in (("commercial", "40"), ("medicare", medicare), ("medicaid", "0")):
            line = f"pharmacy_{pharmacy}_{column}"
            rows.append(_workbook_row("contract_rx_all", line, "100"))
            rows.append(_workbook_row("contract_rx_340b", line, value))
            rows.append(_workbook_row("contract_rx_pct", line, value))
            rows.append(_workbook_row("contract_acquisition_cost", line, "5"))
    found = _workbook_withheld(tuple(rows))
    if not small:
        assert found == {}
        return
    assert found == {
        ("oh-zz", schedule, f"pharmacy_1_{column}"): (
            "reveals_small"
            if schedule == "contract_rx_pct"
            else "fewer_than_6"
            if (schedule, column) == ("contract_rx_340b", "medicare")
            else "beside_small"
        )
        for schedule in ("contract_rx_all", "contract_rx_340b", "contract_rx_pct")
        for column in ("commercial", "medicare", "medicaid")
    }


def test_the_sums_of_a_list_of_pharmacies_are_checked_one_by_one(ohio: tuple[Filing, ...]) -> None:
    (filing,) = [f for f in ohio if f.meta.filing_id == "oh-2025-dsh360003"]
    listed = [c for c in checks(filing) if ".pharmacy_" in c.rule]
    assert len(listed) == 11 * (4 + 6)
    (open_one,) = [c for c in listed if c.applicable and not c.passed]
    assert open_one.rule == "contract_payments_received.pharmacy_10_rows=total"
    assert open_one.difference is not None
    assert round(open_one.difference, 2) == Decimal("119.00")
    assert "Indeterminate" not in open_one.description + note_text(open_one, filing)


def test_every_ohio_note_is_the_one_its_cells_give(ohio: tuple[Filing, ...]) -> None:
    with (ROOT / "reference" / "discrepancy_notes.csv").open(
        newline="", encoding="utf-8"
    ) as handle:
        kept = {
            (r["filing_id"], r["rule"]): r["note"]
            for r in csv.DictReader(handle)
            if r["filing_id"].startswith("oh-")
        }
    given = {
        (c.filing_id, c.rule): note_text(c, f)
        for f in ohio
        for c in checks(f)
        if c.applicable and not c.passed
    }
    assert kept == given


def test_a_note_says_the_indeterminate_cell_is_in_the_total_exactly_when_it_is() -> None:
    """Read from the published tables only: payer cells, Indeterminate and Total of each row."""
    items = {
        (filing_id, r["schedule"], r["line"]): Decimal(r["amount"] or r["claims"] or "0")
        for filing_id, rows in _ohio_line_items().items()
        for r in rows
        if r["schedule"].startswith("contract_") and r["line"] in ("indeterminate", "total")
    }
    included: dict[str, int] = {}
    for d in _rows("discrepancies.csv"):
        schedule = d["rule"].partition(".")[0]
        if (
            not d["filing_id"].startswith("oh-")
            or "Indeterminate" not in d["description"] + d["note"]
        ):
            continue
        assert d["description"].endswith(
            "(the template's Total leaves out the Indeterminate column)"
        )
        held = items[(d["filing_id"], schedule, "indeterminate")]
        total = items[(d["filing_id"], schedule, "total")]
        assert total == Decimal(d["filed"])
        if held and abs(Decimal(d["expected"]) + held - total) <= Decimal("0.001"):
            figure = f"{held:,.2f}" if d["unit"] == "usd" else f"{held:,.0f}"
            assert d["note"].endswith(
                f" The Indeterminate cell holds {figure}, and this Total cell includes it."
            )
            assert "not part of the total" not in d["note"]
            included[d["filing_id"]] = included.get(d["filing_id"], 0) + 1
        else:
            assert d["note"].endswith(" The Indeterminate cell is not part of the total.")
    assert included == {
        "oh-2025-cah361302": 4,
        "oh-2025-ch0516380": 2,
        "oh-2025-ch0537630": 4,
        "oh-2025-ch058470": 4,
        "oh-2025-chc08753": 4,
        "oh-2025-chc11332": 3,
        "oh-2025-chc12886": 4,
    }


def test_a_note_says_nothing_about_a_withheld_indeterminate_cell(ohio: tuple[Filing, ...]) -> None:
    (filing,) = [f for f in ohio if f.meta.filing_id == "oh-2025-cah361302"]
    (check,) = [c for c in checks(filing) if c.rule == "contract_rx_all.rows=total"]
    rows = tuple(
        dataclasses.replace(r, claims=None, claims_as_filed="", claims_withheld="fewer_than_6")
        if (r.schedule, r.line) == ("contract_rx_all", "indeterminate")
        else r
        for r in filing.rows
    )
    assert "Indeterminate" in note_text(check, filing)
    assert "Indeterminate" not in note_text(check, dataclasses.replace(filing, rows=rows))


def test_ohio_notes_state_cell_values_only() -> None:
    path = ROOT / "reference" / "discrepancy_notes.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        notes = [r for r in csv.DictReader(handle) if r["filing_id"].startswith("oh-")]
    assert notes
    assert all("holds" in note["note"] for note in notes)


def test_a_rounded_percentage_is_not_a_difference() -> None:
    """A percentage is compared at the decimal places its cell holds."""
    assert _percent_tolerance(Decimal("63")) == Decimal("0.5")
    assert _percent_tolerance(Decimal("0.93")) == Decimal("0.005")
    assert _percent_tolerance(Decimal("79.42886353")) == Decimal("0.000000005")
    assert _percent_tolerance(Decimal("0.250000000000001")) == PERCENT_TOLERANCE
    assert _percent_tolerance(None) == PERCENT_TOLERANCE
    listed = [d for d in _rows("discrepancies.csv") if d["filing_id"].startswith("oh-")]
    assert not [d for d in listed if d["unit"] == "percent"]


def test_no_initial_and_surname_is_left_in_the_cells_files() -> None:
    """A cell that names a member of staff is withheld like a contact cell."""
    named = re.compile(r"\b(?:per|by|from|contact) [A-Z]\. ?[A-Z][a-z]{2,}\b")
    for path in sorted((OHIO / "cells").glob("*.csv")):
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                assert not named.search(row["value"]), f"{path.name} {row['cell']}"


def test_the_filings_document_is_one_row_per_line_and_small_enough_to_serve() -> None:
    """The combined JSON parses to the tables and stays under 25 MiB, a common host limit."""
    sample = {"b": [{"z": "1", "a": "é"}, {"z": "2", "a": ""}], "a": "x", "c": []}
    assert json.loads(_json_rows_bytes(sample)) == json.loads(_json_bytes(sample)) == sample
    assert _json_rows_bytes(sample).decode("utf-8").count("\n") == 8
    path = ROOT / "data" / "340b-state-filings.json"
    assert path.stat().st_size < 25 * 1024 * 1024
