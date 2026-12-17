"""Check once a month that each law's text still reads as it did when its summary was written.

In plain words: every row of ``laws/laws.csv`` rests on the text of an official page, saved
under ``sources/laws/``. This tool asks for each page again, turns it into text by the same
rules as ``tools/save_law_text.py``, and compares the law's own words with the saved text.
It records, in ``laws/checked.csv``, the day each law's text was last found the same.

It never edits a summary, a quote or any other column of the laws table. When something needs
a person, it writes one issue (title, body) for the workflow to open, update or close:

- the law's text changed: the issue names the law and the sentences that may rest on the
  changed words;
- the page is gone (the site answers 404 or 410), or moved to a new address;
- a date written in a summary, limits or enforcement sentence passes within 45 days;
- a law the machine can read was not confirmed in the last 45 days (it could not be read).

How it behaves towards a site:

- It reads the site's robots.txt first, under its own name, and obeys it. A site whose
  robots.txt answers 401 or 403 is not asked again. The law is then left to a person, who opens
  the page in a browser and saves it; ``--from-file`` records that hand check.
- It gives its name on every request, ``ClinX Open Data Reader``, with the address of the page
  that explains how ClinX reads public files. It never calls itself a browser.
- It waits at least three seconds between requests to one site (longer if robots.txt asks).
- It follows a redirect itself, after checking robots.txt for the new address. A site that
  answers with a check for robots, or refuses the page (401, 403, 429), is not asked again.

Only the law's words are compared, not the page around them. For a page that carries a
site's menus, dates or render times, ``laws/text-bounds.csv`` gives the words where the law
starts and the first words after it ends. A page without bounds is compared whole.

Run it:   uv run python tools/check_laws.py
Options:  --only LAW[,LAW] (some laws), --offline FOLDER (pages named by law id, for tests),
          --today YYYY-MM-DD, --summary FILE (what the monthly workflow reads),
          --law LAW --from-file PAGE (a page a person saved from a browser: a hand check;
          for a scan, add --misreadings-only once the differences shown are misread letters).
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import difflib
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from filings340b.laws import (
    CHECKED_COLUMNS,
    CHECKED_FILE,
    LAWS_FILE,
    law_part,
    load_bounds,
    load_checked,
    load_laws,
)

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent
sys.path.insert(0, str(TOOLS))

from save_law_text import CLIENT, page_text  # noqa: E402

PAUSE_SECONDS = 3.0
TIMEOUT_SECONDS = 60
NOTICE_DAYS = 45
MOST_REDIRECTS = 5
SHOWN_AT_MOST = 12
ISSUE_TITLE = "Law check: sentences to look at"

UNCHANGED = "unchanged"
PAGE_ONLY = "page changed, law text the same"
TEXT_CHANGED = "law text changed"
GONE = "page gone"
MOVED = "page moved"
UNREAD = "could not be read"
PERSON = "needs a person"
CONFIRMED = (UNCHANGED, PAGE_ONLY)

_MONTHS = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]  # fmt: skip
A_DATE = re.compile(rf"\b({'|'.join(_MONTHS)}) (\d{{1,2}}), (\d{{4}})\b")
SENTENCE_END = re.compile(r"(?<=[.;])\s+(?=[A-Z(])")
WORD = re.compile(r"[a-z0-9]{5,}")
SENTENCE_COLUMNS = ("summary", "limits", "enforcement")


class NotReadError(Exception):
    """The page could not be read this time. The message says why, in plain words."""


class LeftToPersonError(Exception):
    """The site bars or refuses automated reads: a person opens the page."""


class GoneError(Exception):
    """The site says the page is not there (404 or 410)."""


@dataclass
class Reply:
    """A page as it came back: its bytes, and the address it ended at if it moved for good."""

    body: bytes
    moved_to: str = ""


class Robots:
    """A site's robots.txt rules for this tool, read the way the major search engines read them.

    The group for this tool's name is used if there is one, else the group for every agent.
    The longest matching rule wins, and an allow rule wins a tie. ``*`` stands for any run of
    characters and a final ``$`` for the end of the address. (Python's own reader does not
    understand ``*``, so a rule such as ``Disallow: /laws/*/download`` would be missed.)
    """

    def __init__(self, text: str) -> None:
        """Read the rules from the text of a robots.txt file."""
        groups: list[tuple[list[str], list[tuple[bool, str]], list[float]]] = []
        current: tuple[list[str], list[tuple[bool, str]], list[float]] | None = None
        last_was_agent = False
        for raw in text.lstrip("\ufeff").splitlines():
            line = raw.split("#", 1)[0].strip()
            name, _, value = line.partition(":")
            name, value = name.strip().lower(), value.strip()
            if name == "user-agent":
                if current is None or not last_was_agent:
                    current = ([], [], [])
                    groups.append(current)
                current[0].append(value.lower())
                last_was_agent = True
                continue
            if current is None or name not in ("allow", "disallow", "crawl-delay"):
                continue
            last_was_agent = False
            if name == "crawl-delay":
                with contextlib.suppress(ValueError):
                    current[2].append(float(value))
            elif value:
                current[1].append((name == "allow", value))
        me = CLIENT.lower()
        own = [g for g in groups if any(a not in ("", "*") and a in me for a in g[0])]
        chosen = own or [g for g in groups if "*" in g[0]]
        self.rules = [rule for group in chosen for rule in group[1]]
        delays = [delay for group in chosen for delay in group[2]]
        self.delay = max(delays) if delays else None

    @staticmethod
    def _matches(pattern: str, path: str) -> bool:
        anchored = pattern.endswith("$")
        body = re.escape(pattern.rstrip("$")).replace(r"\*", ".*")
        return re.match(body + ("$" if anchored else ""), path) is not None

    def allows(self, url: str) -> bool:
        """Say whether this tool may ask for the address."""
        parts = urllib.parse.urlsplit(url)
        path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        best: tuple[int, bool] | None = None
        for allow, pattern in self.rules:
            if self._matches(pattern, path) or self._matches(pattern, urllib.parse.unquote(path)):
                found = (len(pattern), allow)
                if best is None or found > best:
                    best = found
        return best is None or best[1]


@dataclass
class Site:
    """What is known about one site during a run."""

    robots: Robots | None = None
    barred: str = ""
    delay: float = PAUSE_SECONDS
    last: float = field(default=0.0)


def _tool(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise SystemExit(f"{name} is not installed")
    return path


SYSTEM_BUNDLE = Path("/etc/ssl/certs/ca-certificates.crt")


def _bundle(certs: Path) -> list[str]:
    """Add the daily watch's public intermediate certificates to the system's, where it has a file.

    Some state servers leave out the certificate that links theirs to a trusted root
    (watch/certs/README.md). The check of a site's certificate is never switched off.
    """
    extra = sorted(p for p in certs.glob("*") if p.suffix.lower() in (".pem", ".crt", ".cer"))
    if not extra or not SYSTEM_BUNDLE.is_file():
        return []
    joined = Path(tempfile.mkdtemp()) / "bundle.pem"
    joined.write_bytes(SYSTEM_BUNDLE.read_bytes() + b"".join(p.read_bytes() for p in extra))
    return ["--cacert", str(joined)]


def _status(head: str, body: bytes) -> tuple[int, dict[str, str], bytes]:
    """Read the status and headers curl wrote, from the last answer it got."""
    blocks = [b for b in head.replace("\r\n", "\n").split("\n\n") if b.strip()]
    lines = blocks[-1].splitlines() if blocks else ["HTTP/1.1 000"]
    status = int(lines[0].split()[1]) if len(lines[0].split()) > 1 else 0
    headers: dict[str, str] = {}
    for line in lines[1:]:
        name, _, value = line.partition(":")
        headers[name.strip().lower()] = value.strip()
    return status, headers, body


def _quoted(address: str) -> str:
    """Percent-encode spaces and other unsafe marks, keeping what is already encoded."""
    return urllib.parse.quote(address.strip(), safe=":/?#[]@!$&'()*+,;=%~")


class Fetcher:
    """Asks sites for pages politely, or reads saved pages from a folder when testing."""

    def __init__(self, offline: Path | None = None, pause: float = PAUSE_SECONDS) -> None:
        """Read from the sites, or from `offline`, a folder of pages named by law id."""
        self.offline = offline
        self.pause = pause
        self.sites: dict[str, Site] = {}
        self.bundle = _bundle(ROOT / "watch" / "certs")

    def _ask(self, url: str) -> tuple[int, dict[str, str], bytes]:
        host = urllib.parse.urlsplit(url).hostname or ""
        site = self.sites.setdefault(host, Site(delay=self.pause))
        wait = site.last + site.delay - time.monotonic()
        if site.last and wait > 0:
            time.sleep(wait)
        site.last = time.monotonic()
        with tempfile.TemporaryDirectory() as folder:
            head, body = Path(folder) / "head", Path(folder) / "body"
            # The same client as the save tool: curl, under the tool's own name. It does not
            # follow redirects (this tool does, after reading robots.txt), and it undoes the
            # compression a site may send, as a browser does.
            command = [_tool("curl"), "-sS", "--compressed", "--max-time", str(TIMEOUT_SECONDS),
                       "-A", CLIENT, "-H", "Accept: */*", "-D", str(head), "-o", str(body),
                       *self.bundle, url]  # fmt: skip
            done = subprocess.run(command, check=False, capture_output=True, text=True)  # noqa: S603
            if done.returncode != 0:
                why = done.stderr.strip().removeprefix("curl: ") or f"curl exit {done.returncode}"
                raise NotReadError(f"no answer from {host} ({why})")
            return _status(head.read_text(encoding="latin-1"), body.read_bytes())

    def _robots(self, url: str) -> None:
        """Read the site's robots.txt once, and stop if it bars this address."""
        parts = urllib.parse.urlsplit(url)
        host = parts.hostname or ""
        site = self.sites.setdefault(host, Site(delay=self.pause))
        if site.barred:
            raise LeftToPersonError(site.barred)
        if site.robots is None:
            status, headers, body = self._ask(f"https://{parts.netloc}/robots.txt")
            hops = 0
            while status in (301, 302, 303, 307, 308) and headers.get("location") and hops < 5:
                # A robots.txt that redirects is read where it leads (RFC 9309).
                hops += 1
                target = urllib.parse.urljoin(
                    f"https://{parts.netloc}/robots.txt", _quoted(headers["location"])
                )
                if not target.startswith("https://"):
                    break
                status, headers, body = self._ask(target)
            if status in (401, 403):
                site.barred = f"{host} refused its robots.txt ({status}); not asked again"
                raise LeftToPersonError(site.barred)
            if status >= 500:
                raise NotReadError(f"{host} answered {status} for its robots.txt")
            robots = Robots(body.decode("utf-8", "replace") if status == 200 else "")
            site.robots = robots
            if robots.delay is not None:
                site.delay = max(self.pause, robots.delay)
        if not site.robots.allows(url):
            raise LeftToPersonError(f"robots.txt on {host} bars automated reads of this page")

    def get(self, law: str, url: str) -> Reply:
        """Give the page, following redirects itself, or raise saying why it was not read."""
        if self.offline is not None:
            return self._saved(law)
        address = url
        moved_to = ""
        for _ in range(MOST_REDIRECTS):
            self._robots(address)
            status, headers, body = self._ask(address)
            host = urllib.parse.urlsplit(address).hostname or ""
            if headers.get("cf-mitigated", "").lower() == "challenge" or (
                status in (403, 429, 503)
                and any(s in body[:4000].decode("utf-8", "replace").lower()
                        for s in ("captcha", "just a moment", "are you a robot"))
            ):  # fmt: skip
                self.sites[host].barred = f"{host} answered with a check for robots; left alone"
                raise LeftToPersonError(self.sites[host].barred)
            if status in (401, 403, 429):
                self.sites[host].barred = f"{host} refused the page ({status}); not asked again"
                raise LeftToPersonError(self.sites[host].barred)
            if status in (301, 302, 303, 307, 308) and headers.get("location"):
                target = urllib.parse.urljoin(address, _quoted(headers["location"]))
                if not target.startswith("https://"):
                    raise NotReadError(
                        f"the page redirects to an address that is not https: {target}"
                    )
                if status in (301, 308):
                    moved_to = target
                address = target
                continue
            if status in (404, 410):
                raise GoneError(f"{host} answered {status}")
            if status != 200:
                raise NotReadError(f"{host} answered {status}")
            return Reply(body, moved_to)
        raise NotReadError("too many redirects")

    def _saved(self, law: str) -> Reply:
        assert self.offline is not None  # noqa: S101 - only called when testing offline
        moved = self.offline / f"{law}.moved"
        for suffix, error in (
            (".gone", GoneError),
            (".barred", LeftToPersonError),
            (".unread", NotReadError),
        ):
            if (self.offline / f"{law}{suffix}").exists():
                raise error(f"test page marked {suffix[1:]}")
        found = [
            p
            for p in sorted(self.offline.glob(f"{law}.*"))
            if p.suffix in (".html", ".pdf", ".txt")
        ]
        if not found:
            raise NotReadError("no saved page for it in the offline folder")
        return Reply(found[0].read_bytes(), moved.read_text().strip() if moved.exists() else "")


# ---------------------------------------------------------------- comparing


def _texts(page: Path, form: str) -> list[str]:
    """Every way the save tool could have read this page: a PDF in layout and in reading order."""
    if form == "pdf":
        return [page_text(page)[1], page_text(page, flow=True)[1]]
    return [page_text(page)[1]]


@dataclass
class Compared:
    """The result of one comparison, with the lines that differ in the law's words."""

    result: str
    removed: list[str] = field(default_factory=list)
    added: list[str] = field(default_factory=list)


def _lines(words: str) -> list[str]:
    return re.split(r"(?<=[.;:]) (?=[(\"A-Z])", words)


def compare(saved: str, digest: str, fresh: list[str], bounds: tuple[str, str] | None) -> Compared:
    """Compare a fresh text (in each of its readings) with the saved text of the law."""
    if any(hashlib.sha256(text.encode("utf-8")).hexdigest() == digest for text in fresh):
        return Compared(UNCHANGED)
    starts, ends = bounds or ("", "")
    old = law_part(saved, starts, ends) or ""
    best: Compared | None = None
    for text in fresh:
        new = law_part(text, starts, ends)
        if new is not None and new == old:
            return Compared(PAGE_ONLY)
        old_lines, new_lines = _lines(old), _lines(new or "")
        matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False)
        removed: list[str] = []
        added: list[str] = []
        for tag, a1, a2, b1, b2 in matcher.get_opcodes():
            if tag != "equal":
                removed += old_lines[a1:a2]
                added += new_lines[b1:b2]
        if new is None:
            removed = ["(the words where the law starts or ends are no longer on the page)"]
        found = Compared(TEXT_CHANGED, removed, added)
        if best is None or len(found.removed) + len(found.added) < len(best.removed) + len(
            best.added
        ):
            best = found
    assert best is not None  # noqa: S101 - fresh always holds at least one reading
    return best


def sentences(row: dict[str, str]) -> list[tuple[str, str]]:
    """Return the row's sentences a reader sees, each with the column it is in."""
    out: list[tuple[str, str]] = []
    for column in SENTENCE_COLUMNS:
        out += [(column, s) for s in SENTENCE_END.split(row[column]) if s.strip()]
    return out


def resting_on(row: dict[str, str], changed: list[str]) -> list[tuple[str, str]]:
    """Return the sentences sharing words with the changed lines; all of them if none does."""
    words = set(WORD.findall(" ".join(changed).lower()))
    hits = [(c, s) for c, s in sentences(row) if len(set(WORD.findall(s.lower())) & words) >= 3]
    return hits or sentences(row)


def dates_due(row: dict[str, str], today: date) -> list[tuple[str, str, date]]:
    """Sentences with a date that passes between today and NOTICE_DAYS from now."""
    due: list[tuple[str, str, date]] = []
    for column, sentence in sentences(row):
        for month, day, year in A_DATE.findall(sentence):
            when = date(int(year), _MONTHS.index(month) + 1, int(day))
            if today <= when <= today + timedelta(days=NOTICE_DAYS):
                due.append((column, sentence, when))
    return due


# ---------------------------------------------------------------- one run


def _clip(lines: list[str]) -> list[str]:
    lines = [line if len(line) <= 300 else line[:297] + "..." for line in lines]
    if len(lines) <= SHOWN_AT_MOST:
        return lines
    return [*lines[:SHOWN_AT_MOST], f"... and {len(lines) - SHOWN_AT_MOST} more"]


def _quote_sentences(found: list[tuple[str, str]]) -> list[str]:
    return [f'  - {column}: "{sentence}"' for column, sentence in found]


def check_one(
    root: Path,
    row: dict[str, str],
    reply_or_error: Reply | Exception,
    bounds: tuple[str, str] | None,
) -> tuple[str, list[str]]:
    """Return (result, lines for the issue) for one law."""
    law = row["law_id"]
    if isinstance(reply_or_error, LeftToPersonError):
        return PERSON, []
    if isinstance(reply_or_error, GoneError):
        return GONE, [
            f"- `{law}`: the page is gone ({reply_or_error}): {row['source_url']}",
            "  Every sentence of the row rests on this page:",
            *_quote_sentences(sentences(row)),
        ]
    if isinstance(reply_or_error, Exception):
        return UNREAD, []
    with tempfile.TemporaryDirectory() as folder:
        page = Path(folder) / "page"
        page.write_bytes(reply_or_error.body)
        fresh = _texts(page, row["source_form"])
    saved = (root / row["source_text"]).read_text(encoding="utf-8")
    found = compare(saved, row["source_sha256"], fresh, bounds)
    lines: list[str] = []
    if found.result == TEXT_CHANGED:
        lines += [
            f"- `{law}`: the law's text changed on {row['source_url']}",
            "  Words no longer there:",
            *[f"    - {line}" for line in _clip(found.removed)],
            "  Words now there:",
            *[f"    - {line}" for line in _clip(found.added)],
            "  Sentences that may rest on them:",
            *_quote_sentences(resting_on(row, found.removed + found.added)),
        ]
        if not any(row["quote"] in " ".join(text.split()) for text in fresh):
            lines.append(f'  - quote: "{row["quote"]}" is no longer on the page word for word')
    if reply_or_error.moved_to and reply_or_error.moved_to != row["source_url"]:
        lines += [
            f"- `{law}`: the page moved to {reply_or_error.moved_to}",
            f"  The row's source_url still names {row['source_url']}; the summary is unchanged.",
        ]
        if found.result in CONFIRMED:
            return MOVED, lines
    return found.result, lines


def run(  # noqa: PLR0912 - one pass over the table, in plain steps
    root: Path, fetcher: Fetcher, today: date, only: str | None = None
) -> dict[str, Any]:
    """Check each law once, update laws/checked.csv, and return the report and the issue."""
    laws, _ = load_laws(root)
    bounds = load_bounds(root, laws)
    record = {r["law_id"]: r for r in load_checked(root, laws)}
    stamp = today.isoformat()
    report: list[str] = []
    findings: list[str] = []
    by_hand: list[str] = []
    unread: list[str] = []
    for row in laws:
        law = row["law_id"]
        entry = record.setdefault(
            law,
            {"law_id": law, "checked": row["retrieved"], "how": "machine", "last_tried": "",
             "last_result": UNCHANGED},
        )  # fmt: skip
        if only is None or law in only.split(","):
            if row["source_form"] == "scanned pdf":
                # A scan is read by OCR, whose reading differs letter by letter: a person compares.
                got: Reply | Exception = LeftToPersonError("a scanned page")
            else:
                try:
                    got = fetcher.get(law, row["source_url"])
                except (NotReadError, LeftToPersonError, GoneError) as error:
                    got = error
            result, lines = check_one(root, row, got, bounds.get(law))
            entry["last_tried"] = stamp
            entry["last_result"] = result
            if result in CONFIRMED or result == MOVED:
                entry["checked"] = stamp
                entry["how"] = "machine"
            elif result == PERSON:
                entry["how"] = "by hand"
            findings += lines
            why = f" ({got})" if isinstance(got, Exception) else ""
            report.append(f"{result:<32} {law}{why}")
            sys.stderr.write(report[-1] + "\n")
            if result == UNREAD:
                unread.append(f"- `{law}`: {got}")
        for column, sentence, when in dates_due(row, today):
            findings += [
                f"- `{law}`: a date in its {column} passes on {when.isoformat()}:",
                f'  - {column}: "{sentence}"',
            ]
        last = date.fromisoformat(entry["checked"])
        if entry["how"] == "by hand":
            by_hand.append(
                f"- `{law}`: last checked by hand on {entry['checked']}. {row['source_url']}"
            )
        elif today - last > timedelta(days=NOTICE_DAYS):
            findings.append(
                f"- `{law}`: its text was last confirmed on {entry['checked']}, more than "
                f"{NOTICE_DAYS} days ago ({entry['last_result']})."
            )
    _write_checked(root, [record[r["law_id"]] for r in laws])
    body = [
        f"The monthly law check of {stamp} found sentences to look at.",
        "It changed no summary. Each line names the law and the sentence that depends on it.",
        "",
        *findings,
    ]
    if unread:
        body += ["", "Could not be read this time (tried again next month):", *unread]
    if by_hand:
        body += [
            "",
            "Left to a person (the site bars or refuses automated reads). Open each page in a",
            "browser, save it, and record the check with "
            "`uv run python tools/check_laws.py --law LAW --from-file PAGE`:",
            *by_hand,
        ]
    body += ["", "This issue closes itself after a run that finds nothing."]
    return {
        "report": "\n".join(report) + "\n",
        "findings": len(findings),
        "issue": {"title": ISSUE_TITLE, "body": "\n".join(body) + "\n"} if findings else None,
        "by_hand": by_hand,
    }


def _write_checked(root: Path, rows: list[dict[str, str]]) -> None:
    handle = io.StringIO()
    writer = csv.DictWriter(handle, fieldnames=CHECKED_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    (root / CHECKED_FILE).write_text(handle.getvalue(), encoding="utf-8")


def hand_check(
    root: Path, law: str, page: Path, today: date, *, misreadings_only: bool = False
) -> tuple[str, list[str]]:
    """Compare a page a person saved from a browser and record the hand check.

    A scan is read by OCR, as when it was saved, and OCR misreads a letter here and there. The
    differences are shown; a person who has read them and found only misread letters says so
    with ``misreadings_only`` (``--misreadings-only``), and the check is then recorded.
    """
    laws, _ = load_laws(root)
    row = next((r for r in laws if r["law_id"] == law), None)
    if row is None:
        raise SystemExit(f"no law is named {law} in {LAWS_FILE}")
    bounds = load_bounds(root, laws).get(law)
    record = {r["law_id"]: r for r in load_checked(root, laws)}
    saved = (root / row["source_text"]).read_text(encoding="utf-8")
    scan = row["source_form"] == "scanned pdf"
    if misreadings_only and not scan:
        raise SystemExit("--misreadings-only is for a scanned page only")
    fresh = [page_text(page, ocr=True)[1]] if scan else _texts(page, row["source_form"])
    found = compare(saved, row["source_sha256"], fresh, bounds)
    if scan and found.result == TEXT_CHANGED and misreadings_only:
        found = Compared(UNCHANGED, found.removed, found.added)
    entry = record[law]
    entry["last_tried"] = today.isoformat()
    entry["last_result"] = found.result
    if found.result in CONFIRMED:
        entry["checked"] = today.isoformat()
        entry["how"] = "by hand"
    _write_checked(root, [record[r["law_id"]] for r in laws])
    return found.result, _clip(found.removed) + _clip(found.added)


def main(argv: list[str] | None = None) -> int:
    """Run the monthly check, or record one hand check."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--only", default=None)
    parser.add_argument("--offline", type=Path, default=None)
    parser.add_argument("--today", type=date.fromisoformat, default=date.today())
    parser.add_argument("--summary", type=Path, default=None)
    parser.add_argument("--law", default=None)
    parser.add_argument("--from-file", type=Path, default=None)
    parser.add_argument("--misreadings-only", action="store_true")
    args = parser.parse_args(argv)
    if args.from_file is not None or args.law is not None:
        if args.from_file is None or args.law is None:
            raise SystemExit("a hand check needs both --law and --from-file")
        result, lines = hand_check(
            args.root, args.law, args.from_file, args.today, misreadings_only=args.misreadings_only
        )
        sys.stdout.write(f"{args.law}: {result}\n" + "".join(f"  {line}\n" for line in lines))
        return 0 if result in CONFIRMED else 1
    if args.only and not set(args.only.split(",")) <= {
        r["law_id"] for r in load_laws(args.root)[0]
    }:
        raise SystemExit(f"no law is named {args.only}")
    outcome = run(args.root, Fetcher(args.offline), args.today, args.only)
    sys.stdout.write(str(outcome["report"]))
    if args.summary:
        args.summary.write_text(json.dumps(outcome, indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
