"""Builds the site from verified records. Plain files. One script, filter.js, which only hides and orders rows.

    python -m web.build --out public
    python -m web.build --out public --run-id ID    in the daily run: the step is logged in that run's events file

Rules this file keeps (SPEC.md sections 7 to 9):
- W11. Pages are built from data/records/ only, and every record there must say verified.
- R3a. A wrapped value is shown as its lines. Nothing joins two lines.
- W9. Every page says it is not a government site.
- A5. Every row links to its source and page. Every page shows its as-of date and run ID.
- A row is called open only when its end date is on or after the as-of date.
Each page is listed in site-manifest.json with the record IDs it shows and its counts, for check V6.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import tempfile
from datetime import date, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

import yaml

from pipeline.runlog import append_event
from web import clip

SITE_URL = "https://makaiacquisitions.com"
REPO_URL = "https://github.com/makailma/rebid-radar"
REBID_DAYS = 180
TRADE_MIN_ROWS = 5
FILTER_MIN_ROWS = 10  # W14. A table with more rows than this gets filters.
SILENT_DAYS = 7  # S10. After this many days without an answer from the agency's site, its pages say so.
BAR_WIDTH = 180  # W15. Width of a term bar, in the drawing's own units and in CSS pixels.
NOTICE = "This is not a government site. Makai Acquisitions is not part of any city or county."
WORKING_LINE = "Who holds each city and county contract in Dallas-Fort Worth, what it pays, and when it ends."
MENU = (("/agencies/", "Agencies"), ("/trades/", "Trades"), ("/rebids/", "Rebid calendar"), ("/method/", "Method"), ("/proof/", "Proof"),
        ("/corrections/", "Corrections"), ("/about/", "About"))
ORGANIZATION = {"@type": "Organization", "name": "Makai Acquisitions", "url": f"{SITE_URL}/", "description": NOTICE}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
BOTS = ("OAI-SearchBot", "ChatGPT-User", "GPTBot", "Claude-SearchBot", "Claude-User", "ClaudeBot", "PerplexityBot",
        "Perplexity-User", "Googlebot", "Bingbot")


class BuildError(Exception):
    pass


def esc(text) -> str:
    return html.escape(str(text), quote=True)


def lines(text) -> str:
    """A quote as printed: one line of the page per line of the cell. A correction may log a number, or nothing.
    A narrow screen may start a new line after a slash or a comma between two words (SPEC W22)."""
    shown = "<br>".join(esc(line) for line in ("not stated" if text in (None, "") else str(text)).split("\n"))
    return re.sub(r"(?<=[A-Za-z])([/,])(?=[A-Za-z])", r"\1<wbr>", shown)


def long_date(iso: str) -> str:
    day = date.fromisoformat(iso[:10])
    return f"{MONTHS[day.month - 1]} {day.day}, {day.year}"


def review_day(status: dict) -> str:
    """The review's day in words. Empty when the flag gives none that can be read, so a bad date never stops the banner."""
    try:
        return long_date(status["since"])
    except (KeyError, TypeError, ValueError):
        return ""


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]


def server_day(text: str | None) -> date | None:
    """The day in a Last-Modified header, or None when it cannot be read."""
    try:
        return parsedate_to_datetime(text).date() if text else None
    except ValueError:
        return None


# -- what the pages are built from ---------------------------------------------------

def load(root: Path) -> dict:
    sources = {s["id"]: s for s in yaml.safe_load((root / "config" / "sources.yaml").read_text("utf-8"))["sources"]}
    registers = {r["source_id"]: r for r in yaml.safe_load((root / "config" / "registers.yaml").read_text("utf-8"))["registers"]}
    trades = yaml.safe_load((root / "config" / "trades.yaml").read_text("utf-8"))["trades"]
    manifests = [json.loads(p.read_text("utf-8")) for p in sorted((root / "runs").glob("*/manifest.json"))]
    daily = [m for m in manifests if m.get("kind") == "daily" and (root / "runs" / m["run_id"] / "checks.json").is_file()]
    if not daily:
        raise BuildError("no daily run with a checks file")
    last_run = daily[-1]
    checks = json.loads((root / "runs" / last_run["run_id"] / "checks.json").read_text("utf-8"))

    fetches = read_jsonl(root / "raw" / "index.jsonl")
    agencies = []
    for path in sorted((root / "data" / "records").glob("*.jsonl")):
        records = read_jsonl(path)
        if not records:
            continue
        if any(record.get("verified") is not True for record in records):
            raise BuildError(f"{path.name} holds a record that is not verified")
        for record in records:  # a row with no bid name has nothing to match a trade by
            record.setdefault("trade", {"value": [], "matched": {}})
        source_id = records[0]["source_id"]
        sha = records[0]["source_sha256"]
        if any(record["source_sha256"] != sha for record in records):
            raise BuildError(f"{path.name} holds records of two files, and a page gives one date (SPEC V-D12)")
        fetch, first, dated, rows = None, None, [], {}
        for line in fetches:  # the last time the agency's site answered with this same file, in any run
            if line["source_id"] == source_id and line["sha256"] == sha and line["http_status"] == 200:
                first, fetch = first or line, line
        if fetch is None:
            raise BuildError(f"no run fetched the file behind {path.name}")
        for manifest in manifests:  # a probe logs its requests under another name than a daily run
            entry = next((e for e in manifest["sources"] if e["id"] == source_id), {})
            for document in entry.get("documents") or entry.get("requests") or []:
                if document.get("sha256") == sha and server_day(document.get("last_modified")):
                    dated.append((server_day(document["last_modified"]), document["last_modified"]))
        for run in daily:  # the row counts of the run that published these records, not of one the verifier held
            published = json.loads((root / "runs" / run["run_id"] / "checks.json").read_text("utf-8"))["sources"]
            if any(e["id"] == source_id and e.get("published") for e in published):
                rows = next(e for e in run["sources"] if e["id"] == source_id).get("rows") or {}
        day, file_date = min(dated) if dated else (date.fromisoformat(first["fetched_at"][:10]), None)
        today = date.fromisoformat(last_run["run_id"][:10])
        agencies.append({
            "source_id": source_id, "name": sources[source_id]["agency"], "slug": registers[source_id]["record_prefix"],
            "url": records[0]["source_url"], "records": records, "as_of": fetch["fetched_at"][:10],
            "fetch_run": fetch["run_id"], "file_date": file_date, "rows": rows, "columns": registers[source_id]["columns"],
            "file_age": (today - day).days, "silent": (today - date.fromisoformat(fetch["fetched_at"][:10])).days,
            "age_limit": registers[source_id]["update_cycle_days"], "file_day": day.isoformat() if file_date else None,
        })
    if not agencies:
        raise BuildError("no verified records to build from")
    status = json.loads((root / "reviews" / "status.json").read_text("utf-8")) if (root / "reviews" / "status.json").is_file() else {}
    corrections = read_jsonl(root / "data" / "corrections.jsonl") if (root / "data" / "corrections.jsonl").is_file() else []
    waiting = [s["agency"] for s in sources.values() if s.get("status") == "launch" and s["agency"] not in {a["name"] for a in agencies}]
    under_review = status.get("status") != "clear" or "FAIL" in str(status.get("verdict")).upper()  # W12. A lost flag counts too
    return {"under_review": under_review, "agencies": agencies, "trades": trades, "run": last_run, "checks": checks, "status": status,
            "corrections": corrections, "waiting": sorted(set(waiting))}


def days_left(record: dict, as_of: str) -> int | None:
    end = (record.get("term_end") or {}).get("value")
    return (date.fromisoformat(end) - date.fromisoformat(as_of)).days if end else None


def is_open(record: dict, as_of: str) -> bool:
    """Open means only this: the end date read from the list is on or after the as-of date."""
    left = days_left(record, as_of)
    return left is not None and left >= 0


def in_sentence(name: str) -> str:
    return name if name.split()[0].isupper() else name[0].lower() + name[1:]


# -- pieces of a page ---------------------------------------------------------------

def quote(record: dict, name: str, extra: str = "") -> str:
    """A record's text as printed. Every quote on a page sits in an element with data-q and nothing else."""
    return f'<span data-q="{name}"{extra}>{lines(record[name]["quote"])}</span>'


def cell(record: dict, name: str) -> str:
    if not record.get(name):
        return f'<td data-field="{name}" class="none">none read</td>'
    return f'<td data-field="{name}">{quote(record, name)}</td>'


def amount_cell(record: dict) -> str:
    if not record.get("amount"):
        return '<td data-field="amount" class="none">none read</td>'
    return f'<td data-field="amount">{quote(record, "amount", " class=\"mono hl\"")}</td>'


def date_cell(record: dict, name: str) -> str:
    field = record.get(name)
    if not field:
        return f'<td data-field="{name}" class="none">none read</td>'
    read = f'<span class="read mono">{esc(field["value"])}</span>' if field["value"] else '<span class="read">not a calendar date</span>'
    mark = " hl" if name == "term_end" else ""
    return (f'<td data-field="{name}">{quote(record, name, f" class=\"mono{mark}\"")} '
            f'{read}</td>')


def left_text(left: int | None) -> str:
    if left is None:
        return "no end date read"
    return "end date passed" if left < 0 else f"{left} day" if left == 1 else f"{left} days"


def scale_for(as_of: str) -> tuple[date, date]:
    """W15. One time scale for every term bar in a table."""
    year = date.fromisoformat(as_of).year
    return date(year - 1, 1, 1), date(year + 3, 12, 31)


def bar_x(day: str, scale: tuple[date, date]) -> float:
    span = (scale[1] - scale[0]).days
    return round(max(0, min(span, (date.fromisoformat(day) - scale[0]).days)) * BAR_WIDTH / span, 1)


def term_bar(record: dict, as_of: str, scale: tuple[date, date]) -> str:
    """A drawing from two read dates. Grey is the part of the term before the as-of date, ink the part after."""
    start, end = ((record.get(name) or {}).get("value") for name in ("term_start", "term_end"))
    if not start or not end or end < start:
        return '<td class="bar"></td>'
    x0, x1, now = bar_x(start, scale), bar_x(end, scale), bar_x(as_of, scale)
    if end < scale[0].isoformat() or start > scale[1].isoformat():
        return '<td class="bar"></td>'
    if x1 - x0 < 1.5:  # too small to see. An ended term grows to the left, so it never crosses the as-of line
        x0, x1 = (x1 - 1.5, x1) if x1 >= 1.5 and (end < as_of or x0 + 1.5 > BAR_WIDTH) else (x0, x0 + 1.5)
    turn = max(x0, min(x1, now))
    marks = "".join(f'<path class="tick" d="M{bar_x(f"{year}-01-01", scale)} 0V16"/>'
                    for year in range(scale[0].year + 1, scale[1].year + 1))
    if turn > x0:
        marks += f'<rect class="gone" x="{x0}" y="4" width="{round(turn - x0, 1)}" height="8"/>'
    if x1 > turn:
        marks += f'<rect class="left" x="{turn}" y="4" width="{round(x1 - turn, 1)}" height="8"/>'
    marks += f'<path class="now" d="M{now} 0V16"/>'
    return (f'<td class="bar"><svg class="term" viewBox="0 0 {BAR_WIDTH} 16" width="{BAR_WIDTH}" height="16" role="img" '
            f'aria-label="Term from {start} to {end}" data-start="{start}" data-end="{end}">{marks}</svg></td>')


def row(record: dict, agency: dict, with_agency: bool, scale: tuple[date, date]) -> str:
    page = record["row"]["page"]
    left = days_left(record, agency["as_of"])
    amount = (record.get("amount") or {}).get("value")
    head = f'<td data-field="agency">{esc(agency["name"])}</td>' if with_agency else ""
    meta = " ".join(quote(record, name, extra) if record.get(name) else f'<span class="none">no {what} read</span>'
                    for name, extra, what in (("contract_number", ' class="mono"', "contract number"), ("department", "", "department")))
    covers = quote(record, "bid_name") if record.get("bid_name") else '<span class="none">none read</span>'
    return (f'<tr id="{esc(record["record_id"])}" data-record="{esc(record["record_id"])}" '
            f'data-days="{"" if left is None else left}" data-amount="{"" if amount is None else amount}" '
            f'data-trades="{esc(" ".join(record["trade"]["value"]))}" data-agency="{esc(agency["slug"])}"'
            f'{" class=\"past\"" if left is not None and left < 0 else ""}>{head}'
            + cell(record, "vendor")
            + f'<td data-field="bid_name">{covers} <span class="meta">{meta}</span></td>'
            + amount_cell(record) + date_cell(record, "term_start") + date_cell(record, "term_end")
            + f'<td data-field="days_left" class="mono">{left_text(left)}</td>'
            + term_bar(record, agency["as_of"], scale) + cell(record, "renewals_left")
            + f'<td data-field="source"><a href="{esc(record["source_url"])}#page={page}">page {page}</a></td></tr>')


def strip(record: dict, agency: dict, image: dict | None, columns: int) -> str:
    """W21. The row under a contract row: the same row as the file prints it."""
    if not image:
        return ""
    names = ", ".join(c["name"] for c in agency["columns"] if c.get("field") in image["columns"])
    return (f'\n<tr class="printed"><td colspan="{columns}"><img src="{esc(image["path"])}" width="{image["width"]}" height="{image["height"]}" '
            f'loading="lazy" alt="The row above as the file prints it, cropped from the stored file. Page {image["page"]}, contract row {record["row"]["row"]}.">'
            f'<span class="heads">In the file: {esc(names)}</span></td></tr>')


def table(pairs: list[tuple[dict, dict]], with_agency: bool, caption: str, clips: dict[str, dict] | None = None) -> str:
    """clips holds the clipping of each row by record ID, on a page that shows them."""
    if not pairs:
        return ""
    scale = scale_for(max(agency["as_of"] for _, agency in pairs))
    years = "".join(f"<span>{year}</span>" for year in range(scale[0].year, scale[1].year + 1))
    head = ("<th>Agency</th>" if with_agency else "") + (
        '<th>Supplier, as printed</th><th>What it covers, contract number and department</th><th class="num">Amount, as listed</th>'
        f'<th>Begins</th><th>Ends</th><th>Days to end date</th><th class="bar">Term <span class="years mono">{years}</span></th>'
        '<th>Renewals left</th><th>Source</th>')
    legend = (f'On a row whose end date has not passed, yellow marks the amount and the end date as the record prints them. The grey '
              f'date under a printed date is that date as read. Each bar draws a term from its begin date to its end date on one scale, {scale[0].year} to '
              f'{scale[1].year}. The red line is the as-of date. A bar that touches an edge starts or ends there, or runs past it.')
    if clips:  # W21
        legend += (" Under each row is the same row cropped from the stored file, with that file's own headings named left to right. Yellow on the "
                   "amount there is this site's mark. Any other color is the agency's own. On a narrow screen, slide it sideways.")
    wide = 10 if with_agency else 9
    body = "\n".join(row(record, agency, with_agency, scale) + strip(record, agency, (clips or {}).get(record["record_id"]), wide) for record, agency in pairs)
    return (f'<table class="ledger" data-scale="{scale[0]} {scale[1]}"><caption>{esc(caption)} <span class="legend">{legend}</span>'
            f'</caption>\n<thead><tr>{head}</tr></thead>\n<tbody>\n{body}\n</tbody></table>')


END_CHOICES = (("open", "End date not passed"), ("30", "Ends within 30 days"), ("90", "Ends within 90 days"),
               ("180", "Ends within 180 days"), ("passed", "End date passed"), ("none", "No end date read"))


def end_matches(choice: str, left: int | None) -> bool:
    """The rule web/filter.js applies for the end-date filter. tests/browser/filters.js checks the two agree."""
    if choice == "open":
        return left is not None and left >= 0
    if choice == "passed":
        return left is not None and left < 0
    if choice == "none":
        return left is None
    return left is not None and 0 <= left <= int(choice)


def options(first: str, choices: list[tuple[str, str, int]], total: int) -> str:
    """A choice that would show every row or no row is left out."""
    return f'<option value="">{esc(first)}</option>' + "".join(
        f'<option value="{esc(value)}">{esc(label)} ({n})</option>' for value, label, n in choices if 0 < n < total)


def filters(data: dict, pairs: list[tuple[dict, dict]], with_trade: bool, first_order: str) -> str:
    """W14. Hidden until web/filter.js runs. With scripts off the form stays hidden and every row shows."""
    if len(pairs) <= FILTER_MIN_ROWS:
        return ""
    total = len(pairs)
    left = [days_left(record, agency["as_of"]) for record, agency in pairs]
    ends = options("Any end date", [(v, label, sum(end_matches(v, d) for d in left)) for v, label in END_CHOICES], total)
    selects = f'<label>End date <select name="end">{ends}</select></label>\n'
    if with_trade:
        labels = [(t["slug"], t["name"], sum(t["slug"] in r["trade"]["value"] for r, _ in pairs)) for t in data["trades"]]
        labels.append(("none", "No trade label", sum(not r["trade"]["value"] for r, _ in pairs)))
        selects += (f'<label>Trade label, from the bid name <select name="trade">'
                    f'{options("Any or none", labels, total)}</select></label>\n')
    agencies = {a["slug"]: a["name"] for _, a in pairs}
    if len(agencies) > 1:
        each = [(slug, name, sum(a["slug"] == slug for _, a in pairs)) for slug, name in sorted(agencies.items())]
        selects += f'<label>Agency <select name="agency">{options("Any agency", each, total)}</select></label>\n'
    return (f'<form class="filters" hidden role="search" aria-label="Filter the rows below">\n'
            f'<label>Search these rows <input type="search" name="q" autocomplete="off" '
            f'placeholder="Supplier, work or contract number"></label>\n{selects}'
            f'<label>Order <select name="order"><option value="">{esc(first_order)}</option>'
            f'<option value="end">End date, soonest first</option><option value="amount">Amount, largest first</option>'
            f'<option value="vendor">Supplier, A to Z</option></select></label>\n'
            f'<button type="reset">Clear</button>\n'
            f'<p class="shown" aria-live="polite"><span data-shown>{total}</span> of {total} rows shown</p>\n</form>\n')


def count(name: str, number: int) -> str:
    return f'<span data-count="{esc(name)}" class="mono">{number}</span>'


def stamp(agency: dict) -> str:
    file_date = (f' The file itself is dated {esc(agency["file_date"])}.' if agency["file_date"] else
                 " The agency's site gives no date for the file.")
    if agency["file_age"] > agency["age_limit"]:  # W19
        since = "" if agency["file_date"] else "It was first read here "
        file_date += (f' <span class="old">{since or "That is "}{agency["file_age"]} days before the last check. This site marks a '
                      f'file once it is more than {agency["age_limit"]} days old.</span>')
    if agency["silent"] > SILENT_DAYS:  # S10
        file_date += (f' <span class="old">The agency\'s site last gave this file {agency["silent"]} days before the last check. '
                      f'Contracts may have been added or may have ended since.</span>')
    return (f'<div class="stamp"><p class="date mono">Records as of <time datetime="{agency["as_of"]}">'
            f'{long_date(agency["as_of"])}</time>. Run {esc(agency["fetch_run"])}.</p>\n'
            f'<p>Read from the <a href="{esc(agency["url"])}">{esc(agency["name"])} contract list</a>.{file_date} A past '
            f'end date does not prove a contract ended. A renewal may not be in the file yet. '
            f'<a href="/corrections/">Report an error</a>.</p></div>')


def nav_link(href: str, text: str, path: str) -> str:
    here = ' aria-current="page"' if path.startswith(href) else ""
    return f'<a href="{href}"{here}>{text}</a>'


def plain(piece: str) -> str:
    """A piece of a page as text, line for line. The link to a row and the one to report an error are left out."""
    piece = re.sub(r' \(<a href="#[^"]*">row</a>\)| <a href="/corrections/">Report an error</a>\.', "", re.sub(" +", " ", piece)).replace("<br>", "\n")
    return html.unescape(re.sub("<[^>]*>", "", piece))


def linked_data(path: str, body: str, name: str | None, source: dict | None) -> str:
    """SPEC A9 and A11. The page again for programs, as JSON-LD. Its texts are cut from the page, so it says nothing more.
    body: the banner, when it is up, and the page's main part.
    name: this page's own step in the trail, when the menu has none. source: the agency whose list the page is."""
    above = re.split("<form|<table", body)[0]  # the page's answer and all it says of it stand above its rows
    answer, url, out = "\n".join(map(plain, re.findall(r'<p(?: class="(?:banner|answer)")?>(.*?)</p>', above))), SITE_URL + path, []
    if path in ("/", "/about/"):
        out.append(ORGANIZATION)
    if path != "/":
        trail = [("/", "Makai Acquisitions"), *(one for one in MENU if path.startswith(one[0])), *([(path, name)] if name else [])]
        out.append({"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": n, "name": text, "item": SITE_URL + href} for n, (href, text) in enumerate(trail, 1)]})
    question = re.search(r"<h1>(.*?\?)</h1>", body)
    if question:
        out.append({"@type": "FAQPage", "url": url, "mainEntity": [
            {"@type": "Question", "name": plain(question[1]), "acceptedAnswer": {"@type": "Answer", "text": answer}}]})
    if source:
        based = {"@type": "DigitalDocument", "name": f'{source["name"]} contract list', "url": source["url"],
                 "publisher": {"@type": "GovernmentOrganization", "name": source["name"]}}
        if source["file_day"]:
            based["dateModified"] = source["file_day"]
        out.append({"@type": "Dataset", "name": plain(question[1]), "description": answer, "url": url, "creator": ORGANIZATION, "isBasedOn": based})
    text = json.dumps([{"@context": "https://schema.org", **one} for one in out], ensure_ascii=False)
    return '<script type="application/ld+json">' + text.replace("<", "\\u003c") + "</script>"


def page(data: dict, path: str, title: str, body: str, meta: dict, name: str | None = None, source: dict | None = None) -> dict:
    status = data["status"]
    banner = ""
    if data["under_review"]:
        on = f"on {review_day(status)} " if review_day(status) else ""
        said = (f"A review of this site's records {on}did not pass." if "FAIL" in str(status.get("verdict")).upper() else
                "The review of this site's records is not finished.")
        banner = f'<p class="banner">Under review. {said} <a href="/proof/">See the proof page</a>.</p>\n'
    script = '<script src="/filter.js" defer></script>\n' if '<form class="filters"' in body else ""
    first, second = ("".join(nav_link(href, text, path) for href, text in part) for part in (MENU[:3], MENU[3:]))
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<link rel="canonical" href="{SITE_URL}{path}">
<link rel="stylesheet" href="/style.css">
{script}{linked_data(path, banner + body, name, source)}
</head>
<body>
<p class="notice top">{NOTICE}</p>
<header>
<p class="name"><a href="/">Makai Acquisitions</a></p>
<p class="product">Rebid Radar. Public contract records, Dallas-Fort Worth.</p>
<nav aria-label="Site"><span>{first}</span><span>{second}</span></nav>
{banner}</header>
<main>
{body}
</main>
<footer>
<p class="notice">{NOTICE}</p>
<p>Built from run <span class="mono">{esc(data["checks"]["run_id"])}</span>. The code, the run logs and the stored source
files are public: <a href="{REPO_URL}">{REPO_URL.split("//")[1]}</a>.</p>
<nav aria-label="About this site">{second}</nav>
</footer>
</body>
</html>
"""
    return {"path": path, "title": title, "html": doc, **meta}


# -- the pages ----------------------------------------------------------------------

def open_rows(agency: dict) -> list[dict]:
    return [r for r in agency["records"] if is_open(r, agency["as_of"])]


def rebid_rows(data: dict) -> list[tuple[dict, dict]]:
    pairs = [(r, a) for a in data["agencies"] for r in a["records"]
             if days_left(r, a["as_of"]) is not None and 0 <= days_left(r, a["as_of"]) <= REBID_DAYS]
    return sorted(pairs, key=lambda pair: (pair[0]["term_end"]["value"], pair[0]["record_id"]))


def trade_rows(data: dict, slug: str) -> list[tuple[dict, dict]]:
    pairs = [(r, a) for a in data["agencies"] for r in a["records"] if slug in r["trade"]["value"]]
    return sorted(pairs, key=lambda pair: ((pair[0].get("term_end") or {}).get("value") or "9999", pair[0]["record_id"]))


def agency_page(data: dict, agency: dict, clips: dict[str, dict]) -> dict:
    records, still_open = agency["records"], open_rows(agency)
    answer = (f'As of {long_date(agency["as_of"])}, the {esc(agency["name"])} contract list shows '
              f'{count("contracts", len(records))} contracts on this site. {count("open", len(still_open))} have an end '
              f'date on or after that day.')
    priced = [r for r in still_open if (r.get("amount") or {}).get("value") is not None]
    if priced:
        top = max(priced, key=lambda r: (r["amount"]["value"], r["record_id"]))
        answer += (f' Of those with an amount that reads as a number, the largest is <b>{quote(top, "amount", ' class="q mono"')}</b>, '
                   f'listed for {quote(top, "vendor", ' class="q"')}, with an end date of '
                   f'{quote(top, "term_end", ' class="q mono"')} (<a href="#{esc(top["record_id"])}">row</a>).')
    rows = agency["rows"]
    missing = ""
    if rows.get("dropped"):
        missing = (f'<p>The list has {count("rows_in", rows["in"])} contract rows. {count("dropped", rows["dropped"])} are not shown here. '
                   f'<a href="/method/">The method page says why</a>.</p>')
    body = (f'<h1>Who holds {esc(agency["name"])} contracts, and when do they end?</h1>\n<p class="answer">{answer}</p>\n'
            f'{missing}{stamp(agency)}\n' + filters(data, [(r, agency) for r in records], True, "As printed in the list")
            + table([(r, agency) for r in records], False, f'{agency["name"]} contract list, every row read.', clips))
    return page(data, f'/agencies/{agency["slug"]}/', f'Who holds {agency["name"]} contracts, and when do they end?', body,
                {"kind": "agency", "records": [r["record_id"] for r in records],
                 "counts": {"contracts": len(records), "open": len(still_open)}, "as_of": agency["as_of"],
                 "run_id": agency["fetch_run"]}, agency["name"], agency)


def trade_page(data: dict, trade: dict, pairs: list[tuple[dict, dict]], clips: dict[str, dict]) -> dict:
    name = trade["name"]
    read = ", ".join(sorted({a["name"] for a in data["agencies"]}))
    still_open = [r for r, a in pairs if is_open(r, a["as_of"])]
    as_of = max(a["as_of"] for _, a in pairs)
    answer = (f'As of {long_date(as_of)}, the contract lists read for this site show {count("contracts", len(pairs))} '
              f'contracts whose bid name matches this trade. {count("open", len(still_open))} have an end date on or '
              f'after that day. Agencies read so far: {esc(read)}.')
    words = ", ".join(trade["match"])
    question = f"Who holds {in_sentence(name)} contracts with Dallas-Fort Worth cities, and when do they end?"
    body = (f'<h1>{esc(question)}</h1>\n'
            f'<p class="answer">{answer}</p>\n'
            f'<p>A row is on this page when its bid name holds one of these words: <span class="words">{esc(words)}</span>. The label is computed '
            f'from the bid name. It does not say what the contract is. Supply contracts are included.</p>\n'
            + "".join(stamp(a) for a in {a["source_id"]: a for _, a in pairs}.values()) + "\n"
            + filters(data, pairs, False, "By end date, as listed here") + table(pairs, True, f"{name}: every matching row.", clips))
    return page(data, f'/trades/{trade["slug"]}/', question,
                body, {"kind": "trade", "records": [r["record_id"] for r, _ in pairs],
                       "counts": {"contracts": len(pairs), "open": len(still_open)}, "as_of": as_of,
                       "run_id": max(a["fetch_run"] for _, a in pairs)}, name)


def rebid_page(data: dict, pairs: list[tuple[dict, dict]]) -> dict:
    as_of = max(a["as_of"] for a in data["agencies"])
    until = (date.fromisoformat(as_of) + timedelta(days=REBID_DAYS)).isoformat()
    body = (f'<h1>Which Dallas-Fort Worth city contracts end in the next {REBID_DAYS} days?</h1>\n'
            f'<p class="answer">As of {long_date(as_of)}, {count("contracts", len(pairs))} contracts on this site have an '
            f'end date from that day through {long_date(until)}. A contract whose end date had passed by that day is not listed. '
            f'An end date is when the listed term ends. The record does not say when the agency will take bids again.</p>\n'
            + "".join(stamp(a) for a in data["agencies"]) + "\n" + filters(data, pairs, True, "By end date, as listed here")
            + table(pairs, True, f"Every contract with an end date in the next {REBID_DAYS} days."))
    return page(data, "/rebids/", f"Which Dallas-Fort Worth city contracts end in the next {REBID_DAYS} days?", body,
                {"kind": "rebids", "records": [r["record_id"] for r, _ in pairs], "counts": {"contracts": len(pairs)},
                 "as_of": as_of, "run_id": max(a["fetch_run"] for a in data["agencies"])})


def lookup(items: list[tuple[str, str, int]]) -> str:
    """Plain links, each with the number of rows on the page it leads to."""
    return '<ul class="lookup">' + "".join(
        f'<li><a href="{esc(href)}">{esc(text)}</a> <span class="mono" data-count-of="{esc(href)}">{n} {"row" if n == 1 else "rows"}</span></li>'
        for href, text, n in items) + "</ul>"


def clippings(root: Path, agencies: list[dict], scratch: Path) -> list[dict]:
    """W18. One clipping for each record that can be pinned to one row of the file."""
    out = []
    for agency in agencies:
        page = {"number": None}
        for record in agency["records"]:
            stored = root / record["source_path"]
            if not stored.is_file():
                raise BuildError(f"the stored file behind {record['record_id']} is missing")
            if page["number"] != record["row"]["page"]:
                page = clip.open_page(stored, record["row"]["page"])
            made = clip.clip(page, record, agency["columns"], scratch / f"{record['record_id']}.png")
            if made:
                out.append(dict(made, path=f"/clips/{record['record_id']}.png", agency=agency["name"],
                                source_url=record["source_url"], fetched_at=record["fetched_at"]))
    return out


def figure(image: dict, agency: dict) -> str:
    page = image["page"]
    left_out = "" if image["columns"][0] == agency["columns"][0].get("field") else (
        " The crop starts after the columns this site never reads, so it leaves out those and the ones before them.")
    return (f'<h2>A row as the file prints it</h2>\n<figure class="clip">'
            f'<img src="{esc(image["path"])}" width="{image["width"]}" height="{image["height"]}" '
            f'alt="One row of the {esc(image["agency"])} contract list, cropped from page {page} of the stored file.">'
            f'<figcaption>Cropped from page {page} of the <a href="{esc(image["source_url"])}#page={page}">'
            f'{esc(image["agency"])} contract list</a>, fetched {long_date(image["fetched_at"])}. It is '
            f'<a href="#{esc(image["record_id"])}">this row of the table below</a>. Yellow marks the amount. Any other color is the agency\'s own.{left_out}</figcaption></figure>\n')


def home_page(data: dict, trade_pages: list[dict], rebids: list[tuple[dict, dict]], clips: dict[str, dict]) -> dict:
    total = sum(len(a["records"]) for a in data["agencies"])
    checks, covered = data["checks"], len({a["name"] for a in data["agencies"]})
    stamps = "".join(stamp(a) for a in data["agencies"]) + "\n"  # the counts above are of every agency's rows
    waiting = f'<p class="note">No rows shown yet: {esc(", ".join(data["waiting"]))}.</p>\n' if data["waiting"] else ""
    first = next(((clips[r["record_id"]], a) for r, a in rebids[:10] if r.get("amount") and r["record_id"] in clips), None)
    body = (f'<h1>{WORKING_LINE}</h1>\n'
            f'<p class="answer">Free to read. Made for trade contractors who bid on city and county work. Each row is '
            f'quoted from the agency\'s own published contract list and links to the page it came from.</p>\n'
            f'<div class="columns">\n<section>\n<h2>Look up by agency</h2>\n'
            + lookup([(f'/agencies/{a["slug"]}/', a["name"], len(a["records"])) for a in data["agencies"]]) + waiting
            + '<h2>Look up by trade</h2>\n' + lookup([(p["path"], p["name"], p["counts"]["contracts"]) for p in trade_pages])
            + f'<p class="note">A trade has a page once {TRADE_MIN_ROWS} rows match it. <a href="/rebids/">The rebid '
              f'calendar</a> lists the contracts with an end date in the next {REBID_DAYS} days.</p>\n</section>\n'
              f'<section>\n<h2>Counts today</h2>\n<dl class="tally">'
              f'<div><dt>Agencies covered</dt><dd>{count("agencies", covered)}</dd></div>'
              f'<div><dt>Contracts tracked</dt><dd>{count("contracts", total)}</dd></div>'
              f'<div><dt>End date in the next {REBID_DAYS} days</dt><dd>{count("rebids", len(rebids))}</dd></div></dl>\n'
              f'<div class="stamp"><p class="date mono">Last checked <time datetime="{esc(checks["checked_at"])}">'
              f'{long_date(checks["checked_at"])}</time>. Run {esc(checks["run_id"])}. Result: {esc(checks["result"])}.</p>\n'
              f'<p><a href="/proof/">What was checked</a>. <a href="/method/">How the records are read</a>.</p></div>\n'
              f'</section>\n</div>\n' + (figure(*first) if first else "")
            + (f'<h2>Next contracts by end date</h2>\n{stamps}' + table(rebids[:10], True, "")
               + '\n<p><a href="/rebids/">The full rebid calendar</a></p>\n' if rebids else stamps)
            + '<h2>Awards and renewals found this week</h2>\n<p>None. This site does not read council agendas yet.</p>')
    return page(data, "/", "Makai Acquisitions: who holds Dallas-Fort Worth city contracts and when they end", body,
                {"kind": "home", "records": [r["record_id"] for r, _ in rebids[:10]],
                 "counts": {"agencies": covered, "contracts": total, "rebids": len(rebids)},
                 "as_of": max(a["as_of"] for a in data["agencies"]), "run_id": checks["run_id"]})


def text_pages(data: dict) -> list[dict]:
    checks, run = data["checks"], data["run"]
    rows = "".join(f'<tr><td data-field="check" class="mono">{esc(k)}</td><td data-field="what">{esc(v["name"])}</td><td data-field="result">{esc(v["status"])}</td></tr>'
                   for k, v in sorted(checks["checks"].items(), key=lambda kv: int(kv[0][1:])))
    status = data["status"]
    review = "No review yet."
    if status:
        parts = [review_day(status)] if review_day(status) else []
        parts += [f'gate {status["gate"]}'] if status.get("gate") else []
        parts.append(f'verdict {status.get("verdict") or status.get("status")}')
        review = (f'Last review: {esc(", ".join(parts))}. '
                  f'<a href="{REPO_URL}/blob/main/{esc(status.get("review") or "reviews")}">Read the review</a>.')
    proof = (f'<h1>What was checked, and when</h1>\n<p>This site was built from run <span class="mono">{esc(run["run_id"])}</span>, checked '
             f'{esc(checks["checked_at"])}, result {esc(checks["result"])}. '
             f'<a href="{REPO_URL}/blob/main/runs/{esc(run["run_id"])}/checks.json">The checks file</a>. '
             f'<a href="{REPO_URL}/blob/main/runs/{esc(run["run_id"])}/manifest.json">The run log</a>. '
             f'<a href="{REPO_URL}/tree/main/raw">The stored source files</a>.</p>\n'
             f'<table class="ledger plain"><caption>Checks of the records in that run</caption><thead><tr><th>Check</th><th>What it checks</th>'
             f'<th>Result</th></tr></thead><tbody>{rows}</tbody></table>\n<p>V6 to V11 run on the finished pages and on the run\'s '
             f'log, so this page cannot show their result. The pages go up only when all six pass. The result is in '
             f'site-checks.json in <a href="{REPO_URL}/tree/main/runs/{esc(run["run_id"])}">the folder of that run</a>.</p>\n<p>{review}</p>')
    shown = "".join(
        f'<p>{esc(a["name"])}: the list has {count("rows_in:" + a["slug"], a["rows"]["in"])} contract rows, '
        f'{count("shown:" + a["slug"], len(a["records"]))} are shown and {count("dropped:" + a["slug"], a["rows"]["dropped"])} are not. '
        + " ".join(f'{count("dropped:" + a["slug"] + ":" + reason, n)}: {esc(reason)}.'
                   for reason, n in sorted(a["rows"]["dropped_by_reason"].items())) + "</p>"
        for a in data["agencies"] if a["rows"])
    method = ("<h1>How the records are read and checked</h1>\n"
              "<p>Software and AI do the reading. No person retypes a figure. The software was written by Claude, an AI "
              "model, for Makai Acquisitions. A separate AI session reviews samples against the original files.</p>\n"
              "<ol><li>Once a day a program asks each agency's own site for its public contract list. It obeys robots.txt "
              "and stores the file under its SHA-256 hash.</li>"
              "<li>A parser reads the list row by row and cell by cell. A cell's text is kept line for line as printed. "
              "Two lines are never joined, so a word the list wraps stays wrapped here. One thing changes: a run of "
              "spaces inside a line is shown as one space. A cell that is empty, or holds only a dash with or without "
              "a dollar sign or brackets, gives no value. The page then says none read. It does not say the list "
              "states zero.</li>"
              "<li>A second program, the verifier, reads the same file with a different PDF reader. It checks each "
              "field against the cell of its own row, each number against its quote, and each row against the count. "
              "If one check fails, the agency's pages stay at their last good records.</li>"
              "<li>No staff name in the list is read into a record. A row whose supplier is printed as a person's name with no "
              "business name is held back. A row the readers do not agree on is dropped and counted.</li></ol>\n" + shown
              + "<p>A trade label is computed from words in the bid name. An end date is the one printed in the list. "
                "This site reports records. It does not say what to bid.</p>")
    fixed = "".join(
        f'<tr><td data-field="logged_at" class="mono">{lines(c.get("logged_at"))}</td><td data-field="record_id" class="mono">{lines(c.get("record_id"))}</td>'
        f'<td data-field="field">{lines(c.get("field"))}</td><td data-field="value_was">{lines(c.get("value_was"))}</td>'
        f'<td data-field="value"><span class="q">{lines(c.get("value"))}</span></td><td data-field="cause">{lines(c.get("cause"))}</td></tr>'
        for c in data["corrections"])
    corrections = (f'<h1>How to report an error</h1>\n<p>Open an issue on <a href="{REPO_URL}/issues">the public repository</a> '
                   f'and name the row\'s contract number and what the record shows. Each correction is logged below.</p>\n'
                   f'<table class="ledger plain"><caption>Corrections to date</caption><thead><tr><th>Logged</th><th>Record</th>'
                   f'<th>Field</th><th>Was</th><th>Now, as printed</th><th>Cause</th></tr></thead><tbody>{fixed}</tbody></table>')
    about = ("<h1>About</h1>\n<p>Rebid Radar is a product of Makai Acquisitions. It lists who holds city and county "
             "contracts in Dallas-Fort Worth, what each pays and when each ends, read from the agencies' own public "
             f"records. It is free to read. {NOTICE}</p>")
    index = [("/agencies/", "Agencies", "<h1>Agencies</h1>\n"
              + lookup([(f'/agencies/{a["slug"]}/', a["name"], len(a["records"])) for a in data["agencies"]])
              + (f'<p>No rows shown yet: {esc(", ".join(data["waiting"]))}.</p>' if data["waiting"] else ""))]
    out = [page(data, path, title, body, {"kind": "text", "records": [], "counts": {}, "as_of": None, "run_id": None})
           for path, title, body in index + [("/proof/", "What was checked, and when", proof),
                                             ("/method/", "How the records are read and checked", method),
                                             ("/corrections/", "How to report an error", corrections),
                                             ("/about/", "About Makai Acquisitions and Rebid Radar", about)]]
    return out


def build(root: Path, out: Path) -> dict:
    data = load(root)
    rebids = rebid_rows(data)
    with tempfile.TemporaryDirectory() as scratch:
        images = clippings(root, data["agencies"], Path(scratch))
        clips = {image["record_id"]: image for image in images}
        trade_pages = []
        for trade in data["trades"]:
            pairs = trade_rows(data, trade["slug"])
            if len(pairs) >= TRADE_MIN_ROWS:
                trade_pages.append(dict(trade_page(data, trade, pairs, clips), name=trade["name"]))
        trades_index = page(data, "/trades/", "Trades", "<h1>Trades</h1>\n" + lookup([(p["path"], p["name"], p["counts"]["contracts"]) for p in trade_pages])
                           + f"<p>A trade has a page once {TRADE_MIN_ROWS} rows match it.</p>",
                           {"kind": "text", "records": [], "counts": {}, "as_of": None, "run_id": None})
        pages = ([home_page(data, trade_pages, rebids, clips)] + [agency_page(data, a, clips) for a in data["agencies"]]
                 + trade_pages + [trades_index, rebid_page(data, rebids)] + text_pages(data))
        if out.exists():
            shutil.rmtree(out)
        for item in pages:
            target = out / item["path"].strip("/") / "index.html"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item["html"], encoding="utf-8")
        for image in images:
            (out / "clips").mkdir(exist_ok=True)
            shutil.copy(Path(scratch) / Path(image["path"]).name, out / image["path"].strip("/"))
    for name in ("style.css", "filter.js"):
        shutil.copy(Path(__file__).parent / name, out / name)
    shutil.copytree(Path(__file__).parent / "fonts", out / "fonts")
    newest = max(a["as_of"] for a in data["agencies"])
    (out / "robots.txt").write_text("".join(f"User-agent: {bot}\nAllow: /\n\n" for bot in BOTS)
                                    + f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{SITE_URL}{p['path']}</loc><lastmod>{p['as_of'] or newest}</lastmod></url>\n" for p in pages)
        + "</urlset>\n", encoding="utf-8")
    (out / "llms.txt").write_text(
        f"# Makai Acquisitions: Rebid Radar\n\n> {WORKING_LINE} Read from the agencies' own public records. {NOTICE}\n\n"
        + "".join(f"- [{p['title']}]({SITE_URL}{p['path']})\n" for p in pages),
        encoding="utf-8")
    manifest = {"run_id": data["checks"]["run_id"], "images": images, "pages": [{k: v for k, v in p.items() if k not in ("html", "title", "name")} for p in pages]}
    (out / "site-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="public")
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()

    def log(event: str, **detail) -> None:
        if args.run_id:
            append_event(root, args.run_id, "build", event, **detail)

    log("start")
    try:
        manifest = build(root, Path(args.out).resolve())
    except Exception as exc:
        log("end", status="error", error=type(exc).__name__)
        raise
    log("end", status="ok", pages=len(manifest["pages"]))
    print(f"built {len(manifest['pages'])} pages from run {manifest['run_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
