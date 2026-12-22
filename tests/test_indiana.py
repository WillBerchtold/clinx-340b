"""Indiana's form, tested on a made-up report. Nothing here is a real report."""

from __future__ import annotations

import csv
import io
import subprocess
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import Maker

from filings340b.build import build_outputs
from filings340b.errors import DataError
from filings340b.forms import IN_CELLS, IN_STATEWIDE, IN_TABLES, form_of
from filings340b.load import load_filings
from filings340b.model import Basis, Check, Verification
from filings340b.textcheck import check_filing, text_file_for
from filings340b.tieout import checks, measures

FID = "zd-2025-statewide"
PHARMACY_RULE = "statewide.contract_pharmacy_payments=table_1.total_contract_pharmacy"
TOOL = Path(__file__).resolve().parents[1] / "tools" / "compare_in_image_read.py"


def table(outputs: dict[str, bytes], name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(outputs[name].decode("utf-8"))))


def found(root: Path) -> dict[str, Check]:
    (filing,) = load_filings(root)
    return {c.rule: c for c in checks(filing)}


def test_every_rule_holds_on_the_clean_report(make_in_repo: Maker) -> None:
    rules = found(make_in_repo())
    assert all(c.applicable and c.passed for c in rules.values())
    form = [c for c in rules.values() if c.basis is Basis.FORM]
    # One rule for each column of the nine tables, and one for each row of the four by payer.
    assert len(form) == 3 * 14 + 4 * 6 + 2 * 3 + (3 + 5 + 3 + 5)
    # Payments by payer twice, three State Total rows, three nonprofit totals, 18 sentences.
    assert len(rules) - len(form) == (12 + 20) + (14 + 14 + 6) + 3 + 18 + 8
    assert rules["table_1.acquisition_cost.rows=total"].unit == "usd"
    assert rules["table_5.gov.payers=total"].unit == "count"
    assert rules[PHARMACY_RULE].unit == "usd"


def test_a_column_that_does_not_add_to_its_last_row_is_recorded(make_in_repo: Maker) -> None:
    old = 'table_6,dsh_claims_medicare,detail,DSH,,Medicare,,"16,000"'
    rules = found(make_in_repo((old, old.replace("16,000", "16,001"))))
    failed = {rule: c for rule, c in rules.items() if not c.passed}
    assert set(failed) == {"table_6.claims_medicare.rows=total", "table_6.dsh.payers=total"}
    c = failed["table_6.claims_medicare.rows=total"]
    assert (c.expected, c.filed, c.difference) == (Decimal(40001), Decimal(40000), Decimal(-1))


def test_a_sentence_is_compared_with_its_table_and_a_difference_needs_a_note(
    make_in_repo: Maker,
) -> None:
    old = 'in contract-pharmacy payments,,,,"$1,000,000.00"'
    edits = (old, old.replace("1,000,000", "2,500,000"))
    root = make_in_repo(edits)
    c = found(root)[PHARMACY_RULE]
    assert (c.expected, c.filed) == (Decimal(1_000_000), Decimal(2_500_000))
    assert c.basis is Basis.COMPARISON
    with pytest.raises(DataError, match="note"):
        build_outputs(root)
    outputs = build_outputs(make_in_repo(edits, notes=f"{FID},{PHARMACY_RULE},A made-up note.\n"))
    (listed,) = table(outputs, "discrepancies.csv")
    assert (listed["rule"], listed["difference"]) == (PHARMACY_RULE, "1500000.00")


def test_the_record_is_a_statewide_total_with_no_measures(make_in_repo: Maker) -> None:
    root = make_in_repo()
    (filing,) = load_filings(root)
    assert measures(filing) == ()
    outputs = build_outputs(root)
    (record,) = table(outputs, "filings.csv")
    assert (record["record_kind"], record["form"]) == ("state_report_totals", "in-idoh-340b-report")
    assert table(outputs, "measures.csv") == []


def test_the_cells_are_the_nine_tables(make_in_repo: Maker) -> None:
    assert len(IN_TABLES) == 9
    # One printed cell holds two numbers, so there is one more row than printed cells.
    assert len(IN_CELLS) == 42 + 42 + 70 + 18 + 30 + 18 + 30 + 9 + 9 + 1
    assert len({(schedule, line) for schedule, line, *_ in IN_CELLS}) == len(IN_CELLS)
    listed = table(build_outputs(make_in_repo()), "line_items.csv")
    units = {(r["schedule"], r["line"]): r["unit"] for r in listed}
    assert units[("table_1", "gov_reports")] == "count"
    assert units[("table_7", "gov_charity_care_costs")] == "usd"
    assert units[("statewide", "claims_all_payers")] == "count"
    assert units[("page_note", "note_1")] == "none"


def test_only_known_lines_are_allowed(make_in_repo: Maker) -> None:
    form = form_of("in-idoh-340b-report")
    assert form.record_kinds == ("state_report_totals",)
    assert form.knows("table_6", "dsh_claims_all_payers")
    assert not form.knows("table_5", "dsh_claims_all_payers")
    with pytest.raises(DataError, match="is not on form"):
        load_filings(make_in_repo(("table_7,gov_reports", "table_7,gov_hospitals")))


def test_text_check_finds_a_figure_no_row_carries(make_in_repo: Maker) -> None:
    root = make_in_repo()
    (filing,) = load_filings(root)
    path = text_file_for(root, filing)
    assert check_filing(filing, path) == []
    path.write_text(
        path.read_text(encoding="utf-8").replace("100 reports.", "100 reports. $12,345.67"),
        encoding="utf-8",
    )
    problems = [p for p in check_filing(filing, path) if p.fatal]
    assert any("12,345.67 is printed here but no row carries it" in p.detail for p in problems)


def _second_read(root: Path, change: tuple[str, str] | None = None) -> tuple[Path, Path]:
    """Write what a second reader would type from the made-up report."""
    (filing,) = load_filings(root)
    amounts = {(r.schedule, r.line): r.amount_as_filed for r in filing.rows}
    lines = ["page,block,row,column,value"]
    for schedule, line, label, heading, _, _ in IN_CELLS:
        value = amounts[(schedule, line)]
        if line == "lrg_np_systems":
            continue
        if (schedule, line) == ("table_1_5", "lrg_np_reports"):
            value += f" (representing {amounts[(schedule, 'lrg_np_systems')]} hospital systems)"
        block = schedule.removeprefix("table_").replace("_", ".")
        lines.append(f'2,{block},{label},"{heading}","{value}"')
    text = ["## Page 2", "Made-up report of 100 reports."]
    text += [f"{amounts[('statewide', line)]} {words}." for line, words, _ in IN_STATEWIDE]
    cells, running = root / "cells.csv", root / "text.md"
    body = "\n".join(lines) + "\n"
    if change:
        assert change[0] in body
        body = body.replace(*change, 1)
    cells.write_text(body, encoding="utf-8")
    running.write_text("\n".join(text) + "\n", encoding="utf-8")
    return cells, running


def _compare(root: Path, cells: Path, text: Path) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, str(TOOL), str(cells), "--text", str(text), "--root", str(root)]
    return subprocess.run([*command, "--apply"], capture_output=True, text=True, check=False)  # noqa: S603


def test_the_second_read_marks_only_the_rows_that_agree(make_in_repo: Maker) -> None:
    unread = ("text_and_image", "unverified")
    root = make_in_repo(unread)
    result = _compare(root, *_second_read(root))
    assert result.returncode == 0, result.stdout + result.stderr
    (filing,) = load_filings(root)
    assert {r.verification for r in filing.rows} == {Verification.TEXT_AND_IMAGE}

    root = make_in_repo(unread)
    result = _compare(root, *_second_read(root, ('7,GOV,"#","40"', '7,GOV,"#","41"')))
    assert result.returncode == 1
    assert "table_7.gov_reports: '40', read: '41'" in result.stdout
    (filing,) = load_filings(root)
    left = [(r.schedule, r.line) for r in filing.rows if r.verification is Verification.UNVERIFIED]
    assert left == [("table_7", "gov_reports")]
