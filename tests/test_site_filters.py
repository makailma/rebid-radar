"""SPEC W14. Runs web/filter.js in a headless browser. Needs node with the playwright package and its browser."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from tests.conftest import REPO, SITE_REPO
from web import build as site

SCRIPT = REPO / "tests" / "browser" / "filters.js"


def have_playwright() -> bool:
    """True when the browser starts. The package alone is not enough: its browser is a download of its own."""
    return bool(shutil.which("node")) and subprocess.run(
        ["node", "-e", "require('playwright').chromium.launch().then(browser => browser.close())"], capture_output=True,
        cwd=SCRIPT.parent).returncode == 0


needs_browser = pytest.mark.skipif(not have_playwright(), reason="node with the playwright package and its browser is not installed here")


@needs_browser
def test_the_filters_show_the_rows_their_rules_name_and_change_no_row(tmp_path):
    site.build(SITE_REPO, tmp_path / "public")
    done = subprocess.run(["node", str(SCRIPT), str(tmp_path / "public")], capture_output=True, text=True, timeout=240, cwd=REPO)
    assert done.returncode == 0 and done.stdout.strip() == "PASS", done.stdout + done.stderr


MOVES, HIDES = "body.appendChild(tr.under);", "tr.under.hidden = tr.hidden;"


@needs_browser
def test_the_browser_check_fails_when_the_script_is_wrong(tmp_path):
    """The check must be able to fail. Each edit hides less than it should, parts a clipping from its row, or sends a word a reader typed to another host."""
    site.build(SITE_REPO, tmp_path / "public")
    script = tmp_path / "public" / "filter.js"
    text = script.read_text(encoding="utf-8")
    for old, new, words in (
            ('if (f.end === "open" && !(tr.days !== null && tr.days >= 0)) return false;', "", "end date open"),
            (MOVES, f"if (tr.under.cells[0].colSpan === 9) {MOVES}", "/trades/mowing-and-grounds/ order by amount: a clipping is not under its row"),
            (MOVES, f"if (tr.under.ready) {MOVES} tr.under.ready = true;", "a link with ?end=open&order=amount: a clipping is not under its row"),
            (HIDES, HIDES + ' tr.under.querySelector("img").srcset = "/clips/" + rows[0].id + ".png";', "a clipping is not under its row as it was served"),
            (HIDES, HIDES + ' if (f.q) new Image().src = "http://127.0.0.1:9/" + f.q;', "a request leaves the site")):
        assert text.count(old) == 1, old
        script.write_text(text.replace(old, new), encoding="utf-8")
        done = subprocess.run(["node", str(SCRIPT), str(tmp_path / "public")], capture_output=True, text=True, timeout=240, cwd=REPO)
        assert done.returncode == 1 and words in done.stdout, (new, done.stdout + done.stderr)
