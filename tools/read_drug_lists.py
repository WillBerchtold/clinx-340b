"""Read the drug lists a filer added to its form, twice, and write both reads sealed.

Usage: python tools/read_drug_lists.py ri-2025-wellone

Needs ``pdftoppm`` from Poppler and ``tesseract`` on the PATH. The first read is the saved
text of the PDF (``filings340b.druglists.parse_pages``). The second is made from pictures of
the pages: each page is drawn at 300 dots per inch, Tesseract reads the characters, and this
script splits each line it read into a name, a cost and a claim count. The second read never
sees the text. The two are then compared line by line, every claim count included.

A line whose cost and count (and NDC, on an NDC line) agree is marked ``text_and_image``. A
line that differs stops the run unless ``SETTLED`` names it with what a further look at the
picture showed; it is then marked ``adjudicated``. Claim counts above 0 and below 6 are taken
out of both reads in memory, before either file is written, and no message prints a count.
"""

from __future__ import annotations

import csv
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

from filings340b.druglists import (
    BLANK,
    DRUG,
    READ_COLUMNS,
    DrugLine,
    LineKey,
    lists_file,
    printed_lines,
    read_file,
    sealed,
    to_csv,
)
from filings340b.load import load_filings
from filings340b.model import Verification

# (filing, list, line) -> what the picture shows where the character read differed.
_POINT = (
    "The character read of the page image gave the cost as 741, without a decimal point. "
    "The image, looked at again, shows 7.41, as the PDF's text has it."
)
SETTLED = {
    ("ri-2025-wellone", "wellpartner", 1452): _POINT,
    ("ri-2025-wellone", "wellpartner", 1557): _POINT,
}

# The dollar sign is often read as S or as the section sign.
_READ = re.compile(
    r"^(?P<label>.*?)[\s|_=~\u2014-]+(?:[sS\u00a7]?\$|[S\u00a7])\s*"
    r"(?P<amount>\(?[\d.,]*\d\)?)\s+(?P<claims>[\d,.]+)$"
)


@dataclass(frozen=True, slots=True)
class Read:
    """One line of a page as the character reader wrote it."""

    page: int
    label: str
    amount: str
    claims: str


def _tool(name: str) -> str:
    found = shutil.which(name)
    if found is None:
        raise SystemExit(f"{name} is not installed")
    return found


def read_page(pdf: Path, page: int, work: Path) -> list[Read]:
    """Draw one page and read its characters; return its list lines from top to bottom."""
    stem = work / f"p{page}"
    # Fixed arguments, no shell; the PDF is passed as data.
    subprocess.run(  # noqa: S603
        [
            *(_tool("pdftoppm"), "-r", "300", "-gray", "-png", "-singlefile"),
            *("-f", str(page), "-l", str(page), str(pdf), str(stem)),
        ],
        check=True,
    )
    subprocess.run(  # noqa: S603
        [
            *(_tool("tesseract"), f"{stem}.png", str(stem), "--psm", "6"),
            *("-c", "preserve_interword_spaces=1", "tsv"),
        ],
        check=True,
        capture_output=True,
        env={**os.environ, "OMP_THREAD_LIMIT": "1"},
    )
    words: dict[tuple[str, str, str], list[dict[str, str]]] = {}
    with Path(f"{stem}.tsv").open(newline="", encoding="utf-8") as handle:
        for word in csv.DictReader(handle, delimiter="\t", quoting=csv.QUOTE_NONE):
            if word["level"] == "5" and word["text"].strip():
                key = (word["block_num"], word["par_num"], word["line_num"])
                words.setdefault(key, []).append(word)
    printed = sorted(
        (min(int(w["top"]) for w in line), " ".join(w["text"] for w in line))
        for line in words.values()
    )
    out = []
    for _, text in printed:
        found = _READ.match(text)
        if found:
            out.append(Read(page, found["label"].strip(), found["amount"], found["claims"]))
        elif text.strip() == BLANK:
            out.append(Read(page, BLANK, "", ""))
    return out


def _squeeze(text: str) -> str:
    return "".join(text.split())


def compare(
    filing_id: str, lines: Sequence[DrugLine], reads: Sequence[Read]
) -> tuple[list[DrugLine], list[LineKey]]:
    """Mark each line by what the second read says; return them and the names that differ."""
    by_page = {
        page: ([x for x in lines if x.page == page], [r for r in reads if r.page == page])
        for page in sorted({x.page for x in lines})
    }
    marked: list[DrugLine] = []
    names: list[LineKey] = []
    for page, (first, second) in by_page.items():
        if len(first) != len(second):
            raise SystemExit(f"page {page}: {len(first)} lines in the text, {len(second)} read")
        for line, read in zip(first, second, strict=True):
            differs = [
                what
                for what, text, seen in (
                    ("cost", line.amount_as_filed, read.amount),
                    ("claims", line.claims_as_filed, read.claims),
                )
                if text != seen
            ]
            if _squeeze(line.label_as_filed) != _squeeze(read.label):
                if line.row_kind == DRUG:
                    names.append(line.key)
                else:
                    differs.append("label")
            note = SETTLED.get((filing_id, *line.key), "")
            if differs and not (differs == ["cost"] and note):
                raise SystemExit(f"{line.list_key} line {line.line}: {', '.join(differs)} differ")
            if note and not differs:
                raise SystemExit(f"{line.list_key} line {line.line}: settled, but the reads agree")
            mark = Verification.ADJUDICATED if differs else Verification.TEXT_AND_IMAGE
            marked.append(replace(line, verification=mark.value, note=note))
    return marked, names


def main() -> int:
    """Run from the command line."""
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    root = Path.cwd()
    (filing,) = load_filings(root, only=sys.argv[1])
    target = lists_file(root, filing)
    if not target.exists():
        # The reader finds the pages from the filing's meta file once the list file exists.
        target.write_text(to_csv(()), encoding="utf-8")
    lines = printed_lines(root, filing)
    pdf = root / "sources" / filing.meta.state.lower() / str(filing.meta.reporting_year)
    pages = sorted({line.page for line in lines})
    with tempfile.TemporaryDirectory() as work, ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [pool.submit(read_page, pdf / filing.source.file_name, p, Path(work)) for p in pages]
        reads = [read for job in jobs for read in job.result()]
    marked, names = compare(filing.meta.filing_id, lines, reads)
    out = sealed(marked)
    target.write_text(to_csv(out), encoding="utf-8")
    with read_file(root, filing).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(READ_COLUMNS)
        for line, read in zip(out, reads, strict=True):
            claims = "" if line.claims_withheld else read.claims
            writer.writerow(
                (
                    *(line.page, line.list_key, line.line, read.label, read.amount),
                    *(claims, line.claims_withheld),
                )
            )
    settled = sum(1 for line in out if line.note)
    print(
        f"{len(out)} lines, both reads compared: {len(out) - settled} agree, {settled} settled; "
        f"{len(names)} drug names read with another character; "
        f"{sum(1 for line in out if line.claims_withheld)} counts withheld"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
