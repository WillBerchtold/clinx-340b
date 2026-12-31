"""Per-drug lists a filer added to its form, kept apart from the form's own rows.

One Rhode Island filing carries two lists behind its Schedule G: a line for each drug with a
cost and a claim count, and under it a line for each NDC of that drug. The lists are detail
behind figures the form already prints, and each drug is on them twice (once as a drug, once
as its NDCs), so they are a table of their own, ``data/drug_lists.csv``. No sum, measure or
comparison of the form's rows reads them.

The small-number rule of ``smallcounts.py`` applies, in a form that suits two levels:

* a line whose count is above 0 and below 6 is withheld (``fewer_than_6``);
* a drug line of 6 or more is withheld (``beside_small``) whenever an NDC line under it is,
  because the drug's count less its other NDC lines would give the small one away. This does
  not depend on what the small counts are, so the mark itself gives nothing away.

The committed files hold no withheld count. The page text the lists were read from is the
State's public record, so the text check reads each count there again, compares it, and works
the marks out afresh; it never writes one down or prints one.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path

from filings340b.errors import DataError
from filings340b.model import PUBLISHABLE, Attachment, Filing, Verification
from filings340b.money import parse_amount, parse_count, plain
from filings340b.smallcounts import (
    BESIDE_SMALL,
    FEWER_THAN,
    SMALL_HIGHEST,
    SMALL_LIMIT,
    SMALL_LOWEST,
    is_small,
)
from filings340b.textcheck import Problem, page_texts, text_file_for

TABLE = "drug_lists.csv"
DRUG, NDC, TOTAL = "drug", "ndc", "total"
KINDS = frozenset({DRUG, NDC, TOTAL})
# What the filer's own program printed for a line with no drug name and no NDC.
BLANK = "(blank)"

COLUMNS = (
    "list",
    "line",
    "row_kind",
    "label_as_filed",
    "amount_as_filed",
    "claims_as_filed",
    "claims_withheld",
    "page",
    "verification",
    "note",
)
READ_COLUMNS = ("page", "list", "line", "label", "amount", "claims", "claims_withheld")
PUBLISHED_COLUMNS = [
    "filing_id",
    "list",
    "list_title_as_filed",
    "line",
    "row_kind",
    "label_as_filed",
    "drug_name_as_filed",
    "amount_as_filed",
    "amount",
    "unit",
    "claims_as_filed",
    "claims",
    "claims_withheld",
    "page",
    "verification",
    "note",
]

_TITLE = re.compile(r"^Tab G Supplemental Detail \((\w+) Contract\)$")
_HEADING = re.compile(r"^Prescription Drug Name/NDIC Number\s+Drug Cost\s+Claim Count$")
_LINE = re.compile(r"^(?P<label>.*?\S)\s+\$\s*(?P<amount>\(?[\d,]+\.\d\d\)?)\s+(?P<claims>[\d,]+)$")
_NDC = re.compile(r"^(?:\d{11}|\d{5}-\d{4}-\d{2})$")

LineKey = tuple[str, int]


@dataclass(frozen=True, slots=True)
class DrugLine:
    """One printed line of a list."""

    list_key: str
    line: int
    row_kind: str
    label_as_filed: str
    amount_as_filed: str
    claims_as_filed: str
    page: int
    claims_withheld: str = ""
    verification: str = Verification.UNVERIFIED.value
    note: str = ""

    @property
    def key(self) -> LineKey:
        """The list and the line's place in it."""
        return (self.list_key, self.line)

    @property
    def amount(self) -> Decimal | None:
        """The drug cost, negative where the page prints it in parentheses."""
        return parse_amount(self.amount_as_filed)

    @property
    def claims(self) -> int | None:
        """The claim count, or None where the line prints none or it is withheld."""
        return parse_count(self.claims_as_filed)


def title_of(list_key: str) -> str:
    """Return the title the pages of a list print."""
    return f"Tab G Supplemental Detail ({list_key.capitalize()} Contract)"


def _kind(label: str, previous: str) -> str:
    if label.startswith("Grand Total"):
        return TOTAL
    if _NDC.match(label) or (label == BLANK and previous == BLANK):
        return NDC
    return DRUG


def parse_pages(pages: Sequence[str], first: int, last: int, filer: str) -> tuple[DrugLine, ...]:
    """Read every printed line of the lists from the page text, in printed order.

    Every line of every page must be the filer's name, the list's title, the column heading
    or a line of the list. Anything else stops the read, so no line is passed over.
    """
    out: list[DrugLine] = []
    for number in range(first, last + 1):
        printed = [line.strip() for line in pages[number - 1].splitlines() if line.strip()]
        title = _TITLE.match(printed[1]) if len(printed) > 2 else None
        if title is None or printed[0] != filer or not _HEADING.match(printed[2]):
            raise DataError(f"page {number}: not the heading of a drug list")
        list_key = title.group(1).lower()
        for text in printed[3:]:
            before = out[-1] if out and out[-1].list_key == list_key else None
            found = _LINE.match(text)
            if found is None and text != BLANK:
                raise DataError(f"page {number}: a line that does not read as a drug list line")
            label = found["label"] if found else text
            out.append(
                DrugLine(
                    list_key=list_key,
                    line=before.line + 1 if before else 1,
                    row_kind=_kind(label, before.label_as_filed if before else ""),
                    label_as_filed=label,
                    amount_as_filed=found["amount"] if found else "",
                    claims_as_filed=found["claims"] if found else "",
                    page=number,
                )
            )
    return tuple(out)


def groups(lines: Iterable[DrugLine]) -> list[tuple[DrugLine, tuple[DrugLine, ...]]]:
    """Return each drug line with the NDC lines printed under it."""
    out: list[tuple[DrugLine, list[DrugLine]]] = []
    for line in lines:
        if line.row_kind == DRUG:
            out.append((line, []))
        elif line.row_kind == NDC:
            if not out or out[-1][0].list_key != line.list_key:
                raise DataError(f"{line.list_key} line {line.line}: an NDC line under no drug line")
            out[-1][1].append(line)
    return [(drug, tuple(under)) for drug, under in out]


def withheld_lines(lines: Sequence[DrugLine]) -> dict[LineKey, str]:
    """Return line -> reason for every count that is not published (the counts must be known)."""
    out: dict[LineKey, str] = {}
    for drug, under in groups(lines):
        small = [n for n in under if is_small(n.claims)]
        out.update({n.key: FEWER_THAN for n in small})
        if is_small(drug.claims):
            out[drug.key] = FEWER_THAN
        elif small:
            out[drug.key] = BESIDE_SMALL
    if any(is_small(line.claims) for line in lines if line.row_kind == TOTAL):
        raise DataError("a list's total has a small claim count; a person must decide")
    return out


def sealed(lines: Sequence[DrugLine]) -> tuple[DrugLine, ...]:
    """Return the lines with every withheld count taken out and the reason in its place."""
    reasons = withheld_lines(lines)
    return tuple(
        replace(line, claims_as_filed="", claims_withheld=reasons[line.key])
        if line.key in reasons
        else line
        for line in lines
    )


def _own_total(lines: Iterable[DrugLine], list_key: str) -> int | None:
    """Return the claim count a list prints for itself."""
    for line in lines:
        if (
            line.list_key == list_key
            and line.row_kind == TOTAL
            and line.label_as_filed.casefold()
            in {"grand total", f"grand total - {list_key}".casefold()}
        ):
            return line.claims
    return None


def recoverable(lines: Sequence[DrugLine]) -> list[LineKey]:
    """Name every small count a reader of the published lines could work out exactly.

    The reader knows each printed count, each mark and the list's printed total, and that a
    drug's count is the sum of its NDC lines. For each drug the withheld NDC lines add up to
    something between a lowest and a highest value; the list's total narrows both. A count is
    recoverable when only one number is left for it.
    """
    found: list[LineKey] = []
    for list_key in dict.fromkeys(line.list_key for line in lines):
        own = [line for line in lines if line.list_key == list_key]
        ranges: list[tuple[DrugLine, tuple[DrugLine, ...], int, int]] = []
        shown = 0
        for drug, under in groups(own):
            hidden = tuple(n for n in under if n.claims_withheld)
            seen = sum(n.claims or 0 for n in under)
            shown += seen
            if not hidden:
                continue
            low, high = len(hidden) * SMALL_LOWEST, len(hidden) * SMALL_HIGHEST
            if drug.claims_withheld == FEWER_THAN:
                high = min(high, SMALL_HIGHEST - seen)
            elif drug.claims_withheld == BESIDE_SMALL:
                low = max(low, SMALL_LIMIT - seen)
            else:
                low = high = (drug.claims or 0) - seen
            ranges.append((drug, hidden, low, high))
        total = _own_total(own, list_key)
        lowest, highest = sum(r[2] for r in ranges), sum(r[3] for r in ranges)
        for drug, hidden, start, end in ranges:
            low, high = start, end
            if total is not None:
                rest = total - shown
                low = max(low, rest - (highest - end))
                high = min(high, rest - (lowest - start))
            others = len(hidden) - 1
            least = max(SMALL_LOWEST, low - others * SMALL_HIGHEST)
            most = min(SMALL_HIGHEST, high - others * SMALL_LOWEST)
            if least >= most:
                found.extend(n.key for n in hidden)
            if drug.claims_withheld == FEWER_THAN and low >= high:
                found.append(drug.key)
    return found


def lists_file(root: Path, filing: Filing) -> Path:
    """Return where the first read of a filing's lists is kept."""
    folder = root / "transcriptions" / filing.meta.state.lower() / str(filing.meta.reporting_year)
    return folder / f"{filing.meta.filing_id}.drug-lists.csv"


def read_file(root: Path, filing: Filing) -> Path:
    """Return where the second read (from the page images) is kept."""
    folder = root / "verification" / filing.meta.state.lower() / str(filing.meta.reporting_year)
    return folder / f"{filing.meta.filing_id}.drug-lists.image-read.csv"


def attachment_of(root: Path, filing: Filing) -> Attachment | None:
    """Return the attached pages the lists stand on, or None when the filing has no list file."""
    if not lists_file(root, filing).exists():
        return None
    for attachment in filing.meta.attachments:
        if attachment.kind == "supplemental_detail" and attachment.document is None:
            return attachment
    raise DataError(f"{filing.meta.filing_id}: a drug list file and no supplemental_detail pages")


def _table(path: Path, columns: tuple[str, ...]) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != columns:
            raise DataError(f"{path.name}: columns must be exactly {', '.join(columns)}")
        return list(reader)


def _check_marks(where: str, lines: Sequence[DrugLine]) -> None:
    """Refuse a file that shows a small count, or whose marks leave one to be worked out."""
    for line in lines:
        at = f"{where} {line.list_key} line {line.line}"
        if is_small(line.claims):
            raise DataError(f"{at}: a claim count the small-number rule covers is not withheld")
        if line.claims_withheld not in {"", FEWER_THAN, BESIDE_SMALL}:
            raise DataError(f"{at}: not a reason for withholding a count")
        if line.claims_withheld and line.claims_as_filed:
            raise DataError(f"{at}: a withheld claim count must leave claims_as_filed empty")
        if line.row_kind == TOTAL and line.claims_withheld:
            raise DataError(f"{at}: a total is never withheld here; a person must decide")
    for drug, under in groups(lines):
        if bool(drug.claims_withheld) != any(n.claims_withheld for n in under):
            raise DataError(
                f"{where} {drug.list_key} line {drug.line}: a drug line is withheld when, and "
                "only when, an NDC line under it is"
            )
    open_keys = recoverable(lines)
    if open_keys:
        raise DataError(
            f"{where} {open_keys[0][0]} line {open_keys[0][1]}: the withheld count could be "
            "worked out from the lines beside it; a person must decide"
        )


def load_lists(root: Path, filing: Filing) -> tuple[DrugLine, ...]:
    """Read and check the committed lists of one filing; empty when it has none."""
    attachment = attachment_of(root, filing)
    if attachment is None:
        return ()
    fid = filing.meta.filing_id
    out: list[DrugLine] = []
    for record in _table(lists_file(root, filing), COLUMNS):
        where = f"{fid} {record['list']} line {record['line']}"
        try:
            line = DrugLine(
                list_key=record["list"],
                line=int(record["line"]),
                row_kind=record["row_kind"],
                label_as_filed=record["label_as_filed"],
                amount_as_filed=record["amount_as_filed"],
                claims_as_filed=record["claims_as_filed"],
                page=int(record["page"]),
                claims_withheld=record["claims_withheld"],
                verification=Verification(record["verification"]).value,
                note=record["note"],
            )
            _ = (line.amount, line.claims)
        except ValueError as error:
            raise DataError(f"{where}: a cell does not read as the column says") from error
        if line.row_kind not in KINDS:
            raise DataError(f"{where}: unknown row_kind {line.row_kind!r}")
        if not attachment.covers(line.page):
            raise DataError(f"{where}: page {line.page} is not one of the attached pages")
        if line.verification not in PUBLISHABLE:
            raise DataError(f"{where}: not verified against the filing, so it cannot be published")
        if line.verification == Verification.ADJUDICATED and not line.note.strip():
            raise DataError(f"{where}: an adjudicated line must say why in its note")
        before = out[-1] if out and out[-1].list_key == line.list_key else None
        if line.line != (before.line + 1 if before else 1):
            raise DataError(f"{where}: the lines of a list must be numbered in order from 1")
        out.append(line)
    _check_marks(fid, out)
    return tuple(out)


def to_csv(lines: Iterable[DrugLine]) -> str:
    """Write lines in the layout of the committed file."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(COLUMNS)
    for line in lines:
        writer.writerow(
            [
                line.list_key,
                line.line,
                line.row_kind,
                line.label_as_filed,
                line.amount_as_filed,
                line.claims_as_filed,
                line.claims_withheld,
                line.page,
                line.verification,
                line.note,
            ]
        )
    return buffer.getvalue()


def published(root: Path, filings: Iterable[Filing]) -> list[dict[str, str]]:
    """Return the rows of ``data/drug_lists.csv``."""
    out: list[dict[str, str]] = []
    for filing in filings:
        drug = ""
        for line in load_lists(root, filing):
            if line.row_kind != NDC:
                drug = line.label_as_filed if line.row_kind == DRUG else ""
            out.append(
                {
                    "filing_id": filing.meta.filing_id,
                    "list": line.list_key,
                    "list_title_as_filed": title_of(line.list_key),
                    "line": str(line.line),
                    "row_kind": line.row_kind,
                    "label_as_filed": line.label_as_filed,
                    "drug_name_as_filed": drug,
                    "amount_as_filed": line.amount_as_filed,
                    "amount": plain(line.amount),
                    "unit": "usd",
                    "claims_as_filed": line.claims_as_filed,
                    "claims": "" if line.claims is None else str(line.claims),
                    "claims_withheld": line.claims_withheld,
                    "page": str(line.page),
                    "verification": line.verification,
                    "note": line.note,
                }
            )
    return out


def printed_lines(root: Path, filing: Filing) -> tuple[DrugLine, ...]:
    """Read the lists afresh from the saved page text, every count included."""
    attachment = attachment_of(root, filing)
    if attachment is None:
        return ()
    pages = page_texts(text_file_for(root, filing))
    filer = re.sub(r"\s*\([A-Z]\)$", "", filing.meta.name_as_filed)
    return parse_pages(pages, attachment.first_page, attachment.last_page, filer)


def check_text(root: Path, filing: Filing) -> list[Problem]:
    """Compare the committed lists, line for line, with the page text they were read from.

    A withheld count is compared too: the marks are worked out again from the counts the page
    prints and must be the committed ones. No message holds a count.
    """
    committed = load_lists(root, filing)
    if not committed:
        return []
    fid = filing.meta.filing_id
    printed = printed_lines(root, filing)
    if len(printed) != len(committed):
        detail = f"the pages print {len(printed)} drug list lines and the file has {len(committed)}"
        return [Problem(fid, 0, True, detail)]
    problems: list[Problem] = []
    for want, have in zip(sealed(printed), committed, strict=True):
        differing = [
            name
            for name in (
                "list_key",
                "line",
                "row_kind",
                "label_as_filed",
                "amount_as_filed",
                "claims_as_filed",
                "claims_withheld",
                "page",
            )
            if getattr(want, name) != getattr(have, name)
        ]
        if differing:
            detail = f"{want.list_key} line {want.line}: {', '.join(differing)} not as printed"
            problems.append(Problem(fid, want.page, True, detail))
    for drug, under in groups(printed):
        if drug.claims != (sum(n.claims or 0 for n in under) if drug.claims_as_filed else None):
            detail = (
                f"{drug.list_key} line {drug.line}: the claim counts of its NDC lines add up "
                "to something else"
            )
            problems.append(Problem(fid, drug.page, True, detail))
    return problems


@dataclass(frozen=True, slots=True)
class Sums:
    """What the lines of one list add up to."""

    drug_cost: Decimal
    ndc_cost: Decimal
    drug_claims: int
    ndc_claims: int


def sums_of(lines: Iterable[DrugLine], list_key: str) -> Sums:
    """Add up a list's drug lines and its NDC lines (the counts must be known)."""
    own = [line for line in lines if line.list_key == list_key]

    def cost(kind: str) -> Decimal:
        return sum((line.amount or Decimal(0) for line in own if line.row_kind == kind), Decimal(0))

    def claims(kind: str) -> int:
        return sum(line.claims or 0 for line in own if line.row_kind == kind)

    return Sums(cost(DRUG), cost(NDC), claims(DRUG), claims(NDC))


def read_differences(root: Path, filing: Filing) -> tuple[list[str], list[LineKey]]:
    """Compare the committed lists with the second read.

    Returns the lines whose cost, claim count, page, mark or NDC differ and are not settled as
    ``adjudicated``, and the drug lines whose name was read with another character. A withheld
    count is empty in both files and is not compared here.
    """
    lines = load_lists(root, filing)
    if not lines:
        return [], []
    reads: Mapping[LineKey, dict[str, str]] = {
        (r["list"], int(r["line"])): r for r in _table(read_file(root, filing), READ_COLUMNS)
    }
    found = [f"{k[0]} line {k[1]}: only in the second read" for k in reads.keys() - _keys(lines)]
    names: list[LineKey] = []
    for line in lines:
        read = reads.get(line.key)
        at = f"{line.list_key} line {line.line}"
        if read is None:
            found.append(f"{at}: not in the second read")
            continue
        same = (read["amount"], read["claims"], read["claims_withheld"], read["page"]) == (
            line.amount_as_filed,
            line.claims_as_filed,
            line.claims_withheld,
            str(line.page),
        )
        if "".join(read["label"].split()) != "".join(line.label_as_filed.split()):
            if line.row_kind == DRUG:
                names.append(line.key)
            else:
                same = False
        if not same and line.verification != Verification.ADJUDICATED:
            found.append(f"{at}: the second read differs")
    return found, names


def _keys(lines: Iterable[DrugLine]) -> set[LineKey]:
    return {line.key for line in lines}
