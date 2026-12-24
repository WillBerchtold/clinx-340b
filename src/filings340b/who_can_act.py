"""Who can act when a 340B state law is broken: check the hand-kept table and its quotes.

``laws/who-can-act.csv`` is kept by hand, one row for each law of ``laws/laws.csv`` in the
same order. It says whether a clinic and its contract pharmacy can sue, which agency can
act, what a breach costs and where a complaint goes. Each right to sue and each amount
carries its section, words copied from that section and the saved file they stand in.

The file is the law's own saved text, or a section of the state code under
``sources/laws/<state>/code/``. ``laws/code-sections.csv`` lists those sections with their
addresses. A section is saved whole, or with the subsections its name lists.

What an agency can do names the section that gives the power. Words in quotation marks in
a cell stand in a saved text of the same state.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from filings340b.errors import DataError
from filings340b.laws import (
    HEADER_MARK,
    JUDGEMENT,
    SHORTEST_QUOTE,
    STATES,
    TEXT_FOLDER,
    Table,
    _a_date,
    _check_address,
    _one_space,
    _read,
    load_hosts,
)

WHO_FILE = Path("laws") / "who-can-act.csv"
CODE_FILE = Path("laws") / "code-sections.csv"

# The columns of laws/who-can-act.csv, in order. The published CSV has the same columns.
WHO_COLUMNS = [
    "law_id",
    "clinic_can_sue",
    "pharmacy_can_sue",
    "sue_for",
    "sue_section",
    "sue_quote",
    "sue_text",
    "agency",
    "agency_can",
    "penalty",
    "penalty_section",
    "penalty_quote",
    "penalty_text",
    "complaint_to",
    "complaint_url",
    "complaint_note",
    "open_point",
    "read_on",
]
CODE_COLUMNS = ["state", "section", "url", "text", "sha256", "read_on"]

# The four answers. "not said" is not a "no": neither the law nor the laws it sends a breach to
# give or bar a suit. "not settled": the words can be read two ways, or a general law may give one.
ANSWERS = ("yes", "no", "not said", "not settled")

# Columns that hold more than one entry, joined with this mark, in the same order.
JOIN = " | "
TOGETHER = (
    ("sue_section", "sue_quote", "sue_text"),
    ("agency", "agency_can"),
    ("penalty", "penalty_section", "penalty_quote", "penalty_text"),
)
_IN_OUR_WORDS = ("sue_for", "agency_can", "penalty", "complaint_note", "open_point")
_SENTENCES = ("sue_for", "complaint_note", "open_point")

_NAMES_A_SECTION = re.compile(r"\([^()]*\d.*\)")
_IN_QUOTATION_MARKS = re.compile(r'"([^"]+)"')


def load_code_sections(root: Path) -> Table:
    """Return the saved code sections, each checked against its file."""
    listed = _read(root / CODE_FILE, CODE_COLUMNS) if (root / CODE_FILE).is_file() else []
    hosts = load_hosts(root)
    for row in listed:
        where = f"{CODE_FILE}: {row['section']}"
        if row["state"] not in STATES or not row["section"]:
            raise DataError(f"{where}: a row needs a state and a section")
        _check_address(where, row["url"], row["state"], hosts)
        if _a_date(row["read_on"], f"{where} read_on") is None:
            raise DataError(f"{where}: read_on is the day the section was read")
        folder = (TEXT_FOLDER / row["state"].lower() / "code").as_posix()
        path = root / row["text"]
        if not row["text"].startswith(f"{folder}/") or not path.is_file():
            raise DataError(f"{where}: {row['text']!r} is not a file in {folder}")
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != row["sha256"]:
            raise DataError(f"{where}: {row['text']} is not the file whose SHA-256 the row names")
        # The address is the page the section stands on, or a state's page that links to its code.
        places = (row["url"], f"the code that {row['url']} links to,")
        openings = tuple(
            f"{HEADER_MARK}{row['section']}, read from {place} on {row['read_on']}.\n{HEADER_MARK}"
            for place in places
        )
        if not content.decode("utf-8").startswith(openings):
            raise DataError(f"{where}: {row['text']} does not open with its ClinX header")
    order = [(r["state"], r["text"]) for r in listed]
    if order != sorted(set(order)):
        raise DataError(f"{CODE_FILE}: rows are kept in order of state and file, once each")
    kept = {p.relative_to(root).as_posix() for p in (root / TEXT_FOLDER).glob("*/code/*")}
    extra = sorted(kept - {r["text"] for r in listed})
    if extra:
        raise DataError(f"{CODE_FILE}: no row names {', '.join(extra)}")
    return listed


def _entries(cell: str) -> list[str]:
    return cell.split(JOIN) if cell else []


def _saved_words(root: Path, laws: Table, sections: Table) -> dict[str, str]:
    """Return the words of each saved file a quote may stand in, without our own lines."""
    names = [row["text"] for row in sections]
    names += [law[c] for law in laws for c in ("source_text", "more_text") if law[c]]
    saved: dict[str, str] = {}
    for name in names:
        lines = (root / name).read_text(encoding="utf-8").split("\n")
        words = [line for line in lines if not line.startswith(HEADER_MARK)]
        saved[name] = _one_space("\n".join(words))
    return saved


def _check_quotes(row: dict[str, str], saved: dict[str, str]) -> None:
    law = row["law_id"]
    for columns in TOGETHER:
        entries = [_entries(row[column]) for column in columns]
        if len({len(cell) for cell in entries}) != 1 or not all(all(cell) for cell in entries):
            raise DataError(f"{law}: {', '.join(columns)} hold as many entries as each other")
    for kind in ("sue", "penalty"):
        quotes = _entries(row[f"{kind}_quote"])
        for quote, name in zip(quotes, _entries(row[f"{kind}_text"]), strict=True):
            if name not in saved or f"/{law[:2]}/" not in name:
                raise DataError(f"{law}: {kind}_text {name!r} is not a saved text of the state")
            if quote != _one_space(quote) or len(quote) < SHORTEST_QUOTE:
                raise DataError(f"{law}: a {kind}_quote is words from the text, single-spaced")
            if quote not in saved[name]:
                raise DataError(f"{law}: a {kind}_quote is not in {name} word for word")
    of_the_state = [words for name, words in saved.items() if f"/{law[:2]}/" in name]
    for column in _IN_OUR_WORDS:
        for quote in _IN_QUOTATION_MARKS.findall(row[column]):
            if not any(quote in words for words in of_the_state):
                raise DataError(f"{law}: {column} quotes {quote!r}, not in a saved text")


def _check_answers(row: dict[str, str]) -> None:
    law = row["law_id"]
    answers = {row["clinic_can_sue"], row["pharmacy_can_sue"]}
    if not answers <= set(ANSWERS):
        raise DataError(f"{law}: a right to sue is one of {', '.join(ANSWERS)}")
    if answers & {"yes", "no"} and not row["sue_quote"]:
        raise DataError(f"{law}: a yes or a no needs the words that say it")
    if ("yes" in answers) != bool(row["sue_for"]):
        raise DataError(f"{law}: sue_for says what a court may give, where the answer is yes")
    if "not settled" in answers and not row["open_point"]:
        raise DataError(f"{law}: open_point says why the answer is not settled")
    for column in _IN_OUR_WORDS:
        word = JUDGEMENT.search(row[column])
        if word:
            raise DataError(f"{law}: {column} uses {word.group(0)!r}; say what the text says")
    for column in _SENTENCES:
        if row[column] and not row[column].endswith("."):
            raise DataError(f"{law}: {column} is a full sentence")
    for power in _entries(row["agency_can"]):
        if not _NAMES_A_SECTION.search(power):
            raise DataError(f"{law}: agency_can names the section that gives the power")
        if not power.endswith("."):
            raise DataError(f"{law}: agency_can is a full sentence")
    if _a_date(row["read_on"], f"{law} read_on") is None:
        raise DataError(f"{law}: read_on is the day the sections were read")


def _idle_sections(rows: Table, sections: Table) -> list[str]:
    """Return the saved sections that no cell of their state quotes or names."""
    idle = []
    for section in sections:
        own = [r for r in rows if r["law_id"][:2].upper() == section["state"]]
        quoted = {n for r in own for c in ("sue_text", "penalty_text") for n in _entries(r[c])}
        number = section["section"].split("(")[0].split()[-1]
        named = re.compile(rf"(?<![\w.:-]){re.escape(number)}(?![\w:-])")
        cells = [r[c] for r in own for c in ("agency_can", "penalty_section", "open_point")]
        if section["text"] not in quoted and not any(named.search(cell) for cell in cells):
            idle.append(section["text"])
    return idle


def load_who_can_act(root: Path, laws: Table) -> Table:
    """Return who can act on each law after every check; empty where no table is kept."""
    sections = load_code_sections(root)
    if not (root / WHO_FILE).is_file():
        return []
    rows = _read(root / WHO_FILE, WHO_COLUMNS)
    if [r["law_id"] for r in rows] != [r["law_id"] for r in laws]:
        raise DataError(f"{WHO_FILE}: one row for each law, in the order of laws/laws.csv")
    hosts = load_hosts(root)
    saved = _saved_words(root, laws, sections)
    for row in rows:
        law = row["law_id"]
        _check_answers(row)
        _check_quotes(row, saved)
        complaint = [bool(row[c]) for c in ("complaint_to", "complaint_url", "complaint_note")]
        if any(complaint) and not all(complaint):
            raise DataError(f"{law}: a complaint page needs its office, address and note")
        if row["complaint_url"]:
            _check_address(f"{law} complaint_url", row["complaint_url"], law[:2].upper(), hosts)
    idle = _idle_sections(rows, sections)
    if idle:
        raise DataError(f"{CODE_FILE}: no cell quotes or names {', '.join(idle)}")
    return rows
