"""SPEC W14. Runs web/filter.js in a headless browser. Needs node with the playwright package and its browser."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from tests.conftest import REPO, SITE_REPO
from web import build as site

SCRIPT = REPO / "tests" / "browser" / "filters.js"


def have_playwright() -> bool:
    return bool(shutil.which("node")) and subprocess.run(
        ["node", "-e", "require('playwright')"], capture_output=True, cwd=REPO).returncode == 0


needs_browser = pytest.mark.skipif(not have_playwright(), reason="node with the playwright package is not installed here")


@needs_browser
def test_the_filters_show_the_rows_their_rules_name_and_change_no_row(tmp_path):
    site.build(SITE_REPO, tmp_path / "public")
    done = subprocess.run(["node", str(SCRIPT), str(tmp_path / "public")], capture_output=True, text=True, timeout=240, cwd=REPO)
    assert done.returncode == 0 and done.stdout.strip() == "PASS", done.stdout + done.stderr


@needs_browser
def test_the_browser_check_fails_when_the_script_keeps_a_row_it_should_hide(tmp_path):
    """The check must be able to fail. Here the script is broken so the end-date choice hides nothing."""
    site.build(SITE_REPO, tmp_path / "public")
    script = tmp_path / "public" / "filter.js"
    text = script.read_text(encoding="utf-8")
    broken = text.replace('if (f.end === "open" && !(tr.days !== null && tr.days >= 0)) return false;', "")
    assert broken != text
    script.write_text(broken, encoding="utf-8")
    done = subprocess.run(["node", str(SCRIPT), str(tmp_path / "public")], capture_output=True, text=True, timeout=240, cwd=REPO)
    assert done.returncode == 1 and "end date open" in done.stdout, done.stdout + done.stderr
