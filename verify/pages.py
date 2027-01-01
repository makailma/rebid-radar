"""What each page must say, word for word: the approved wording, filled in from the repo's own files.

The builder in web/ holds its own copy of these sentences, and the two share no code. verify/site.py reads the built page
and the page made here with one reader and compares them tag by tag. So a number under the wrong label, another trade's
name in a heading, a lost menu or an extra sentence is a failure of V6. A new sentence goes in both places, and the diff
of this file is what a reviewer reads to approve it.
"""
from __future__ import annotations

import datetime
import json
import re
from html import escape

from verify import htmlread

SITE = "https://makaiacquisitions.com"
REPO = "https://github.com/makailma/rebid-radar"
NOTICE = "This is not a government site."
FULL_NOTICE = f"{NOTICE} Makai Acquisitions is not part of any city or county."
WORKING_LINE = "Who holds each city and county contract in Dallas-Fort Worth, what it pays, and when it ends."
REBID_DAYS, TRADE_MIN, HOME_ROWS, FILTER_MIN = 180, 5, 10, 10
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")
# The heading of each column, by its data-field.
COLUMNS = {
    "agency": "Agency", "vendor": "Supplier, as printed", "bid_name": "What it covers, contract number and department",
    "amount": "Amount, as listed", "term_start": "Begins", "term_end": "Ends", "days_left": "Days to end date", "bar": "Term",
    "renewals_left": "Renewals left", "source": "Source",
}
CORRECTION_COLUMNS = {"logged_at": "Logged", "record_id": "Record", "field": "Field", "value_was": "Was", "value": "Now, as printed", "cause": "Cause"}
FOR_PROGRAMS = "application/ld+json"  # SPEC A9. The type of the block in a page's head that programs read
CHECK_COLUMNS = {"check": "Check", "what": "What it checks", "result": "Result"}
# SPEC V-D13. The files that change what a reader sees and cannot be judged as text, each by its SHA-256. An edit to one
# goes in here once tests/browser/look.js and tests/browser/filters.js pass on it. `sha256sum web/style.css` gives the hash.
APPROVED = {
    "style.css": "9e606afa7be8146debe58ac6d4896a84d7e9d764b47407000dcef9f99c4dcf74",
    "filter.js": "f83146faed2560758938ddec5c54a8bd07a826bd2c4466d1b2fe5cec7de02516",
    "fonts/LICENSE-ibm-plex-mono.txt": "37784b44044a4ffd9256702b7c0982c37e5c8887ba90c6dca0479aea93dc898d",
    "fonts/LICENSE-source-serif-4.txt": "5f94c3fd3a23131a417ab5a0c8452de57e70c3cfb9f604d88241f7065ebf9fd9",
    "fonts/ibm-plex-mono-latin-400-normal.woff2": "8e78b2a9c6e08d97f5a6b1a8a3d1fd6859ee314e52eb23e5097e108e41128dbc",
    "fonts/ibm-plex-mono-latin-500-normal.woff2": "4ae77c15808b998b83d3927645b467fd8e6da04a11394f33477a37dac67a99fd",
    "fonts/source-serif-4-latin-400-normal.woff2": "27578e31764d9c23490009a8b37751893b27470b9f8a1555ea5a2908b387c0e9",
    "fonts/source-serif-4-latin-600-normal.woff2": "7072c9a9da9458fa2d35d14706e8275c84f06ff7bfc5edb4c0aaa0c60113a19c",
}


def long_date(iso: str) -> str:
    day = datetime.date.fromisoformat(iso[:10])
    return f"{MONTHS[day.month - 1]} {day.day}, {day.year}"


def review_day(review: dict) -> str:
    try:
        return long_date(review["since"])
    except (KeyError, TypeError, ValueError):  # a flag with no date that can be read is a flag all the same
        return ""


def printed(text) -> str:
    shown = "<br>".join(escape(line) for line in ("not stated" if text in (None, "") else str(text)).split("\n"))
    return re.sub("([a-zA-Z][/,])(?=[a-zA-Z])", r"\1<wbr>", shown)


def quote(record: dict, name: str, look: str = "") -> str:
    return f'<span data-q="{name}"' + (f' class="{look}"' if look else "") + f'>{printed(record[name]["quote"])}</span>'


def count(name: str, n: int) -> str:
    return f'<span data-count="{escape(name)}" class="mono">{n}</span>'


def lower_first(name: str) -> str:
    return name if name.split()[0].isupper() else name[0].lower() + name[1:]


# -- the parts pages share ------------------------------------------------------------------------

LISTS = (("/agencies/", "Agencies"), ("/trades/", "Trades"), ("/rebids/", "Rebid calendar"))
ABOUT = (("/method/", "Method"), ("/proof/", "Proof"), ("/corrections/", "Corrections"), ("/about/", "About"))


def menu(path: str, links: tuple) -> str:
    return "".join(f'<a href="{to}"' + (' aria-current="page"' if path.startswith(to) else "") + f">{text}</a>" for to, text in links)


def without_row_link(node) -> str:
    """An element's text, line for line, without the word that links to a row and the brackets around it. They end a paragraph."""
    links = [one for one in node.find("a") if (one.attrs.get("href") or "").startswith("#")]
    text = node.text(skip=lambda one: one in links)
    return text.removesuffix(" ().") + "." if links and text.endswith(" ().") else text


def for_programs(truth, path: str, body: str) -> str:
    """SPEC A9. The one JSON-LD block of a page. Its texts are read off the page written here."""
    want, here = truth.pages[path], SITE + path
    top = htmlread.parse(re.split("<form|<table", body)[0])[0]  # the banner and what stands above the rows
    said = "\n".join(without_row_link(node).removesuffix(" Report an error.") for node in top.find("p") if node.attrs.get("class") in (None, "banner", "answer"))
    maker = {"@type": "Organization", "name": "Makai Acquisitions", "url": SITE + "/", "description": FULL_NOTICE}
    things = [maker] if path in ("/", "/about/") else []
    steps = [(SITE + to, text) for to, text in (("/", "Makai Acquisitions"), *LISTS, *ABOUT) if path.startswith(to)]
    if want["title"]:  # an agency's page or a trade's, one step below its list
        steps.append((here, want["title"]))
    if path != "/":
        things.append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": place, "name": text, "item": to} for place, (to, text) in enumerate(steps, 1)]})
    if want["kind"] in ("agency", "trade", "rebids"):
        things.append({"@type": "FAQPage", "url": here, "mainEntity": [
            {"@type": "Question", "name": top.find("h1")[0].text(), "acceptedAnswer": {"@type": "Answer", "text": said}}]})
    if want["kind"] == "agency":
        (own,) = want["agencies"]
        things.append({
            "@type": "Dataset", "name": top.find("h1")[0].text(), "description": said, "url": here, "creator": maker, "isBasedOn": {
                "@type": "DigitalDocument", "name": want["title"] + " contract list", "url": own["url"], "publisher": {"@type": "GovernmentOrganization", "name": want["title"]},
                **({"dateModified": own["file_day"]} if own["file_day"] else {})}})
    block = json.dumps([{"@context": "https://schema.org"} | thing for thing in things], ensure_ascii=False)
    return f'<script type="{FOR_PROGRAMS}">{block.replace("<", chr(92) + "u003c")}</script>'


def frame(truth, path: str, title: str, body: str) -> str:
    lists, about = menu(path, LISTS), menu(path, ABOUT)
    on = f"on {review_day(truth.review)} " if review_day(truth.review) else ""
    state = f"A review of this site's records {on}did not pass." if truth.failed_review else "The review of this site's records is not finished."
    banner = f'<p class="banner">Under review. {state} <a href="/proof/">See the proof page</a>.</p>' if truth.under_review else ""
    script = '<script src="/filter.js" defer></script>' if "<form " in body else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>{escape(title)}</title>
<link rel="canonical" href="{SITE}{path}"><link rel="stylesheet" href="/style.css">{script}{for_programs(truth, path, banner + body)}</head>
<body><p class="notice top">{FULL_NOTICE}</p>
<header><p class="name"><a href="/">Makai Acquisitions</a></p><p class="product">Rebid Radar. Public contract records, Dallas-Fort Worth.</p>
<nav aria-label="Site"><span>{lists}</span><span>{about}</span></nav>{banner}</header>
<main>{body}</main>
<footer><p class="notice">{FULL_NOTICE}</p>
<p>Built from run <span class="mono">{truth.run_id}</span>. The code, the run logs and the stored source files are public: <a
href="{REPO}">{REPO.removeprefix("https://")}</a>.</p><nav aria-label="About this site">{about}</nav></footer></body></html>"""


def file_age(agency: dict) -> str:
    """What the stamp says of the file's own date (SPEC S9), and whether the file is old."""
    if agency["file_date"]:
        said, since = f"The file itself is dated {escape(agency['file_date'])}.", "That is"
    else:
        said, since = "The agency's site gives no date for the file.", "It was first read here"
    if agency["age"] <= agency["limit"]:
        return said
    return (f'{said} <span class="old">{since} {agency["age"]} days before the last check. This site marks a file once it is more than '
            f'{agency["limit"]} days old.</span>')


def last_answer(agency: dict) -> str:
    """SPEC S10. Said only when the agency's site has not given the file for more than a week."""
    if agency["silent"] <= agency["silent_limit"]:
        return ""
    return (f' <span class="old">The agency\'s site last gave this file {agency["silent"]} days before the last check. Contracts may have been '
            "added or may have ended since.</span>")


def stamp(agency: dict) -> str:
    day = agency["as_of"]
    return (f'<div class="stamp"><p class="date mono">Records as of <time datetime="{day}">{long_date(day)}</time>. Run {agency["fetch_run"]}.</p>'
            f'<p>Read from the <a href="{escape(agency["url"])}">{escape(agency["name"])} contract list</a>. {file_age(agency)}'
            f'{last_answer(agency)} A past end date does not prove a contract ended. A renewal may not be in the file yet. '
            '<a href="/corrections/">Report an error</a>.</p></div>')


def lookup(truth, kind: str) -> str:
    return '<ul class="lookup">' + "".join(
        f'<li><a href="{path}">{escape(page["title"])}</a> <span class="mono" data-count-of="{path}">{len(page["rows"])} '
        f'row{"" if len(page["rows"]) == 1 else "s"}</span></li>'
        for path, page in truth.pages.items() if page["kind"] == kind) + "</ul>"


# -- a contract table -----------------------------------------------------------------------------

def row(truth, record: dict, agency: dict, with_agency: bool) -> str:
    rid, page, days = record["record_id"], record["row"]["page"], truth.days(record, agency)
    amount = (record.get("amount") or {}).get("value")

    def cell(name: str, inside: str, look: str = "") -> str:
        return f'<td data-field="{name}"' + (f' class="{look}"' if look else "") + f">{inside}</td>"

    def plain(name: str, look: str = "") -> str:
        return cell(name, quote(record, name, look)) if record.get(name) else cell(name, "none read", "none")

    def dated(name: str, look: str) -> str:
        if not record.get(name):
            return plain(name)
        read = record[name]["value"]
        return cell(name, f'{quote(record, name, look)} <span class="read{" mono" if read else ""}">{read or "not a calendar date"}</span>')

    covers = quote(record, "bid_name") if record.get("bid_name") else '<span class="none">none read</span>'
    number = quote(record, "contract_number", "mono") if record.get("contract_number") else '<span class="none">no contract number read</span>'
    department = quote(record, "department") if record.get("department") else '<span class="none">no department read</span>'
    left = "no end date read" if days is None else "end date passed" if days < 0 else "1 day" if days == 1 else f"{days} days"
    return "".join((
        f'<tr id="{escape(rid)}" data-record="{escape(rid)}" data-days="{"" if days is None else days}" '
        f'data-amount="{"" if amount is None else amount}" data-trades="{" ".join(record["trade"]["value"])}" data-agency="{agency["slug"]}"',
        ' class="past">' if days is not None and days < 0 else ">",
        cell("agency", escape(agency["name"])) if with_agency else "", plain("vendor"),
        cell("bid_name", f'{covers} <span class="meta">{number} {department}</span>'),
        plain("amount", "mono hl"), dated("term_start", "mono"), dated("term_end", "mono hl"), cell("days_left", left, "mono"),
        '<td class="bar"></td>',  # V11 draws the bar again
        plain("renewals_left"), cell("source", f'<a href="{escape(record["source_url"])}#page={page}">page {page}</a>'), "</tr>"))


def under_row(truth, record: dict, agency: dict, clip: dict, columns: int) -> str:
    """SPEC W21. The row as the file prints it, under its row."""
    names = ", ".join(column["name"] for column in truth.crop(agency["source_id"]))
    return (f'<tr class="printed"><td colspan="{columns}"><img src="/clips/{escape(record["record_id"])}.png" width="{clip["width"]}" height="{clip["height"]}" '
            f'loading="lazy" alt="The row above as the file prints it, cropped from the stored file. Page {record["row"]["page"]}, contract row '
            f'{record["row"]["row"]}."><span class="heads">In the file: {escape(names)}</span></td></tr>')


def table(truth, want: dict, caption: str, clips: dict[str, dict] | None = None) -> str:
    """clips holds each clipping by its record's ID, on a page that shows one under each row."""
    if not want["rows"]:
        return ""
    with_agency = want["kind"] != "agency"
    year = int(max(agency["as_of"] for _, agency in want["rows"])[:4])
    years = "".join(f"<span>{y}</span>" for y in range(year - 1, year + 4))
    heads = {name: f"<th>{head}</th>" for name, head in COLUMNS.items() if with_agency or name != "agency"}
    heads["amount"] = '<th class="num">Amount, as listed</th>'
    heads["bar"] = f'<th class="bar">Term <span class="years mono">{years}</span></th>'
    about_clips = ""
    if clips is not None:
        about_clips = (" Under each row is the same row cropped from the stored file, with that file's own headings named left to right. Yellow on "
                       "the amount there is this site's mark. Any other color is the agency's own. On a narrow screen, slide it sideways.")
    return (f'<table class="ledger" data-scale="{year - 1}-01-01 {year + 3}-12-31"><caption>{escape(caption)} <span class="legend">On a row whose '
            "end date has not passed, yellow marks the amount and the end date as the record prints them. The grey date under a printed date is "
            "that date as read. Each bar draws a term from its "
            f"begin date to its end date on one scale, {year - 1} to {year + 3}. The red line is the as-of date. A bar that touches an edge "
            f"starts or ends there, or runs past it.{about_clips}</span></caption>"
            f'<thead><tr>{"".join(heads.values())}</tr></thead><tbody>'
            + "".join(row(truth, record, agency, with_agency)
                      + (under_row(truth, record, agency, clips[record["record_id"]], len(heads)) if record["record_id"] in (clips or {}) else "")
                      for record, agency in want["rows"]) + "</tbody></table>")


def filters(truth, want: dict, first_order: str) -> str:
    """SPEC W14. A choice that would show every row or none is not offered."""
    pairs = want["rows"]
    if len(pairs) <= FILTER_MIN:
        return ""
    days = [truth.days(*pair) for pair in pairs]

    def select(label: str, name: str, first: str, choices: list[tuple[str, str, int]]) -> str:
        offered = "".join(f'<option value="{value}">{escape(text)} ({n})</option>' for value, text, n in choices if 0 < n < len(pairs))
        return f'<label>{label} <select name="{name}"><option value="">{first}</option>{offered}</select></label>'

    known = [d for d in days if d is not None]
    out = select("End date", "end", "Any end date", [
        ("open", "End date not passed", sum(d >= 0 for d in known)),
        *((str(n), f"Ends within {n} days", sum(0 <= d <= n for d in known)) for n in (30, 90, 180)),
        ("passed", "End date passed", sum(d < 0 for d in known)), ("none", "No end date read", days.count(None))])
    if want["kind"] != "trade":
        labels = [record["trade"]["value"] for record, _ in pairs]
        out += select("Trade label, from the bid name", "trade", "Any or none", [
            *((trade["slug"], trade["name"], sum(trade["slug"] in label for label in labels)) for trade in truth.trades),
            ("none", "No trade label", labels.count([]))])
    slugs = [agency["slug"] for _, agency in pairs]
    if len(set(slugs)) > 1:
        names = {agency["slug"]: agency["name"] for _, agency in pairs}
        out += select("Agency", "agency", "Any agency", [(slug, names[slug], slugs.count(slug)) for slug in sorted(names)])
    return (f'<form class="filters" hidden role="search" aria-label="Filter the rows below"><label>Search these rows <input type="search" name="q" '
            f'autocomplete="off" placeholder="Supplier, work or contract number"></label>{out}<label>Order <select name="order"><option value="">'
            f'{first_order}</option><option value="end">End date, soonest first</option><option value="amount">Amount, largest first</option>'
            '<option value="vendor">Supplier, A to Z</option></select></label><button type="reset">Clear</button>'
            f'<p class="shown" aria-live="polite"><span data-shown>{len(pairs)}</span> of {len(pairs)} rows shown</p></form>')


def plain_table(caption: str, columns: dict, rows: list[tuple]) -> str:
    return (f'<table class="ledger plain"><caption>{caption}</caption><thead><tr>' + "".join(f"<th>{head}</th>" for head in columns.values())
            + "</tr></thead><tbody>" + "".join("<tr>" + "".join(cells) + "</tr>" for cells in rows) + "</tbody></table>")


# -- the pages ------------------------------------------------------------------------------------

def home(truth, want: dict, clips: dict[str, dict]) -> tuple[str, str]:
    n, checked = want["counts"], truth.checks["checked_at"]
    clip = ""
    first = next((pair for pair in want["rows"] if pair[0].get("amount")), None)  # SPEC W18
    if first and first[0]["record_id"] in clips:
        (record, agency), image = first, clips[first[0]["record_id"]]
        page, name = record["row"]["page"], escape(agency["name"])
        starts_later = truth.registers[agency["source_id"]]["columns"][0] != truth.crop(agency["source_id"])[0]
        clip = (f'<h2>A row as the file prints it</h2><figure class="clip"><img src="/clips/{record["record_id"]}.png" width="{image["width"]}" '
                f'height="{image["height"]}" alt="One row of the {name} contract list, cropped from page {page} of the stored file.">'
                f'<figcaption>Cropped from page {page} of the <a href="{escape(record["source_url"])}#page={page}">{name} contract list</a>, '
                f'fetched {long_date(record["fetched_at"])}. It is <a href="#{record["record_id"]}">this row of the table below</a>. Yellow marks '
                "the amount. Any other color is the agency's own." + (" The crop starts after the columns this site never reads, so it leaves out those and the ones before them."
                                 if starts_later else "") + "</figcaption></figure>")
    waiting = f'<p class="note">No rows shown yet: {escape(", ".join(truth.waiting))}.</p>' if truth.waiting else ""
    next_rows = ('<h2>Next contracts by end date</h2>' + "".join(map(stamp, want["agencies"])) + table(truth, want, "")
                 + '<p><a href="/rebids/">The full rebid calendar</a></p>') if want["rows"] else "".join(map(stamp, want["agencies"]))
    return "Makai Acquisitions: who holds Dallas-Fort Worth city contracts and when they end", (
        f'<h1>{WORKING_LINE}</h1><p class="answer">Free to read. Made for trade contractors who bid on city and county work. Each row is quoted '
        "from the agency's own published contract list and links to the page it came from.</p>"
        f'<div class="columns"><section><h2>Look up by agency</h2>{lookup(truth, "agency")}{waiting}<h2>Look up by trade</h2>'
        f'{lookup(truth, "trade")}<p class="note">A trade has a page once {TRADE_MIN} rows match it. <a href="/rebids/">The rebid calendar</a> lists '
        f'the contracts with an end date in the next {REBID_DAYS} days.</p></section><section><h2>Counts today</h2><dl class="tally">'
        f'<div><dt>Agencies covered</dt><dd>{count("agencies", n["agencies"])}</dd></div>'
        f'<div><dt>Contracts tracked</dt><dd>{count("contracts", n["contracts"])}</dd></div>'
        f'<div><dt>End date in the next {REBID_DAYS} days</dt><dd>{count("rebids", n["rebids"])}</dd></div></dl>'
        f'<div class="stamp"><p class="date mono">Last checked <time datetime="{checked}">{long_date(checked)}</time>. Run {truth.run_id}. Result: '
        f'{truth.checks["result"]}.</p><p><a href="/proof/">What was checked</a>. <a href="/method/">How the records are read</a>.</p></div>'
        f"</section></div>{clip}{next_rows}<h2>Awards and renewals found this week</h2>"
        "<p>None. This site does not read council agendas yet.</p>")


def agency(truth, want: dict, clips: dict[str, dict]) -> tuple[str, str]:
    (own,), n, name = want["agencies"], want["counts"], escape(want["title"])
    question = f"Who holds {want['title']} contracts, and when do they end?"
    answer = (f'As of {long_date(own["as_of"])}, the {name} contract list shows {count("contracts", n["contracts"])} contracts on this site. '
              f'{count("open", n["open"])} have an end date on or after that day.')
    open_rows = [(record["amount"]["value"], record["record_id"], record) for record, _ in want["rows"]
                 if (record.get("amount") or {}).get("value") is not None and (days := truth.days(record, own)) is not None and days >= 0]
    if open_rows:
        top = max(open_rows, key=lambda one: one[:2])[2]
        answer += (f' Of those with an amount that reads as a number, the largest is <b>{quote(top, "amount", "q mono")}</b>, listed for '
                   f'{quote(top, "vendor", "q")}, with an end date of {quote(top, "term_end", "q mono")} (<a href="#{top["record_id"]}">row</a>).')
    missing = (f'<p>The list has {count("rows_in", n["rows_in"])} contract rows. {count("dropped", n["dropped"])} are not shown here. '
               '<a href="/method/">The method page says why</a>.</p>') if "dropped" in n else ""
    return question, (f'<h1>{escape(question)}</h1><p class="answer">{answer}</p>{missing}{stamp(own)}{filters(truth, want, "As printed in the list")}'
                      + table(truth, want, f"{want['title']} contract list, every row read.", clips))


def trade(truth, want: dict, clips: dict[str, dict]) -> tuple[str, str]:
    n, name = want["counts"], want["title"]
    question = f"Who holds {lower_first(name)} contracts with Dallas-Fort Worth cities, and when do they end?"
    words = next(", ".join(t["match"]) for t in truth.trades if t["name"] == name)
    read = ", ".join(sorted({one["name"] for one in truth.agencies}))
    return question, (
        f'<h1>{escape(question)}</h1><p class="answer">As of {long_date(max(one["as_of"] for one in want["agencies"]))}, the contract lists read for '
        f'this site show {count("contracts", n["contracts"])} contracts whose bid name matches this trade. {count("open", n["open"])} have an end '
        f'date on or after that day. Agencies read so far: {escape(read)}.</p><p>A row is on this page when its bid name holds one of these words: '
        f'<span class="words">{escape(words)}</span>. The label is computed from the bid name. It does not say what the contract is. Supply '
        f'contracts are included.</p>{"".join(map(stamp, want["agencies"]))}{filters(truth, want, "By end date, as listed here")}'
        + table(truth, want, f"{name}: every matching row.", clips))


def rebids(truth, want: dict) -> tuple[str, str]:
    question = f"Which Dallas-Fort Worth city contracts end in the next {REBID_DAYS} days?"
    first = max(one["as_of"] for one in want["agencies"])
    last = (datetime.date.fromisoformat(first) + datetime.timedelta(days=REBID_DAYS)).isoformat()
    return question, (
        f'<h1>{question}</h1><p class="answer">As of {long_date(first)}, {count("contracts", want["counts"]["contracts"])} contracts on this site have '
        f'an end date from that day through {long_date(last)}. A contract whose end date had passed by that day is not listed. An end date is when '
        "the listed term ends. The record does not say when the agency will take bids again.</p>"
        + "".join(map(stamp, want["agencies"])) + filters(truth, want, "By end date, as listed here")
        + table(truth, want, f"Every contract with an end date in the next {REBID_DAYS} days."))


def agencies(truth, want: dict) -> tuple[str, str]:
    waiting = f'<p>No rows shown yet: {escape(", ".join(truth.waiting))}.</p>' if truth.waiting else ""
    return "Agencies", f"<h1>Agencies</h1>{lookup(truth, 'agency')}{waiting}"


def trades(truth, want: dict) -> tuple[str, str]:
    return "Trades", f"<h1>Trades</h1>{lookup(truth, 'trade')}<p>A trade has a page once {TRADE_MIN} rows match it.</p>"


def proof(truth, want: dict) -> tuple[str, str]:
    run, checks, review = truth.run_id, truth.checks, truth.review
    rows = [(f'<td data-field="check" class="mono">{name}</td>', f'<td data-field="what">{escape(one["name"])}</td>',
             f'<td data-field="result">{escape(one["status"])}</td>') for name, one in sorted(checks["checks"].items(), key=lambda kv: int(kv[0][1:]))]
    last = "No review yet."
    if review:
        parts = [review_day(review), f"gate {review['gate']}" if review.get("gate") else "",
                 f"verdict {review.get('verdict') or review.get('status')}"]
        last = (f'Last review: {escape(", ".join(filter(None, parts)))}. '
                f'<a href="{REPO}/blob/main/{escape(review.get("review") or "reviews")}">Read the review</a>.')
    return "What was checked, and when", (
        f'<h1>What was checked, and when</h1><p>This site was built from run <span class="mono">{run}</span>, checked {checks["checked_at"]}, result {checks["result"]}. '
        f'<a href="{REPO}/blob/main/runs/{run}/checks.json">The checks file</a>. <a href="{REPO}/blob/main/runs/{run}/manifest.json">The run log</a>. '
        f'<a href="{REPO}/tree/main/raw">The stored source files</a>.</p>{plain_table("Checks of the records in that run", CHECK_COLUMNS, rows)}<p>V6 to V11 run on '
        "the finished pages and on the run's log, so this page cannot show their result. The pages go up only when all six pass. The result is in "
        f'site-checks.json in <a href="{REPO}/tree/main/runs/{run}">the folder of that run</a>.</p><p>{last}</p>')


def method(truth, want: dict) -> tuple[str, str]:
    shown = ""
    for one in truth.agencies:
        if one["rows"]:
            n, slug = want["counts"], one["slug"]
            reasons = " ".join(f'{count(f"dropped:{slug}:{why}", number)}: {escape(why)}.' for why, number in sorted(one["rows"]["dropped_by_reason"].items()))
            shown += (f'<p>{escape(one["name"])}: the list has {count(f"rows_in:{slug}", n[f"rows_in:{slug}"])} contract rows, '
                      f'{count(f"shown:{slug}", n[f"shown:{slug}"])} are shown and {count(f"dropped:{slug}", n[f"dropped:{slug}"])} are not. {reasons}</p>')
    return "How the records are read and checked", (
        "<h1>How the records are read and checked</h1><p>Software and AI do the reading. No person retypes a figure. The software was written by "
        "Claude, an AI model, for Makai Acquisitions. A separate AI session reviews samples against the original files.</p>"
        "<ol><li>Once a day a program asks each agency's own site for its public contract list. It obeys robots.txt and stores the file under its "
        "SHA-256 hash.</li><li>A parser reads the list row by row and cell by cell. A cell's text is kept line for line as printed. Two lines are "
        "never joined, so a word the list wraps stays wrapped here. One thing changes: a run of spaces inside a line is shown as one space. "
        "A cell that is empty, or holds only a dash with or without a dollar sign or brackets, gives no value. The page then says none read. "
        "It does not say the list states zero.</li><li>A second program, the verifier, reads the same file with a different "
        "PDF reader. It checks each field against the cell of its own row, each number against its quote, and each row against the count. If one "
        "check fails, the agency's pages stay at their last good records.</li><li>No staff name in the list is read into a record. A row whose supplier is "
        "printed as a person's name with no business name is held back. A row the readers do not agree on is dropped and counted.</li></ol>"
        f"{shown}<p>A trade label is computed from words in the bid name. An end date is the one printed in the list. This site reports records. "
        "It does not say what to bid.</p>")


def corrections(truth, want: dict) -> tuple[str, str]:
    rows = []
    for one in truth.corrections:
        inside = {name: printed(one.get(name)) for name in CORRECTION_COLUMNS}
        inside["value"] = f'<span class="q">{inside["value"]}</span>'
        rows.append(tuple(f'<td data-field="{name}"' + (' class="mono"' if name in ("logged_at", "record_id") else "") + f">{inside[name]}</td>"
                          for name in CORRECTION_COLUMNS))
    return "How to report an error", (
        f'<h1>How to report an error</h1><p>Open an issue on <a href="{REPO}/issues">the public repository</a> and name the row\'s contract number and '
        f'what the record shows. Each correction is logged below.</p>{plain_table("Corrections to date", CORRECTION_COLUMNS, rows)}')


def about(truth, want: dict) -> tuple[str, str]:
    return "About Makai Acquisitions and Rebid Radar", (
        "<h1>About</h1><p>Rebid Radar is a product of Makai Acquisitions. It lists who holds city and county contracts in Dallas-Fort Worth, what "
        f"each pays and when each ends, read from the agencies' own public records. It is free to read. {FULL_NOTICE}</p>")


TEXT = {"/agencies/": agencies, "/trades/": trades, "/method/": method, "/proof/": proof, "/about/": about, "/corrections/": corrections}


def page(truth, path: str, clips: dict[str, dict]) -> tuple[str, str]:
    """(title, the whole page) for one path of the site. clips: what site-manifest.json says of each clipping, by record ID."""
    want = truth.pages[path]
    if want["kind"] in ("home", "agency", "trade"):
        title, body = {"home": home, "agency": agency, "trade": trade}[want["kind"]](truth, want, clips)
    else:
        title, body = (rebids if want["kind"] == "rebids" else TEXT[path])(truth, want)
    return title, frame(truth, path, title, body)


def llms(truth, titles: dict[str, str]) -> str:
    return (f"# Makai Acquisitions: Rebid Radar\n\n> {WORKING_LINE} Read from the agencies' own public records. {FULL_NOTICE}\n\n"
            + "".join(f"- [{titles[path]}]({SITE}{path})\n" for path in truth.pages))
