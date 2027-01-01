"""Page checks V6, V7, V8, V10 and V11. Each fixture damages a private copy of the built site and must fail its check."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import zlib
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
import pytest
import yaml
from PIL import Image

from tests.conftest import ARLINGTON_PDF, REPO as CODE, SITE_REPO as REPO
from tests.test_site_filters import needs_browser
from verify import htmlread, style
from verify import site as checks
from verify.verify import trade_slugs
from web import build, clip

ARLINGTON = "/agencies/arlington/"
SPANS = (1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3, 3, 1)  # the drawn columns under each heading of the Arlington list


class Case:
    """A private copy of the built site, and a repo root whose folders can be swapped one by one."""

    def __init__(self, tmp: Path, built: Path):
        self.out, self.root = tmp / "public", tmp / "repo"
        shutil.copytree(built, self.out, copy_function=lambda one, two: os.link(one, two) if one.endswith(".png") else shutil.copy2(one, two))
        self.root.mkdir()
        for name in ("config", "data", "raw", "reviews", "runs"):
            (self.root / name).symlink_to(REPO / name)

    def file(self, path: str) -> Path:
        return self.out / path.strip("/") / "index.html" if path.endswith("/") else self.out / path

    def read(self, path: str) -> str:
        return self.file(path).read_text(encoding="utf-8")

    def edit(self, path: str, old: str, new: str, count: int = 1) -> None:
        """In what a reader sees, when the words stand there. The JSON-LD block in the head says some of them too."""
        text = self.read(path)
        assert old in text, (path, old)
        head, end, body = text.partition("</head>")
        if old in body:
            text = head + end + body.replace(old, new, count)
        else:
            text = text.replace(old, new, count)
        self.file(path).write_text(text, encoding="utf-8")

    def add(self, path: str, html: str) -> None:
        self.edit(path, "</main>", html + "</main>")

    def swap(self, path: str, one: str, two: str) -> None:
        text = self.read(path)
        assert one in text and two in text and one != two
        self.file(path).write_text(text.replace(one, "\0", 1).replace(two, one, 1).replace("\0", two, 1), encoding="utf-8")

    def own(self, name: str) -> Path:
        """Makes one folder of the root a private copy."""
        (self.root / name).unlink()
        shutil.copytree(REPO / name, self.root / name)
        return self.root / name

    def manifest(self, change) -> None:
        body = json.loads(self.read("site-manifest.json"))
        change(body)
        self.file("site-manifest.json").write_text(json.dumps(body), encoding="utf-8")

    def folder(self, name: str) -> Path:
        """The root's folder as a private copy, made on first use."""
        return self.own(name) if (self.root / name).is_symlink() else self.root / name

    def records(self, change) -> None:
        """Changes the published records, then logs the file as the one the verifier published, as a passing run would."""
        path = self.folder("data") / "records" / "arlington-contract-list.jsonl"
        body = checks.jsonl(path)
        body = change(body) or body
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in body), encoding="utf-8")
        self.publish(path)

    def publish(self, path: Path) -> None:
        log = self.folder("runs") / "2026-12-29T0312Z"
        body, run = (json.loads((log / name).read_text("utf-8")) for name in ("checks.json", "manifest.json"))
        next(s for s in body["sources"] if s["id"] == path.stem)["published"] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        next(s for s in run["sources"] if s["id"] == path.stem)["rows"].update({"emitted": len(checks.jsonl(path))})
        for name, one in (("checks.json", body), ("manifest.json", run)):
            (log / name).write_text(json.dumps(one), encoding="utf-8")

    def rebuild(self) -> None:
        build.build(self.root, self.out)

    def result(self) -> dict:
        return checks.check_site(self.root, self.out)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("site") / "public"
    build.build(REPO, out)
    return out


@pytest.fixture
def case(built, tmp_path):
    return Case(tmp_path, built)


@pytest.fixture(scope="module")
def truth():
    return checks.Truth(REPO)


def rows(html: str) -> list[str]:
    return re.findall(r'<tr id="[^"]+" data-record=.*?</tr>', html, flags=re.S)


def cell(row: str, name: str) -> str:
    return re.search(rf'<td data-field="{name}".*?</td>', row, flags=re.S).group(0)


def in_first_row(case: Case, old: str, new: str, path: str = ARLINGTON) -> None:
    row = rows(case.read(path))[0]
    assert re.search(old, row), old
    case.edit(path, row, re.sub(old, new, row, count=1))


BLOCK = re.compile(r'<script type="application/ld\+json">(.*?)</script>\n')  # SPEC A9
NEST = "[" * 5000 + "]" * 5000

def for_programs(change, path: str = ARLINGTON):
    """Damages the JSON-LD block of a page. change gets the things in it by their type."""
    def damage(case):
        text = case.read(path)
        old = BLOCK.search(text).group(1)
        things = json.loads(old)
        change({one["@type"]: one for one in things})
        new = json.dumps(things, ensure_ascii=False)
        assert new != old
        case.file(path).write_text(text.replace(old, new, 1), encoding="utf-8")
    return damage


def in_the_answer(change, path: str = "/rebids/"):
    def damage(things):
        answer = things["FAQPage"]["mainEntity"][0]["acceptedAnswer"]
        answer["text"] = change(answer["text"])
    return for_programs(damage, path)


# -- V6 fixtures --------------------------------------------------------------------------------

def answer_for_programs_wrong(case):
    in_the_answer(lambda text: text.replace("$55,000,000.00", "$5,500,000.00"), ARLINGTON)(case)

def answer_for_programs_without_the_files_date(case):
    in_the_answer(lambda text: text.split("\n")[0])(case)

def source_link_spelled_out(case):
    """The words of the tag in place of the tag. </> shows nothing and parts the text as a tag would."""
    was = re.search(r'<a href="([^"]*)">(page 1)</a>', rows(case.read(ARLINGTON))[0])
    case.edit(ARLINGTON, was.group(0), f'&lt;a href="{was.group(1)}"&gt;</>{was.group(2)}</>&lt;/a&gt;')

def words_where_the_rows_begin(case):
    """verify/site.py once wrote [row] where a page's rows stand."""
    case.edit("/trades/hvac/", "<tbody>\n", "<tbody>[row]")

def two_attributes_in_one(case):
    case.edit("/trades/hvac/", '<span data-q="amount" class="mono hl">', """<span class='mono hl" data-q="amount'>""")

def dataset_left_out(case):
    text = case.read(ARLINGTON)
    things = json.loads(BLOCK.search(text).group(1))
    assert things.pop()["@type"] == "Dataset"
    case.file(ARLINGTON).write_text(text.replace(BLOCK.search(text).group(1), json.dumps(things, ensure_ascii=False)), encoding="utf-8")

def trail_that_skips_a_step(case):
    for_programs(lambda things: things["BreadcrumbList"]["itemListElement"].pop(1), "/trades/hvac/")(case)

def city_named_as_the_maker(case):
    for_programs(lambda things: things["Dataset"].update(creator=things["Dataset"]["isBasedOn"]["publisher"]))(case)

def row_removed(case):
    case.edit(ARLINGTON, rows(case.read(ARLINGTON))[40], "")

def row_shown_twice(case):
    row = rows(case.read(ARLINGTON))[3]
    case.edit(ARLINGTON, row, row + row)

def two_rows_out_of_order(case):
    case.swap("/rebids/", *rows(case.read("/rebids/"))[4:6])

def row_of_another_trade(case):
    row = rows(case.read("/trades/janitorial/"))[0]
    case.edit("/trades/hvac/", "<tbody>\n", "<tbody>\n" + row)

def row_no_record_backs(case):
    case.edit("/trades/hvac/", "</tbody>", "<tr><td>City of Arlington</td><td>Some Company</td></tr></tbody>")

def contract_table_as_a_plain_one(case):
    case.edit("/trades/hvac/", '<table class="ledger" ', '<table class="ledger plain" ')

def row_with_no_link(case):
    in_first_row(case, r'<a href="[^"]+">(page \d+)</a>', r"\1")

def link_to_another_page(case):
    in_first_row(case, r"#page=\d+", "#page=7")

def link_to_another_address(case):
    in_first_row(case, r'href="https://www\.arlingtontx\.gov/', 'href="https://example.org/')

def amounts_swapped(case):
    one, two = (cell(row, "amount") for row in rows(case.read(ARLINGTON))[:2])
    case.swap(ARLINGTON, one, two)

def one_digit_changed(case):
    in_first_row(case, r"\$95,000\.00", "$96,000.00")

def wrapped_value_joined(case):
    case.edit(ARLINGTON, "NetSync/<wbr>E<br>SRI", "NetSync/<wbr>E SRI")

def headings_swapped(case):
    case.swap(ARLINGTON, "<th>Begins</th>", "<th>Ends</th>")

def cells_swapped(case):
    row = rows(case.read(ARLINGTON))[0]
    start, end = cell(row, "term_start"), cell(row, "term_end")
    case.edit(ARLINGTON, start + end, end + start)

def read_date_wrong(case):
    in_first_row(case, "2026-09-30</span></td>", "2026-09-29</span></td>")

def days_wrong(case):
    case.edit("/rebids/", '<td data-field="days_left" class="mono">2 days</td>', '<td data-field="days_left" class="mono">3 days</td>')

def past_row_not_marked(case):
    in_first_row(case, ' class="past"', "")

def words_added_to_a_cell(case):
    in_first_row(case, "</span></td><td data-field=\"bid_name\">", " Inc.</span> family owned</td><td data-field=\"bid_name\">")

def word_added_beside_a_quote(case):
    in_first_row(case, "</span></td><td data-field=\"term_start\">", "</span> a year</td><td data-field=\"term_start\">")

def quote_marked_up(case):
    in_first_row(case, r'\$95,000\.00', '$95,<a href="/">000</a>.00')

def missing_field_not_said(case):
    case.edit(ARLINGTON, '<span class="none">no contract number read</span>', "")

def filter_value_wrong(case):
    in_first_row(case, 'data-days="-89"', 'data-days="89"')

def headline_count_wrong(case):
    case.edit(ARLINGTON, '<span data-count="open" class="mono">202</span>', '<span data-count="open" class="mono">203</span>')

def headline_count_left_out(case):
    case.edit("/", '<span data-count="agencies" class="mono">1</span>', "one")

def count_of_nothing(case):
    case.add("/about/", '<p><span data-count="customers" class="mono">40</span> customers</p>')

def bare_number(case):
    case.edit(ARLINGTON, '<span data-count="rows_in" class="mono">339</span>', "340")

def number_in_the_copy(case):
    case.add("/about/", "<p>Contractors here save 20 percent.</p>")

def number_in_a_title(case):
    case.edit("/rebids/", "end in the next 180 days?</title>", "end in the next 90 days?</title>")

def made_up_quote_in_the_copy(case):
    case.add(ARLINGTON, '<p>The lowest is <span data-q="amount" class="q mono">$95,000.01</span> (<a href="#arlington-23-0197R2-bf260ac2">row</a>).</p>')

def quote_with_no_row(case):
    case.add(ARLINGTON, '<p>The lowest is <span data-q="amount" class="q mono">$95,000.00</span>.</p>')

def largest_is_not_the_largest(case):
    text = case.read(ARLINGTON)
    answer = re.search(r"Of those with an amount.*?</p>", text).group(0)
    second = next(r for r in rows(text) if 'data-amount="9' in r and 'class="past"' not in r and 'data-days=""' not in r)
    rid = re.search(r'id="([^"]+)"', second).group(1)
    quote = {n: re.search(rf'<span data-q="{n}"[^>]*>(.*?)</span>', second, flags=re.S).group(1) for n in ("vendor", "amount", "term_end")}
    case.edit(ARLINGTON, answer, f'Of those with an amount that reads as a number, the largest is <b><span data-q="amount" class="q mono">{quote["amount"]}</span></b>, '
              f'listed for <span data-q="vendor" class="q">{quote["vendor"]}</span>, with an end date of <span data-q="term_end" class="q mono">'
              f'{quote["term_end"]}</span> (<a href="#{rid}">row</a>).</p>')

def look_up_count_wrong(case):
    case.edit("/", 'data-count-of="/trades/hvac/">5 rows', 'data-count-of="/trades/hvac/">6 rows')

def look_up_name_wrong(case):
    case.swap("/trades/", ">HVAC</a>", ">Janitorial</a>")

def look_up_line_missing(case):
    line = next(li for li in re.findall(r"<li>.*?</li>", case.read("/")) if "/trades/hvac/" in li)
    case.edit("/", line, "")

def filter_choice_count_wrong(case):
    case.edit(ARLINGTON, "Ends within 90 days (60)", "Ends within 90 days (61)")

def filter_choice_name_wrong(case):
    case.edit(ARLINGTON, "Ends within 90 days (60)", "Ends within 60 days (60)")

def rows_shown_wrong(case):
    case.edit(ARLINGTON, "<span data-shown>333</span> of 333", "<span data-shown>333</span> of 339")

def page_missing(case):
    shutil.rmtree(case.out / "trades" / "hvac")

def page_no_one_expects(case):
    shutil.copytree(case.out / "about", case.out / "pricing")

def proof_calls_a_check_passed(case):
    case.edit("/proof/", 'Page fidelity</td><td data-field="result">not built</td>', 'Page fidelity</td><td data-field="result">pass</td>')

def correction_changed(case):
    case.edit("/corrections/", ">Resoluti on</td>", ">Resolution</td>")

def reason_left_out(case):
    case.edit("/method/", "held back: the supplier is printed as a person&#x27;s name with no business name", "other")

def manifest_records_wrong(case):
    case.manifest(lambda m: m["pages"][1]["records"].pop())

def counts_under_the_wrong_labels(case):
    case.swap("/", '<span data-count="contracts" class="mono">333</span>', '<span data-count="rebids" class="mono">111</span>')

def another_trade_in_a_heading(case):
    case.edit("/trades/hvac/", "<h1>Who holds HVAC", "<h1>Who holds janitorial")

def another_trade_in_a_title(case):
    case.edit("/trades/hvac/", "<title>Who holds HVAC", "<title>Who holds janitorial")
    case.edit("llms.txt", "Who holds HVAC", "Who holds janitorial")

def another_agency_in_a_sentence(case):
    case.edit("/method/", "<p>City of Arlington: the list", "<p>City of Dallas: the list")

def begin_date_called_the_end_date(case):
    case.edit(ARLINGTON, '<span data-q="term_end" class="q mono">12 31 26</span>', '<span data-q="term_start" class="q mono">6 1 17</span>')

def another_trades_words(case):
    case.edit("/trades/hvac/", "hvac, air conditioning, heating and air, chiller, boiler", "janitorial, custodial, cleaning services")

def words_changed_after_the_records_were_matched(case):
    path = case.own("config") / "trades.yaml"
    path.write_text(path.read_text("utf-8").replace("[hvac, air conditioning, heating and air, chiller, boiler]", "[boiler]"), encoding="utf-8")
    case.rebuild()

def was_and_now_swapped(case):
    case.swap("/corrections/", "<th>Was</th>", "<th>Now, as printed</th>")

def quote_in_the_footer(case):
    case.edit("/", "<footer>\n", '<footer>\n<p>Largest: <span data-q="amount" class="q mono">$99,000,000.00</span></p>\n')

def table_in_the_footer(case):
    case.edit("/about/", "<footer>\n", '<footer>\n<table class="ledger plain"><tbody><tr><td>Contractors helped</td><td>4,000</td></tr></tbody></table>\n')

def text_loose_in_a_table(case):
    case.edit(ARLINGTON, "<tbody>\n", "<tbody>\nTotal $999,999,999\n")

def text_loose_in_a_row(case):
    in_first_row(case, '</td><td data-field="bid_name">', '</td>None<td data-field="bid_name">')

def text_in_the_head(case):
    case.edit("/about/", "</head>", "None</head>")

def text_after_the_body(case):
    case.edit("/about/", "</body>", "</body><p>40 cities covered.</p>")

def sentence_no_one_approved(case):
    case.add("/about/", "<p>The lists are certified by each city.</p>")

def leftover_code(case):
    case.edit("/about/", "</header>", "{esc(read)}</header>")

def yellow_on_another_cell(case):
    in_first_row(case, '<span data-q="vendor">', '<span data-q="vendor" class="hl">')

def legend_left_out(case):
    text = case.read(ARLINGTON)
    case.edit(ARLINGTON, re.search(r'<span class="legend">.*?</span>', text).group(0), "")

def menu_left_out(case):
    text = case.read(ARLINGTON)
    case.edit(ARLINGTON, re.search(r"<nav.*?</nav>", text, flags=re.S).group(0), "")

def look_up_headings_swapped(case):
    case.swap("/", "Look up by agency", "Look up by trade")

def filters_left_out(case):
    text = case.read(ARLINGTON).replace('<script src="/filter.js" defer></script>\n', "")
    case.file(ARLINGTON).write_text(re.sub(r"<form.*?</form>\n", "", text, flags=re.S), encoding="utf-8")

def order_names_swapped(case):
    case.swap(ARLINGTON, "Amount, largest first", "Supplier, A to Z")

def proof_links_to_an_older_run(case):
    case.edit("/proof/", "2026-12-29T0312Z/checks.json", "2026-12-27T0751Z/checks.json")

def second_caption(case):
    case.edit("/", "</figcaption>", "</figcaption><figcaption>Photo of the signed contract.</figcaption>")

def llms_says_more(case):
    case.edit("llms.txt", "> Who holds", "> 500 contracts in 5 cities. Who holds")

def manifest_run_wrong(case):
    case.manifest(lambda m: m["pages"][1].update(run_id="2026-12-27T0751Z"))

def manifest_not_a_manifest(case):
    case.file("site-manifest.json").write_text("[]")

def record_changed_after_it_was_published(case):
    path = case.own("data") / "records" / "arlington-contract-list.jsonl"
    path.write_text(path.read_text("utf-8").replace('"value": 55000000.0, "quote": "$55,000,000.00"', '"value": 5500000.0, "quote": "$5,500,000.00"', 1), encoding="utf-8")
    case.rebuild()

def record_not_verified(case):
    case.records(lambda records: records[0].update(verified=False))

def amount_on_another_basis(case):
    case.records(lambda records: records[0]["amount"].update(basis="annual"))

def source_no_one_asked(case):
    case.records(lambda records: records[0].update(source_url="https://example.org/list.pdf"))

def request_log_lost(case):
    path = case.own("raw") / "index.jsonl"
    path.write_text("".join(line + "\n" for line in path.read_text("utf-8").split("\n") if line and "arlington" not in line), encoding="utf-8")


# -- V7 fixtures --------------------------------------------------------------------------------

def block_dated_a_day_late(case):
    for_programs(lambda things: things["FAQPage"].update(dateModified="2026-12-29"), "/rebids/")(case)

def file_called_new_in_the_block(case):
    for_programs(lambda things: things["Dataset"]["isBasedOn"].update(dateModified="2026-12-28"))(case)

def page_dated_a_day_late(case):
    text = case.read(ARLINGTON)
    case.file(ARLINGTON).write_text(text.replace("December 28, 2026", "December 29, 2026").replace('datetime="2026-12-28"', 'datetime="2026-12-29"'), encoding="utf-8")

def answer_dated_a_day_late(case):
    case.edit("/rebids/", "As of December 28, 2026", "As of December 29, 2026")

def stamp_left_out(case):
    text = case.read("/trades/hvac/")
    case.edit("/trades/hvac/", re.search(r'<div class="stamp">.*?</div>', text, flags=re.S).group(0), "")

def stamp_names_another_run(case):
    case.edit(ARLINGTON, "Run 2026-12-28T2129Z.", "Run 2026-12-29T0312Z.")

def date_element_wrong(case):
    case.edit(ARLINGTON, '<time datetime="2026-12-28">', '<time datetime="2026-12-27">')

def old_file_not_flagged(case):
    text = case.read(ARLINGTON)
    case.edit(ARLINGTON, re.search(r' <span class="old">.*?</span>', text).group(0), "")

def old_file_flag_wrong(case):
    text = case.read(ARLINGTON)
    age = re.search(r"That is (\d+) days before", text).group(1)
    case.edit(ARLINGTON, f"That is {age} days before", f"That is {int(age) - 100} days before")

def file_date_left_out(case):
    text = case.read(ARLINGTON)
    case.edit(ARLINGTON, re.search(r" The file itself is dated .*? GMT\.", text).group(0), "")

def built_from_an_older_run(case):
    runs = case.own("runs")
    last = sorted(p for p in runs.iterdir() if (p / "checks.json").is_file())[-1]
    later = runs / "2027-01-15T1107Z"
    shutil.copytree(last, later)
    for name in ("manifest.json", "checks.json"):
        (later / name).write_text((later / name).read_text("utf-8").replace(last.name, later.name), encoding="utf-8")

def request_not_in_the_run_log(case):
    path = case.own("raw") / "index.jsonl"
    kept = path.read_text("utf-8").rstrip("\n").split("\n")
    last = json.loads([line for line in kept if "arlington-contract-list" in line][-1])
    path.write_text("\n".join(kept + [json.dumps({**last, "fetched_at": "2026-12-28T23:59:00Z"})]) + "\n", encoding="utf-8")

def sitemap_date_wrong(case):
    case.edit("sitemap.xml", "<lastmod>2026-12-28</lastmod>", "<lastmod>2026-12-29</lastmod>")

def last_check_wrong(case):
    case.edit("/", "Result: pass.", "Result: all pass.")

def last_review_wrong(case):
    case.edit("/proof/", "verdict PASS WITH NOTES", "verdict PASS")

def sitemap_without_dates(case):
    case.file("sitemap.xml").write_text(re.sub(r"<lastmod>.*?</lastmod>", "", case.read("sitemap.xml")), encoding="utf-8")

def later_run(case, run: str, change=lambda entry: None) -> None:
    """A daily run after the last one that published nothing, as when the agency's site is down or a check failed."""
    log = case.folder("runs") / run
    shutil.copytree(case.root / "runs" / "2026-12-29T0312Z", log)
    for name in ("manifest.json", "checks.json"):
        body = json.loads((log / name).read_text("utf-8").replace("2026-12-29T0312Z", run))
        entry = next(s for s in body["sources"] if s["id"] == "arlington-contract-list")
        if name == "manifest.json":
            change(entry)
        else:
            entry.pop("published")
            body.update(result="fail", checked_at=run[:10] + "T11:08:00Z")
        (log / name).write_text(json.dumps(body), encoding="utf-8")

def silent_site_not_flagged(case):
    later_run(case, "2027-01-20T1107Z", lambda entry: entry.update(documents=[], rows=None))
    case.rebuild()
    text = case.read(ARLINGTON)
    case.edit(ARLINGTON, re.search(r" <span class=\"old\">The agency&#x27;s site last|<span class=\"old\">The agency's site last", text).group(0), '<span class="old">It last')

def second_agency(case, pick, agency="City of Mesquite", day="2026-12-28", files=1) -> None:
    """A second list with rows of its own, read from one stored file or two."""
    source_id, run, rows = "second-list", "2026-12-28T2129Z", [r for r in checks.jsonl(REPO / "data/records/arlington-contract-list.jsonl") if pick(r)][:12]
    for name, key, change in (("sources", "sources", {"id": source_id, "agency": agency, "urls": ["https://www.cityofmesquite.com/a.pdf"]}),
                              ("registers", "registers", {"source_id": source_id, "record_prefix": "second"})):
        path = case.folder("config") / f"{name}.yaml"
        body = yaml.safe_load(path.read_text("utf-8"))
        path.write_text(yaml.safe_dump({**body, key: body[key] + [{**body[key][0], **change}]}), encoding="utf-8")
    old, logs, records = (REPO / rows[0]["source_path"]).read_bytes(), [], []
    (case.folder("raw") / source_id).mkdir()
    for n in range(files):
        sha = hashlib.sha256(old + b"%d" % n).hexdigest()
        path = f"raw/{source_id}/{sha}.pdf"
        (case.root / path).write_bytes(old + b"%d" % n)
        logs.append({"source_id": source_id, "sha256": sha, "http_status": 200, "fetched_at": f"{day}T21:31:00Z", "run_id": run, "url": "https://www.cityofmesquite.com/a.pdf"})
        records += [{**r, "record_id": r["record_id"].replace("arlington", "second"), "agency": agency, "source_id": source_id, "source_url": logs[-1]["url"], "source_sha256": sha,
                     "source_path": path, "fetched_at": logs[-1]["fetched_at"], "run_id": run} for r in rows[n::files]]
    with (case.root / "raw" / "index.jsonl").open("a", encoding="utf-8") as index:
        index.writelines(json.dumps(line) + "\n" for line in logs)
    path = case.folder("data") / "records" / f"{source_id}.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    entry = {"id": source_id, "documents": logs, "rows": {"in": len(records), "emitted": len(records), "dropped": 0, "dropped_by_reason": {}}}
    for log, name in ((run, "manifest.json"), ("2026-12-29T0312Z", "manifest.json"), ("2026-12-29T0312Z", "checks.json")):
        file = case.folder("runs") / log / name
        body = json.loads(file.read_text("utf-8"))
        file.write_text(json.dumps({**body, "sources": body["sources"] + [entry]}), encoding="utf-8")
    case.publish(path)

def ends_soon(record) -> bool:
    return "2026-12-28" <= ((record.get("term_end") or {}).get("value") or "") <= "2027-06-26"

def two_agencies_fetched_on_two_days(case):
    second_agency(case, ends_soon, day="2026-12-27")
    case.rebuild()

def records_of_two_files(case):
    second_agency(case, ends_soon, files=2)


# -- V8 fixtures --------------------------------------------------------------------------------

def block_left_out(case):
    case.edit("/about/", BLOCK.search(case.read("/about/")).group(0), "")

def block_cut_short(case):
    case.edit("/about/", "]</script>", "</script>")

def block_no_browser_finds(case):
    case.edit("/about/", 'type="application/ld+json"', 'type="application/ld&#1;+json"')

def tag_no_browser_knows(case):
    case.edit("/about/", '<link rel="stylesheet"', '<lin\u212a rel="stylesheet"')

def block_says_more_than_the_page(case):
    for_programs(lambda things: things["Organization"].update(description="Trusted by 500 contractors."), "/")(case)

def notice_removed(case):
    case.edit("/rebids/", f'<p class="notice top">{build.NOTICE}</p>\n', "")

def notice_not_at_the_foot(case):
    case.edit("/rebids/", f'<footer>\n<p class="notice">{build.NOTICE}</p>', "<footer>")

def notice_hidden(case):
    case.edit("/rebids/", '<p class="notice top">', '<p class="notice top" hidden>')

def phone_number(case):
    case.add("/about/", "<p>Call 817-459-6300.</p>")

def phone_number_split_by_a_tag(case):
    case.add("/about/", "<p>Call (817) <b>459</b>-6300.</p>")

def phone_number_with_no_marks(case):
    case.add("/about/", "<p>Call 8174596300.</p>")

def phone_number_in_a_label(case):
    case.edit("/", 'alt="One row of', 'alt="817.459.6300 One row of')

def email_address(case):
    case.add("/about/", "<p>Write to purchasing&#64;example.gov.</p>")

def mail_link(case):
    case.add("/about/", '<p><a href="mailto:x">Write</a></p>')

def email_in_llms(case):
    case.edit("llms.txt", "# Makai", "# buyer@example.gov Makai")

def row_hidden(case):
    in_first_row(case, "<tr ", "<tr hidden ")

def row_hidden_by_style(case):
    in_first_row(case, "<tr ", '<tr style="display:none" ')

def script_in_the_page(case):
    case.edit(ARLINGTON, "</head>", "<script>document.title = 1</script></head>")

def script_from_elsewhere(case):
    case.edit("/about/", "</head>", '<script src="https://example.org/a.js" defer></script></head>')

def script_on_an_element(case):
    case.edit("/about/", "<h1>", '<h1 onclick="go()">')

def frame(case):
    case.add("/about/", '<iframe src="https://example.org/"></iframe>')

def form_without_scripts(case):
    case.edit(ARLINGTON, '<form class="filters" hidden', '<form class="filters"')

def table_inside_the_hidden_form(case):
    text = case.read(ARLINGTON)
    case.file(ARLINGTON).write_text(text.replace("</form>\n", "", 1).replace("</table>", "</table></form>", 1), encoding="utf-8")

def dead_link(case):
    case.edit("/about/", 'href="/method/"', 'href="/methods/"')

def dead_anchor(case):
    case.edit(ARLINGTON, 'href="#arlington-16-0134-ae23b298"', 'href="#arlington-16-0134"')

def link_to_a_site_that_is_no_source(case):
    case.add("/about/", '<p><a href="https://example.org/">A partner</a></p>')

def link_to_a_file_the_repo_lacks(case):
    case.edit("/proof/", "/checks.json", "/check.json")

def robots_closes_a_page(case):
    case.edit("robots.txt", "User-agent: GPTBot\nAllow: /", "User-agent: GPTBot\nDisallow: /proof/")

def robots_forgets_a_crawler(case):
    case.edit("robots.txt", "User-agent: PerplexityBot\nAllow: /\n\n", "")

def sitemap_misses_a_page(case):
    case.edit("sitemap.xml", "<url><loc>https://makaiacquisitions.com/rebids/</loc><lastmod>2026-12-28</lastmod></url>\n", "")

def llms_misses_a_page(case):
    case.edit("llms.txt", "](https://makaiacquisitions.com/rebids/)", "](https://makaiacquisitions.com/rebid/)")

def style_sheet_not_the_approved_one(case):
    case.edit("style.css", "--mark: #ffe85c", "--mark: #ffe85d")

def script_not_the_approved_one(case):
    case.edit("filter.js", "form.hidden = false;", 'form.hidden = false; rows[0].cells[2].textContent += " (ended)";')

def license_missing(case):
    (case.out / "fonts" / "LICENSE-ibm-plex-mono.txt").unlink()

def font_cut_short(case):
    path = case.out / "fonts" / "ibm-plex-mono-latin-400-normal.woff2"
    path.write_bytes(path.read_bytes()[:100])

def file_no_one_expects(case):
    (case.out / "CNAME").write_text("example.org")

def no_banner_under_review(case):
    path = case.own("reviews") / "status.json"
    path.write_text(json.dumps({**json.loads(path.read_text("utf-8")), "status": "under review", "verdict": "FAIL"}), encoding="utf-8")

def banner_when_clear(case):
    case.edit("/", "</header>", '<p class="banner">Under review.</p></header>')

def alert_price(case):
    case.add("/about/", "<p>Alerts are $19 a month.</p>")

def comment(case):
    case.edit("/about/", "<h1>", "<!-- draft --><h1>")

def tag_never_closed(case):
    case.edit("/about/", "</h1>", "")

def attribute_given_twice(case):
    in_first_row(case, "<tr ", '<tr data-days="5" ')

def closed_to_search(case):
    case.edit("/about/", "</head>", '<meta name="robots" content="noindex"></head>')

def no_phone_width(case):
    case.edit("/about/", '<meta name="viewport" content="width=device-width, initial-scale=1">\n', "")

def two_ids(case):
    case.edit("/about/", "<h1>", '<h1 id="a"><span id="a"></span>')

def bar_tags_not_closed(case):
    case.file(ARLINGTON).write_text(re.sub(r"(<(?:path|rect) [^>]*)/>", r"\1>", case.read(ARLINGTON)), encoding="utf-8")

def list_inside_a_paragraph(case):
    case.add("/about/", "<p><ul><li>Free</li></ul></p>")

def stamp_inside_the_hidden_form(case):
    text = case.read("/rebids/")
    one = re.search(r'<div class="stamp">.*?</div>', text, flags=re.S).group(0)
    case.file("/rebids/").write_text(text.replace(one, "", 1).replace("</form>", one + "</form>", 1), encoding="utf-8")

def button_with_no_form(case):
    case.add("/about/", '<p><button type="button">Show expired rows</button></p>')

def text_before_the_notice(case):
    case.edit("/about/", "<body>\n", "<body>\nNone\n")

def empty_body(case):
    case.edit("/about/", "<body>", "<body></body>")

CONTACTS = ("(817)-459-6300", "(817) - 459-6300", "817-459-6300x12", "817-4596300", "(817)4596300", "Ph.8174596300", "8174596300x12",
            "817\u2212459\u22126300", "817-459-63\n00", "sales@artexover\nhead.com", "sales @ artex.com")

def contact_in_a_quote(shape: str):
    def fixture(case):
        case.records(lambda records: records[0]["vendor"].update(quote=records[0]["vendor"]["quote"] + "\n" + shape))
        case.rebuild()
    fixture.__name__ = "contact_in_a_quote_" + re.sub(r"\W+", "_", shape)
    return fixture

def contact_as_a_contract_number(shape: str):
    def fixture(case):
        case.records(lambda records: records[0]["contract_number"].update(quote="23-0197R2\n" + shape))
        case.rebuild()
    fixture.__name__ = "contact_as_a_contract_number_" + re.sub(r"\W+", "_", shape)
    return fixture

def phone_in_a_correction(case):
    path = case.own("data") / "corrections.jsonl"
    path.write_text(path.read_text("utf-8").replace("The list wraps this cell", "Call (817)-459-6300. The list wraps this cell", 1), encoding="utf-8")
    case.rebuild()

def failed_review_with_a_clear_flag(case):
    path = case.own("reviews") / "status.json"
    path.write_text(path.read_text("utf-8").replace("PASS WITH NOTES", "FAIL"), encoding="utf-8")

def link_to_nothing(case):
    case.edit(ARLINGTON, '<a href="/corrections/">Report an error</a>', '<a href="#">Report an error</a>')

def link_to_a_page_the_file_lacks(case):
    url = checks.jsonl(REPO / "data/records/arlington-contract-list.jsonl")[0]["source_url"]
    case.add("/about/", f'<p><a href="{url}#page=999">The list</a></p>')

def alert_by_another_name(case):
    case.add("/about/", "<p>Get an email when a contract in your trade is about to end.</p>")


# -- V11 fixtures -------------------------------------------------------------------------------

def picture_with_no_entry(case):
    Image.new("RGB", (40, 40), "red").save(case.out / "clips" / "team.png")
    case.add("/about/", '<figure><img src="/clips/team.png" width="40" height="40" alt="The team"></figure>')

def picture_no_page_shows(case):
    Image.new("RGB", (40, 40), "red").save(case.out / "logo.png")

def entry_removed(case):
    case.manifest(lambda m: m["images"].clear())

def clip_path(case, at: int = 0) -> Path:
    """The file of one listed clipping, as a private copy. A case shares its other clippings with the built site."""
    path = case.out / json.loads(case.read("site-manifest.json"))["images"][at]["path"].strip("/")
    data = path.read_bytes()
    path.unlink()
    path.write_bytes(data)
    return path

def relist(case, change=lambda entry: None) -> None:
    """Lists the image as it now is, so only the drawing itself can give it away."""
    path = clip_path(case)
    with Image.open(path) as image:
        size = image.size
    case.manifest(lambda m: (m["images"][0].update(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), width=size[0], height=size[1]), change(m["images"][0])))

def digit_painted_over(case):
    path = clip_path(case)
    image = Image.open(path).convert("RGB")
    image.paste((255, 255, 255), (700, 35, 716, 65))
    image.save(path)
    relist(case)

def clipping_of_another_row(case):
    records = {r["record_id"]: r for r in checks.jsonl(REPO / "data" / "records" / "arlington-contract-list.jsonl")}
    path = clip_path(case)
    other = next(r for rid, r in records.items() if rid != path.stem and r["row"]["page"] == records[path.stem]["row"]["page"] and "amount" in r)
    columns = checks.Truth(REPO).registers["arlington-contract-list"]["columns"]
    made = clip.clip(clip.open_page(REPO / other["source_path"], other["row"]["page"]), other, columns, path)
    relist(case, lambda entry: entry.update(box=made["box"], marked=made["marked"]))

def crop_takes_in_a_staff_column(case):
    def widen(entry):
        entry["box"][0] -= 40
    case.manifest(lambda m: widen(m["images"][0]))

def mark_on_another_cell(case):
    def move(entry):
        entry["marked"]["field"] = "vendor"
    case.manifest(lambda m: move(m["images"][0]))

def caption_names_another_page(case):
    case.edit("/", "Cropped from page 5 of", "Cropped from page 6 of")

def image_text_wrong(case):
    case.edit("/", "cropped from page 5 of the stored file", "cropped from the stored file")

def bar_too_long(case):
    text = case.read(ARLINGTON)
    width = re.search(r'<rect class="gone" x="[\d.]+" y="4" width="([\d.]+)"', text).group(1)
    case.edit(ARLINGTON, f'y="4" width="{width}"', f'y="4" width="{float(width) + 3}"')

def bar_with_other_dates(case):
    in_first_row(case, 'data-end="2026-09-30"', 'data-end="2026-12-30"')

def bar_missing(case):
    in_first_row(case, r"<svg.*?</svg>", "")

def scale_years_wrong(case):
    case.edit(ARLINGTON, "<span>2025</span><span>2026</span>", "<span>2024</span><span>2025</span>")

def drawing_that_is_no_bar(case):
    case.add("/about/", '<svg class="term" viewBox="0 0 180 16" width="180" height="16"><path d="M0 0V16"/></svg>')

def years_wrong_and_no_scale_named(case):
    case.edit("/rebids/", ' data-scale="2025-01-01 2029-12-31"', "")
    case.edit("/rebids/", "<span>2025</span><span>2026</span>", "<span>2024</span><span>2025</span>")

def bar_with_no_size(case):
    in_first_row(case, r'(class="gone" x="[^"]+" y="4" width=")[^"]+', r"\1nan")

def as_of_line_under_the_bar(case):
    one = rows(case.read(ARLINGTON))[0]
    line = re.search(r'<path class="now"[^>]*/>', one).group(0)
    case.edit(ARLINGTON, one, one.replace(line, "").replace("<rect", line + "<rect", 1))

def picture_turned_by_its_metadata(case):
    path = clip_path(case)
    image, turn = Image.open(path).convert("RGB"), Image.Exif()
    turn[0x0112] = 3
    image.save(path, exif=turn)
    relist(case)

def home_page_without_a_clipping(case):
    text = case.read("/")
    case.edit("/", re.search(r"<h2>A row as the file prints it</h2>\n<figure.*?</figure>\n", text, flags=re.S).group(0), "")

def under(html: str, rid: str) -> str:
    """The line that holds the clipping under a row."""
    return re.search(rf'<tr class="printed"><td colspan="\d+"><img src="/clips/{rid}\.png".*?</tr>', html).group(0)

def row_with_no_clipping(case, at: int = 0):
    """Left out everywhere at once: the page, the list of images and the file."""
    rid = json.loads(case.read("site-manifest.json"))["images"][at]["record_id"]
    for path in case.out.rglob("index.html"):
        text = path.read_text(encoding="utf-8")
        path.write_text(re.sub(rf'\n<tr class="printed"><td colspan="\d+"><img src="/clips/{rid}\.png".*?</tr>', "", text), encoding="utf-8")
    (case.out / "clips" / f"{rid}.png").unlink()
    case.manifest(lambda m: m["images"].pop(at))

def clippings_changed_over(case):
    text, listed = case.read(ARLINGTON), json.loads(case.read("site-manifest.json"))["images"]
    case.swap(ARLINGTON, *(under(text, entry["record_id"]) for entry in listed[:2]))

def clipping_files_changed_over(case):
    """Each entry lists the hash and the size of the file it now has."""
    one, two = clip_path(case, 0), clip_path(case, 1)
    first, second = one.read_bytes(), two.read_bytes()
    one.write_bytes(second)
    two.write_bytes(first)
    def change(m):
        a, b = m["images"][:2]
        for name in ("sha256", "width", "height"):
            a[name], b[name] = b[name], a[name]
    case.manifest(change)

def clipping_of_another_height(case):
    path = clip_path(case)
    image = Image.open(path).convert("RGB")
    image.crop((0, 0, image.size[0], image.size[1] - 8)).save(path)
    relist(case)

def clipping_above_its_row(case):
    text = case.read(ARLINGTON)
    line, one = under(text, rows(text)[0].split('id="')[1].split('"')[0]), rows(text)[0]
    case.edit(ARLINGTON, one + "\n" + line, line + "\n" + one)

def no_amount(case) -> int:
    """The place in the list of a clipping whose record has no amount."""
    have = {r["record_id"] for r in checks.jsonl(REPO / "data" / "records" / "arlington-contract-list.jsonl") if "amount" in r}
    return next(i for i, entry in enumerate(json.loads(case.read("site-manifest.json"))["images"]) if entry["record_id"] not in have)

def paint(case, at: int, color, box) -> None:
    path = clip_path(case, at)
    image = Image.open(path).convert("RGB")
    image.paste(color, box)
    image.save(path)
    case.manifest(lambda m: m["images"][at].update(sha256=hashlib.sha256(path.read_bytes()).hexdigest()))

def mark_where_there_is_no_amount(case):
    at = no_amount(case)
    paint(case, at, (255, 232, 92), (1800, 5, 1850, 15))
    case.manifest(lambda m: m["images"][at].update(marked={"field": "amount", "box": m["images"][at]["box"]}))

def mark_that_names_no_field(case):
    at = no_amount(case)
    paint(case, at, (255, 232, 92), (1800, 5, 1850, 15))
    case.manifest(lambda m: m["images"][at].update(marked={"field": None, "box": m["images"][at]["box"]}))

def faint_block(case):
    paint(case, 0, (250, 250, 250), (60, 5, 300, 15))

def trade_page_with_no_clippings(case):
    text = case.read("/trades/hvac/")
    case.file("/trades/hvac/").write_text(re.sub(r'\n<tr class="printed">.*?</tr>', "", text), encoding="utf-8")

def headings_changed_over(case):
    """The names of two columns, in config/registers.yaml. The site says what that file says."""
    path = case.own("config") / "registers.yaml"
    path.write_text(path.read_text(encoding="utf-8").replace("name: BEGIN", "name: X").replace("name: END", "name: BEGIN").replace("name: X", "name: END"),
                    encoding="utf-8")

def yellow_no_entry_names(case):
    paint(case, no_amount(case), (255, 232, 92), (1800, 5, 1850, 15))

def mark_left_out(case):
    """The amount is not marked, and the entry says so."""
    page = clip.open_page(ARLINGTON_PDF, 1)
    record = checks.jsonl(REPO / "data" / "records" / "arlington-contract-list.jsonl")[0]
    columns = checks.Truth(REPO).registers["arlington-contract-list"]["columns"]
    path = clip_path(case)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(clip, "MARK", (255, 255, 255))
        clip.clip(page, {**record, "action": "another key for the drawing"}, columns, path)
    relist(case, lambda entry: entry.update(marked=None))

def entry_names_a_staff_column(case):
    case.manifest(lambda m: m["images"][0].update(columns=["agent", "contract_administrator"]))

def entry_of_another_kind(case):
    case.manifest(lambda m: m["images"][0].update(kind="photo"))

def entry_with_no_resolution(case):
    case.manifest(lambda m: m["images"][0].update(resolution=None))

def clipping_shows_what_the_record_lacks(case):
    stem = clip_path(case).stem
    case.records(lambda records: [{name: field for name, field in r.items() if (r["record_id"], name) != (stem, "vendor")} for r in records])

def stored_file_changed(case):
    path = next((case.own("raw") / "arlington-contract-list").glob("*.pdf"))
    path.write_bytes(path.read_bytes() + b"\n")


FIXTURES = {
    "V6": [row_removed, row_with_no_link, row_shown_twice, two_rows_out_of_order, row_of_another_trade, row_no_record_backs,
           contract_table_as_a_plain_one, link_to_another_page, link_to_another_address, amounts_swapped, one_digit_changed,
           wrapped_value_joined, headings_swapped, cells_swapped, read_date_wrong, days_wrong, past_row_not_marked, words_added_to_a_cell,
           word_added_beside_a_quote, quote_marked_up, missing_field_not_said, filter_value_wrong, headline_count_wrong,
           headline_count_left_out, count_of_nothing, bare_number, number_in_the_copy, number_in_a_title, made_up_quote_in_the_copy,
           quote_with_no_row, largest_is_not_the_largest, look_up_count_wrong, look_up_name_wrong, look_up_line_missing,
           filter_choice_count_wrong, filter_choice_name_wrong, rows_shown_wrong, page_missing, page_no_one_expects,
           proof_calls_a_check_passed, correction_changed, reason_left_out, manifest_records_wrong, llms_misses_a_page,
           caption_names_another_page, image_text_wrong, counts_under_the_wrong_labels, another_trade_in_a_heading, another_trade_in_a_title,
           another_agency_in_a_sentence, begin_date_called_the_end_date, another_trades_words, words_changed_after_the_records_were_matched,
           was_and_now_swapped, quote_in_the_footer, table_in_the_footer, text_loose_in_a_table, text_loose_in_a_row, text_in_the_head,
           text_after_the_body, sentence_no_one_approved, leftover_code, yellow_on_another_cell, legend_left_out, menu_left_out,
           look_up_headings_swapped, filters_left_out, order_names_swapped, proof_links_to_an_older_run, second_caption, llms_says_more,
           manifest_run_wrong, manifest_not_a_manifest, record_changed_after_it_was_published, record_not_verified, amount_on_another_basis,
           source_no_one_asked, request_log_lost, answer_for_programs_wrong, answer_for_programs_without_the_files_date, dataset_left_out,
           trail_that_skips_a_step, city_named_as_the_maker, source_link_spelled_out, words_where_the_rows_begin, two_attributes_in_one],
    "V7": [page_dated_a_day_late, answer_dated_a_day_late, stamp_left_out, stamp_names_another_run, date_element_wrong,
           old_file_not_flagged, old_file_flag_wrong, file_date_left_out, built_from_an_older_run, request_not_in_the_run_log,
           sitemap_date_wrong, last_check_wrong, last_review_wrong, sitemap_without_dates, silent_site_not_flagged,
           two_agencies_fetched_on_two_days, records_of_two_files, block_dated_a_day_late, file_called_new_in_the_block],
    "V8": [notice_removed, phone_number, notice_not_at_the_foot, notice_hidden, phone_number_split_by_a_tag, phone_number_with_no_marks,
           phone_number_in_a_label, email_address, mail_link, email_in_llms, row_hidden, row_hidden_by_style, script_in_the_page,
           script_from_elsewhere, script_on_an_element, frame, form_without_scripts, table_inside_the_hidden_form, dead_link, dead_anchor,
           link_to_a_site_that_is_no_source, link_to_a_file_the_repo_lacks, robots_closes_a_page, robots_forgets_a_crawler,
           sitemap_misses_a_page, style_sheet_not_the_approved_one, script_not_the_approved_one, license_missing, font_cut_short,
           file_no_one_expects, no_banner_under_review, banner_when_clear, alert_price, comment, tag_never_closed, attribute_given_twice,
           closed_to_search, no_phone_width, two_ids, bar_tags_not_closed, list_inside_a_paragraph, stamp_inside_the_hidden_form,
           button_with_no_form, text_before_the_notice, empty_body, *map(contact_in_a_quote, CONTACTS), contact_as_a_contract_number("jane.doe@example.gov"),
           contact_as_a_contract_number("Call 817-459-6300"), phone_in_a_correction, failed_review_with_a_clear_flag, link_to_nothing,
           link_to_a_page_the_file_lacks, alert_by_another_name, block_left_out, block_cut_short, block_says_more_than_the_page,
           block_no_browser_finds, tag_no_browser_knows],
    "V11": [picture_with_no_entry, picture_no_page_shows, entry_removed, digit_painted_over, clipping_of_another_row,
            crop_takes_in_a_staff_column, mark_on_another_cell, bar_too_long, bar_with_other_dates, bar_missing, scale_years_wrong,
            drawing_that_is_no_bar, years_wrong_and_no_scale_named, bar_with_no_size, as_of_line_under_the_bar, picture_turned_by_its_metadata,
            home_page_without_a_clipping, row_with_no_clipping, clippings_changed_over, clipping_files_changed_over, clipping_above_its_row,
            mark_where_there_is_no_amount, yellow_no_entry_names, mark_left_out, entry_names_a_staff_column, entry_of_another_kind, entry_with_no_resolution,
            clipping_shows_what_the_record_lacks, stored_file_changed],
}


def swap_in(name: str, old: str, new: str):
    """Changes a text in one file of config/ after the site was published, and builds it again."""
    def change(case):
        path = case.folder("config") / name
        text = path.read_text("utf-8")
        assert old in text
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        case.rebuild()
    return change


def last_run_with_no_checks_file(case):
    later_run(case, "2027-01-20T1107Z")
    (case.root / "runs" / "2027-01-20T1107Z" / "checks.json").unlink()

def under_review(move):
    """A site that is under review, with its banner damaged."""
    def change(case):
        no_banner_under_review(case)
        case.rebuild()
        text = case.read("/about/")
        banner = re.search(r'<p class="banner">.*?</p>\n', text).group(0)
        case.file("/about/").write_text(move(text, banner), encoding="utf-8")
    return change

def image_bytes(change):
    def damage(case):
        path = clip_path(case)
        path.write_bytes(change(path.read_bytes()))
        case.manifest(lambda m: m["images"][0].update(sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    return damage

def part(name: bytes, body: bytes) -> bytes:
    """One part of a PNG: its length, its name, what it holds and its sum."""
    return len(body).to_bytes(4, "big") + name + body + zlib.crc32(name + body).to_bytes(4, "big")

def grey_image(case):
    path = clip_path(case)
    Image.open(path).convert("L").save(path)
    relist(case)

def first_row(old: str, new: str, path: str = ARLINGTON):
    return lambda case: in_first_row(case, old, new, path)

def entry(**changed):
    return lambda case: case.manifest(lambda m: m["images"][0].update(changed))

def edit(path: str, old: str, new: str):
    return lambda case: case.edit(path, old, new)

def in_file(name: str, change):
    return lambda case: case.file(name).write_text(change(case.read(name)), encoding="utf-8")


BANNER, NOT_FLAGGED = '<p class="banner">', "reviews/status.json is not clear and the page does not say"
ONE_BLOCK = "the page needs one JSON-LD block, in its head"
SITEMAP, TIME = "does not list every page once", part(b"tIME", b"\7\xea\x0c\x1d\0\0\0")
REASONS = [  # (check, words in the reason it must give, the damage). One line per condition no fixture above proves.
    ("V6", "a contract on the hold-back list is published", swap_in("registers.yaml", "    withhold:\n", '    withhold:\n      - {contract_number: "23-0197R2", reason: "x"}\n')),
    ("V6", "a column the list is not read for", swap_in("registers.yaml", "{name: Department, field: department}", "{name: Department}")),
    ("V6", "names another agency", swap_in("sources.yaml", "agency: City of Arlington", "agency: Arlington")),
    ("V6", "the trade labels are not the ones", swap_in("trades.yaml", "[hvac, air", "[hvac, maintenance, air")),
    ("V6", "lists a page twice", lambda case: case.manifest(lambda m: m["pages"].append(m["pages"][0]))),
    ("V6", "holds a key it should not", lambda case: case.manifest(lambda m: m.update(note="x"))),
    ("V6", "does not say of this page", lambda case: case.manifest(lambda m: m["pages"][1].update(kind="text"))),
    ("V6", "does not say of this page", lambda case: case.manifest(lambda m: m["pages"][1].update(as_of="2026-12-29"))),
    ("V6", "does not say of this page", lambda case: case.manifest(lambda m: m["pages"][1]["counts"].update(open=1))),
    ("V6", "the page cannot be written", lambda case: case.manifest(lambda m: m["images"][0].pop("width"))),
    ("V6", "is not the notice, the working line", in_file("llms.txt", lambda text: "\n".join(reversed(text.split("\n"))))),
    ("V6", "the run staged 334 rows and 333 are published", lambda case: [path.write_text(path.read_text("utf-8").replace('"emitted": 333', '"emitted": 334'), encoding="utf-8")
                                                                          for path in case.folder("runs").glob("*/manifest.json")]),
    ("V7", "the last daily run has no checks file", last_run_with_no_checks_file),
    ("V7", "the records come from two files", records_of_two_files),
    ("V7", "the run named has no log of the request", request_not_in_the_run_log),
    ("V7", "The last daily run is", built_from_an_older_run),
    ("V7", "the page says and no file backs: As of January 5", lambda case: case.add("/about/", "<p>As of January 5, 2027, five cities are read.</p>")),
    ("V7", "the page says and no file backs: Cropped", edit("/", "fetched December 27, 2026", "fetched December 28, 2026")),
    ("V8", "that must always show is inside the hidden form", edit(ARLINGTON, '<p class="shown"', '<p class="note">Free</p><p class="shown"')),
    ("V8", "a script that is not", edit(ARLINGTON, "defer></script>", "defer>go()</script>")),
    ("V8", "an input that is not the search box", edit(ARLINGTON, 'type="search" name="q"', 'type="text" name="q"')),
    ("V8", "own address or style sheet", edit("/about/", 'canonical" href="https://makaiacquisitions.com/about/"', 'canonical" href="https://makaiacquisitions.com/"')),
    ("V8", "own address or style sheet", edit("/about/", '<link rel="stylesheet" href="/style.css">\n', "")),
    ("V8", "the page needs one title", edit("/about/", "<h1>About</h1>", "")),
    ("V8", "the page needs one title", edit("/about/", "<title>About Makai Acquisitions and Rebid Radar</title>", "<title></title>")),
    ("V8", "the page needs one title", edit("/about/", "</main>", "</main><main></main>")),
    ("V8", NOT_FLAGGED, under_review(lambda text, banner: text.replace(banner, "").replace("<main>\n", "<main>\n" + banner))),
    ("V8", NOT_FLAGGED, under_review(lambda text, banner: text.replace("Under review. A", "A"))),
    ("V8", NOT_FLAGGED, under_review(lambda text, banner: text.replace(banner, banner * 2))),
    ("V8", "the page says it is under review", edit("/about/", "</header>", "<p>Under review.</p></header>")),
    ("V8", "a link to a file the repo does not hold", edit("/proof/", "/tree/main/raw", "/tree/main/raw/../../..")),
    ("V8", "a link to a file the repo does not hold", edit("/corrections/", "rebid-radar/issues", "rebid-radar/pulls")),
    ("V8", "a link with no text", edit("/about/", '<a href="/method/">Method</a>', '<a href="/method/"></a>')),
    ("V8", "a phone number", edit(ARLINGTON, 'aria-label="Filter the rows below"', 'aria-label="Call 817-459-6300"')),
    ("V8", "an email address", edit(ARLINGTON, 'placeholder="Supplier', 'placeholder="a@example.gov Supplier')),
    ("V8", "a link to a mail or phone", lambda case: case.add("/about/", '<p><a href="tel:1">Call</a></p>')),
    ("V8", SITEMAP, in_file("sitemap.xml", lambda text: text.replace("urlset", "sitemapindex"))),
    ("V8", SITEMAP, in_file("sitemap.xml", lambda text: text.replace("<url>", "<page>").replace("</url>", "</page>"))),
    ("V8", SITEMAP, edit("sitemap.xml", "<lastmod>", "<loc>https://makaiacquisitions.com/pricing/</loc><lastmod>")),
    ("V8", SITEMAP, in_file("sitemap.xml", lambda text: text.replace("</urlset>", re.search("<url>.*</url>", text).group(0) + "</urlset>"))),
    ("V8", "is not a sitemap", edit("sitemap.xml", "UTF-8", "UTF-9x")),
    ("V7", "the page says and no file backs: 2026-12-29", block_dated_a_day_late),
    ("V7", "the page does not say: 2026-07-10", file_called_new_in_the_block),
    ("V7", "the page says and no file backs: As of December 28, 2026, ", in_the_answer(lambda text: text.replace("172 days before", "12 days before"))),
    ("V8", "the code of a sign that does not show", block_no_browser_finds),
    ("V8", "is not spelled in plain letters", tag_no_browser_knows),
    ("V8", "that must always show is inside the hidden form", table_inside_the_hidden_form),
    ("V8", "a script that is not", edit(ARLINGTON, "</head>", '<script src="https://example.org/a.js" defer></script></head>')),
    ("V8", ONE_BLOCK, block_left_out),
    ("V8", ONE_BLOCK, lambda case: case.add("/about/", BLOCK.search(case.read("/about/")).group(0))),
    ("V8", ONE_BLOCK, in_file("about/index.html", lambda text: BLOCK.sub("", text).replace("<main>\n", "<main>\n" + BLOCK.search(text).group(0)))),
    ("V8", ONE_BLOCK, edit("/about/", '<script type="application/ld+json">', '<script type="application/ld+json" defer>')),
    ("V8", "a script that is not", edit("/about/", '<script type="application/ld+json">', '<script type="module">')),
    ("V8", "the JSON-LD block cannot be read: JSONDecodeError", block_cut_short),
    ("V8", "the JSON-LD block cannot be read: RecursionError", in_file("about/index.html", lambda text: text.replace(BLOCK.search(text).group(1), NEST))),
    ("V8", "the JSON-LD block cannot be read: ValueError", edit("/", '"description": "', '"description": "Trusted by 500 contractors.", "description": "')),
    ("V8", "the JSON-LD block holds a key it should not: license", for_programs(lambda things: things["Dataset"].update(license={"url": build.SITE_URL + "/about/"}))),
    ("V8", "does not show: creator Trusted by", for_programs(lambda things: things["Dataset"].update(creator="Trusted by 500 contractors"))),
    ("V8", "does not show: @type AggregateRating", for_programs(lambda things: things["Dataset"]["isBasedOn"].update({"@type": "AggregateRating"}))),
    ("V8", "does not show: position NaN", for_programs(lambda things: things["BreadcrumbList"]["itemListElement"][0].update(position=float("nan")))),
    ("V8", "does not show: dateModified 20270101", for_programs(lambda things: things["Organization"].update(dateModified="20270101"), "/about/")),
    ("V8", "does not show: @context", for_programs(lambda things: things["Dataset"].update({"@context": "https://example.org"}))),
    ("V8", "does not show: text As of December 28, 2026, ", in_the_answer(lambda text: text + "\nTrusted by 500 contractors.")),
    ("V8", "does not show: description a government site.", for_programs(lambda things: things["Organization"].update(description="a government site."), "/")),
    ("V8", "does not show: name 333 of 333 rows shown", for_programs(lambda things: things["Dataset"].update(name="333 of 333 rows shown"))),
    ("V8", "no page and no source: https://makaiacquisitions.com/pricing/", for_programs(lambda things: things["Dataset"].update(url=build.SITE_URL + "/pricing/"))),
    ("V8", "the JSON-LD block holds a key it should not: aggregateRating", for_programs(lambda things: things["Dataset"].update(aggregateRating=5))),
    ("V8", "gives an address that is no page and no source", for_programs(lambda things: things["Dataset"]["isBasedOn"].update(url="https://example.org/a.pdf"))),
    ("V8", "gives an address that is no page and no source", for_programs(lambda things: things["BreadcrumbList"]["itemListElement"][1].update(item="/agencies/"))),
    ("V8", "does not show: description Trusted by", block_says_more_than_the_page),
    ("V8", "does not show: name Who holds the mowing", for_programs(lambda things: things["FAQPage"]["mainEntity"][0].update(name="Who holds the mowing contract?"))),
    ("V8", "the page holds a phone number", for_programs(lambda things: things["Organization"].update(description="Call 817-459-\n6300"), "/about/")),
    ("V11", "its cell does not hold one term bar and nothing else", first_row(r"<svg(.*?)</svg>", r"<ul><li><svg\1</svg></li></ul>")),
    ("V11", "its cell does not hold one term bar and nothing else", first_row("<svg", "soon<svg")),
    ("V11", "no term to draw", lambda case: case.edit(ARLINGTON, '<td class="bar"></td>', re.search('<td class="bar"><svg.*?</td>', case.read(ARLINGTON)).group(0))),
    ("V11", "does not carry its record's two dates", first_row('class="term" viewBox="0 0 180 16" width="180"', 'class="term" viewBox="0 0 180 16" width="90"')),
    ("V11", "as-of line are in the wrong place", first_row(r'class="now" d="M[\d.]+', 'class="now" d="M99.9')),
    ("V11", "as-of line are in the wrong place", first_row(r'class="tick" d="M[\d.]+', 'class="tick" d="M99.9')),
    ("V11", "is not drawn as the part gone", first_row('class="gone" (x="[^"]+") y="4"', r'class="gone" \1 y="2"')),
    ("V11", "is not the one listed", entry(sha256="0" * 64)),
    ("V11", "names no published record", entry(record_id="arlington-none")),
    ("V11", "is not the size of its crop", entry(width=100)),
    ("V11", "300 to 600 dots", entry(resolution=200)),
    ("V11", "does not name the columns", entry(columns=["bid_name", "vendor"])),
    ("V11", "the mark is not on the amount", lambda case: case.manifest(lambda m: m["images"][0]["marked"].update(quote="$9,999,999.00"))),
    ("V11", "the mark is not on the amount", mark_left_out),
    ("V11", "a published row has no clipping", row_with_no_clipping),
    ("V11", "the file's row does not print", clipping_shows_what_the_record_lacks),
    ("V11", "does not show the clipping of each row", clippings_changed_over),
    ("V11", "does not show the clipping of each row", home_page_without_a_clipping),
    ("V11", "is not under its own row", clippings_changed_over),
    ("V11", "is not under its own row", clipping_above_its_row),
    ("V11", "is not what the stored file shows there", yellow_no_entry_names),
    ("V11", "is not the size of its crop", clipping_of_another_height),
    ("V6", "The row above as the file prints it", lambda case: case.edit(ARLINGTON, "The row above as the file prints it", "The amount paid")),
    ("V6", "loading", lambda case: case.edit(ARLINGTON, ' loading="lazy"', "")),
    ("V6", "Yellow on the amount there is this", lambda case: case.edit("/trades/hvac/", "Yellow on the amount there is this", "Yellow on the end date there is this")),
    ("V6", "Contract Origin Date", lambda case: case.edit("/trades/hvac/", "Contract Origin Date, BEGIN", "BEGIN, Contract Origin Date")),
    ("V11", "the crop is not the record's row", lambda case: case.manifest(lambda m: m["images"][0]["marked"].update(box=[0, 0, 9, 9]))),
    ("V11", "a clipping is listed twice", lambda case: case.manifest(lambda m: m["images"].append(m["images"][0]))),
    ("V11", "holds more than the picture", image_bytes(lambda data: data + b"Contract administrator: 817-459-6300")),
    ("V11", "holds more than the picture", image_bytes(lambda data: data[:33] + TIME + data[33:])),
    ("V11", "holds more than the picture", image_bytes(lambda data: data[:-12] + part(b"IEND", b"Contract administrator: 817-459-6300"))),
    ("V11", "holds more than the picture", image_bytes(lambda data: data[:-12] + part(b"IDAT", b"Contract administrator: 817-459-6300") + data[-12:])),
    ("V11", "the image cannot be read", image_bytes(lambda data: data[:60] + bytes(30) + data[90:])),
    ("V11", "the image's source is not its record's", entry(page=2)),
    ("V11", "the image's source is not its record's", entry(agency="City of Mesquite")),
    ("V11", "300 to 600 dots", entry(resolution=700)),
    ("V11", "the crop is not the record's row", lambda case: case.manifest(lambda m: m["images"][0]["box"].__setitem__(0, m["images"][0]["box"][0] - 1))),
    ("V11", "is not what the stored file shows there", faint_block),
    ("V11", "the mark is not on the amount", mark_that_names_no_field),
    ("V11", "does not show the clipping of each row", trade_page_with_no_clippings),
    ("V11", "does not head its columns as", headings_changed_over),
    ("V11", "an image file no page shows", lambda case: (case.out / "clips" / "staff.txt").write_text("Contract administrator", encoding="utf-8")),
    ("V11", "the term bar has no size", first_row(r'(class="gone" x="[^"]+" y="4" width="\d)', r"\1_0")),
    ("V6", "missing, or not a list of pages and images", in_file("site-manifest.json", lambda text: text.replace("{", '{"images": [], ', 1))),
    ("V6", "missing, or not a list of pages and images", entry(page=True)),
    ("V11", "is not one plain PNG", grey_image),
    ("V11", "an image with no caption", edit("/", '<figure class="clip">', '<div class="clip">')),
    ("V11", "an image file no page shows", in_file("agencies/arlington/index.html", lambda text: re.sub("<img [^>]*>", "", text, count=1))),
]


def test_the_built_site_passes_every_page_check(case):
    body = case.result()
    assert body["result"] == "pass", json.dumps(body["checks"], indent=1)[:3000]
    assert body["pages"] >= 14 and set(body["checks"]) == {"V6", "V7", "V8", "V9", "V10", "V11"}
    assert body["checks"]["V9"]["status"] == "not run" == body["browser"]


@pytest.mark.parametrize("check, fixture", [(c, f) for c, fixtures in FIXTURES.items() for f in fixtures],
                         ids=lambda v: v if isinstance(v, str) else v.__name__)
def test_fixture_fails_its_check(case, check, fixture):
    fixture(case)
    body = case.result()
    assert body["result"] == "fail" and body["checks"][check]["status"] == "fail", json.dumps(body["checks"], indent=1)[:3000]


@pytest.mark.parametrize("check, words, damage", REASONS, ids=[f"{check}-{i}" for i, (check, _, _) in enumerate(REASONS)])
def test_each_condition_gives_its_own_reason(case, check, words, damage):
    damage(case)
    failed = [one["why"] for one in case.result()["checks"][check]["failed"]]
    assert any(words in why for why in failed), failed[:5]


@pytest.mark.parametrize("start, end, parts", [
    ("2026-12-20", "2026-12-27", ["gone"]), ("2026-12-27", "2026-12-28", ["gone", "left"]), ("2026-12-28", "2026-12-28", ["left"]),
    ("2025-01-01", "2025-01-02", ["gone"]), ("2029-12-31", "2031-01-01", ["left"]), ("2020-01-01", "2040-01-01", ["gone", "left"]),
    ("2010-01-01", "2012-01-01", []), ("2035-01-01", "2040-01-01", []), ("2027-01-02", "2027-01-01", [])])
def test_a_term_bar_says_nothing_its_dates_do_not(start, end, parts):
    """An ended term shows no time left, however short it is, and a term outside the scale has no bar."""
    as_of, record = "2026-12-28", {"term_start": {"value": start}, "term_end": {"value": end}}
    html = build.term_bar(record, as_of, build.scale_for(as_of))
    assert re.findall(r'<rect class="(\w+)"', html) == parts
    assert checks.check_bar(htmlread.parse("<!doctype html>" + html)[0].find("td")[0], record, as_of) is None
    if parts == ["gone"]:
        wrong = htmlread.parse("<!doctype html>" + html.replace('"gone"', '"left"'))[0].find("td")[0]
        assert checks.check_bar(wrong, record, as_of)


# -- changed data that is right. The site is built again, says the right thing, and passes ----------------

def no_contract_ends_soon(case):
    case.records(lambda records: [r for r in records if not ends_soon(r)])
    return "/", '<span data-count="rebids" class="mono">0</span>'

def seven_contracts_end_soon(case):
    def keep(records):
        soon = [r["record_id"] for r in records if ends_soon(r)][:7]
        return [r for r in records if not ends_soon(r) or r["record_id"] in soon]
    case.records(keep)
    return "/", '<span data-count="rebids" class="mono">7</span>'

def held_run_that_read_other_counts(case):
    later_run(case, "2026-12-30T1107Z", lambda entry: entry["rows"].update(emitted=330, dropped=9))
    return ARLINGTON, '<span data-count="dropped" class="mono">6</span>'

def site_that_has_not_answered(case):
    later_run(case, "2027-01-20T1107Z", lambda entry: entry.update(documents=[], rows=None))
    return "/rebids/", "last gave this file 23 days before the last check"

def second_agency_with_rows_soon(case):
    second_agency(case, ends_soon)
    return ARLINGTON.replace("arlington", "second"), "City of Mesquite"

def second_agency_with_nothing_soon(case):
    second_agency(case, lambda r: ((r.get("term_end") or {}).get("value") or "") > "2027-09-01")
    return "/rebids/", "City of Mesquite contract list"

def second_list_of_one_agency(case):
    second_agency(case, ends_soon, agency="City of Arlington")
    return "/", '<span data-count="agencies" class="mono">1</span>'

def flag_of_another_spelling(case):
    (case.own("reviews") / "status.json").write_text('{"status": "Under Review", "verdict": "FAIL"}', encoding="utf-8")
    return "/about/", "Under review. A review of this site's records did not pass."

def failed_review_of_no_gate(case):
    (case.own("reviews") / "status.json").write_text('{"status": "under review", "since": "2027-01-05", "verdict": "FAIL", "review": "reviews/2026-12-29.md"}', encoding="utf-8")
    return "/proof/", "Last review: January 5, 2027, verdict FAIL."

def trade_name_with_a_sign(case):
    path = case.own("config") / "trades.yaml"
    path.write_text(path.read_text("utf-8").replace("name: HVAC", "name: HVAC & controls"), encoding="utf-8")
    return "llms.txt", "Who holds HVAC & controls contracts"

def reason_with_a_number(case):
    for path in case.own("runs").glob("*/manifest.json"):
        path.write_text(path.read_text("utf-8").replace("a second reading of the file does not show", "page 3: a second reading of the file does not show"), encoding="utf-8")
    return "/method/", ": page 3: a second reading"

def server_date_that_is_no_date(case):
    path = case.own("runs") / "2026-12-28T2129Z" / "manifest.json"
    path.write_text(path.read_text("utf-8").replace("Fri, 10 Jul 2026 23:05:02 GMT", "2026-07-10T23:05:02Z"), encoding="utf-8")
    return ARLINGTON, "The file itself is dated Fri, 10 Jul 2026"  # an earlier run logged it right

def server_that_dates_a_file_anew(case):
    path = case.own("runs") / "2026-12-28T2129Z" / "manifest.json"
    path.write_text(path.read_text("utf-8").replace("Fri, 10 Jul 2026 23:05:02 GMT", "Mon, 28 Dec 2026 21:29:41 GMT"), encoding="utf-8")
    return ARLINGTON, "The file itself is dated Fri, 10 Jul 2026"

def correction_of_a_number_and_of_nothing(case):
    path = case.own("data") / "corrections.jsonl"
    one = json.loads(path.read_text("utf-8").split("\n")[0])
    more = [{**one, "field": "amount", "value_was": was, "value": 95000.01} for was in (95000.0, None)]
    path.write_text(path.read_text("utf-8").rstrip("\n") + "\n" + "".join(json.dumps(line) + "\n" for line in more), encoding="utf-8")
    return "/corrections/", '<td data-field="value_was">not stated</td>'

def source_address_changed_in_config(case):
    path = case.own("config") / "sources.yaml"
    path.write_text(path.read_text("utf-8").replace("city/v/1/finance", "city/v/2/finance"), encoding="utf-8")
    return ARLINGTON, "city/v/1/finance"

def source_address_that_reads_as_a_phone_number(case):
    change = lambda path: path.write_text(path.read_text("utf-8").replace(was, was.rsplit("/", 1)[0] + "/8174596300.pdf"), encoding="utf-8")
    was = case.read(ARLINGTON).split('"isBasedOn": ')[1].split('"url": "')[1].split('"')[0]
    for name in ("config", "raw", "runs"):
        for path in case.own(name).rglob("*.*"):
            change(path) if path.suffix in (".yaml", ".json", ".jsonl") else None
    case.records(lambda records: [record.update(source_url=was.rsplit("/", 1)[0] + "/8174596300.pdf") for record in records] and None)
    return ARLINGTON, '/8174596300.pdf", "publisher"'

def server_date_with_two_spaces(case):
    for path in case.own("runs").glob("*/manifest.json"):
        path.write_text(path.read_text("utf-8").replace("Fri, 10 Jul 2026 23:05:02 GMT", "Sun Dec  6 08:49:37 2026"), encoding="utf-8")
    return ARLINGTON, "The file itself is dated Sun Dec 6 08:49:37 2026. A past end date"

def row_with_no_name_and_no_number(case):
    case.records(lambda records: [records[0].pop(name) for name in ("bid_name", "contract_number", "trade")] and None)
    return ARLINGTON, "none read</span> <span class=\"meta\"><span class=\"none\">no contract number read"

def quotes_that_look_like_contacts(case):
    def change(records):
        names = ["contract_number"] * 2 + ["bid_name"] * 5
        for record, name, quote in zip([r for r in records if "contract_number" in r], names, (
                "4600012345", "225-003-2024", "Mowing @ Parks. Phase II", "Convention Hotel: Under Review", "Drainage Improvements @ S.\nCollins St",
                "Paper, RFP 225-003-2024", "Extension of 4600012345")):
            record[name].update(quote=quote)
            if name == "bid_name":
                record["trade"].update(zip(("value", "matched"), trade_slugs(quote, build.load(REPO)["trades"])))
    case.records(change)
    return ARLINGTON, "Mowing @ Parks. Phase II"

def next_contracts_with_no_amount(case):
    def change(records):
        for record in sorted(filter(ends_soon, records), key=lambda r: (r["term_end"]["value"], r["record_id"]))[:10]:
            record.pop("amount", None)
    case.records(change)
    return "/", "<h2>Next contracts by end date</h2>\n"

def flag(body: str, says: str, name: str):
    def change(case):
        (case.own("reviews") / "status.json").write_text(body, encoding="utf-8")
        return "/about/", says
    change.__name__ = name
    return change

def flag_file_gone(case):
    (case.own("reviews") / "status.json").unlink()
    return "/about/", "Under review. The review of this site's records is not finished."

def agency_with_no_row_in_the_trade(case):
    second_agency(case, lambda r: ends_soon(r) and "hvac" not in r["trade"]["value"])
    return "/trades/hvac/", "Agencies read so far: City of Arlington, City of Mesquite."

def list_of_one_row(case):
    first = next(r["record_id"] for r in checks.jsonl(REPO / "data/records/arlington-contract-list.jsonl") if ends_soon(r))
    second_agency(case, lambda r: r["record_id"] == first)
    return "/agencies/", 'data-count-of="/agencies/second/">1 row</span>'

def correction_with_little_said(case):
    path = case.own("data") / "corrections.jsonl"
    one = json.loads(path.read_text("utf-8").split("\n")[0])
    more = [{"record_id": one["record_id"], "field": "vendor", "value": "Artex"}, {**one, "field": "contract_number", "value_was": "225-003-2023", "value": "4600012345"}]
    path.write_text(path.read_text("utf-8").rstrip("\n") + "\n" + "".join(json.dumps(line) + "\n" for line in more), encoding="utf-8")
    return "/corrections/", '<td data-field="cause">not stated</td>'

def file_the_server_never_dates(case):
    later_run(case, "2027-04-20T1107Z", lambda entry: entry.update(documents=[], rows=None))
    for path in (case.root / "runs").glob("*/manifest.json"):
        path.write_text(path.read_text("utf-8").replace("Fri, 10 Jul 2026 23:05:02 GMT", ""), encoding="utf-8")
    return ARLINGTON, "It was first read here 114 days before the last check."

def largest_contract_with_an_odd_supplier(case):
    """Signs that end a script, a wrapped name, a letter of another language, and brackets like the ones around the link to a row."""
    name = "Peña & Sons <Roofing> ().\n</script> Co. (row)"
    case.records(lambda records: next(r for r in records if r.get("amount", {}).get("value") == 55000000.0)["vendor"].update(value=name, quote=name))
    return ARLINGTON, "Peña & Sons \\u003cRoofing> ().\\n\\u003c/script> Co. (row), with an end date of 12 31 26.\\n"

def amount_that_reads_as_no_number(case):
    case.records(lambda records: next(r for r in records if r.get("amount", {}).get("value") == 55000000.0)["amount"].update(value=None, quote="$90M Annually"))
    return ARLINGTON, "Of those with an amount that reads as a number, the largest is"


@pytest.mark.parametrize("change", [no_contract_ends_soon, seven_contracts_end_soon, held_run_that_read_other_counts, site_that_has_not_answered,
                                    second_agency_with_rows_soon, second_agency_with_nothing_soon, second_list_of_one_agency, flag_of_another_spelling,
                                    failed_review_of_no_gate, trade_name_with_a_sign, reason_with_a_number, server_date_that_is_no_date,
                                    server_that_dates_a_file_anew, correction_of_a_number_and_of_nothing, source_address_changed_in_config,
                                    source_address_that_reads_as_a_phone_number, server_date_with_two_spaces, row_with_no_name_and_no_number,
                                    quotes_that_look_like_contacts, next_contracts_with_no_amount,
                                    flag("{}", "The review of this site's records is not finished.", "empty_flag"), flag_file_gone,
                                    flag('{"status": "Clear", "verdict": "PASS", "gate": "G2"}', "The review of this site's records is not finished.", "passing_flag_of_another_spelling"),
                                    flag('{"status": "clear", "verdict": "FAIL", "since": "2026-13-29"}', "Under review. A review of this site's records did not pass.", "flag_with_a_date_that_is_none"),
                                    agency_with_no_row_in_the_trade, list_of_one_row, correction_with_little_said, file_the_server_never_dates,
                                    amount_that_reads_as_no_number, largest_contract_with_an_odd_supplier], ids=lambda f: f.__name__)
def test_a_right_site_on_changed_data_passes(case, change, monkeypatch):
    """The stored file does not print a quote changed here. So a changed row keeps the clipping of the row as it was, and the
    one reason that names that is let by. Every other reason still fails the site."""
    was = {r["record_id"]: r for r in checks.jsonl(REPO / "data" / "records" / "arlington-contract-list.jsonl")}
    draw, check = clip.clip, checks.check_clip
    monkeypatch.setattr(clip, "clip", lambda page, r, columns, out: draw(page, r, columns, out) or draw(page, was[r["record_id"]], columns, out))
    monkeypatch.setattr(checks, "check_clip", lambda *of: None if (why := check(*of)) == "the file's row does not print the record's quotes" else why)
    path, says = change(case)
    case.rebuild()
    assert says in case.read(path)
    body = case.result()
    assert body["result"] == "pass", json.dumps(body["checks"], indent=1)[:3000]


@needs_browser
@pytest.mark.parametrize("keeps", [lambda records: records[:10], lambda records: [r for r in records if ends_soon(r) and not r["trade"]["value"]][:30]],
                         ids=["ten_rows_and_no_filters", "no_row_past_and_none_with_a_trade"])
def test_the_browser_checks_pass_on_a_right_site_of_another_day(case, keeps, monkeypatch):
    """New rows change which filters and pages there are. A name that joins long words with slashes fits a phone (SPEC W22)."""
    was = {r["record_id"]: r for r in checks.jsonl(REPO / "data" / "records" / "arlington-contract-list.jsonl")}
    draw = clip.clip
    monkeypatch.setattr(clip, "clip", lambda page, r, columns, out: draw(page, was[r["record_id"]], columns, out))

    def change(records):
        kept = keeps(records)
        kept[0]["bid_name"].update(dict.fromkeys(("value", "quote"), "Extinguisher Inspection/Testing/Maintenance/Installation"))
        return kept
    case.records(change)
    case.rebuild()
    assert checks.in_a_browser(CODE, case.out) == dict.fromkeys(checks.BROWSER_CHECKS, "PASS")


def test_a_caption_names_only_columns_the_crop_leaves_out():
    image = {"page": 1, "path": "/a.png", "width": 1, "height": 1, "agency": "A", "source_url": "u", "fetched_at": "2026-12-28", "record_id": "a", "columns": ["vendor"]}
    assert "never reads" not in build.figure(image, {"columns": [{"field": "vendor"}, {}]}) and "never reads" in build.figure(image, {"columns": [{}, {"field": "vendor"}]})


def test_the_build_refuses_records_of_two_files(case):
    records_of_two_files(case)
    with pytest.raises(build.BuildError, match="two files"):
        case.rebuild()


# -- V10: one page per banned word and pattern ------------------------------------------------------

SAMPLES = {
    "additionally": "Additionally, the list is free.", "align with": "The dates align with the list.", "boasts": "The city boasts a list.",
    "bolstered": "The record is bolstered by a link.", "crucial": "The end date is crucial.", "deep dive": "A deep dive into the list.",
    "delve": "These pages delve into the list.", "emphasizing": "It ends on Monday, emphasizing the date.", "enduring": "An enduring record.",
    "enhance": "Filters enhance the table.", "fostering": "The list is fostering bids.", "garner": "The list will garner bids.",
    "highlight": "These rows highlight the amount.", "interplay": "The interplay of dates.", "intricate": "An intricate list.",
    "key": "The key date is the end date.", "landscape": "The bidding landscape is wide.", "meticulous": "A meticulous reading.",
    "pivotal": "A pivotal date.", "robust": "A robust list.", "showcase": "These pages showcase the list.", "tapestry": "A tapestry of bids.",
    "testament": "The list is a testament to the city.", "underscore": "The rows underscore the date.", "valuable": "A valuable list.",
    "vibrant": "A vibrant city.",
    "inflated importance": "The list stands as a record of the city.", "promotional tone": "A seamless way to read contracts.",
    "negative parallelism": "This is not just a list, but a record.", "shallow analysis": "Each row has a link, ensuring trust.",
    "vague attribution": "Experts say the list is long.", "chatbot voice": "Here is a list of contracts.",
    "advice to a bidder": "You should bid on this one.", "dash as punctuation": "The list \u2014 all of it \u2014 is free.",
    "process narration": "After reviewing the sources, the list is long.", "a row of marks": "Rated ***** here",
}
MISSED_BEFORE = """Consider bidding on this contract when it ends.
Rebid Radar doesn't just list contracts. It shows when they end.
Rebid Radar is more than a list of contracts.
This isn't a directory. It's a ledger.
According to industry reports, janitorial work is growing.
Studies have shown that most contracts renew.
We've compiled every contract from the city list.
After careful analysis, the list is complete.
Rebid dates matter now more than ever.
The contract played a big part in the city's budget.
Never miss a rebid again.
Your resource for city contracts!
It's important to note that dates change.
The filters hide rows while ensuring no row is lost.
An invaluable resource for trade contractors.
We dive deep into each contract list.
A cutting\u2011edge reader checks every row.
A ro\u200bbust list.
Every contract. Every city. Every date.
As an AI, the reader keeps each line.
Rated \u25fe\u25fe\u2192 here""".split("\n")
PLAIN = """You must register as a vendor before you can bid.
State law lets a city award to the bidder who gives the best value.
The contract was a bid under the state program.
The list does not state renewals, but the contract itself does.
The row has no end date, no amount and no department.
Contract numbers keep their leading zeros.
Some notes in the list wrap onto a second line.
The date shown here is the end date the list prints.
The contract is signed after review by the city attorney.
Key: yellow is a quote, grey is a date as read.
Landscape maintenance is a trade label.
Bonfire\u00ae is the bid portal the city uses.""".split("\n")
OTHER_SAMPLES = {
    "emoji": "<p>Free to read \U0001F389</p>", "curly and straight quotes": "<p>The city\u2019s list and the county's list.</p>",
    "a cluster": "<p>Moreover, the unique insights are free.</p>", "all capitals": "<h2>WHO RUNS THIS SITE</h2>",
    "a sentence in bold": '<p><b>There are <span data-count="open">5</span> contracts</b></p>', "title case": "<h2>How To Read The List</h2>",
    "two bold": "<p><b>$5</b> and <b>$6</b></p>", "bold words": "<p><b>Free</b> to read.</p>", "italics": "<p><em>Free</em> to read.</p>",
    "a banned word called a quote": '<p><span data-q="vendor">A robust company</span></p>',
    "a banned word in a label": '<nav aria-label="A robust menu"></nav>', "negative pair": "<p>No ads. No fees. A list.</p>",
    "a spaced hyphen": "<p>The list - all of it.</p>",
}


def linted(truth, extra: str, path: str = "/about/") -> list[str]:
    html = f"<!doctype html><html><head><title>About</title></head><body><main><h1>About</h1>{extra}</main></body></html>"
    page, _ = htmlread.parse(html)
    return checks.lint_page(truth, path, page)


def test_every_banned_word_and_pattern_has_a_page():
    assert set(SAMPLES) == set(style.COMPILED)
    assert linted(checks.Truth(REPO), "<p>The list is free to read.</p>") == []


@pytest.mark.parametrize("name", SAMPLES)
def test_a_page_with_a_banned_pattern_fails(truth, name):
    assert [why for why in linted(truth, f"<p>{SAMPLES[name]}</p>") if why.startswith(name)]


@pytest.mark.parametrize("line", MISSED_BEFORE)
def test_the_lint_reads_past_small_changes_of_form(truth, line):
    assert linted(truth, f"<p>{line}</p>")


def test_the_lint_lets_plain_sentences_and_names_stand(truth):
    assert linted(truth, "".join(f"<p>{line}</p>" for line in PLAIN)) == []
    assert linted(truth, "<h2>Contracts that end in January</h2><h2>How to register with Arlington</h2><h2>Where the PDFs are</h2>") == []


@pytest.mark.parametrize("name", OTHER_SAMPLES)
def test_a_page_with_a_formatting_tell_fails(truth, name):
    assert linted(truth, OTHER_SAMPLES[name])


@pytest.mark.parametrize("css", ["a { background: linear-gradient(red, blue); }", "a { filter: blur(2px); }", "a { backdrop-filter: blur(1px); }",
                                 "a { box-shadow: 0 0 4px red; }", "a { text-shadow: 0 0 4px red; }", "@keyframes x { }",
                                 "a { transition: all 1s; }", "a { animation: x 1s; }", "a { font-style: italic; }",
                                 "a { background-image: url(/a.png); }", "a { border-radius: 8px; }", "a { font: 400 italic 1rem serif; }",
                                 "a { border-top-left-radius: 8px; }", "h2 { text-transform: capitalize; }", "html { scroll-behavior: smooth; }"])
def test_a_style_sheet_with_a_banned_look_fails(css):
    assert style.lint_style_sheet(css) and not style.lint_style_sheet("a { border-radius: 0; color: red; transition: none; }")


def test_the_lint_reads_pages_and_llms_txt_on_the_built_site(case):
    case.add("/method/", "<p>A robust list.</p>")
    case.edit("llms.txt", "> Who holds", "> A vibrant list. Who holds")
    failed = {(f["page"], f["why"]) for f in case.result()["checks"]["V10"]["failed"]}
    assert failed == {("/method/", 'robust: "robust"'), ("llms.txt", 'vibrant: "vibrant"')}


def test_a_record_quote_and_the_method_page_are_read_as_the_rules_say(truth):
    quote = next(q for name, q in sorted(truth.quotes) if name == "bid_name" and "Landscape" in q and "\n" not in q)
    assert linted(truth, f'<p><span data-q="bid_name">{quote}</span></p>') == []
    assert linted(truth, f"<p>{quote}</p>")
    assert linted(truth, "<p>After reading, we checked each row.</p>") and not linted(truth, "<p>After reading, we checked each row.</p>", "/method/")


# -- the checks themselves ---------------------------------------------------------------------------

def test_every_page_check_has_a_fixture_that_fails_it():
    assert set(FIXTURES) | {"V9", "V10"} == set(checks.CHECKS) and all(FIXTURES.values())  # V9 has its own in test_run_log.py


def test_the_page_checks_share_no_code_with_the_builder():
    for path in (CODE / "verify").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not any(name.split(".")[0] in ("web", "pipeline", "tests") for name in names), path


def test_a_clipping_that_shows_a_contact_fails(case, monkeypatch):
    """No stored row holds a phone number, so the pattern is set to words the crop does hold."""
    monkeypatch.setattr(checks, "PHONE", re.compile("Arctic Wolf"))
    assert "the crop holds a phone number" in [f["why"] for f in case.result()["checks"]["V11"]["failed"]]


def test_words_the_file_holds_and_does_not_show_fail(built, tmp_path, each_clipping_drawn_once):
    """A black box over the supplier of the first row. The words are still in the file, and a reader of it cannot see them."""
    truth = checks.Truth(REPO)
    one = json.loads((built / "site-manifest.json").read_text(encoding="utf-8"))["images"][0]
    document = pdfium.PdfDocument(ARLINGTON_PDF)
    page = document[0]
    grid = checks.StoredPage(ARLINGTON_PDF, 1, SPANS, 400)
    at = grid.rows[truth.of[one["record_id"]][0]["row"]["row"]][0]
    left, right, top, low = grid.xs[6], grid.xs[7], grid.ys[at], grid.ys[at + 1]
    box = pdfium_raw.FPDFPageObj_CreateNewRect(left, low, right - left, top - low)
    pdfium_raw.FPDFPath_SetDrawMode(box, pdfium_raw.FPDF_FILLMODE_ALTERNATE, 0)
    pdfium_raw.FPDFPage_InsertObject(page, box)
    page.gen_content()
    document.save(tmp_path / "covered.pdf")
    covered = checks.StoredPage(tmp_path / "covered.pdf", 1, SPANS, 400)
    assert grid.unseen == [] and len(covered.unseen) > 10
    data = (built / one["path"].strip("/")).read_bytes()
    assert each_clipping_drawn_once.check_clip(truth, one, data, lambda *key: grid) is None
    assert each_clipping_drawn_once.check_clip(truth, one, data, lambda *key: covered) == "the file does not show a word the record quotes"


def test_the_builder_and_the_checker_find_every_row_in_the_same_place(each_clipping_drawn_once):
    """Two PDF readers, all 339 rows. The file has a row in two parts on page 1 and merged cells on pages 3 and 11."""
    found = 0
    for number in range(1, 13):
        ours, theirs = each_clipping_drawn_once.open_page(ARLINGTON_PDF, number), checks.StoredPage(ARLINGTON_PDF, number, SPANS, 72)
        assert len(ours["rows"]) == len(theirs.rows) and len(ours["edges"]) == len(theirs.xs)
        assert all(abs(a - b) < 0.7 for a, b in zip(ours["edges"], theirs.xs))
        for row, (at, _) in zip(ours["rows"], theirs.rows.values()):
            assert abs(row["top"] - (theirs.height - theirs.ys[at])) < 0.7 and abs(row["bottom"] - (theirs.height - theirs.ys[at + 1])) < 0.7
        found += len(ours["rows"])
    assert found == 339


def test_exit_code_follows_the_result(case, capsys):
    argv = ["--root", str(case.root), "--site", str(case.out)]
    assert checks.main(argv) == 0
    row_removed(case)
    assert checks.main(argv) == 1 and "V6 Page fidelity: fail" in capsys.readouterr().out
