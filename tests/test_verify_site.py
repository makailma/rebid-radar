"""Page checks V6, V7, V8, V10 and V11. Each fixture damages a private copy of the built site and must fail its check."""
from __future__ import annotations

import ast
import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest
from PIL import Image

from tests.conftest import REPO
from verify import htmlread, style
from verify import site as checks
from web import build, clip

ARLINGTON = "/agencies/arlington/"


class Case:
    """A private copy of the built site, and a repo root whose folders can be swapped one by one."""

    def __init__(self, tmp: Path, built: Path):
        self.out, self.root = tmp / "public", tmp / "repo"
        shutil.copytree(built, self.out)
        self.root.mkdir()
        for name in ("config", "data", "raw", "reviews", "runs", "web"):
            (self.root / name).symlink_to(REPO / name)

    def file(self, path: str) -> Path:
        return self.out / path.strip("/") / "index.html" if path.endswith("/") else self.out / path

    def read(self, path: str) -> str:
        return self.file(path).read_text(encoding="utf-8")

    def edit(self, path: str, old: str, new: str, count: int = 1) -> None:
        text = self.read(path)
        assert old in text, (path, old)
        self.file(path).write_text(text.replace(old, new, count), encoding="utf-8")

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


# -- V6 fixtures --------------------------------------------------------------------------------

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
    case.edit(ARLINGTON, "NetSync/E<br>SRI", "NetSync/E SRI")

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
    case.edit(ARLINGTON, '<span class="none">no contract number stated</span>', "")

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
    answer = re.search(r"The largest of those.*?</p>", text).group(0)
    second = next(r for r in rows(text) if 'data-amount="9' in r and 'class="past"' not in r and 'data-days=""' not in r)
    rid = re.search(r'id="([^"]+)"', second).group(1)
    quote = {n: re.search(rf'<span data-q="{n}"[^>]*>(.*?)</span>', second, flags=re.S).group(1) for n in ("vendor", "amount", "term_end")}
    case.edit(ARLINGTON, answer, f'The largest of those by listed amount is <span data-q="vendor" class="q">{quote["vendor"]}</span> at '
              f'<b><span data-q="amount" class="q mono">{quote["amount"]}</span></b>, with an end date of <span data-q="term_end" '
              f'class="q mono">{quote["term_end"]}</span> (<a href="#{rid}">row</a>).</p>')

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
    case.edit("/proof/", "<td>Page fidelity</td><td>not built</td>", "<td>Page fidelity</td><td>pass</td>")

def correction_changed(case):
    case.edit("/corrections/", "<td>Resoluti on</td>", "<td>Resolution</td>")

def reason_left_out(case):
    case.edit("/method/", "held back: the supplier is printed as a person&#x27;s name with no business name", "other")

def phone_label_wrong(case):
    case.edit("style.css", 'td[data-field="term_start"]::before { content: "Begins"; }', 'td[data-field="term_start"]::before { content: "Ends"; }')

def manifest_records_wrong(case):
    case.manifest(lambda m: m["pages"][1]["records"].pop())


# -- V7 fixtures --------------------------------------------------------------------------------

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


# -- V8 fixtures --------------------------------------------------------------------------------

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

def style_sheet_not_the_repos(case):
    case.edit("style.css", "--mark: #ffe85c", "--mark: #ffe85d")

def style_sheet_hides_the_notice(case):
    web = case.own("web")
    for path in (web / "style.css", case.out / "style.css"):
        path.write_text(path.read_text("utf-8") + "\n.notice { display: none; }\n", encoding="utf-8")

def font_missing(case):
    (case.out / "fonts" / "LICENSE-ibm-plex-mono.txt").unlink()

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


# -- V11 fixtures -------------------------------------------------------------------------------

def picture_with_no_entry(case):
    Image.new("RGB", (40, 40), "red").save(case.out / "clips" / "team.png")
    case.add("/about/", '<figure><img src="/clips/team.png" width="40" height="40" alt="The team"></figure>')

def picture_no_page_shows(case):
    Image.new("RGB", (40, 40), "red").save(case.out / "logo.png")

def entry_removed(case):
    case.manifest(lambda m: m["images"].clear())

def clip_path(case) -> Path:
    return next((case.out / "clips").glob("*.png"))

def relist(case, change=lambda entry: None) -> None:
    """Lists the image as it now is, so only the drawing itself can give it away."""
    path = clip_path(case)
    with Image.open(path) as image:
        size = image.size
    case.manifest(lambda m: (m["images"][0].update(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), width=size[0], height=size[1]), change(m["images"][0])))

def digit_painted_over(case):
    path = clip_path(case)
    image = Image.open(path).convert("RGB")
    image.paste((255, 255, 255), (700, 10, 716, 40))
    image.save(path)
    relist(case)

def clipping_of_another_row(case):
    records = {r["record_id"]: r for r in checks.jsonl(REPO / "data" / "records" / "arlington-contract-list.jsonl")}
    path = clip_path(case)
    other = next(r for rid, r in records.items() if rid != path.stem and r["row"]["page"] == records[path.stem]["row"]["page"] and "amount" in r)
    columns = checks.Truth(REPO).registers["arlington-contract-list"]["columns"]
    made = clip.clip(REPO / other["source_path"], other, columns, "amount", path)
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


FIXTURES = {
    "V6": [row_removed, row_with_no_link, row_shown_twice, two_rows_out_of_order, row_of_another_trade, row_no_record_backs,
           contract_table_as_a_plain_one, link_to_another_page, link_to_another_address, amounts_swapped, one_digit_changed,
           wrapped_value_joined, headings_swapped, cells_swapped, read_date_wrong, days_wrong, past_row_not_marked, words_added_to_a_cell,
           word_added_beside_a_quote, quote_marked_up, missing_field_not_said, filter_value_wrong, headline_count_wrong,
           headline_count_left_out, count_of_nothing, bare_number, number_in_the_copy, number_in_a_title, made_up_quote_in_the_copy,
           quote_with_no_row, largest_is_not_the_largest, look_up_count_wrong, look_up_name_wrong, look_up_line_missing,
           filter_choice_count_wrong, filter_choice_name_wrong, rows_shown_wrong, page_missing, page_no_one_expects,
           proof_calls_a_check_passed, correction_changed, reason_left_out, phone_label_wrong, manifest_records_wrong],
    "V7": [page_dated_a_day_late, answer_dated_a_day_late, stamp_left_out, stamp_names_another_run, date_element_wrong,
           old_file_not_flagged, old_file_flag_wrong, file_date_left_out, built_from_an_older_run, request_not_in_the_run_log,
           sitemap_date_wrong, last_check_wrong, last_review_wrong],
    "V8": [notice_removed, phone_number, notice_not_at_the_foot, notice_hidden, phone_number_split_by_a_tag, phone_number_with_no_marks,
           phone_number_in_a_label, email_address, mail_link, email_in_llms, row_hidden, row_hidden_by_style, script_in_the_page,
           script_from_elsewhere, script_on_an_element, frame, form_without_scripts, table_inside_the_hidden_form, dead_link, dead_anchor,
           link_to_a_site_that_is_no_source, link_to_a_file_the_repo_lacks, robots_closes_a_page, robots_forgets_a_crawler,
           sitemap_misses_a_page, llms_misses_a_page, style_sheet_not_the_repos, style_sheet_hides_the_notice, font_missing,
           file_no_one_expects, no_banner_under_review, banner_when_clear, alert_price, comment, tag_never_closed, attribute_given_twice,
           closed_to_search, no_phone_width, two_ids],
    "V11": [picture_with_no_entry, picture_no_page_shows, entry_removed, digit_painted_over, clipping_of_another_row,
            crop_takes_in_a_staff_column, mark_on_another_cell, caption_names_another_page, image_text_wrong, bar_too_long,
            bar_with_other_dates, bar_missing, scale_years_wrong, drawing_that_is_no_bar],
}


def test_the_built_site_passes_every_page_check(case):
    body = case.result()
    assert body["result"] == "pass", json.dumps(body["checks"], indent=1)[:3000]
    assert body["pages"] >= 14 and set(body["checks"]) == {"V6", "V7", "V8", "V10", "V11"}


@pytest.mark.parametrize("check, fixture", [(c, f) for c, fixtures in FIXTURES.items() for f in fixtures],
                         ids=lambda v: v if isinstance(v, str) else v.__name__)
def test_fixture_fails_its_check(case, check, fixture):
    fixture(case)
    body = case.result()
    assert body["result"] == "fail" and body["checks"][check]["status"] == "fail", json.dumps(body["checks"], indent=1)[:3000]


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
    "process narration": "After reviewing the sources, the list is long.",
}
OTHER_SAMPLES = {
    "emoji": "<p>Free to read \U0001F389</p>", "curly and straight quotes": "<p>The city\u2019s list and the county's list.</p>",
    "a cluster": "<p>Moreover, the unique insights are ongoing.</p>", "title case": "<h2>How To Read The List</h2>",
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


@pytest.mark.parametrize("name", OTHER_SAMPLES)
def test_a_page_with_a_formatting_tell_fails(truth, name):
    assert linted(truth, OTHER_SAMPLES[name])


@pytest.mark.parametrize("css", ["a { background: linear-gradient(red, blue); }", "a { filter: blur(2px); }", "a { backdrop-filter: none; }",
                                 "a { box-shadow: 0 0 4px red; }", "a { text-shadow: 0 0 4px red; }", "@keyframes x { }",
                                 "a { transition: all 1s; }", "a { animation: x 1s; }", "a { font-style: italic; }",
                                 "a { background-image: url(/a.png); }", "a { border-radius: 8px; }"])
def test_a_style_sheet_with_a_banned_look_fails(css):
    assert style.lint_style_sheet(css) and not style.lint_style_sheet("a { border-radius: 0; color: red; }")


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
    assert set(FIXTURES) | {"V10"} == set(checks.CHECKS) and all(FIXTURES.values())


def test_the_page_checks_share_no_code_with_the_builder():
    for path in (REPO / "verify").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            assert not any(name.split(".")[0] in ("web", "pipeline", "tests") for name in names), path


def test_a_clipping_that_shows_a_contact_fails(case, monkeypatch):
    """No stored row holds a phone number, so the pattern is set to words the crop does hold."""
    monkeypatch.setattr(checks, "PHONE", re.compile("Arctic Wolf"))
    assert "the crop holds a phone number" in [f["why"] for f in case.result()["checks"]["V11"]["failed"]]


def test_exit_code_follows_the_result(case, capsys):
    argv = ["--root", str(case.root), "--site", str(case.out)]
    assert checks.main(argv) == 0
    row_removed(case)
    assert checks.main(argv) == 1 and "V6 Page fidelity: fail" in capsys.readouterr().out
