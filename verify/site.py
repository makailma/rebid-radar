"""Page checks V6, V7, V8, V10 and V11. Reads the built site and proves it against the repo's own files.

Usage: python -m verify.site --site public [--root .]
Exit code 0 means every page check passed and the site may be deployed. 1 means the last good site stays up.

It imports nothing from web/ or pipeline/. It works out for itself which pages there should be, which records each
page shows, and every count and date, from data/records/, config/, runs/, raw/ and reviews/status.json. Then it
reads the pages (verify/htmlread.py) and compares. site-manifest.json is what the build says about itself, so it is
checked like a page and never trusted. It names the clippings, and each one is drawn again from the stored file.
"""
from __future__ import annotations

import argparse
import datetime
import email.utils
import hashlib
import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pypdfium2 as pdfium
import yaml
from PIL import Image, ImageChops, ImageDraw

from verify import gridread, htmlread, style

CHECKS = {"V6": "Page fidelity", "V7": "Freshness", "V8": "Site rules", "V10": "Style lint", "V11": "Image provenance"}
LISTED = 50  # failures listed per check. The count is always exact.
SITE = "https://makaiacquisitions.com"
REPO = "https://github.com/makailma/rebid-radar"
NOTICE = "This is not a government site."
BOTS = ("OAI-SearchBot", "ChatGPT-User", "GPTBot", "Claude-SearchBot", "Claude-User", "ClaudeBot", "PerplexityBot",
        "Perplexity-User", "Googlebot", "Bingbot")
REBID_DAYS, TRADE_MIN, HOME_ROWS = 180, 5, 10
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
          "December")
TEXT_PAGES = ("/agencies/", "/trades/", "/method/", "/proof/", "/about/", "/corrections/")
# Each column of a contract table: its heading, its label on a phone, and the quotes its cell holds.
COLUMNS = {
    "agency": ("Agency", "Agency", ()), "vendor": ("Supplier, as printed", "Supplier", ("vendor",)),
    "bid_name": ("What it covers, contract number and department", "Covers", ("bid_name", "contract_number", "department")),
    "amount": ("Amount, as listed", "Amount", ("amount",)), "term_start": ("Begins", "Begins", ("term_start",)),
    "term_end": ("Ends", "Ends", ("term_end",)), "days_left": ("Days to end date", "To end date", ()),
    "bar": ("Term", "Term", ()), "renewals_left": ("Renewals left", "Renewals left", ("renewals_left",)),
    "source": ("Source", "Source", ()),
}
LACKS = {"contract_number": "no contract number stated", "department": "no department stated"}  # any other: "not stated"
ATTRIBUTES = {  # V8. The only tags a page is made of, and the only attributes each may carry beside class and id.
    "html": "lang", "head": "", "meta": "charset name content", "title": "", "link": "rel href", "script": "src defer", "body": "",
    "header": "", "main": "", "footer": "", "section": "", "nav": "aria-label", "div": "", "p": "aria-live", "span":
    "data-q data-count data-count-of data-shown", "a": "href aria-current", "b": "", "br": "", "time": "datetime", "h1": "", "h2": "",
    "ul": "", "ol": "", "li": "", "dl": "", "dt": "", "dd": "", "figure": "", "figcaption": "", "img": "src width height alt",
    "table": "data-scale", "caption": "", "thead": "", "tbody": "", "th": "", "td": "data-field",
    "tr": "data-record data-days data-amount data-trades data-agency", "form": "hidden role aria-label", "label": "",
    "input": "type name autocomplete placeholder", "select": "name", "option": "value", "button": "type",
    "svg": "viewbox width height role aria-label data-start data-end", "path": "d", "rect": "x y width height",
}
MAY_HIDE = {"[hidden]", "table.ledger thead", "td.bar:empty", "nav, form.filters"}  # selectors style.css may set to display: none
BLOCKS = {"title", "p", "h1", "h2", "li", "dt", "dd", "caption", "th", "td", "label", "option", "button", "figcaption", "div", "form",
          "section", "tr", "select", "nav", "ul", "ol", "dl", "table", "thead", "tbody", "figure", "main", "header", "footer", "svg"}
HEADINGS = {"title", "h1", "h2", "dt", "caption", "th", "label", "button"}
EMAIL = re.compile(r"[\w.+-]+\s?(?:@|[(\[]at[)\]])\s?[\w-]+\s?(?:\.|[(\[]dot[)\]])\s?[a-z]{2,}", re.I)
GAP = r"[-.\s/\u00a0\u2010-\u2015]"
PHONE = re.compile(rf"(?<![\w$])(?:\+?1{GAP}?)?(?:\(\d{{3}}\)\s?|\d{{3}}{GAP}{{1,3}})\d{{3}}{GAP}{{1,3}}\d{{4}}(?!\w)")
PHONE_RUN = re.compile(r"(?<![\w$.,-])1?[2-9]\d{9}(?![\w.,-]\d|\w)")
ALERTS = re.compile(r"\balerts?\b|\bsubscri\w+|\bsign(?:ing)?[- ]?up\b|\bnewsletter\b|\$\s?19\b|\b(?:per|a|each) month\b|\bpaid (?:tier|plan)\b", re.I)
MARK, INSET = (255, 232, 92), 3  # the yellow on a clipping, and how many pixels inside the cell it starts
PAGE_WORDS = ("Makai Acquisitions", "Rebid Radar", "Dallas-Fort Worth", "Texas", "AI", "SHA-256")


class Report:
    def __init__(self) -> None:
        self.failed: dict[str, list[dict]] = {check: [] for check in CHECKS}

    def fail(self, check: str, page: str, why: str, record_id: str | None = None) -> None:
        self.failed[check].append({"page": page, "why": why, **({"record_id": record_id} if record_id else {})})


# -- what the site should be, worked out from the repo's own files ---------------------------------

def long_date(iso: str) -> str:
    year, month, day = (int(part) for part in iso[:10].split("-"))
    return f"{MONTHS[month - 1]} {day}, {year}"


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").split("\n") if line.strip()] if path.is_file() else []


class Truth:
    """The facts a page may state."""

    def __init__(self, root: Path) -> None:
        def config(name: str):
            return yaml.safe_load((root / "config" / name).read_text("utf-8"))

        self.root = root
        self.sources = {s["id"]: s for s in config("sources.yaml")["sources"]}
        self.registers = {r["source_id"]: r for r in config("registers.yaml")["registers"]}
        self.trades = config("trades.yaml")["trades"]
        manifests = [json.loads(path.read_text("utf-8")) for path in sorted((root / "runs").glob("*/manifest.json"))]
        checked = [m for m in manifests if m.get("kind") == "daily" and (root / "runs" / m["run_id"] / "checks.json").is_file()]
        self.run_id = checked[-1]["run_id"]
        self.checks = json.loads((root / "runs" / self.run_id / "checks.json").read_text("utf-8"))
        flag = root / "reviews" / "status.json"
        self.review = json.loads(flag.read_text("utf-8")) if flag.is_file() else {}
        self.corrections = jsonl(root / "data" / "corrections.jsonl")
        asked = [line for line in jsonl(root / "raw" / "index.jsonl") if line.get("http_status") == 200]

        self.agencies: list[dict] = []
        self.unverified: list[str] = []
        self.requests_not_logged: list[str] = []
        for path in sorted((root / "data" / "records").glob("*.jsonl")):
            records = jsonl(path)
            if not records:
                continue
            self.unverified += [r["record_id"] for r in records if r.get("verified") is not True]
            source_id, sha = path.stem, records[0]["source_sha256"]
            answers = [line for line in asked if (line["source_id"], line["sha256"]) == (source_id, sha)]
            entries = [(m["run_id"], s) for m in manifests for s in m["sources"] if s["id"] == source_id]
            documents = [(run, entry, d) for run, entry in entries for d in entry.get("documents") or entry.get("requests") or []
                         if d.get("sha256") == sha]
            last = answers[-1]
            if not any(run == last["run_id"] and d.get("http_status") == 200 and d.get("fetched_at") == last["fetched_at"]
                       for run, _, d in documents):
                self.requests_not_logged.append(f"{source_id}: run {last['run_id']}")
            dates = [d["last_modified"] for _, _, d in documents if d.get("last_modified")]
            day = (email.utils.parsedate_to_datetime(dates[-1]).date() if dates
                   else datetime.date.fromisoformat(answers[0]["fetched_at"][:10]))
            rows = [entry["rows"] for _, entry, _ in documents if entry.get("rows")]
            self.agencies.append({
                "source_id": source_id, "records": records, "name": self.sources[source_id]["agency"],
                "slug": self.registers[source_id]["record_prefix"], "urls": self.sources[source_id]["urls"],
                "url": records[0]["source_url"], "as_of": last["fetched_at"][:10], "fetch_run": last["run_id"],
                "file_date": dates[-1] if dates else None, "rows": rows[-1] if rows else None,
                "age": (datetime.date.fromisoformat(self.run_id[:10]) - day).days,
                "limit": self.registers[source_id]["update_cycle_days"],
            })
        self.of = {record["record_id"]: (record, agency) for agency in self.agencies for record in agency["records"]}
        self.quotes = {(name, field["quote"]) for record, _ in self.of.values() for name, field in record.items()
                       if isinstance(field, dict) and "quote" in field}
        self.pages = self._pages()

    def days(self, record: dict, agency: dict) -> int | None:
        end = (record.get("term_end") or {}).get("value")
        return (datetime.date.fromisoformat(end) - datetime.date.fromisoformat(agency["as_of"])).days if end else None

    def _pages(self) -> dict[str, dict]:
        """Each page by path: its kind, its rows in order, and each count it states."""
        def by_end(pairs):
            return sorted(pairs, key=lambda p: ((p[0].get("term_end") or {}).get("value") or "9999", p[0]["record_id"]))

        def still_open(pairs):
            return sum((self.days(*pair) if self.days(*pair) is not None else -1) >= 0 for pair in pairs)

        pairs = [(record, agency) for agency in self.agencies for record in agency["records"]]
        rebids = by_end(p for p in pairs if self.days(*p) is not None and 0 <= self.days(*p) <= REBID_DAYS)
        pages = {"/": {"kind": "home", "rows": rebids[:HOME_ROWS], "title": None, "counts": {
            "agencies": len(self.agencies), "contracts": len(pairs), "rebids": len(rebids)}}}
        method = {}
        for agency in self.agencies:
            own = [(record, agency) for record in agency["records"]]
            counts = {"contracts": len(own), "open": still_open(own)}
            rows, slug = agency["rows"], agency["slug"]
            if rows:
                method.update({f"rows_in:{slug}": rows["in"], f"shown:{slug}": len(own), f"dropped:{slug}": rows["dropped"]})
                method.update({f"dropped:{slug}:{reason}": n for reason, n in rows["dropped_by_reason"].items()})
                if rows["dropped"]:
                    counts.update({"rows_in": rows["in"], "dropped": rows["dropped"]})
            pages[f"/agencies/{slug}/"] = {"kind": "agency", "rows": own, "title": agency["name"], "counts": counts}
        for trade in self.trades:
            own = by_end(p for p in pairs if trade["slug"] in p[0]["trade"]["value"])
            if len(own) >= TRADE_MIN:
                pages[f"/trades/{trade['slug']}/"] = {"kind": "trade", "rows": own, "title": trade["name"],
                                                     "counts": {"contracts": len(own), "open": still_open(own)}}
        pages["/rebids/"] = {"kind": "rebids", "rows": rebids, "title": None, "counts": {"contracts": len(rebids)}}
        for path in TEXT_PAGES:
            pages[path] = {"kind": "text", "rows": [], "title": None, "counts": method if path == "/method/" else {}}
        for page in pages.values():
            page["agencies"] = list({agency["source_id"]: agency for _, agency in page["rows"]}.values())
        return pages


# -- V6 -------------------------------------------------------------------------------------------

def is_quote(node) -> bool:
    return "data-q" in node.attrs


def flat(text: str) -> str:
    return " ".join(text.split())


def check_row(report: Report, path: str, tr, record: dict, agency: dict, days: int | None, names: list[str]) -> None:
    rid = record["record_id"]

    def fail(why: str) -> None:
        report.fail("V6", path, why, rid)

    cells = [node for node in tr.children if isinstance(node, htmlread.Node)]
    if [c.attrs.get("data-field") or c.attrs.get("class") for c in cells] != names:
        return fail("the row's cells are not the table's columns, in order")
    for name, cell in zip(names, cells):
        wanted = [(q, record[q]["quote"]) for q in COLUMNS[name][2] if record.get(q)]
        shown = [node for node in cell.walk() if is_quote(node)]
        if [(node.attrs["data-q"], node.text()) for node in shown] != wanted:
            fail(f"the {name} cell does not show the record's quote, line for line")
        if any(isinstance(child, htmlread.Node) and child.tag != "br" for node in shown for child in node.children):
            fail(f"the {name} cell marks up part of a quote")
        rest = [LACKS.get(q, "not stated") for q in COLUMNS[name][2] if not record.get(q)]
        if name in ("term_start", "term_end") and record.get(name):
            rest = [record[name]["value"] or "not a calendar date"]
        elif name == "agency":
            rest = [agency["name"]]
        elif name == "days_left":
            rest = ["no end date read" if days is None else "end date passed" if days < 0 else "1 day" if days == 1 else f"{days} days"]
        elif name == "source":
            rest = [f"page {record['row']['page']}"]
            links = [node.attrs.get("href") for node in cell.find("a")]
            if links != [f"{record['source_url']}#page={record['row']['page']}"] or record["source_url"] not in agency["urls"]:
                fail("the row does not link to its source and page")
        if flat(cell.text(skip=is_quote)) != " ".join(rest):
            fail(f"the {name} cell says something its record does not")
    amount = (record.get("amount") or {}).get("value")
    if (record.get("amount") or {}).get("basis", "as listed") != "as listed":
        fail("the heading says the amount is as listed and the record gives another basis")
    said = tr.attrs
    try:
        same_amount = (said.get("data-amount") == "") if amount is None else Decimal(said.get("data-amount") or "x") == Decimal(repr(amount))
    except InvalidOperation:
        same_amount = False
    if (not same_amount or said.get("data-days") != ("" if days is None else str(days)) or said.get("data-agency") != agency["slug"]
            or said.get("data-trades") != " ".join(record["trade"]["value"]) or said.get("id") != rid):
        fail("what the filters read is not the record")
    if (said.get("class") == "past") != (days is not None and days < 0):
        fail("the row is not marked by whether its end date has passed")


def option_count(truth: Truth, select: str, value: str, pairs: list) -> int | None:
    if select == "trade":
        return sum((value in r["trade"]["value"]) if value != "none" else not r["trade"]["value"] for r, _ in pairs)
    if select == "agency":
        return sum(agency["slug"] == value for _, agency in pairs)
    days = [truth.days(*pair) for pair in pairs]
    if value in ("open", "passed", "none"):
        return sum(d is None if value == "none" else d is not None and (d >= 0) == (value == "open") for d in days)
    return sum(d is not None and 0 <= d <= int(value) for d in days) if value.isdigit() else None


def option_label(truth: Truth, select: str, value: str) -> str | None:
    if select == "trade":
        return {**{t["slug"]: t["name"] for t in truth.trades}, "none": "No trade label"}.get(value)
    if select == "agency":
        return {a["slug"]: a["name"] for a in truth.agencies}.get(value)
    return {"open": "End date not passed", "passed": "End date passed", "none": "No end date read"}.get(value, f"Ends within {value} days")


def check_fidelity(report: Report, truth: Truth, path: str, page) -> None:
    want, main = truth.pages[path], page.find("main")[0]

    def fail(why: str, rid: str | None = None) -> None:
        report.fail("V6", path, why, rid)

    # The contract table: exactly the page's records, in order, under the right headings.
    tables = [t for t in main.find("table") if t.attrs.get("class") != "ledger plain"]
    if len(tables) != (1 if want["rows"] else 0):
        fail(f"the page has {len(tables)} contract tables")
    for table in tables:
        names = [name for name in COLUMNS if name != "agency" or want["kind"] != "agency"]
        heads = [flat(th.text(skip=lambda n: n.attrs.get("class") == "years mono")) for th in table.find("th")]
        if heads != [COLUMNS[name][0] for name in names]:
            fail("the table's headings are not the columns, in order")
        body = [node for part in table.find("tbody") for node in part.children if isinstance(node, htmlread.Node)]
        ids = [node.attrs.get("data-record") for node in body]
        wanted = [record["record_id"] for record, _ in want["rows"]]
        if ids != wanted or len(table.find("tr")) != len(wanted) + 1:
            missing, extra = [i for i in wanted if i not in ids], [i for i in ids if i not in wanted]
            fail(f"the page does not show exactly its records in order. {len(missing)} missing, {len(extra)} that do not belong",
                 (missing + extra + [None])[0])
        for tr in body:
            if tr.attrs.get("data-record") in truth.of:
                record, agency = truth.of[tr.attrs["data-record"]]
                check_row(report, path, tr, record, agency, truth.days(record, agency), names)

    # A quote outside the table names its row, and is that record's.
    for node in main.find(data_q=True):
        if node.under("tr"):
            continue
        around = node.under("p")
        rows = [a.attrs.get("href", "")[1:] for a in around.find("a") if (a.attrs.get("href") or "").startswith("#")] if around else []
        record = truth.of[rows[0]][0] if len(rows) == 1 and rows[0] in {r["record_id"] for r, _ in want["rows"]} else None
        if record is None or (record.get(node.attrs["data-q"]) or {}).get("quote") != node.text():
            fail("a quote outside the table is not the quote of the row it links to")
        elif want["kind"] == "agency":
            amounts = {r["record_id"]: r["amount"]["value"] for r, a in want["rows"]
                       if (r.get("amount") or {}).get("value") is not None and (truth.days(r, a) or 0) >= 0 and truth.days(r, a) is not None}
            if amounts.get(rows[0]) is None or amounts[rows[0]] != max(amounts.values()):
                fail("the contract called the largest is not", rows[0])
        if not node.text() or node.children and any(isinstance(c, htmlread.Node) and c.tag != "br" for c in node.children):
            fail("a quote outside the table is marked up or empty")

    # Counts.
    counts = [(node.attrs["data-count"], node.text()) for node in page.find(data_count=True)]
    if sorted(counts) != sorted((name, str(n)) for name, n in want["counts"].items()):
        wrong = sorted(set(counts) ^ {(name, str(n)) for name, n in want["counts"].items()})
        fail(f"a count is wrong, missing or not one this page states: {wrong[:4]}")
    for node in page.find(data_count_of=True):
        to, line = node.attrs["data-count-of"], node.under("li")
        link = line.find("a") if line else []
        target = truth.pages.get(to, {"rows": [], "title": None})
        if (node.text() != f"{len(target['rows'])} rows" or len(link) != 1 or link[0].attrs.get("href") != to
                or link[0].text() != target["title"]):
            fail(f"a look-up line does not give the name and rows of the page it links to: {to}")
    listed = [node.attrs["data-count-of"] for node in page.find(data_count_of=True)]
    kinds = {"/": ("agency", "trade"), "/agencies/": ("agency",), "/trades/": ("trade",)}.get(path, ())
    if listed != [p for kind in kinds for p, other in truth.pages.items() if other["kind"] == kind]:
        fail("the look-up lines are not every page they should lead to, once each")
    for option in page.find("option"):
        select = option.under("select")
        name, value = select.attrs.get("name") if select else None, option.attrs.get("value")
        if name in ("end", "trade", "agency") and value:
            n = option_count(truth, name, value, want["rows"])
            if n is None or option.text() != f"{option_label(truth, name, value)} ({n})":
                fail(f"a filter choice gives the wrong name or number of rows: {option.text()}")
    for node in page.find(data_shown=True):
        if node.text() != str(len(want["rows"])) or flat(node.parent.text()) != f"{len(want['rows'])} of {len(want['rows'])} rows shown":
            fail("the line on rows shown is wrong")

    # Two tables that are not contracts.
    plain = [[tuple(td.text() for td in tr.find("td")) for part in t.find("tbody") for tr in part.find("tr")]
             for t in main.find("table") if t.attrs.get("class") == "ledger plain"]
    if path == "/proof/":
        wanted = [[(name, c["name"], c["status"]) for name, c in sorted(truth.checks["checks"].items(), key=lambda kv: int(kv[0][1:]))]]
    elif path == "/corrections/":
        wanted = [[tuple(str(c[k]) for k in ("logged_at", "record_id", "field", "value_was", "value", "cause")) for c in truth.corrections]]
    else:
        wanted = []
    if plain != wanted:
        fail("a table does not hold what the file behind it holds")
    if path == "/method/":
        text = flat(main.text())
        for agency in truth.agencies:
            rows = agency["rows"]
            if rows and rows["emitted"] != len(agency["records"]):
                fail(f"the run staged {rows['emitted']} rows and {len(agency['records'])} are published")
            for reason, n in (rows or {}).get("dropped_by_reason", {}).items():
                if f"{n}: {reason}." not in text:
                    fail("the page does not say why each row left out is left out")

    # Any other number must be one of the run's own facts.
    backed = facts(truth, path, page)
    for _, text in pieces(page, truth, path, numbers=True):
        for fact in backed:
            text = text.replace(fact, " ")
        found = re.search(r"\S*\d\S*", text)
        if found:
            fail(f"a number no record or run backs: \"{found.group(0)}\"")


def facts(truth: Truth, path: str, page) -> list[str]:
    """Phrases with a number in them that this page may print outside its quotes and counts."""
    want = truth.pages[path]
    out = [f"Built from run {truth.run_id}", "SHA-256"]
    for agency in want["agencies"]:
        out += [f"s of {long_date(agency['as_of'])}", f"Run {agency['fetch_run']}", f"is {agency['age']} days before the last check",
                f"here {agency['age']} days before the last check", f"more than {agency['limit']} days old"]
        out += [f"dated {agency['file_date']}"] if agency["file_date"] else []
        year = int(agency["as_of"][:4])
        out.append(f"one scale, {year - 1} to {year + 3}.")
    out += [f"of {len(want['rows'])} rows shown"] if page.find(data_shown=True) else []
    checked = truth.checks["checked_at"]
    if path == "/":
        out += [f"next {REBID_DAYS} days", f"Next {HOME_ROWS} contracts by end date", f"once {TRADE_MIN} rows match it",
                f"Last checked {long_date(checked)}", f"Run {truth.run_id}"]
        for image in page.find("img"):  # check V11 holds each of these to the record it shows
            record, _ = truth.of.get(Path(image.attrs.get("src") or "").stem, (None, None))
            if record:
                out += [f"from page {record['row']['page']} of", f"fetched {long_date(record['fetched_at'])}"]
    elif path == "/trades/":
        out.append(f"once {TRADE_MIN} rows match it")
    elif path == "/rebids/":
        until = [datetime.date.fromisoformat(a["as_of"]) + datetime.timedelta(days=REBID_DAYS) for a in want["agencies"]]
        out += [f"next {REBID_DAYS} days"] + [f"through {long_date(day.isoformat())}" for day in until]
    elif path == "/proof/":
        out += [f"Last run: {truth.run_id}, checked {checked}, result {truth.checks['result']}."]
        if truth.review:
            out.append(f"Last review: {long_date(truth.review['since'])}, gate {truth.review.get('gate')}, verdict {truth.review.get('verdict')}.")
    if truth.review.get("status") == "under review":
        out.append(f"on {long_date(truth.review['since'])} did not pass")
    return sorted(out, key=len, reverse=True)


# -- page copy ------------------------------------------------------------------------------------

def pieces(page, truth: Truth, path: str, numbers: bool = False) -> list[tuple[str, str]]:
    """The page's copy as (kind, text), one piece per block. A record quote becomes style.QUOTE, and only when it is
    a quote of a published record. For the number rule, counts and tables that V6 compares cell by cell go too."""
    was = {str(c[k]) for c in truth.corrections for k in ("value_was", "value")}
    words = {", ".join(trade["match"]) for trade in truth.trades}
    out: list[tuple[str, str]] = []

    def exempt(node) -> bool:
        text = node.text()
        if is_quote(node):
            return numbers or (node.attrs["data-q"], text) in truth.quotes
        if node.attrs.get("class") == "words" and text in words:
            return True
        if path == "/corrections/" and node.under("td") is None and node.tag == "td" and text in was:
            return True
        return numbers and (node.tag in ("tbody", "option") or bool({"data-count", "data-count-of", "data-shown"} & set(node.attrs))
                            or node.attrs.get("class") == "years mono")

    def add(node, kind: str, into: list[str]) -> None:
        for child in node.children:
            if isinstance(child, str):
                into.append(child)
            elif child.tag == "br":
                into.append(" ")
            elif exempt(child):
                into.append(style.QUOTE if child.tag != "tbody" else "")
            elif child.tag in BLOCKS or child.attrs.get("class") == "legend" or child.under("nav") is node.under("nav") is not None:
                own: list[str] = []
                add(child, "heading" if child.tag in HEADINGS or child.under("nav") and child.tag == "a" else "text", own)
                out.append(("heading" if child.tag in HEADINGS or (child.under("nav") and child.tag == "a") else "text", flat("".join(own))))
            elif child.tag not in ("script", "head"):
                add(child, kind, into)
            if isinstance(child, htmlread.Node) and child.tag != "svg":
                out.extend(("text", flat(child.attrs[name] or "")) for name in ("alt", "aria-label", "placeholder") if name in child.attrs)

    for part in page.find("title") + page.find("body"):
        own: list[str] = []
        add(part, "text", own)
        out.append(("heading" if part.tag == "title" else "text", flat("".join(own))))
    return [(kind, text) for kind, text in out if text.strip(" " + style.QUOTE)]


# -- V10 ------------------------------------------------------------------------------------------

def proper_names(truth: Truth) -> list[str]:
    return [*PAGE_WORDS, *{source["agency"] for source in truth.sources.values()}]


def lint_page(truth: Truth, path: str, page) -> list[str]:
    bold = [node.text() for node in page.find("b", "strong")]
    out = style.lint(pieces(page, truth, path), proper_names(truth), bold, method_page=path == "/method/")
    return out + (["italics"] if page.find("em", "i", "cite", "var", "dfn", "address") else [])


# -- V7 -------------------------------------------------------------------------------------------

def check_freshness(report: Report, truth: Truth, path: str, page) -> None:
    want = truth.pages[path]
    text = flat(page.find("body")[0].text())

    def fail(why: str) -> None:
        report.fail("V7", path, why)

    if f"Built from run {truth.run_id}." not in text:
        fail(f"the page does not say it was built from the last daily run, {truth.run_id}")
    if len({agency["as_of"] for agency in want["agencies"]}) > 1:
        fail("the page shows agencies fetched on different days under one as-of date (SPEC V-D12)")
    dates = {agency["as_of"]: long_date(agency["as_of"]) for agency in want["agencies"]}
    for said in re.findall(r"\bas of (\w+ \d+, \d{4}|\S+ ?\S*)", text, flags=re.I):
        if re.search(r"\d", said) and said not in dates.values():
            fail(f"the page is dated {said} and its file was fetched on {', '.join(dates.values()) or 'no day'}")
    if want["kind"] in ("agency", "trade", "rebids") and not re.search(r"\bAs of \w+ \d+, \d{4}, ", text):
        fail("the answer gives no as-of date")
    stamps = [node for node in page.find("div", cls="stamp") if node.text().startswith("Records as of")]
    if len(stamps) != len(want["agencies"]):
        fail(f"{len(stamps)} as-of stamps for {len(want['agencies'])} agencies")
    for agency in want["agencies"]:
        old = f"{agency['age']} days before the last check. This site marks a file once it is more than {agency['limit']} days old."
        if agency["file_date"]:
            said = f"The file itself is dated {agency['file_date']}." + (f" That is {old}" if agency["age"] > agency["limit"] else "")
        else:
            said = "The agency's site gives no date for the file." + (
                f" It was first read here {old}" if agency["age"] > agency["limit"] else "")
        full = (f"Records as of {long_date(agency['as_of'])}. Run {agency['fetch_run']}. Read from the {agency['name']} contract list. "
                f"{said} A past end date does not prove a contract ended.")
        if not any(flat(" ".join(p.text() for p in stamp.find("p"))).startswith(full)
                   and agency["url"] in [a.attrs.get("href") for a in stamp.find("a")] for stamp in stamps):
            fail(f"the stamp for {agency['name']} does not give the fetch date, the run, the file's date"
                 + (" and that the file is old" if agency["age"] > agency["limit"] else ""))
    checked = truth.checks["checked_at"]
    if path == "/":
        dates[checked] = long_date(checked)
        if f"Last checked {long_date(checked)}. Run {truth.run_id}. Result: {truth.checks['result']}." not in text:
            fail("the last check is not the last daily run's")
    if path == "/proof/" and f"Last run: {truth.run_id}, checked {checked}, result {truth.checks['result']}." not in text:
        fail("the last run is not the last daily run")
    if path == "/proof/" and truth.review and (
            f"Last review: {long_date(truth.review['since'])}, gate {truth.review.get('gate')}, verdict {truth.review.get('verdict')}." not in text):
        fail("the last review is not the one reviews/status.json names")
    for node in page.find("time"):
        if dates.get(node.attrs.get("datetime")) != node.text():
            fail(f"a date element says {node.text()} and carries {node.attrs.get('datetime')}")


# -- V8 -------------------------------------------------------------------------------------------

def check_page_rules(report: Report, truth: Truth, path: str, page, problems: list[str], ids: dict[str, set]) -> None:
    def fail(why: str) -> None:
        report.fail("V8", path, why)

    for problem in dict.fromkeys(problems):
        fail(f"the page is not well formed: {problem}")
    form = page.find("form")
    for node in page.walk():
        if node.tag == "#page":
            continue
        if node.tag not in ATTRIBUTES:
            fail(f"a <{node.tag}> is not one of the tags a page is made of")
            continue
        extra = set(node.attrs) - set(ATTRIBUTES[node.tag].split()) - {"class", "id"}
        if extra:
            fail(f"a <{node.tag}> carries {', '.join(sorted(extra))}")
        if "hidden" in node.attrs and node.attrs.get("class") != "filters":
            fail(f"a <{node.tag}> is hidden")
    if [node.attrs.get("class") for node in form] not in ([], ["filters"]) or any("hidden" not in node.attrs for node in form):
        fail("a form that is not the filter form, or one that shows with scripts off")
    if any(node.under("form") for node in page.find("table", "h1", "figure", "ul") + page.find(data_q=True)):
        fail("a part of the page that must always show is inside the hidden form")
    if [node.attrs for node in page.find("script")] != ([{"src": "/filter.js", "defer": None}] if form else []) or any(
            node.children for node in page.find("script")):
        fail("a script that is not the site's own filter file, or one where there is no filter")
    if any(node.attrs.get("type") != "search" for node in page.find("input")):
        fail("an input that is not the search box")
    if [node.attrs for node in page.find("meta")] != [{"charset": "utf-8"}, {"name": "viewport", "content": "width=device-width, initial-scale=1"}]:
        fail("the page's meta tags are not the two it needs")
    if [node.attrs for node in page.find("link")] != [{"rel": "canonical", "href": SITE + path}, {"rel": "stylesheet", "href": "/style.css"}]:
        fail("the page's own address or style sheet is wrong")
    if [len(page.find(tag)) for tag in ("html", "head", "title", "body", "header", "main", "h1", "footer")] != [1] * 8 or not (
            page.find("title")[0].text() and page.find("h1")[0].text()):
        fail("the page needs one title, one header, one main part with one heading, and one footer")
        return
    # The notice: the first thing on the page, and again at its foot.
    first = next(node for node in page.find("body")[0].children if isinstance(node, htmlread.Node))
    foot = [node for node in page.find("footer")[0].find("p") if node.text().startswith(NOTICE)]
    if first.tag != "p" or not first.text().startswith(NOTICE) or not foot:
        fail("the notice that this is not a government site is missing")
    banner = page.find(cls="banner")
    if truth.review.get("status") == "under review":
        if len(banner) != 1 or not banner[0].under("header") or not banner[0].text().startswith("Under review. A review of this site's records on "
                                                                                              f"{long_date(truth.review['since'])} did not pass."):
            fail("a review did not pass and the page does not say so")
    elif banner or "under review" in page.find("body")[0].text().lower():
        fail("the page says it is under review and reviews/status.json does not")
    # Links.
    seen = [node.attrs["id"] for node in page.walk() if "id" in node.attrs]
    if len(seen) != len(set(seen)):
        fail("two elements share an id")
    files = {agency["url"] for agency in truth.agencies}
    for node in page.find("a"):
        href = node.attrs.get("href") or ""
        to, _, part = href.partition("#")
        if to.startswith("/") or not to:
            if (to or path) not in ids or (part and part not in ids[to or path]) or not href:
                fail(f"a link leads nowhere: {href}")
        elif to.startswith(REPO):
            kept = re.fullmatch(r"(?:/(?:issues|(?:blob|tree)/main/(.+)))?", to[len(REPO):])
            if not kept or (kept.group(1) and (".." in kept.group(1) or not (truth.root / kept.group(1)).exists())):
                fail(f"a link to a file the repo does not hold: {href}")
        elif to not in files or not re.fullmatch(r"(page=\d+)?", part):
            fail(f"a link to an address that is no source: {href}")
        if not node.text():
            fail(f"a link with no text: {href}")
    for _, text in pieces(page, truth, path):
        if ALERTS.search(text):
            fail(f"the page speaks of alerts or their price, and alerts are not built: \"{ALERTS.search(text).group(0)}\"")


def contacts(text: str) -> str | None:
    if EMAIL.search(text):
        return "an email address"
    return "a phone number" if PHONE.search(text) or PHONE_RUN.search(text) else None


def check_contacts(report: Report, path: str, page, raw: str) -> None:
    """Block by block, so two cells side by side do not read as one number. Then the page's own source."""
    texts = [node.text().replace("\n", " ") for node in page.walk() if node.tag in BLOCKS and not any(
        isinstance(child, htmlread.Node) and child.tag in BLOCKS for child in node.children)]
    texts += [flat(node.text(skip=lambda n: n.tag in BLOCKS)) for node in page.walk()]
    texts += [value or "" for node in page.walk() for name, value in node.attrs.items() if name != "d"]
    found = next((what for what in map(contacts, texts) if what), None)
    if found or re.search(r"(?:mailto|tel|sms):", raw, re.I):
        report.fail("V8", path, f"the page holds {found or 'a link to a mail or phone'}")


def check_site_files(report: Report, truth: Truth, files: dict[str, bytes], pages: dict) -> None:
    paths = list(truth.pages)

    def fail(name: str, why: str) -> None:
        report.fail("V8", name, why)

    def text(name: str) -> str:
        return files.get(name, b"").decode("utf-8", "replace")

    # Files served as they stand in the repo.
    own = truth.root / "web"
    for name in ["style.css", "filter.js"] + [f"fonts/{p.name}" for p in sorted((own / "fonts").iterdir())]:
        if files.get(name) != (own / name).read_bytes():
            fail(name, "missing, or not the repo's own file")
    css = re.sub(r"/\*.*?\*/", " ", text("style.css"), flags=re.S)
    for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if re.search(r"display\s*:\s*none", body) and flat(selector) not in MAY_HIDE:
            fail("style.css", f"hides {flat(selector)}")
        if re.search(r"visibility\s*:\s*(?:hidden|collapse)|opacity\s*:\s*0?\.?0*\s*[;}]|font-size\s*:\s*0\s*[;}]|text-indent\s*:\s*-|clip(?:-path)?\s*:|left\s*:\s*-\d", body + "}"):
            fail("style.css", f"hides {flat(selector)}")
    if "@import" in css or any(not url.strip("\"' ").startswith("/fonts/") for url in re.findall(r"url\(([^)]*)\)", css)):
        fail("style.css", "asks for a file that is not one of the site's fonts")
    # robots.txt: every named crawler is let in, and nothing is closed.
    lines = [line.strip() for line in text("robots.txt").split("\n") if line.strip()]
    fields = [tuple(part.strip() for part in line.partition(":")[::2]) for line in lines]
    named = [value for field, value in fields if field.lower() == "user-agent"]
    if (sorted(named) != sorted([*BOTS, "*"]) or [f for f in fields if f[0].lower() not in ("user-agent", "allow", "sitemap")]
            or [value for field, value in fields if field.lower() == "allow"] != ["/"] * len(named)
            or [value for field, value in fields if field.lower() == "sitemap"] != [SITE + "/sitemap.xml"]
            or [f[0].lower() for f in fields] != ["user-agent", "allow"] * len(named) + ["sitemap"]):
        fail("robots.txt", "does not let in each crawler SPEC A8 names, or closes something")
    # sitemap.xml: every page once, dated by the fetch behind it.
    space = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    newest = max(agency["as_of"] for agency in truth.agencies)
    try:
        tree = ET.fromstring(files.get("sitemap.xml", b""))
        entries = {url.findtext(space + "loc"): url.findtext(space + "lastmod") for url in tree}
        if tree.tag != space + "urlset" or len(entries) != len(tree) or set(entries) != {SITE + path for path in paths}:
            fail("sitemap.xml", "does not list every page once")
        for path, page in truth.pages.items():
            day = max([agency["as_of"] for agency in page["agencies"]] or [newest])
            if entries.get(SITE + path) not in (day, None):
                report.fail("V7", "sitemap.xml", f"{path} is dated {entries[SITE + path]} and its file was fetched on {day}")
    except ET.ParseError:
        fail("sitemap.xml", "is not a sitemap")
    # llms.txt: every page once, by its own title.
    llms = text("llms.txt")
    titles = [(pages[path][0].find("title")[0].text(), SITE + path) for path in paths if path in pages and pages[path][0].find("title")]
    if NOTICE not in llms or not llms.startswith("# ") or sorted(re.findall(r"^- \[(.*)\]\((\S+)\)$", llms, flags=re.M)) != sorted(titles):
        fail("llms.txt", "does not carry the notice and every page by its title")
    for name, data in files.items():
        if name.endswith((".txt", ".xml", ".json", ".js", ".css")) and not name.startswith("fonts/"):
            body = data.decode("utf-8", "replace")
            if EMAIL.search(body) or PHONE.search(body):
                fail(name, "holds an email address or a phone number")


def check_manifest(report: Report, truth: Truth, manifest: dict) -> None:
    """site-manifest.json is served, so what it says about each page must be true too."""
    if manifest.get("run_id") != truth.run_id:
        report.fail("V7", "site-manifest.json", f"built from run {manifest.get('run_id')}. The last daily run is {truth.run_id}")
    listed = {page.get("path"): page for page in manifest.get("pages", [])}
    if set(listed) != set(truth.pages) or len(listed) != len(manifest.get("pages", [])):
        report.fail("V6", "site-manifest.json", "does not list every page once")
    for path, want in truth.pages.items():
        said = listed.get(path, {})
        if said.get("records") != [r["record_id"] for r, _ in want["rows"]]:
            report.fail("V6", path, "site-manifest.json lists other records for this page")
        if want["rows"] and said.get("as_of") not in {a["as_of"] for a in want["agencies"]}:
            report.fail("V7", path, "site-manifest.json gives another as-of date for this page")
        if any(want["counts"].get(name) != n for name, n in (said.get("counts") or {}).items()):
            report.fail("V6", path, "site-manifest.json gives another count for this page")


# -- V11 ------------------------------------------------------------------------------------------

def check_bar(tr_cell, record: dict, as_of: str) -> str | None:
    """None when the term bar is the record's two dates on the table's scale. Otherwise the reason."""
    start, end = ((record.get(name) or {}).get("value") for name in ("term_start", "term_end"))
    drawings = tr_cell.find("svg")
    if not start or not end or end < start:
        return "a term bar where the record gives no two dates to draw" if drawings or tr_cell.children else None
    if len(drawings) != 1:
        return "the row has two dates and no term bar"
    svg, year = drawings[0], int(as_of[:4])
    first, last = datetime.date(year - 1, 1, 1), datetime.date(year + 3, 12, 31)

    def at(day: str) -> float:
        return max(0, min((last - first).days, (datetime.date.fromisoformat(day) - first).days)) * 180 / (last - first).days

    want = {"class": "term", "viewbox": "0 0 180 16", "width": "180", "height": "16", "role": "img",
            "aria-label": f"Term from {start} to {end}", "data-start": start, "data-end": end}
    if svg.attrs != want or tr_cell.text():
        return "the term bar does not carry its record's two dates"
    shapes = [(node.tag, node.attrs) for node in svg.walk() if node is not svg]
    ticks = [f"M{round(at(f'{y}-01-01'), 1)} 0V16" for y in range(first.year + 1, last.year + 1)]
    bars = [a for tag, a in shapes if tag == "rect"]
    if [a for tag, a in shapes if tag == "path"] != [{"class": "tick", "d": d} for d in ticks] + [{"class": "now", "d": f"M{round(at(as_of), 1)} 0V16"}]:
        return "the term bar's year lines or as-of line are in the wrong place"
    if [a.get("class") for a in bars] not in (["gone"], ["left"], ["gone", "left"]) or any((a.get("y"), a.get("height")) != ("4", "8") for a in bars):
        return "the term bar is not drawn as the part gone and the part left"
    try:
        edges = [(a["class"], float(a["x"]), float(a["x"]) + float(a["width"])) for a in bars]
    except (KeyError, TypeError, ValueError):
        return "the term bar has no size"
    now, slack = at(as_of), 0.16 if at(end) - at(start) >= 1.5 else 1.66  # a very short term is drawn 1.5 wide
    if abs(edges[0][1] - at(start)) > slack or abs(edges[-1][2] - at(end)) > slack or edges[-1][2] <= edges[0][1]:
        return "the term bar does not run from its begin date to its end date"
    if any((x1 > now + 0.16) if kind == "gone" else (x0 < now - 0.16) for kind, x0, x1 in edges) or (
            len(edges) == 2 and abs(edges[0][2] - edges[1][1]) > 0.11):
        return "the term bar does not change at the as-of date"
    return None


def check_clip(truth: Truth, entry: dict, data: bytes | None) -> str | None:
    """None when the clipping is the record's row, drawn from the stored file. Otherwise the reason."""
    record, agency = truth.of.get(entry.get("record_id"), (None, None))
    if data is None or hashlib.sha256(data).hexdigest() != entry.get("sha256"):
        return "the image file is missing or is not the one listed"
    if record is None:
        return "the image names no published record"
    if (entry.get("source_sha256"), entry.get("source_path"), entry.get("page"), entry.get("source_url"), entry.get("agency"),
            entry.get("fetched_at")) != (record["source_sha256"], record["source_path"], record["row"]["page"], record["source_url"],
                                         agency["name"], record["fetched_at"]):
        return "the image's source is not its record's"
    stored = truth.root / record["source_path"]
    if not stored.is_file() or hashlib.sha256(stored.read_bytes()).hexdigest() != record["source_sha256"]:
        return "the stored file behind the image is missing or changed"
    columns = truth.registers[agency["source_id"]]["columns"]
    spans = [int(column.get("grid_columns", 1)) for column in columns]
    names = [column.get("field") for column in columns]
    document = pdfium.PdfDocument(str(stored))
    try:
        document.init_forms()
        page = document[record["row"]["page"] - 1]
        height, (xs, ys) = page.get_size()[1], gridread.grid_lines(page)
        number, at = 0, None
        for index, cells in enumerate(gridread.read_page(page, spans)):
            if index and any(cells[1:]):  # the numbering of SPEC R14: no header, no section row
                number += 1
                if number == record["row"]["row"]:
                    at = index
                    printed = dict(zip(names, cells))
        if at is None or any(name and record.get(name) and record[name]["quote"].split("\n") != printed[name] for name in names):
            return "the file's row does not print the record's quotes"
        marked = (entry.get("marked") or {}).get("field")
        if marked != "amount" or marked not in record:
            return "the mark is not on the amount"
        lefts = [sum(spans[:i]) for i in range(len(spans) + 1)]
        first = last = names.index(marked)
        while first and names[first - 1]:
            first -= 1
        while last + 1 < len(names) and names[last + 1]:
            last += 1
        top, bottom = height - ys[at], height - ys[at + 1]
        crop = (xs[lefts[first]], top, xs[lefts[last + 1]], bottom)
        cell = (xs[lefts[names.index(marked)]], top, xs[lefts[names.index(marked) + 1]], bottom)
        box, mark = entry.get("box"), entry["marked"].get("box")
        for said, want in ((box, crop), (mark, cell)):
            if not isinstance(said, list) or len(said) != 4 or any(abs(a - b) > 1.2 for a, b in zip(said, want)):
                return "the crop is not the record's row, or takes in a column that is never read"
        inside = page.get_textpage().get_text_bounded(left=box[0], bottom=height - box[3], right=box[2], top=height - box[1])
        if contacts(inside):
            return f"the crop holds {contacts(inside)}"
        scale = entry.get("resolution", 0) / 72
        if not 300 <= entry.get("resolution", 0) <= 600:
            return "the image is not drawn at 300 to 600 dots an inch"
        whole = page.render(scale=scale).to_pil().convert("RGB")
    finally:
        document.close()
    corner = [round((mark[0] - box[0]) * scale) + INSET, round((mark[1] - box[1]) * scale) + INSET,
              round((mark[2] - box[0]) * scale) - INSET, round((mark[3] - box[1]) * scale) - INSET]
    try:
        shown = Image.open(io.BytesIO(data))
        if shown.format != "PNG" or getattr(shown, "n_frames", 1) != 1 or shown.mode != "RGB" or shown.info.get("transparency"):
            return "the image is not one plain PNG"
        sides = ((box[2] - box[0]) * scale, (box[3] - box[1]) * scale)
        if shown.size != (entry.get("width"), entry.get("height")) or any(abs(a - b) > 1 for a, b in zip(shown.size, sides)):
            return "the image is not the size of its crop"
        left, up = int(box[0] * scale), int(box[1] * scale)
        want, ink = whole.crop((left, up, left + shown.size[0], up + shown.size[1])), Image.new("RGB", shown.size, "white")
        ImageDraw.Draw(ink).rectangle(corner, fill=MARK)
        if ImageChops.difference(shown, ImageChops.multiply(want, ink)).point(lambda v: 255 if v > 2 else 0).getbbox():
            return "the image is not what the stored file shows there"
    except Exception as exc:
        return f"the image cannot be read: {type(exc).__name__}"
    return None


def check_images(report: Report, truth: Truth, files: dict[str, bytes], pages: dict, manifest: dict) -> None:
    listed = {}
    for entry in manifest.get("images", []):
        path = str(entry.get("path"))
        why = "the image is listed twice" if path in listed else check_clip(truth, entry, files.get(path.lstrip("/")))
        if path != f"/clips/{entry.get('record_id')}.png":
            why = why or "the image is not named after its record"
        if why:
            report.fail("V11", path, why, entry.get("record_id"))
        listed[path] = entry
    used = set()
    for path, (page, _, _) in pages.items():
        for image in page.find("img"):
            src, around = image.attrs.get("src"), image.under("figure")
            used.add(src)
            entry = listed.get(src)
            if entry is None:
                report.fail("V11", path, f"an image with no provenance entry: {src}")
                continue
            record, agency = truth.of.get(entry.get("record_id"), (None, None))
            if record is None or around is None or not around.find("figcaption"):
                report.fail("V11", path, "a clipping with no caption or no record")
                continue
            number, caption = record["row"]["page"], around.find("figcaption")[0]
            says = (f"Cropped from page {number} of the {agency['name']} contract list, fetched {long_date(record['fetched_at'])}. It is this row "
                    "of the table below. Yellow marks the amount. The crop leaves out the columns this site never reads.")
            if (flat(caption.text()) != says or [a.attrs.get("href") for a in caption.find("a")] != [
                    f"{record['source_url']}#page={number}", f"#{record['record_id']}"]
                    or image.attrs.get("alt") != f"One row of the {agency['name']} contract list, cropped from page {number} of the stored file."
                    or (image.attrs.get("width"), image.attrs.get("height")) != (str(entry.get("width")), str(entry.get("height")))):
                report.fail("V11", path, "the caption does not say what the clipping is", record["record_id"])
        drawn = 0
        for tr in page.find("tr", data_record=True):
            record, agency = truth.of.get(tr.attrs["data-record"], (None, None))
            for cell in tr.find("td", cls="bar") if record else []:
                drawn += len(cell.find("svg"))
                why = check_bar(cell, record, agency["as_of"])
                if why:
                    report.fail("V11", path, why, record["record_id"])
        if len(page.find("svg")) != drawn:
            report.fail("V11", path, "a drawing that is not the term bar of a record")
        for table in page.find("table", data_scale=True):
            year = int(max([a["as_of"] for a in truth.pages[path]["agencies"]] or [truth.run_id])[:4])
            years = [node.text() for node in table.find("span") if node.parent.attrs.get("class") == "years mono"]
            if table.attrs["data-scale"] != f"{year - 1}-01-01 {year + 3}-12-31" or years != [str(y) for y in range(year - 1, year + 4)]:
                report.fail("V11", path, "the years over the term bars are not the scale they are drawn on")
    for name in files:
        if name.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg", ".ico", ".bmp")) or name.startswith("clips/"):
            if "/" + name not in listed or "/" + name not in used:
                report.fail("V11", name, "an image file no page shows, or with no provenance entry")


# -- the run --------------------------------------------------------------------------------------

def check_site(root: Path, folder: Path) -> dict:
    root, folder, report = Path(root).resolve(), Path(folder).resolve(), Report()
    truth = Truth(root)
    files = {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}
    for rid in truth.unverified:
        report.fail("V6", "data/records", "a published record is not verified", rid)
    for run in truth.requests_not_logged:
        report.fail("V7", "raw/index.jsonl", f"the run named has no log of the request. {run}")
    try:
        manifest = json.loads(files.get("site-manifest.json", b""))
    except ValueError:
        manifest = {}
        report.fail("V6", "site-manifest.json", "missing or not JSON")

    pages = {}
    for path in truth.pages:
        name = f"{path.strip('/')}/index.html".lstrip("/")
        if name not in files:
            report.fail("V6", path, "the page is missing")
            continue
        raw = files[name].decode("utf-8", "replace")
        page, problems = htmlread.parse(raw)
        pages[path] = (page, problems, raw)
    ids = {path: {node.attrs["id"] for node in page.walk() if node.attrs.get("id")} for path, (page, _, _) in pages.items()}
    for path, (page, problems, raw) in pages.items():
        check_page_rules(report, truth, path, page, problems, ids)
        check_contacts(report, path, page, raw)
        if not page.find("main") or not page.find("body"):
            report.fail("V6", path, "the page has no main part")
            continue
        check_fidelity(report, truth, path, page)
        check_freshness(report, truth, path, page)
        for why in lint_page(truth, path, page):
            report.fail("V10", path, why)
    llms = [("text", re.sub(r"\]\(\S+\)|^[#>-] \[?", " ", line)) for line in files.get("llms.txt", b"").decode("utf-8", "replace").split("\n")]
    for why in style.lint(llms, proper_names(truth), []):
        report.fail("V10", "llms.txt", why)
    css = files.get("style.css", b"").decode("utf-8", "replace")
    for why in style.lint_style_sheet(css):
        report.fail("V10", "style.css", why)
    labels = dict(re.findall(r"td(?:\[data-field=\"(\w+|)\"\]|\.bar)::before\s*\{\s*content:\s*\"([^\"]*)\"", css))
    if labels != {("" if name == "bar" else name): label for name, (_, label, _) in COLUMNS.items()}:
        report.fail("V6", "style.css", "a column's label on a phone is not its heading's")
    check_site_files(report, truth, files, pages)
    check_manifest(report, truth, manifest)
    check_images(report, truth, files, pages, manifest)
    known = ({f"{path.strip('/')}/index.html".lstrip("/") for path in truth.pages}
             | {"style.css", "filter.js", "robots.txt", "sitemap.xml", "llms.txt", "site-manifest.json"}
             | {f"fonts/{path.name}" for path in (root / "web" / "fonts").iterdir()})
    for name in files:
        if name not in known and not name.startswith("clips/"):
            report.fail("V6" if name.endswith((".html", ".htm")) else "V8", name, "a file no check accounts for")

    checks = {check: {"name": name, "status": "fail" if report.failed[check] else "pass", "failed_count": len(report.failed[check]),
                      "failed": report.failed[check][:LISTED]} for check, name in CHECKS.items()}
    return {"run_id": truth.run_id, "result": "fail" if any(report.failed.values()) else "pass", "pages": len(pages), "checks": checks}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rebid Radar page checks")
    parser.add_argument("--root", default=".")
    parser.add_argument("--site", default="public")
    args = parser.parse_args(argv)
    body = check_site(Path(args.root), Path(args.site))
    print(f"Page checks on {body['pages']} pages from run {body['run_id']}: {body['result'].upper()}")
    for check, entry in body["checks"].items():
        print(f"{check} {entry['name']}: {entry['status']}" + (f", {entry['failed_count']} failures" if entry["failed_count"] else ""))
        for item in entry["failed"][:10]:
            print("  " + " ".join(str(item[key]) for key in ("page", "record_id", "why") if item.get(key)))
    return 0 if body["result"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
