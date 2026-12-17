"""The monthly law check (tools/check_laws.py), tested without the network.

Every law, page and site here is invented for the test.
"""

from __future__ import annotations

import csv
import hashlib
import importlib.util
import io
import sys
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from filings340b.errors import DataError
from filings340b.laws import COLUMNS, load_laws

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str) -> ModuleType:
    sys.path.insert(0, str(ROOT / "tools"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


check = _load("check_laws")
save = _load("save_law_text")

TODAY = date(2026, 12, 20)
KINDS = "kind,label,description\ncontract-pharmacy,Contract pharmacy access,Limits a drug maker.\n"
HOSTS = "host,state,owner\nexample.invalid,RI,A made-up legislature\n"
MENU = "<nav>Home | Search | Updated {day}</nav>"
LAW = (
    "<h1>Section 1.</h1><p>A manufacturer shall not deny a 340B drug to a pharmacy under "
    "contract with a covered entity.</p><p>Section 2. The department reports to the {who} "
    "by January 15, 2027.</p><footer>Contact us</footer>"
)
QUOTE = "A manufacturer shall not deny a 340B drug to a pharmacy under contract"


def page(day: str = "1 Nov 2026", who: str = "governor") -> str:
    return "<html><body>" + MENU.format(day=day) + LAW.format(who=who) + "</body></html>"


def a_row(law: str, **changes: str) -> dict[str, str]:
    row = dict.fromkeys(COLUMNS, "")
    row.update({
        "law_id": law,
        "state": "RI",
        "kinds": "contract-pharmacy",
        "title": "Made-Up Act",
        "session_year": "2025",
        "binds": "Drug makers",
        "summary": "A drug maker may not hold back a 340B drug from a contract pharmacy.",
        "limits": "The department reports to the governor by March 1, 2026.",
        "quote": QUOTE,
        "source_url": f"https://example.invalid/{law}",
        "source_form": "web page",
        "source_text": f"sources/laws/ri/{law}.txt",
        "retrieved": "2026-11-15",
    })  # fmt: skip
    row.update(changes)
    return row


LAWS = ["ri-2025-a", "ri-2025-b", "ri-2025-c", "ri-2025-d", "ri-2025-e", "ri-2025-f"]


def make(tmp_path: Path, rows: list[dict[str, str]] | None = None) -> Path:
    """A made-up repository: six laws whose saved text is the page read by the save tool."""
    root = tmp_path / "repo"
    (root / "laws").mkdir(parents=True)
    (root / "laws" / "kinds.csv").write_text(KINDS, encoding="utf-8")
    (root / "laws" / "hosts.csv").write_text(HOSTS, encoding="utf-8")
    folder = root / "sources" / "laws" / "ri"
    folder.mkdir(parents=True)
    rows = rows or [a_row(law) for law in LAWS]
    for row in rows:
        source = tmp_path / "page.html"
        source.write_text(page(), encoding="utf-8")
        _, text = save.page_text(source)
        (folder / f"{row['law_id']}.txt").write_text(text, encoding="utf-8")
        row["source_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    handle = io.StringIO()
    writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    (root / "laws" / "laws.csv").write_text(handle.getvalue(), encoding="utf-8")
    checked = ["law_id,checked,how,last_tried,last_result"]
    checked += [
        f"{r['law_id']},2026-11-20,{'by hand' if r['law_id'] == 'ri-2025-e' else 'machine'},"
        "2026-11-20,unchanged"
        for r in rows
    ]
    (root / "laws" / "checked.csv").write_text("\n".join(checked) + "\n", encoding="utf-8")
    (root / "laws" / "text-bounds.csv").write_text(
        "law_id,starts,ends\nri-2025-b,Section 1.,Contact us\n", encoding="utf-8"
    )
    return root


def offline(tmp_path: Path, pages: dict[str, str | None]) -> Path:
    """A folder of pages by law id. A value naming a mark (gone, barred, unread) marks it so."""
    folder = tmp_path / "offline"
    folder.mkdir(exist_ok=True)
    for law, body in pages.items():
        if body in ("gone", "barred", "unread"):
            (folder / f"{law}.{body}").write_text("", encoding="utf-8")
        elif body is not None:
            (folder / f"{law}.html").write_text(body, encoding="utf-8")
    return folder


def checked(root: Path) -> dict[str, dict[str, str]]:
    rows = csv.DictReader((root / "laws" / "checked.csv").open(encoding="utf-8"))
    return {r["law_id"]: r for r in rows}


def clean_pages() -> dict[str, str | None]:
    pages: dict[str, str | None] = {law: page() for law in LAWS if law != "ri-2025-e"}
    return pages | {"ri-2025-e": "barred"}


def test_an_unchanged_law_is_recorded_as_checked_today(tmp_path: Path) -> None:
    root = make(tmp_path)
    outcome = check.run(root, check.Fetcher(offline(tmp_path, clean_pages())), TODAY)
    rows = checked(root)
    assert rows["ri-2025-a"] == {
        "law_id": "ri-2025-a",
        "checked": "2026-12-20",
        "how": "machine",
        "last_tried": "2026-12-20",
        "last_result": "unchanged",
    }
    assert outcome["issue"] is None
    assert outcome["findings"] == 0


def test_a_page_whose_menu_changed_counts_as_the_same_law(tmp_path: Path) -> None:
    root = make(tmp_path)
    pages = clean_pages() | {"ri-2025-b": page(day="20 Dec 2026")}
    outcome = check.run(root, check.Fetcher(offline(tmp_path, pages)), TODAY)
    assert checked(root)["ri-2025-b"]["last_result"] == "page changed, law text the same"
    assert checked(root)["ri-2025-b"]["checked"] == "2026-12-20"
    assert outcome["issue"] is None


def test_the_same_menu_change_without_bounds_is_a_text_change(tmp_path: Path) -> None:
    root = make(tmp_path)
    pages = clean_pages() | {"ri-2025-a": page(day="20 Dec 2026")}
    outcome = check.run(root, check.Fetcher(offline(tmp_path, pages)), TODAY)
    assert checked(root)["ri-2025-a"]["last_result"] == "law text changed"
    assert "`ri-2025-a`: the law's text changed" in outcome["issue"]["body"]


def test_a_changed_law_opens_one_issue_naming_the_law_and_its_sentence(tmp_path: Path) -> None:
    root = make(tmp_path)
    before = (root / "laws" / "laws.csv").read_bytes()
    pages = clean_pages() | {"ri-2025-c": page(who="legislature")}
    outcome = check.run(root, check.Fetcher(offline(tmp_path, pages)), TODAY)
    body = outcome["issue"]["body"]
    assert outcome["issue"]["title"] == check.ISSUE_TITLE
    assert "`ri-2025-c`: the law's text changed" in body
    assert "governor by January 15, 2027" in body
    assert "legislature by January 15, 2027" in body
    assert 'limits: "The department reports to the governor by March 1, 2026."' in body
    # The check never edits a summary, and the date checked stays where it was.
    assert (root / "laws" / "laws.csv").read_bytes() == before
    assert checked(root)["ri-2025-c"]["checked"] == "2026-11-20"


def test_a_page_that_vanished_is_named_with_every_sentence(tmp_path: Path) -> None:
    root = make(tmp_path)
    pages = clean_pages() | {"ri-2025-d": "gone"}
    outcome = check.run(root, check.Fetcher(offline(tmp_path, pages)), TODAY)
    body = outcome["issue"]["body"]
    assert "`ri-2025-d`: the page is gone" in body
    assert 'summary: "A drug maker may not hold back a 340B drug from a contract pharmacy."' in body
    assert checked(root)["ri-2025-d"]["last_result"] == "page gone"


def test_a_page_a_robot_may_not_read_is_left_to_a_person(tmp_path: Path) -> None:
    root = make(tmp_path)
    outcome = check.run(root, check.Fetcher(offline(tmp_path, clean_pages())), TODAY)
    row = checked(root)["ri-2025-e"]
    assert (row["how"], row["checked"], row["last_result"]) == (
        "by hand",
        "2026-11-20",
        "needs a person",
    )
    assert outcome["by_hand"] == [
        "- `ri-2025-e`: last checked by hand on 2026-11-20. https://example.invalid/ri-2025-e"
    ]
    # A law left to a person does not by itself keep an issue open.
    assert outcome["issue"] is None


def test_a_date_about_to_pass_is_named(tmp_path: Path) -> None:
    soon = a_row("ri-2025-f", limits="The board reports by January 15, 2027.")
    rows = [a_row(law) for law in LAWS[:-1]] + [soon]
    root = make(tmp_path, rows)
    outcome = check.run(root, check.Fetcher(offline(tmp_path, clean_pages())), TODAY)
    body = outcome["issue"]["body"]
    assert "`ri-2025-f`: a date in its limits passes on 2027-01-15:" in body
    assert 'limits: "The board reports by January 15, 2027."' in body
    # 46 days ahead is not yet named.
    later = check.run(root, check.Fetcher(offline(tmp_path, clean_pages())), date(2026, 11, 30))
    assert later["issue"] is None


def test_a_law_not_confirmed_for_45_days_is_named(tmp_path: Path) -> None:
    root = make(tmp_path)
    pages = clean_pages() | {"ri-2025-a": "unread"}
    soon = check.run(root, check.Fetcher(offline(tmp_path, pages)), TODAY)
    assert soon["issue"] is None
    assert checked(root)["ri-2025-a"]["last_result"] == "could not be read"
    late = check.run(root, check.Fetcher(offline(tmp_path, pages)), date(2027, 1, 20))
    assert "`ri-2025-a`: its text was last confirmed on 2026-11-20" in late["issue"]["body"]


def test_a_later_clean_run_leaves_no_issue_so_it_closes(tmp_path: Path) -> None:
    root = make(tmp_path)
    changed = clean_pages() | {"ri-2025-c": page(who="legislature")}
    first = check.run(root, check.Fetcher(offline(tmp_path, changed)), TODAY)
    assert first["issue"] is not None
    (tmp_path / "offline" / "ri-2025-c.html").write_text(page(), encoding="utf-8")
    second = check.run(root, check.Fetcher(offline(tmp_path, clean_pages())), TODAY)
    assert second["issue"] is None
    assert checked(root)["ri-2025-c"]["checked"] == "2026-12-20"


def test_a_page_moved_for_good_is_named_and_still_checked(tmp_path: Path) -> None:
    root = make(tmp_path)
    folder = offline(tmp_path, clean_pages())
    (folder / "ri-2025-a.moved").write_text("https://www.example.invalid/ri-2025-a\n")
    outcome = check.run(root, check.Fetcher(folder), TODAY)
    assert (
        "`ri-2025-a`: the page moved to https://www.example.invalid/ri-2025-a"
        in (outcome["issue"]["body"])
    )
    assert checked(root)["ri-2025-a"]["checked"] == "2026-12-20"


def test_a_hand_check_from_a_saved_page_records_its_own_date(tmp_path: Path) -> None:
    root = make(tmp_path)
    saved = tmp_path / "saved-by-hand.html"
    saved.write_text(page(), encoding="utf-8")
    result, _ = check.hand_check(root, "ri-2025-e", saved, date(2027, 1, 5))
    assert result == "unchanged"
    row = checked(root)["ri-2025-e"]
    assert (row["how"], row["checked"]) == ("by hand", "2027-01-05")
    saved.write_text(page(who="legislature"), encoding="utf-8")
    result, lines = check.hand_check(root, "ri-2025-e", saved, date(2027, 2, 5))
    assert result == "law text changed"
    assert any("legislature" in line for line in lines)
    assert checked(root)["ri-2025-e"]["checked"] == "2027-01-05"


# ---------------------------------------------------------------- how the check treats a site


class FakeSite:
    """Answers the fetcher's requests from a table, and notes what was asked."""

    def __init__(self, answers: dict[str, tuple[int, dict[str, str], bytes]]) -> None:
        self.answers = answers
        self.asked: list[str] = []

    def __call__(self, url: str) -> tuple[int, dict[str, str], bytes]:
        self.asked.append(url)
        return self.answers.get(url, (404, {}, b""))


def fetcher_for(site: FakeSite, monkeypatch: pytest.MonkeyPatch) -> Any:
    fetcher = check.Fetcher(pause=0)
    monkeypatch.setattr(fetcher, "_ask", site)
    return fetcher


def test_robots_rules_that_bar_the_page_stop_before_it_is_asked_for(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = FakeSite({
        "https://a.invalid/robots.txt": (200, {}, b"User-agent: *\nDisallow: /laws/\n"),
    })  # fmt: skip
    fetcher = fetcher_for(site, monkeypatch)
    with pytest.raises(check.LeftToPersonError):
        fetcher.get("x", "https://a.invalid/laws/1")
    assert site.asked == ["https://a.invalid/robots.txt"]


def test_a_refused_robots_file_means_the_site_is_not_asked_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = FakeSite({"https://b.invalid/robots.txt": (403, {}, b"")})
    fetcher = fetcher_for(site, monkeypatch)
    for law in ("x", "y"):
        with pytest.raises(check.LeftToPersonError):
            fetcher.get(law, f"https://b.invalid/{law}")
    assert site.asked == ["https://b.invalid/robots.txt"]


def test_a_redirect_with_a_space_is_followed_whole_and_noted_as_moved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    NEW = "https://www.c.invalid/25 Regular/HB1.PDF"  # noqa: N806
    site = FakeSite({
        "https://c.invalid/robots.txt": (404, {}, b""),
        "https://c.invalid/25 Regular/HB1.PDF": (301, {"location": NEW}, b""),
        "https://www.c.invalid/robots.txt": (200, {}, b"User-agent: *\nDisallow: /*.axd\n"),
        "https://www.c.invalid/25%20Regular/HB1.PDF": (200, {}, b"%PDF-1.4"),
    })  # fmt: skip
    fetcher = fetcher_for(site, monkeypatch)
    reply = fetcher.get("x", "https://c.invalid/25 Regular/HB1.PDF")
    assert reply.moved_to == "https://www.c.invalid/25%20Regular/HB1.PDF"
    assert reply.body == b"%PDF-1.4"


def test_a_page_that_refuses_us_ends_the_attempt_on_that_site(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = FakeSite({
        "https://d.invalid/robots.txt": (404, {}, b""),
        "https://d.invalid/1": (403, {}, b"Forbidden"),
    })  # fmt: skip
    fetcher = fetcher_for(site, monkeypatch)
    for law in ("1", "2"):
        with pytest.raises(check.LeftToPersonError):
            fetcher.get(law, f"https://d.invalid/{law}")
    assert site.asked == ["https://d.invalid/robots.txt", "https://d.invalid/1"]


def test_a_missing_page_is_gone(monkeypatch: pytest.MonkeyPatch) -> None:
    site = FakeSite({"https://e.invalid/robots.txt": (404, {}, b"")})
    with pytest.raises(check.GoneError):
        fetcher_for(site, monkeypatch).get("x", "https://e.invalid/1")


# ---------------------------------------------------------------- the record itself


def test_a_record_that_breaks_a_rule_stops_the_build(tmp_path: Path) -> None:
    root = make(tmp_path)
    path = root / "laws" / "checked.csv"
    path.write_text(path.read_text().replace("by hand", "by guess"), encoding="utf-8")
    with pytest.raises(DataError, match="how is one of"):
        load_laws(root)


def test_bounds_that_miss_the_saved_text_stop_the_build(tmp_path: Path) -> None:
    root = make(tmp_path)
    (root / "laws" / "text-bounds.csv").write_text(
        "law_id,starts,ends\nri-2025-b,Section 9.,Contact us\n", encoding="utf-8"
    )
    with pytest.raises(DataError, match="bounds"):
        load_laws(root)


def test_the_repository_record_covers_every_law() -> None:
    laws, _ = load_laws(ROOT)
    rows = list(csv.DictReader((ROOT / "laws" / "checked.csv").open(encoding="utf-8")))
    assert [r["law_id"] for r in rows] == [r["law_id"] for r in laws]


def test_robots_rules_with_a_wildcard_bar_the_matching_addresses() -> None:
    robots = check.Robots(
        "﻿User-agent: *\n"
        "Disallow: /admin/\n"
        "# a comment between rules does not end the group\n"
        "Disallow: /laws/session-laws/*/download\n"
        "Disallow: /*.axd$\n"
        "Allow: /\n"
        "Crawl-delay: 120\n"
    )
    assert not robots.allows("https://x.invalid/laws/session-laws/SB25-071/313/download")
    assert robots.allows("https://x.invalid/laws/session-laws/SB25-071")
    assert not robots.allows("https://x.invalid/a/b.axd")
    assert robots.allows("https://x.invalid/a/b.axd?x=1")
    assert robots.delay == 120


def test_robots_rules_for_this_tool_by_name_come_before_those_for_all() -> None:
    robots = check.Robots(
        "User-agent: *\nDisallow: /\n\nUser-agent: ClinX\nAllow: /laws/\nDisallow: /\n"
    )
    assert robots.allows("https://x.invalid/laws/1")
    assert not robots.allows("https://x.invalid/other")
    everyone = check.Robots("User-agent: SomeBot\nDisallow: /\n\nUser-agent: *\nAllow: /\n")
    assert everyone.allows("https://x.invalid/laws/1")


def test_a_robots_file_that_redirects_is_read_where_it_leads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    site = FakeSite({
        "https://f.invalid/robots.txt": (308, {"location": "https://g.invalid/robots.txt"}, b""),
        "https://g.invalid/robots.txt": (200, {}, b"User-agent: *\nDisallow: /files/\n"),
    })  # fmt: skip
    with pytest.raises(check.LeftToPersonError):
        fetcher_for(site, monkeypatch).get("x", "https://f.invalid/files/1.pdf")
    assert site.asked == ["https://f.invalid/robots.txt", "https://g.invalid/robots.txt"]


def test_the_last_answer_curl_wrote_gives_the_status_and_headers() -> None:
    head = (
        "HTTP/1.1 100 Continue\r\n\r\n"
        "HTTP/2 308\r\nLocation: https://www.x.invalid/a b.pdf\r\nServer: nginx\r\n\r\n"
    )
    status, headers, body = check._status(head, b"")
    assert (status, headers["location"], body) == (308, "https://www.x.invalid/a b.pdf", b"")


def test_misread_letters_may_be_waved_through_for_a_scan_only(tmp_path: Path) -> None:
    root = make(tmp_path)
    saved = tmp_path / "saved-by-hand.html"
    saved.write_text(page(who="legislature"), encoding="utf-8")
    with pytest.raises(SystemExit, match="scanned page only"):
        check.hand_check(root, "ri-2025-e", saved, date(2027, 1, 5), misreadings_only=True)
