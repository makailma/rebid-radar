"""The site builder, run on the repo's own verified records. The page checks are in tests/test_verify_site.py."""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from datetime import date, timedelta

import pdfplumber
import pytest
import yaml

from tests.conftest import REPO as CODE, SITE_REPO as REPO
from web import build as site
from web import clip

SHOWN_FIELDS = ("vendor", "bid_name", "contract_number", "department", "amount", "term_start", "term_end", "renewals_left")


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
    """Each record row as (record ID, the row's other attributes, its cells)."""
    return re.findall(r'<tr id="[^"]+" data-record="([^"]+)"([^>]*)>(.*?)</tr>', html, flags=re.S)


def quoted(cells, name):
    """The text an element with data-q holds, with its line breaks, or None."""
    found = re.findall(rf'<span data-q="{name}"[^>]*>(.*?)</span>', cells, flags=re.S)
    assert len(found) <= 1, name
    return found[0] if found else None


def copy_text(html):
    """Page copy without record quotes, tags or the stylesheet link."""
    html = re.sub(r'<span data-q="[^"]*"[^>]*>.*?</span>', " ", html, flags=re.S)
    html = re.sub(r'<span class="q">.*?</span>', " ", html, flags=re.S)
    html = re.sub(r'<span class="words">.*?</span>', " ", html, flags=re.S)  # match words from config/trades.yaml
    return re.sub(r"<[^>]+>", " ", html)


def test_every_page_carries_the_notice_and_asks_no_other_site_for_anything(built):
    out, manifest, pages = built
    assert {"/", "/agencies/", "/agencies/arlington/", "/trades/", "/rebids/", "/method/", "/proof/", "/about/",
            "/corrections/"} <= set(pages)
    under_review = json.loads((REPO / "reviews" / "status.json").read_text("utf-8")).get("status") == "under review"
    for path, html in pages.items():
        assert html.count(site.NOTICE) >= 2, path  # top of the page and footer
        # W14 and W16. The one script is the site's own filter file, and it is there only with a filter form. A9: one block that runs nothing.
        scripts = re.findall(r"<script[^>]*>", html)
        assert scripts == (['<script src="/filter.js" defer>'] if '<form class="filters"' in html else []) + ['<script type="application/ld+json">'], path
        assert html.count("<form") == html.count('<form class="filters" hidden '), path  # hidden until the script runs
        assert "<iframe" not in html and " style=" not in html, path
        # hard rule 9. An image is on a page only when the manifest lists it. W18, W21: one on the home page, one under each
        # row of an agency's page and a trade page, none anywhere else.
        shown, (page,) = re.findall(r'<img src="([^"]+)"', html), [p for p in manifest["pages"] if p["path"] == path]
        assert set(shown) <= {i["path"] for i in manifest["images"]} and html.count("<img") == len(shown), path
        assert shown == [f"/clips/{rid}.png" for rid in page["records"][:1 if path == "/" else None] if page["kind"] in ("home", "agency", "trade")], path
        assert re.findall(r'<link rel="(\w+)" href="([^"]+)">', html) == [
            ("canonical", site.SITE_URL + path), ("stylesheet", "/style.css")], path
        assert len(re.findall(r"<h1>", html)) == 1, path
        assert 'href="/method/"' in html and 'href="/proof/"' in html and 'href="/corrections/"' in html, path
        assert ("Under review." in html) == under_review, path  # W12, from the flag as it stands
        assert not re.search(r"alert|subscri|\$19|per month|a month", copy_text(html), flags=re.I), path  # SPEC A4
    css = (out / "style.css").read_text(encoding="utf-8")
    fonts = re.findall(r"url\(([^)]+)\)", css)
    assert len(fonts) == 4 and "@import" not in css and "http" not in css
    for url in fonts:
        assert url.startswith("/fonts/") and (out / url.strip("/")).read_bytes() == (CODE / "web" / url.strip("/")).read_bytes()
    assert {p.name for p in (out / "fonts").glob("LICENSE*")} == {"LICENSE-source-serif-4.txt", "LICENSE-ibm-plex-mono.txt"}


def test_the_agency_page_shows_every_verified_record_once_in_file_order(built):
    _, manifest, pages = built
    html, recs = pages["/agencies/arlington/"], records()
    shown = rows(html)
    assert [rid for rid, _, _ in shown] == [r["record_id"] for r in recs]
    meta = next(p for p in manifest["pages"] if p["path"] == "/agencies/arlington/")
    assert meta["records"] == [r["record_id"] for r in recs] and meta["counts"]["contracts"] == len(recs)
    assert f'<span data-count="contracts" class="mono">{len(recs)}</span>' in html
    as_of = date.fromisoformat(meta["as_of"])
    for (rid, attrs, cells), record in zip(shown, recs):
        page = record["row"]["page"]
        assert f'<a href="{record["source_url"]}#page={page}">page {page}</a>' in cells, rid
        for name in SHOWN_FIELDS:  # every quote, line for line, and nothing where the record has none
            want = site.lines(record[name]["quote"]) if record.get(name) else None
            assert quoted(cells, name) == want, (rid, name)
        assert set(re.findall(r'data-q="(\w+)"', cells)) <= set(SHOWN_FIELDS), rid
        if "amount" not in record:
            assert '<td data-field="amount" class="none">none read</td>' in cells, rid
        # what the filters read
        end = (record.get("term_end") or {}).get("value")
        days = "" if end is None else str((date.fromisoformat(end) - as_of).days)
        amount = (record.get("amount") or {}).get("value")
        assert f' data-days="{days}" ' in attrs and f' data-amount="{"" if amount is None else amount}" ' in attrs, rid
        assert f' data-trades="{" ".join(record["trade"]["value"])}" ' in attrs, rid


def test_the_block_for_programs_restates_the_page(built):
    """SPEC A9 and A11."""
    _, manifest, pages = built
    record = max((r for r in records() if (r.get("amount") or {}).get("value") and (r.get("term_end") or {}).get("value", "") >= "2026-12-28"),
                 key=lambda r: (r["amount"]["value"], r["record_id"]))
    for page in manifest["pages"]:
        html, kind, url = pages[page["path"]], page["kind"], site.SITE_URL + page["path"]
        (block,) = re.findall(r'<script type="application/ld\+json">(.*)</script>\n</head>', html)
        things = {one["@type"]: one for one in json.loads(block)}
        question = kind in ("agency", "trade", "rebids")
        assert set(things) == ({"Organization"} if page["path"] in ("/", "/about/") else set()) | (set() if kind == "home" else {"BreadcrumbList"}) | (
            {"FAQPage"} if question else set()) | ({"Dataset"} if kind == "agency" else set()), url
        assert all(one["@context"] == "https://schema.org" for one in things.values())
        if kind != "home":
            steps = things["BreadcrumbList"]["itemListElement"]
            assert [one["position"] for one in steps] == list(range(1, len(steps) + 1)) and len(steps) == (3 if kind in ("agency", "trade") else 2)
            assert [one["item"] for one in (steps[0], steps[-1])] == [site.SITE_URL + "/", url] and steps[0]["name"] == "Makai Acquisitions"
            for one in steps[1:]:  # each name is the one that leads there
                there = one["item"].removeprefix(site.SITE_URL)
                assert f">{one['name']}</a>" in next(a for a in re.findall(r"<a [^>]*>[^<]*</a>", pages["/"]) if f'href="{there}"' in a)
        if question:
            (asked,), text = things["FAQPage"]["mainEntity"], things["FAQPage"]["mainEntity"][0]["acceptedAnswer"]["text"]
            assert f"<h1>{asked['name']}</h1>" in html and set(things["FAQPage"]) == {"@context", "@type", "url", "mainEntity"} and things["FAQPage"]["url"] == url
            assert text.startswith("As of December 28, 2026, ") and "The file itself is dated Fri, 10 Jul 2026 23:05:02 GMT. That is 172 days before" in text
            assert text.endswith("A past end date does not prove a contract ended. A renewal may not be in the file yet.")
        if kind == "agency":
            data = things["Dataset"]
            assert f'the largest is {record["amount"]["quote"]}, listed for {record["vendor"]["quote"]}, with an end date of {record["term_end"]["quote"]}.\n' in text
            assert "\nThe list has 339 contract rows. 6 are not shown here." in text
            assert set(data) == {"@context", "@type", "name", "description", "url", "creator", "isBasedOn"} and data["name"] == asked["name"]
            assert data["description"] == text and 50 <= len(text) <= 5000  # the limits Google gives for a Dataset
            assert data["creator"]["name"] == "Makai Acquisitions" and data["isBasedOn"]["publisher"]["name"] == "City of Arlington"
            assert data["isBasedOn"]["url"] == record["source_url"] and data["isBasedOn"]["dateModified"] == "2026-07-10"


def test_a_wrapped_value_is_shown_as_its_lines(built):
    """Review 2026-12-27, finding F1. The page must not join what the list wraps."""
    html = built[2]["/agencies/arlington/"]
    assert "Dell/SHI/CDW/Insight/NetSync/E<br>SRI/PTG<br>/Carasoft/CyberOne/Microsoft/U<br>nisys" in html.replace("<wbr>", "")
    assert "E SRI" not in html and "U nisys" not in html and "NetSync/ESRI" not in html and "/Unisys" not in html


def test_a_line_may_break_after_a_slash_or_a_comma_between_two_words():
    """SPEC W22. The build and the verifier mark the same places, each in its own code. A date, a number and a line's end get none."""
    from verify import pages

    quote = "HVAC/A/C Repair/Testing/\n1/2 & 8/31/2026 </b> Lee,Ray, Kim,\n$95,000.00"
    assert site.lines(quote) == pages.printed(quote) == "HVAC/<wbr>A/<wbr>C Repair/<wbr>Testing/<br>1/2 &amp; 8/31/2026 &lt;/b&gt; Lee,<wbr>Ray, Kim,<br>$95,000.00"


def test_a_past_end_date_is_never_called_open(built):
    _, manifest, pages = built
    recs = {r["record_id"]: r for r in records()}
    as_of = date.fromisoformat(next(p for p in manifest["pages"] if p["kind"] == "agency")["as_of"])
    open_count = 0
    for rid, attrs, cells in rows(pages["/agencies/arlington/"]):
        end = (recs[rid].get("term_end") or {}).get("value")
        left = re.search(r'<td data-field="days_left" class="mono">([^<]+)</td>', cells).group(1)
        assert ('class="past"' in attrs) == (end is not None and date.fromisoformat(end) < as_of), rid
        if end is None:
            assert left == "no end date read", rid
        elif date.fromisoformat(end) < as_of:
            assert left == "end date passed", rid
        else:
            days = (date.fromisoformat(end) - as_of).days
            assert left == ("1 day" if days == 1 else f"{days} days"), rid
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
    assert [rid for rid, _, _ in shown] == [rid for _, rid in want] and len(shown) == meta["counts"]["contracts"]
    assert all("end date passed" not in cells and "past" not in attrs for _, attrs, cells in shown)
    home = rows(pages["/"])
    assert [rid for rid, _, _ in home] == [rid for _, rid in want[:10]]


def test_a_trade_has_a_page_only_with_five_rows_and_shows_each_matching_row(built):
    _, manifest, pages = built
    recs = records()
    for slug in {t for r in recs for t in r["trade"]["value"]}:
        ids = {r["record_id"] for r in recs if slug in r["trade"]["value"]}
        path = f"/trades/{slug}/"
        if len(ids) < 5:
            assert path not in pages
        else:
            assert {rid for rid, _, _ in rows(pages[path])} == ids
            assert f'<span data-count="contracts" class="mono">{len(ids)}</span>' in pages[path]
            link = f'<a href="{path}">'
            for index in ("/", "/trades/"):  # the lookup line gives the same count as the page
                line = next(li for li in re.findall(r"<li>.*?</li>", pages[index]) if link in li)
                assert f'data-count-of="{path}">{len(ids)} rows</span>' in line, (index, path)


def test_a_term_bar_is_drawn_from_the_two_read_dates_and_nothing_else(built):
    """SPEC W15. The test works the positions out again from the record's dates."""
    _, manifest, pages = built
    recs = {r["record_id"]: r for r in records()}
    as_of = date.fromisoformat(next(p for p in manifest["pages"] if p["kind"] == "agency")["as_of"])
    first, last = date(as_of.year - 1, 1, 1), date(as_of.year + 3, 12, 31)
    html = pages["/agencies/arlington/"]
    assert f'<table class="ledger" data-scale="{first} {last}">' in html
    assert "".join(f"<span>{year}</span>" for year in range(first.year, last.year + 1)) in html

    def at(day):
        return max(0, min((last - first).days, (day - first).days)) * 180 / (last - first).days

    drawn = 0
    for rid, _, cells in rows(html):
        start, end = ((recs[rid].get(name) or {}).get("value") for name in ("term_start", "term_end"))
        if not start or not end or end < start:  # one row prints a begin date after its end date
            assert '<td class="bar"></td>' in cells and "<svg" not in cells, rid
            continue
        drawn += 1
        assert f'data-start="{start}" data-end="{end}"' in cells, rid
        rects = [(kind, float(x), float(w)) for kind, x, w in
                 re.findall(r'<rect class="(gone|left)" x="([\d.]+)" y="4" width="([\d.]+)" height="8"/>', cells)]
        left_edge, right_edge = min(x for _, x, _ in rects), max(x + w for _, x, w in rects)
        want_left, want_right = at(date.fromisoformat(start)), at(date.fromisoformat(end))
        assert abs(left_edge - want_left) <= 1.6 and abs(right_edge - want_right) <= 1.6, rid  # 1.5 is the least width drawn
        now = at(as_of)
        for kind, x, w in rects:  # grey is before the as-of date, ink is after it
            assert (x + w <= now + 0.11) if kind == "gone" else (x >= now - 0.11), (rid, kind)
        assert ("left" in {k for k, _, _ in rects}) == (want_right > now + 0.05 or (want_right - want_left < 1.5 and want_left >= now)), rid
        assert f'<path class="now" d="M{round(now, 1)} 0V16"/>' in cells, rid
    assert 300 < drawn < len(recs)


def test_each_filter_choice_names_the_number_of_rows_it_shows(built):
    """SPEC W14. tests/browser/filters.js checks the same numbers against what the script shows in a browser."""
    _, manifest, pages = built
    recs = records()
    as_of = date.fromisoformat(next(p for p in manifest["pages"] if p["kind"] == "agency")["as_of"])
    left = [(date.fromisoformat(r["term_end"]["value"]) - as_of).days if (r.get("term_end") or {}).get("value") else None
            for r in recs]
    html = pages["/agencies/arlington/"]
    choices = dict(re.findall(r'<option value="([^"]+)">[^<]*\((\d+)\)</option>', html))
    want = {"open": sum(d is not None and d >= 0 for d in left), "passed": sum(d is not None and d < 0 for d in left),
            "none": sum(d is None and not r["trade"]["value"] for d, r in zip(left, recs)),  # replaced below
            "30": sum(d is not None and 0 <= d <= 30 for d in left), "90": sum(d is not None and 0 <= d <= 90 for d in left),
            "180": sum(d is not None and 0 <= d <= 180 for d in left)}
    del want["none"]  # "none" is used by two selects, so it is read per select below
    for value, n in want.items():
        assert choices.get(value) == str(n), value
    end_select = re.search(r'<select name="end">(.*?)</select>', html, flags=re.S).group(1)
    assert f'<option value="none">No end date read ({sum(d is None for d in left)})</option>' in end_select
    trade_select = re.search(r'<select name="trade">(.*?)</select>', html, flags=re.S).group(1)
    assert f'<option value="none">No trade label ({sum(not r["trade"]["value"] for r in recs)})</option>' in trade_select
    for slug in {t for r in recs for t in r["trade"]["value"]}:
        assert re.search(rf'<option value="{slug}">[^<]+ \({sum(slug in r["trade"]["value"] for r in recs)}\)</option>', trade_select), slug
    assert f"<span data-shown>{len(recs)}</span> of {len(recs)} rows shown" in html
    assert "<form" not in pages["/"] and "<form" not in pages["/trades/hvac/"]  # 10 rows or fewer: no filters


def test_every_clipping_is_its_record_row_without_the_columns_never_read(built):
    """SPEC W18, W21 and hard rule 4. Read back from the stored file with the test's own steps, for every record."""
    out, manifest, pages = built
    recs, images = {r["record_id"]: r for r in records()}, manifest["images"]
    assert [i["record_id"] for i in images] == list(recs)
    columns = yaml.safe_load((REPO / "config" / "registers.yaml").read_text("utf-8"))["registers"][0]["columns"]
    fields = [c.get("field") for c in columns for _ in range(c.get("grid_columns", 1))]
    unread = [i for i, field in enumerate(fields) if not field]
    assert len(unread) == 2 and len({r["source_path"] for r in recs.values()}) == 1
    with pdfplumber.open(REPO / images[0]["source_path"]) as pdf:
        tables = {n: pdf.pages[n - 1].find_tables()[0] for n in {i["page"] for i in images}}
        texts = {n: table.extract() for n, table in tables.items()}
        for image in images:
            record, stored = recs[image["record_id"]], out / image["path"].strip("/")
            assert hashlib.sha256(stored.read_bytes()).hexdigest() == image["sha256"]
            assert int.from_bytes(stored.read_bytes()[16:20], "big") == image["width"]
            assert image["source_sha256"] == record["source_sha256"] and image["page"] == record["row"]["page"]
            x0, top, x1, bottom = image["box"]
            (at,) = [i for i, row in enumerate(tables[image["page"]].rows) if abs(row.bbox[1] - top) < 1 and abs(row.bbox[3] - bottom) < 1]
            row, printed = tables[image["page"]].rows[at], texts[image["page"]][at]  # one row, not its neighbors
            for name in ("bid_name", "vendor", "amount", "renewals_left"):
                text = printed[fields.index(name)] or ""
                assert (record[name]["quote"] if name in record else "") == ("" if text in ("-", "$-", "(-)") else text), (image["record_id"], name)
            for i in unread:  # a staff column lies wholly outside the crop
                assert row.cells[i][2] <= x0 + 0.01 or row.cells[i][0] >= x1 - 0.01  # the box is stored to a thousandth of a point
            cell = row.cells[fields.index("amount")]
            assert (image["marked"] is None) == ("amount" not in record)
            if image["marked"]:
                assert image["marked"]["field"] == "amount" and all(abs(a - b) < 0.01 for a, b in zip(image["marked"]["box"], cell))
            assert image["columns"] == ["bid_name", "vendor", "vendor_state", "amount", "origin_date", "term_start", "term_end", "renewals_left"]
        image = next(i for i in images if i["record_id"] == rows(pages["/"])[0][0])  # the first row of the home table, read whole
        page, record = pdf.pages[image["page"] - 1], recs[image["record_id"]]
        inside = page.crop(image["box"]).extract_text()
        assert all(record[name]["quote"] in inside for name in ("bid_name", "vendor", "amount", "renewals_left"))
        (staff,) = [t for t in texts[image["page"]] if t[1] == record["contract_number"]["quote"]]
        assert all(staff[i] and staff[i] not in inside for i in unread)
    assert sum(i["marked"] is None for i in images) == 4
    assert f'<a href="#{record["record_id"]}">this row of the table below</a>' in pages["/"]


def test_each_clipping_sits_under_its_row_and_the_words_beside_it_name_its_columns(built):
    """SPEC W21."""
    _, manifest, pages = built
    for page in manifest["pages"]:
        html, count = pages[page["path"]], page["kind"] in ("agency", "trade")
        under = re.findall(r'<tr id="([^"]+)" data-record=(?:(?!</tr>).)*</tr>\n<tr class="printed"><td colspan="(\d+)"><img src="/clips/([^"]+)\.png"', html, flags=re.S)
        assert [(a, b) for a, _, b in under] == [(rid, rid) for rid in page["records"] if count], page["path"]
        heads = len(re.findall("<th[ >]", html))
        assert {int(n) for _, n, _ in under} == ({heads} if count else set()), page["path"]
        said = '<span class="heads">In the file: Bid Name, Supplier Name, State, Contract Amt., Contract Origin Date, BEGIN, END, Renewals Remaining</span>'
        assert html.count(said) == len(under), page["path"]
        assert ("Yellow on the amount there is this site's mark." in html) == count, page["path"]


def test_no_clipping_is_made_when_the_row_does_not_print_the_records_quotes(tmp_path):
    """The check that must fail: a record changed after verifying gets no image."""
    record = records()[0]
    columns = yaml.safe_load((REPO / "config" / "registers.yaml").read_text("utf-8"))["registers"][0]["columns"]
    page = clip.open_page(REPO / record["source_path"], record["row"]["page"])
    assert clip.clip(page, record, columns, tmp_path / "good.png") and (tmp_path / "good.png").is_file()
    for name, quote in (("amount", "$95,000.01"), ("vendor", "Some Other Company"), ("term_end", "9 30 27")):
        changed = {**record, name: {**record[name], "quote": quote}}
        assert clip.clip(page, changed, columns, tmp_path / f"{name}.png") is None
        assert not (tmp_path / f"{name}.png").exists()
    left_out = {name: field for name, field in record.items() if name != "amount"}  # the row prints one, and the record has none
    assert clip.clip(page, left_out, columns, tmp_path / "none.png") is None
    other_row = {**record, "row": {**record["row"], "row": record["row"]["row"] + 1}}  # the row is the one the record names
    assert clip.clip(page, other_row, columns, tmp_path / "row.png") is None
    other_page = {**record, "row": {**record["row"], "page": record["row"]["page"] + 1}}
    assert clip.clip(page, other_page, columns, tmp_path / "page.png") is None


def test_robots_sitemap_and_llms_files(built):
    out, manifest, _ = built
    robots = (out / "robots.txt").read_text(encoding="utf-8")
    for bot in site.BOTS:
        assert f"User-agent: {bot}\nAllow: /" in robots
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
    for page in manifest["pages"]:
        assert f"<loc>{site.SITE_URL}{page['path']}</loc><lastmod>20" in sitemap
    assert (out / "llms.txt").read_text(encoding="utf-8").startswith("# Makai Acquisitions")


def test_the_banner_follows_the_review_flag(tmp_path):
    """SPEC W12 and review 2026-12-29, note N12. The banner is up for a FAIL and down once a review clears it."""
    for name in ("config", "data", "raw", "reviews", "runs"):
        shutil.copytree(REPO / name, tmp_path / name)
    flag = tmp_path / "reviews" / "status.json"
    for status, shown in (("under review", True), ("clear", False)):
        flag.write_text(json.dumps({"status": status, "since": "2026-12-27", "gate": "G1", "verdict": "FAIL" if shown else
                                    "PASS", "review": "reviews/2026-12-27.md"}), encoding="utf-8")
        manifest = site.build(tmp_path, tmp_path / "public")
        for page in manifest["pages"]:
            html = (tmp_path / "public" / page["path"].strip("/") / "index.html").read_text(encoding="utf-8")
            assert ("Under review." in html) == shown, (status, page["path"])
            assert ('class="banner"' in html) == shown, (status, page["path"])
            if page["kind"] in ("agency", "trade", "rebids"):  # A9. The answer a program takes away carries the banner too
                assert ('"text": "Under review. A review of this site\'s records on December 27, 2026 did not pass.' in html) == shown, page["path"]


def test_the_build_refuses_a_record_that_is_not_verified(tmp_path):
    for name in ("config", "data", "reviews", "runs"):
        shutil.copytree(REPO / name, tmp_path / name)
    (tmp_path / "raw").symlink_to(REPO / "raw")  # the build reads the fetch dates from raw/index.jsonl
    path = tmp_path / "data" / "records" / "arlington-contract-list.jsonl"
    lines = path.read_text(encoding="utf-8").split("\n")
    lines[0] = json.dumps({**json.loads(lines[0]), "verified": False})
    path.write_text("\n".join(lines), encoding="utf-8")
    with pytest.raises(site.BuildError, match="not verified"):
        site.build(tmp_path, tmp_path / "public")
    assert not (tmp_path / "public").exists()
