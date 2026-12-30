"""SPEC V-D13. What a reader sees in a real browser. Needs node with the playwright package and its browser."""
from __future__ import annotations

import json
import shutil
import subprocess

from tests.conftest import REPO as CODE, SITE_REPO as REPO
from tests.test_site_filters import needs_browser
from web import build as site

CSS = (CODE / "web" / "style.css").read_text(encoding="utf-8")


def replaced(old: str, new: str) -> str:
    assert old in CSS, old
    return CSS.replace(old, new)


# Each is an edit someone could make, and the page it draws would mislead or hide something.
DAMAGED = {
    "a stray brace": replaced(".term .gone {", "}\n.term .gone {"),
    "a missing brace": replaced(".meta .mono { color: var(--ink); }", ".meta .mono { color: var(--ink);"),
    "no as-of line on the screen": replaced(".term .now { stroke: var(--stamp); stroke-width: 1.5; }", "@media print { .term .now { stroke: red; } }"),
    "phone labels blank": replaced("table.ledger td::before { color", 'table.ledger td::before { content: ""; color'),
    "a phone label wrong": replaced('td[data-field="term_start"]::before { content: "Begins"; }', 'td[data-field="term_start"]::before { content: "Ends"; }'),
    "labels at one width and headings at another": replaced('  td[data-field="agency"]::before', '}\n@media (max-width: 30rem) {\n  td[data-field="agency"]::before'),
    "headings off their columns": CSS + "table.ledger thead { display: block; }",
    "bars off their years": replaced("padding: 0.55rem 0.9rem 0.55rem 0;", "padding: 0.55rem 0.9rem;"),
    "bars of another width": CSS + "rect { width: 60px; }",
    "notice covered": CSS + "header { position: absolute; top: 0; left: 0; right: 0; background: var(--paper); }",
    "notice at the foot": CSS + "body { display: flex; flex-direction: column; } .notice.top { order: 9; }",
    "notice tiny": replaced("font-size: 0.85rem; text-align: center; }", "font-size: 0.085rem; text-align: center; }"),
    "a quote cut": CSS + 'td[data-field="vendor"] { display: block; max-height: 1.3em; overflow: auto; }',
    "a word broken in two": replaced("overflow-wrap: break-word", "overflow-wrap: anywhere"),
    "a quote in capitals": CSS + 'td[data-field="vendor"] { text-transform: uppercase; }',
    "a quote struck out": CSS + "tr.past td { text-decoration: line-through; }",
    "words added to a quote": CSS + 'td[data-field="amount"]::after { content: " a year"; }',
    "text no one can see": CSS + ".old { color: transparent; }",
    "hidden rows shown": replaced("  .read { display: block; }\n", "  table.ledger tr { display: block !important; }\n"),
    "the form with scripts off": replaced("[hidden] { display: none !important; }", ""),
    "yellow that is blue": replaced("--mark: #ffe85c", "--mark: #bfe3ff"),
    "clippings hidden": CSS + "tr.printed img { visibility: hidden; }",
    "clippings too small to read": replaced("max-width: 60rem; height: auto;", "max-width: 20rem; height: auto;"),
    "clippings out of shape": replaced("max-width: 60rem; height: auto;", "max-width: 60rem; height: 1rem;"),
    "clippings cut on a phone": replaced("padding: 0; overflow-x: auto; }", "padding: 0; overflow-x: hidden; }"),
    "clippings off their rows": replaced("table.ledger tr.printed td { padding: 0 0 0.75rem; }", "table.ledger tr.printed td { padding: 5rem 0 0.75rem; }"),
    "clippings in other colors": CSS + "tr.printed img { filter: invert(1); }",
    "a list with words for numbers": CSS + 'ol { list-style-type: "Audited. "; }',
}


def look(out, *sheets) -> dict[str, str]:
    done = subprocess.run(["node", str(CODE / "tests" / "browser" / "look.js"), str(out), *map(str, sheets)], capture_output=True, text=True,
                          timeout=580, cwd=CODE)
    assert done.stdout, done.stderr
    return dict(line.split(": ", 1) for line in done.stdout.strip().split("\n"))


@needs_browser
def test_the_site_reads_right_at_every_width_with_the_banner_up_or_down(tmp_path):
    site.build(REPO, tmp_path / "public")
    assert look(tmp_path / "public") == {"site": "PASS"}
    root = tmp_path / "repo"
    root.mkdir()
    for name in ("config", "data", "raw", "runs"):
        (root / name).symlink_to(REPO / name)
    shutil.copytree(REPO / "reviews", root / "reviews")
    (root / "reviews" / "status.json").write_text('{"status": "under review", "verdict": "FAIL", "since": "2026-12-29"}', encoding="utf-8")
    site.build(root, tmp_path / "flagged")
    assert look(tmp_path / "flagged") == {"site": "PASS"}


@needs_browser
def test_a_style_sheet_that_misleads_fails(tmp_path):
    site.build(REPO, tmp_path / "public")
    (tmp_path / "sheets.json").write_text(json.dumps(DAMAGED), encoding="utf-8")
    passed = [name for name, said in look(tmp_path / "public", tmp_path / "sheets.json").items() if said == "PASS"]
    assert passed == []
