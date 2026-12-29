"""The site builder, run on the repo's own verified records. Checks V6 to V11 are separate and come next."""
from __future__ import annotations

import json
import re
import shutil
from datetime import date, timedelta

import pytest

from tests.conftest import REPO
from web import build as site

BANNED = ("additionally", "align with", "boasts", "bolstered", "crucial", "deep dive", "delve", "emphasizing", "enduring",
          "enhance", "fostering", "garner", "highlight", "interplay", "intricate", "key", "landscape", "meticulous",
          "pivotal", "robust", "showcase", "tapestry", "testament", "underscore", "valuable", "vibrant")
PROPER = {"Makai", "Acquisitions", "Rebid", "Radar", "City", "Arlington", "Dallas-Fort", "Worth", "HVAC", "Dallas", "Fort"}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("site") / "public"
    manifest = site.build(REPO, out)
    pages = {p["path"]: (out / p["path"].strip("/") / "index.html").read_text(encoding="utf-8") for p in manifest["pages"]}
    return out, manifest, pages


def records():
    path = REPO / "data" / "records" / "arlington-contract-list.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]


def rows(html):
    return re.findall(r'<tr id="[^"]+" data-record="([^"]+)">(.*?)</tr>', html, flags=re.S)


def copy_text(html):
    """Page copy without record quotes, tags or the stylesheet link."""
    html = re.sub(r'<td data-field="(?:vendor|amount|bid_name|renewals_left|contract_number)"[^>]*>.*?</td>', " ", html, flags=re.S)
    html = re.sub(r'<(span|b|td) class="q[^"]*">.*?</\1>', " ", html, flags=re.S)
    html = re.sub(r'<span class="words">.*?</span>', " ", html, flags=re.S)  # match words from config/trades.yaml
    return re.sub(r"<[^>]+>", " ", html)


def test_every_page_carries_the_notice_and_no_script(built):
    _, manifest, pages = built
    assert {"/", "/agencies/", "/agencies/arlington/", "/trades/", "/rebids/", "/method/", "/proof/", "/about/",
            "/corrections/"} <= set(pages)
    for path, html in pages.items():
        assert html.count(site.NOTICE) >= 2, path  # header and footer
        assert "<script" not in html and "<img" not in html, path
        assert len(re.findall(r"<h1>", html)) == 1, path
        assert 'href="/method/"' in html and 'href="/proof/"' in html and 'href="/corrections/"' in html, path
        assert "Under review." in html, path  # reviews/status.json says under review


def test_the_agency_page_shows_every_verified_record_once_in_file_order(built):
    _, manifest, pages = built
    html, recs = pages["/agencies/arlington/"], records()
    shown = rows(html)
    assert [rid for rid, _ in shown] == [r["record_id"] for r in recs]
    meta = next(p for p in manifest["pages"] if p["path"] == "/agencies/arlington/")
    assert meta["records"] == [r["record_id"] for r in recs] and meta["counts"]["contracts"] == len(recs)
    assert f'<span data-count="contracts" class="mono">{len(recs)}</span>' in html
    for (rid, cells), record in zip(shown, recs):
        page = record["row"]["page"]
        assert f'<a href="{record["source_url"]}#page={page}">page {page}</a>' in cells, rid
        assert site.lines(record["vendor"]["quote"]) in cells, rid
        if "amount" in record:
            assert f'>{site.lines(record["amount"]["quote"])}</td>' in cells, rid
        else:
            assert '<td data-field="amount" class="none">not stated</td>' in cells, rid


def test_a_wrapped_value_is_shown_as_its_lines(built):
    """Review 2026-12-27, finding F1. The page must not join what the list wraps."""
    html = built[2]["/agencies/arlington/"]
    assert "Dell/SHI/CDW/Insight/NetSync/E<br>SRI/PTG<br>/Carasoft/CyberOne/Microsoft/U<br>nisys" in html
    assert "E SRI" not in html and "U nisys" not in html and "NetSync/ESRI" not in html and "/Unisys" not in html


def test_a_past_end_date_is_never_called_open(built):
    _, manifest, pages = built
    recs = {r["record_id"]: r for r in records()}
    as_of = date.fromisoformat(next(p for p in manifest["pages"] if p["kind"] == "agency")["as_of"])
    open_count = 0
    for rid, cells in rows(pages["/agencies/arlington/"]):
        end = (recs[rid].get("term_end") or {}).get("value")
        left = re.search(r'<td data-field="days_left" class="mono">([^<]+)</td>', cells).group(1)
        if end is None:
            assert left == "no end date read", rid
        elif date.fromisoformat(end) < as_of:
            assert left == "end date passed", rid
        else:
            assert left == f"{(date.fromisoformat(end) - as_of).days} days", rid
            open_count += 1
    assert f'<span data-count="open" class="mono">{open_count}</span>' in pages["/agencies/arlington/"]


def test_the_rebid_calendar_holds_only_end_dates_in_the_next_180_days(built):
    _, manifest, pages = built
    recs = {r["record_id"]: r for r in records()}
    meta = next(p for p in manifest["pages"] if p["path"] == "/rebids/")
    as_of = date.fromisoformat(meta["as_of"])
    want = sorted((r["term_end"]["value"], rid) for rid, r in recs.items() if (r.get("term_end") or {}).get("value")
                  and as_of <= date.fromisoformat(r["term_end"]["value"]) <= as_of + timedelta(days=180))
    shown = rows(pages["/rebids/"])
    assert [rid for rid, _ in shown] == [rid for _, rid in want] and len(shown) == meta["counts"]["contracts"]
    assert all("end date passed" not in cells for _, cells in shown)
    home = rows(pages["/"])
    assert [rid for rid, _ in home] == [rid for _, rid in want[:10]]


def test_a_trade_has_a_page_only_with_five_rows_and_shows_each_matching_row(built):
    _, manifest, pages = built
    recs = records()
    for slug in {t for r in recs for t in r["trade"]["value"]}:
        ids = {r["record_id"] for r in recs if slug in r["trade"]["value"]}
        path = f"/trades/{slug}/"
        if len(ids) < 5:
            assert path not in pages
        else:
            assert {rid for rid, _ in rows(pages[path])} == ids
            assert f'<span data-count="contracts" class="mono">{len(ids)}</span>' in pages[path]
            assert f'href="{path}"' in pages["/"] and f'href="{path}"' in pages["/trades/"]


def test_page_copy_keeps_the_style_rules(built):
    for path, html in built[2].items():
        text = copy_text(html)
        assert "\u2014" not in text and "\u2013" not in text, path  # a record quote may hold one, page copy may not
        assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", html), path
        assert "<em>" not in html and "<i>" not in html, path
        assert html.count("<b ") + html.count("<b>") + html.count("<strong") <= 1, path
        for word in BANNED:
            assert not re.search(rf"\b{re.escape(word)}\b", text, flags=re.I), (path, word)
        for heading in re.findall(r"<h[12]>(.*?)</h[12]>", html, flags=re.S):
            for word in re.sub(r"<[^>]+>", "", heading).split()[1:]:
                assert not word[0].isupper() or word.strip("?,.:") in PROPER or word.isupper(), (path, heading)


def test_robots_sitemap_and_llms_files(built):
    out, manifest, _ = built
    robots = (out / "robots.txt").read_text(encoding="utf-8")
    for bot in site.BOTS:
        assert f"User-agent: {bot}\nAllow: /" in robots
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
    for page in manifest["pages"]:
        assert f"<loc>{site.SITE_URL}{page['path']}</loc><lastmod>20" in sitemap
    assert (out / "llms.txt").read_text(encoding="utf-8").startswith("# Makai Acquisitions")


def test_the_build_refuses_a_record_that_is_not_verified(tmp_path):
    for name in ("config", "data", "reviews", "runs"):
        shutil.copytree(REPO / name, tmp_path / name)
    path = tmp_path / "data" / "records" / "arlington-contract-list.jsonl"
    lines = path.read_text(encoding="utf-8").split("\n")
    lines[0] = json.dumps({**json.loads(lines[0]), "verified": False})
    path.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(site.BuildError, match="not verified"):
        site.build(tmp_path, tmp_path / "public")
    assert not (tmp_path / "public").exists()
