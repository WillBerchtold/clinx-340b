"""Who can act on a state law, tested on a made-up law, then on the real table."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

import pytest
from conftest import Maker
from test_laws import a_row, write_laws

from filings340b.build import build_outputs
from filings340b.errors import DataError
from filings340b.laws import load_laws
from filings340b.who_can_act import (
    ANSWERS,
    CODE_COLUMNS,
    WHO_COLUMNS,
    load_code_sections,
    load_who_can_act,
)

ROOT = Path(__file__).resolve().parents[1]
LAW_TEXT = "sources/laws/ri/ri-2025-h1.txt"
CODE_TEXT = "sources/laws/ri/code/0-0-1.txt"
ADDRESS = "https://example.invalid/code"
SUE = "A manufacturer shall not deny a 340B drug to a pharmacy"
FINE = "a civil penalty of not more than one hundred dollars for each violation"
CODE = (
    f"[ClinX] R.I. Gen. Laws 0-0-1, read from {ADDRESS} on 2026-01-02.\n"
    "[ClinX] The section's own words.\n\n"
    "A person who breaks this chapter shall pay a civil penalty of not more\n"
    "than one hundred dollars for each violation.\n"
)


def who_row(**changes: str) -> dict[str, str]:
    row = dict.fromkeys(WHO_COLUMNS, "")
    row |= {
        "law_id": "ri-2025-h1",
        "clinic_can_sue": "yes",
        "pharmacy_can_sue": "not said",
        "sue_for": "A court order to stop.",
        "sue_section": "R.I. Gen. Laws 0-0-0",
        "sue_quote": SUE,
        "sue_text": LAW_TEXT,
        "agency": "Attorney General",
        "agency_can": "Sue for a penalty (R.I. Gen. Laws 0-0-1).",
        "penalty": "Up to $100 for each violation",
        "penalty_section": "R.I. Gen. Laws 0-0-1",
        "penalty_quote": FINE,
        "penalty_text": CODE_TEXT,
        "read_on": "2026-01-02",
    }
    return row | changes


def code_row(content: str = CODE, **changes: str) -> dict[str, str]:
    row = {
        "state": "RI",
        "section": "R.I. Gen. Laws 0-0-1",
        "url": ADDRESS,
        "text": CODE_TEXT,
        "sha256": hashlib.sha256(content.encode()).hexdigest(),
        "read_on": "2026-01-02",
    }
    return row | changes


def write_csv(path: Path, columns: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_who(
    root: Path,
    rows: list[dict[str, str]],
    code: dict[str, str] | None = None,
    content: str = CODE,
) -> Path:
    write_laws(root, [a_row()])
    path = root / CODE_TEXT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    write_csv(root / "laws" / "code-sections.csv", CODE_COLUMNS, [code or code_row(content)])
    write_csv(root / "laws" / "who-can-act.csv", WHO_COLUMNS, rows)
    return root


def load(root: Path) -> list[dict[str, str]]:
    return load_who_can_act(root, load_laws(root)[0])


def test_the_table_is_published_as_a_file_and_under_each_law(make_repo: Maker) -> None:
    outputs = build_outputs(write_who(make_repo(), [who_row()]))
    (row,) = csv.DictReader(io.StringIO(outputs["state-laws-who-can-act.csv"].decode("utf-8")))
    assert row == who_row()
    (law,) = json.loads(outputs["340b-state-laws.json"])["laws"]
    assert {"law_id": law["law_id"], **law["who_can_act"]} == who_row()


def test_a_repository_without_the_table_still_builds(make_repo: Maker) -> None:
    outputs = build_outputs(write_laws(make_repo(), [a_row()]))
    assert "state-laws-who-can-act.csv" not in outputs
    assert "who_can_act" not in json.loads(outputs["340b-state-laws.json"])["laws"][0]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"clinic_can_sue": "maybe"}, "is one of yes, no, not said, not settled"),
        ({"clinic_can_sue": ""}, "is one of"),
        ({"sue_section": "", "sue_quote": "", "sue_text": ""}, "needs the words that say it"),
        ({"sue_for": ""}, "sue_for says what a court may give"),
        ({"clinic_can_sue": "no"}, "sue_for says what a court may give"),
        ({"pharmacy_can_sue": "not settled"}, "open_point says why"),
        ({"open_point": "Section 9 names no office"}, "open_point is a full sentence"),
        ({"open_point": "The act should have said more."}, "say what the text says"),
        ({"sue_quote": "A pharmacy may sue a manufacturer"}, "not in .* word for word"),
        ({"sue_quote": "A manufacturer"}, "is words from the text"),
        ({"sue_quote": "A manufacturer  shall not deny a 340B drug"}, "single-spaced"),
        ({"penalty_quote": "[ClinX] The section's own words."}, "not in .* word for word"),
        ({"penalty_text": "sources/laws/ri/other.txt"}, "is not a saved text of the state"),
        ({"penalty": "$100 | $200"}, "as many entries as each other"),
        ({"penalty_section": ""}, "as many entries as each other"),
        ({"agency_can": ""}, "as many entries as each other"),
        ({"agency_can": "Sue for a penalty."}, "names the section that gives the power"),
        ({"agency_can": "Sue (R.I. Gen. Laws 0-0-1)"}, "agency_can is a full sentence"),
        ({"open_point": 'It says "a fine of two hundred dollars".'}, "not in a saved text"),
        ({"open_point": 'It says "The section\'s own words".'}, "not in a saved text"),
        ({"read_on": ""}, "read_on is the day"),
        ({"complaint_to": "An office"}, "needs its office, address and note"),
        (
            {
                "complaint_to": "An office",
                "complaint_url": "https://elsewhere.invalid/",
                "complaint_note": "Anyone may use it.",
            },
            "elsewhere.invalid",
        ),
    ],
)
def test_a_row_that_does_not_hold_stops_the_build(
    make_repo: Maker, changes: dict[str, str], message: str
) -> None:
    with pytest.raises(DataError, match=message):
        load(write_who(make_repo(), [who_row(**changes)]))


def test_every_law_is_there_once(make_repo: Maker) -> None:
    root = make_repo()
    for rows in ([], [who_row(), who_row()], [who_row(law_id="ri-2025-h2")]):
        with pytest.raises(DataError, match="one row for each law"):
            load(write_who(root, rows))


def test_words_in_quotation_marks_may_stand_in_the_law(make_repo: Maker) -> None:
    row = who_row(open_point='The law says "shall not deny a 340B drug" and names no office.')
    assert load(write_who(make_repo(), [row])) == [row]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"sha256": "0" * 64}, "is not the file whose SHA-256"),
        ({"read_on": "2026-01-03"}, "does not open with its ClinX header"),
        ({"section": "R.I. Gen. Laws 0-0-2"}, "does not open with its ClinX header"),
        ({"text": "sources/laws/ri/ri-2025-h1.txt"}, "is not a file in"),
        ({"url": "https://elsewhere.invalid/code"}, "elsewhere.invalid"),
    ],
)
def test_a_code_section_is_what_its_row_says(
    make_repo: Maker, changes: dict[str, str], message: str
) -> None:
    root = write_who(make_repo(), [who_row()], code_row(**changes))
    with pytest.raises(DataError, match=message):
        load_code_sections(root)


def test_a_section_may_be_read_in_the_code_its_page_links_to(make_repo: Maker) -> None:
    linked = CODE.replace(f"from {ADDRESS} on", f"from the code that {ADDRESS} links to, on")
    assert linked != CODE
    root = write_who(make_repo(), [who_row()], content=linked)
    assert load_code_sections(root) == [code_row(linked)]


def test_no_code_file_is_kept_without_a_row_and_a_cell_that_uses_it(make_repo: Maker) -> None:
    root = write_who(make_repo(), [who_row()])
    extra = root / "sources" / "laws" / "ri" / "code" / "extra.txt"
    extra.write_text("x\n", encoding="utf-8")
    with pytest.raises(DataError, match=r"no row names .*extra\.txt"):
        load(root)
    extra.unlink()
    bare = dict.fromkeys(("penalty", "penalty_section", "penalty_quote", "penalty_text"), "")
    named = who_row(**bare)
    assert load(write_who(root, [named])) == [named]
    unnamed = who_row(**bare, agency_can="Sue (R.I. Gen. Laws 0-0-11).")
    with pytest.raises(DataError, match="no cell quotes or names"):
        load(write_who(root, [unnamed]))


def test_the_real_table_has_every_law_and_only_the_four_answers() -> None:
    laws, _ = load_laws(ROOT)
    rows = load_who_can_act(ROOT, laws)
    assert [r["law_id"] for r in rows] == [r["law_id"] for r in laws]
    assert len(rows) == 78
    assert {r[c] for r in rows for c in ("clinic_can_sue", "pharmacy_can_sue")} == set(ANSWERS)
    hawaii = next(r for r in rows if r["law_id"] == "hi-2025-hb712")
    assert (hawaii["clinic_can_sue"], hawaii["pharmacy_can_sue"]) == ("yes", "no")
