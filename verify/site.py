"""Page checks V6, V7, V8, V10 and V11, and check V9 of the run's log. Reads the built site and proves it against the repo's
own files.

Usage: python -m verify.site --site public [--root .]                  the page checks alone, by hand
       python -m verify.site --site public --run-id ID [--root .]      in the daily run, after the build
With --run-id it also reads that run's log (V9), opens the site in a real browser (V8), and writes the results once, in
runs/<run_id>/site-checks.json.
Exit code 0 means every check that ran passed. Only with --run-id does it mean the site may be deployed. 1 means the last
good site stays up.

It imports nothing from web/ or pipeline/. It works out for itself which pages there should be, which records each
page shows, and every count and date, from data/records/, config/, runs/, raw/ and reviews/status.json. It writes each
page again from those facts and the approved wording (verify/pages.py), reads the built page and its own with one reader
(verify/htmlread.py), and compares them tag by tag. The rules in V7, V8, V10 and V11 are then read off the built page, so
wording that breaks a rule fails even when both copies have it. site-manifest.json is what the build says about itself, so
it is checked like a page and never trusted. It names the clippings, and each one is drawn again from the stored file.
"""
from __future__ import annotations

import argparse
import datetime
import email.utils
import hashlib
import io
import json
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path

import pypdfium2 as pdfium
import yaml
from PIL import Image, ImageChops, ImageDraw

from verify import gridread, htmlread, style
from verify import pages as wording
from verify.pages import APPROVED, HOME_ROWS, NOTICE, REBID_DAYS, REPO, SITE, TRADE_MIN
from verify.verify import EMPTY_CELL_MARKS, bare, log_event, trade_slugs

CHECKS = {"V6": "Page fidelity", "V7": "Freshness", "V8": "Site rules", "V9": "Log complete", "V10": "Style lint", "V11": "Image provenance"}
STEP = "site-checks"  # this file's own step in the run's log. It is still open while V9 reads the log.
IN_ORDER = ("manifest", "daily", "verify", "build")  # V9. The order these steps end in
COMMITTED = (".", ":!raw/index.jsonl", ":!data/staging", ":!data/records")  # V9. What no run changes once it is committed
NEW = ("?? raw/", "?? text/", "?? runs/")  # V9. Where a run adds files
BROWSER_CHECKS = ("look.js", "filters.js")  # in tests/browser
LISTED = 50  # failures listed per check. The count is always exact.
BOTS = ("OAI-SearchBot", "ChatGPT-User", "GPTBot", "Claude-SearchBot", "Claude-User", "ClaudeBot", "PerplexityBot",
        "Perplexity-User", "Googlebot", "Bingbot")
SILENT_DAYS = 7  # SPEC S10. After this many days without an answer from the agency's site, its pages say so.
ATTRIBUTES = {  # V8. The only tags a page is made of, and the only attributes each may carry beside class and id.
    "html": "lang", "head": "", "meta": "charset name content", "title": "", "link": "rel href", "script": "src defer type", "body": "",
    "header": "", "main": "", "footer": "", "section": "", "nav": "aria-label", "div": "", "p": "aria-live", "span":
    "data-q data-count data-count-of data-shown", "a": "href aria-current", "b": "", "br": "", "wbr": "", "time": "datetime", "h1": "", "h2": "",
    "ul": "", "ol": "", "li": "", "dl": "", "dt": "", "dd": "", "figure": "", "figcaption": "", "img": "src width height alt loading",
    "table": "data-scale", "caption": "", "thead": "", "tbody": "", "th": "", "td": "data-field colspan",
    "tr": "data-record data-days data-amount data-trades data-agency", "form": "hidden role aria-label", "label": "",
    "input": "type name autocomplete placeholder", "select": "name", "option": "value", "button": "type",
    "svg": "viewbox width height role aria-label data-start data-end", "path": "d", "rect": "x y width height",
}
PROGRAM_KEYS = {  # V8. The only keys of a page's JSON-LD block (SPEC A9), each with the form of a plain value. "" takes only more keys.
    "@context": "https://schema.org", "position": r"\d", "dateModified": r"\d{4}-\d\d-\d\d", "itemListElement": "", "mainEntity": "",
    "acceptedAnswer": "", "creator": "", "publisher": "", "isBasedOn": "", "@type": "Organization|BreadcrumbList|ListItem|FAQPage|Question|Answer|"
    "Dataset|DigitalDocument|GovernmentOrganization", **dict.fromkeys(("url", "item", "name", "text", "description"))}  # SPEC A11 holds these five
CONTRACT_NUMBER = re.compile(r"[\w./-]+")
BLOCKS = {"title", "p", "h1", "h2", "li", "dt", "dd", "caption", "th", "td", "label", "option", "button", "figcaption", "div", "form",
          "section", "tr", "select", "nav", "ul", "ol", "dl", "table", "thead", "tbody", "figure", "main", "header", "footer", "svg"}
HEADINGS = {"title", "h1", "h2", "dt", "caption", "th", "label", "button"}
EMAIL = re.compile(r"[\w.+-]+(?:@|\s?[(\[]at[)\]]\s?)[\w-]+(?:\.|\s?[(\[]dot[)\]]\s?)[a-z]{2,}", re.I)
SPACED_EMAIL = re.compile(r"[\w.+-]+\s?@\s?[\w-]+\.[a-z]{2,}", re.I)
GAP = r"[-.\s/()_\u00a0\u00b7\u2022\u2010-\u2015\u2212]"
PHONE = re.compile(rf"(?<![\d$])(?:\+?1{GAP}{{0,4}})?\(?[2-9]\d{{2}}{GAP}{{0,4}}[2-9]\d{{2}}{GAP}{{0,4}}\d{{4}}(?!\d)")
ALERTS = re.compile(r"\balerts?\b|\bsubscri\w+|\bsign(?:ing|s)?[- ]?ups?\b|\bnewsletters?\b|\bnotif(?:y|ie[sd]|ications?)\b|\breminders?\b|\bwait ?list\b"
                    r"|\bfree trial\b|\b(?:an|by|via) e-?mail\b|\be-?mail (?:updates|me|you)\b|\bpaid (?:tier|plan)\b|\bpro version\b|\bupgrade\b"
                    r"|\$\s?19\b|(?:\$\s?\d[\d.]*|\bdollars) (?:per|a|each) month\b", re.I)
MARK, INSET = (255, 232, 92), 3  # the yellow on a clipping, and how many pixels inside the cell it starts
PAGE_WORDS = ("Makai Acquisitions", "Rebid Radar", "Dallas-Fort Worth", "Texas", "AI", "SHA-256", *wording.MONTHS)


class Report:
    def __init__(self) -> None:
        self.failed: dict[str, list[dict]] = {check: [] for check in CHECKS}

    def fail(self, check: str, page: str, why: str, record_id: str | None = None) -> None:
        self.failed[check].append({"page": page, "why": why, **({"record_id": record_id} if record_id else {})})


# -- what the site should be, worked out from the repo's own files ---------------------------------

def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").split("\n") if line.strip()] if path.is_file() else []


def server_date(text: str | None) -> datetime.date | None:
    """The day in a Last-Modified header, or None when there is none or it cannot be read."""
    try:
        return email.utils.parsedate_to_datetime(text).date() if text else None
    except ValueError:
        return None


class Truth:
    """The facts a page may state. wrong holds what in the repo's own files does not hang together, as (check, file, why, record ID)."""

    def __init__(self, root: Path) -> None:
        def config(name: str):
            return yaml.safe_load((root / "config" / name).read_text("utf-8"))

        self.root = root
        self.wrong: list[tuple] = []
        self.sources = {s["id"]: s for s in config("sources.yaml")["sources"]}
        self.registers = {r["source_id"]: r for r in config("registers.yaml")["registers"]}
        self.trades = config("trades.yaml")["trades"]
        manifests = [json.loads(path.read_text("utf-8")) for path in sorted((root / "runs").glob("*/manifest.json"))]
        daily = [m for m in manifests if m.get("kind") == "daily"]
        checked = [(m, json.loads((root / "runs" / m["run_id"] / "checks.json").read_text("utf-8"))) for m in daily
                   if (root / "runs" / m["run_id"] / "checks.json").is_file()]
        if not checked:
            raise ValueError("no daily run has a checks file")
        self.run_id, self.checks = checked[-1][0]["run_id"], checked[-1][1]
        if daily[-1]["run_id"] != self.run_id:  # a verifier that stops half way leaves this
            self.wrong.append(("V7", f"runs/{daily[-1]['run_id']}", "the last daily run has no checks file", None))
        flag = root / "reviews" / "status.json"
        self.review = json.loads(flag.read_text("utf-8")) if flag.is_file() else {}
        self.failed_review = "FAIL" in str(self.review.get("verdict")).upper()
        self.under_review = self.failed_review or self.review.get("status") != "clear"  # SPEC W12. A lost flag counts too
        self.corrections = jsonl(root / "data" / "corrections.jsonl")
        asked = jsonl(root / "raw" / "index.jsonl")  # it logs only requests that brought a file

        self.agencies: list[dict] = []
        for path in sorted((root / "data" / "records").glob("*.jsonl")):
            records = jsonl(path)
            if not records:
                continue
            source_id, sha, name = path.stem, records[0]["source_sha256"], f"data/records/{path.name}"
            for record in records:  # a row with no bid name has nothing to match a trade by
                record.setdefault("trade", {"value": [], "matched": {}})
                self.wrong += [("V6", name, why, record["record_id"]) for why in self._out_of_date(source_id, record)]
            self.wrong += [("V6", name, "a published record is not verified", r["record_id"]) for r in records if r.get("verified") is not True]
            if {r["source_sha256"] for r in records} != {sha}:
                self.wrong.append(("V7", name, "the records come from two files, and a page gives one date (SPEC V-D12)", None))
            passed = [(entry["published"], next(s for s in m["sources"] if s["id"] == source_id)) for m, checks in checked
                      for entry in checks["sources"] if entry["id"] == source_id and entry.get("published")]
            if not passed or passed[-1][0]["sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
                self.wrong.append(("V6", name, "not the file the verifier last published", None))
            answers = [line for line in asked if (line["source_id"], line["sha256"]) == (source_id, sha)]
            if not answers:
                raise ValueError(f"raw/index.jsonl has no request for the file behind {name}")
            documents = [(m["run_id"], d) for m in manifests for s in m["sources"] if s["id"] == source_id
                         for d in s.get("documents") or s.get("requests") or [] if d.get("sha256") == sha]
            last = answers[-1]
            if not any(run == last["run_id"] and d.get("fetched_at") == last["fetched_at"] for run, d in documents):
                self.wrong.append(("V7", "raw/index.jsonl", f"the run named has no log of the request. {source_id}: run {last['run_id']}", None))
            dated = sorted((day, text) for day, text in ((server_date(d.get("last_modified")), d.get("last_modified")) for _, d in documents) if day)
            first = dated[0] if dated else (datetime.date.fromisoformat(answers[0]["fetched_at"][:10]), None)
            today = datetime.date.fromisoformat(self.run_id[:10])
            urls = {*self.sources[source_id]["urls"], *(line["url"] for line in answers)}
            self.wrong += [("V6", name, "the source link is not an address this site asked", r["record_id"]) for r in records if r["source_url"] not in urls]
            self.agencies.append({
                "source_id": source_id, "records": records, "name": self.sources[source_id]["agency"],
                "slug": self.registers[source_id]["record_prefix"], "url": records[0]["source_url"], "as_of": last["fetched_at"][:10],
                "fetch_run": last["run_id"], "file_date": first[1],
                "file_day": first[0].isoformat() if dated else None, "rows": passed[-1][1].get("rows") if passed else None,
                "age": (today - first[0]).days, "limit": self.registers[source_id]["update_cycle_days"],
                "silent": (today - datetime.date.fromisoformat(last["fetched_at"][:10])).days, "silent_limit": SILENT_DAYS,
            })
        if not self.agencies:
            raise ValueError("data/records/ holds no record")
        names = {agency["name"] for agency in self.agencies}
        self.waiting = sorted({s["agency"] for s in self.sources.values() if s.get("status") == "launch"} - names)
        self.of = {record["record_id"]: (record, agency) for agency in self.agencies for record in agency["records"]}
        self.quotes = {(name, field["quote"]) for record, _ in self.of.values() for name, field in record.items()
                       if isinstance(field, dict) and "quote" in field}
        self.pages = self._pages()

    def _out_of_date(self, source_id: str, record: dict) -> list[str]:
        """How a published record parts from config/ as it stands now. A held run leaves the records of an older config up."""
        register, name = self.registers[source_id], record.get("bid_name")
        columns = {column.get("field") for column in register["columns"]}
        found, matched = trade_slugs(name["quote"], self.trades) if name else ([], {})
        return [why for broken, why in (
            (bare((record.get("contract_number") or {}).get("quote")) in {bare(one["contract_number"]) for one in register.get("withhold") or []},
             "a contract on the hold-back list is published"),
            (any(isinstance(field, dict) and "quote" in field and key not in columns for key, field in record.items()),
             "the record holds a column the list is not read for"),
            (record["agency"] != self.sources[source_id]["agency"], "the record names another agency than config/sources.yaml"),
            ((record["trade"]["value"], record["trade"]["matched"]) != (found, matched), "the trade labels are not the ones config/trades.yaml gives now"),
            ((record.get("amount") or {}).get("basis", "as listed") != "as listed", "the heading says the amount is as listed and the record gives another basis"),
        ) if broken]

    def crop(self, source_id: str) -> list[dict]:
        """The columns a clipping shows: the amount's, and each one beside it up to a column that is never read (SPEC W18)."""
        columns = self.registers[source_id]["columns"]
        first = last = next(i for i, column in enumerate(columns) if column.get("field") == "amount")
        while first and columns[first - 1].get("field"):
            first -= 1
        while last + 1 < len(columns) and columns[last + 1].get("field"):
            last += 1
        return columns[first:last + 1]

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
            "agencies": len({agency["name"] for agency in self.agencies}), "contracts": len(pairs), "rebids": len(rebids)}}}
        method = {}
        for agency in self.agencies:
            own = [(record, agency) for record in agency["records"]]
            counts = {"contracts": len(own), "open": still_open(own)}
            rows, slug = agency["rows"], agency["slug"]
            if rows:
                method.update({f"rows_in:{slug}": rows["in"], f"shown:{slug}": len(own), f"dropped:{slug}": rows["dropped"]})
                if rows["emitted"] != len(own):
                    self.wrong.append(("V6", "/method/", f"the run staged {rows['emitted']} rows and {len(own)} are published", None))
                if rows["dropped"]:
                    counts.update({"rows_in": rows["in"], "dropped": rows["dropped"]})
            pages[f"/agencies/{slug}/"] = {"kind": "agency", "rows": own, "title": agency["name"], "counts": counts}
        for trade in self.trades:
            own = by_end(p for p in pairs if trade["slug"] in p[0]["trade"]["value"])
            if len(own) >= TRADE_MIN:
                pages[f"/trades/{trade['slug']}/"] = {"kind": "trade", "rows": own, "title": trade["name"],
                                                     "counts": {"contracts": len(own), "open": still_open(own)}}
        pages["/rebids/"] = {"kind": "rebids", "rows": rebids, "title": None, "counts": {"contracts": len(rebids)}}
        for path in wording.TEXT:
            pages[path] = {"kind": "text", "rows": [], "title": None, "counts": method if path == "/method/" else {}}
        for page in pages.values():  # the home page and the rebid calendar count every agency's rows, so they date every list
            page["agencies"] = (self.agencies if page["kind"] in ("home", "rebids")
                                else list({agency["source_id"]: agency for _, agency in page["rows"]}.values()))
        return pages


# -- V6 -------------------------------------------------------------------------------------------

def is_quote(node) -> bool:
    return "data-q" in node.attrs


def flat(text: str) -> str:
    return " ".join(text.split())


LAYOUT = {"#page", "html", "head", "body", "header", "main", "footer", "section", "nav", "div", "ul", "ol", "dl", "table", "thead", "tbody", "tr",
          "figure", "form", "select", "svg"}  # white space right inside one of these shows nothing


def tokens(node, rows: bool = True) -> list[str]:
    """An element's tags and words in order, so spelled that no word can read as a tag. A term bar's drawing is left to V11.
    rows=False leaves "<row>" for the contract rows."""
    out: list[str] = []
    for child in node.children:
        if isinstance(child, str):
            text = re.sub(r"[ \t\r\n\f]+", " ", child)
            if text != " " or node.tag not in LAYOUT:
                out.append(escape(text, quote=False))
        elif not rows and "data-record" in child.attrs:
            out += ["<row>"] if out[-1:] != ["<row>"] else []
        else:
            out.append(f"<{child.tag}" + "".join(f' {name}="{escape(str(value))}"' for name, value in sorted(child.attrs.items())) + ">")
            out += [] if child.tag == "td" and child.attrs.get("class") == "bar" else tokens(child, rows)
            out += [] if child.tag in htmlread.VOID else [f"</{child.tag}>"]
    return out


def difference(said: list[str], want: list[str]) -> str | None:
    """The first place two readings part, or None."""
    if said == want:
        return None
    at = next((i for i, (a, b) in enumerate(zip(said, want)) if a != b), min(len(said), len(want)))
    a, b = ("".join(side[at:at + 2]) or "nothing" for side in (said, want))
    same = max(0, len(os.path.commonprefix([a, b])) - 40)
    return f'the page has "{a[same:same + 160]}" where the records and the approved wording give "{b[same:same + 160]}"'


def check_fidelity(report: Report, page, want, path: str) -> None:
    """page is the built page and want is the same page written by verify/pages.py."""
    said, due = ({node.attrs["data-record"]: node for node in one.find("tr", data_record=True)} for one in (page, want))
    order = [node.attrs["data-record"] for node in page.find("tr", data_record=True)]
    if order != list(due):
        missing, extra = [rid for rid in due if rid not in said], [rid for rid in order if rid not in due]
        report.fail("V6", path, f"the page does not show exactly its records in order. {len(missing)} missing, {len(extra)} that do not belong",
                    (missing + extra + [None])[0])
    for rid in due:
        why = difference([str(sorted(said[rid].attrs.items())), *tokens(said[rid])], [str(sorted(due[rid].attrs.items())), *tokens(due[rid])]) if rid in said else None
        if why:
            report.fail("V6", path, why, rid)
    why = difference(tokens(page, rows=False), tokens(want, rows=False))
    if why:
        report.fail("V6", path, why)


# -- page copy ------------------------------------------------------------------------------------

def pieces(page, truth: Truth) -> list[tuple[str, str]]:
    """The page's copy as (kind, text), one piece per block. A record quote becomes style.QUOTE, and only when it is a
    quote of a published record. So do a trade's match words and the two values of a logged correction."""
    was = {str(c.get(k)) for c in truth.corrections for k in ("value_was", "value")}
    words = {", ".join(trade["match"]) for trade in truth.trades}
    out: list[tuple[str, str]] = []

    def exempt(node) -> bool:
        if is_quote(node):
            return (node.attrs["data-q"], node.text()) in truth.quotes
        return (node.attrs.get("class") == "words" and node.text() in words) or (
            node.attrs.get("data-field") in ("value_was", "value") and node.text() in was)

    def add(node, into: list[str]) -> None:
        for child in node.children:
            if isinstance(child, str):
                into.append(child)
                continue
            menu_link = child.tag == "a" and child.under("nav") is not None
            if child.tag == "br":
                into.append(" ")
            elif exempt(child):
                into.append(style.QUOTE)
            elif child.tag in BLOCKS or child.attrs.get("class") == "legend" or menu_link:
                own: list[str] = []
                add(child, own)
                out.append(("heading" if child.tag in HEADINGS or menu_link else "text", flat("".join(own))))
            elif child.tag != "script":
                add(child, into)
            if child.tag != "svg":
                out.extend(("text", flat(child.attrs[name] or "")) for name in ("alt", "aria-label", "placeholder") if name in child.attrs)

    for part in page.find("title") + page.find("body"):
        own: list[str] = []
        add(part, own)
        out.append(("heading" if part.tag == "title" else "text", flat("".join(own))))
    return [(kind, text) for kind, text in out if text.strip(" " + style.QUOTE)]


def for_programs(page) -> tuple[list[tuple[str, str]], str | None]:
    """The values in the page's JSON-LD block (SPEC A9) as (key, text), and what is wrong with the block itself, or None."""
    blocks, told = page.find("script", type=wording.FOR_PROGRAMS), []
    if len(blocks) != 1 or set(blocks[0].attrs) != {"type"} or blocks[0].parent.tag != "head":
        return [], "the page needs one JSON-LD block, in its head"

    def read(value, key: str) -> None:
        if isinstance(value, dict):
            for name, one in value.items():
                told.extend([(name, "")] if isinstance(one, (dict, list)) else [])
                read(one, name)
        elif isinstance(value, list):
            for one in value:
                read(one, key)
        else:
            told.append((key, value if isinstance(value, str) else json.dumps(value)))
    try:
        read(json.loads("".join(blocks[0].children), object_pairs_hook=once), "")
    except (ValueError, RecursionError) as exc:
        return [], f"the JSON-LD block cannot be read: {type(exc).__name__}"
    return told, None


# -- V10 ------------------------------------------------------------------------------------------

def proper_names(truth: Truth) -> list[str]:
    agencies = {source["agency"] for source in truth.sources.values()}
    return [*PAGE_WORDS, *agencies, *(name.removeprefix("City of ") for name in agencies), *(trade["name"] for trade in truth.trades)]


def lint_page(truth: Truth, path: str, page) -> list[str]:
    bold = [flat(node.text(skip=lambda n: is_quote(n) or "data-count" in n.attrs)) for node in page.find("b", "strong")]
    out = style.lint(pieces(page, truth), proper_names(truth), bold, method_page=path == "/method/")
    return out + (["italics"] if page.find("em", "i", "cite", "var", "dfn", "address") else [])


# -- V7 -------------------------------------------------------------------------------------------

DATED = re.compile(rf"\b(?:{'|'.join(wording.MONTHS)}) \d|\d{{4}}-\d\d-\d\d|\d+ days? before|gives no date|\bas of\b", re.I)


def check_freshness(report: Report, truth: Truth, page, want, path: str) -> None:
    """Every sentence with a day, a run or an age in it, and every date element, is the one the repo's files give."""
    def dated(one) -> list[str]:
        return [flat(p.text(skip=is_quote)) for p in one.find("p", "figcaption") if DATED.search(p.text())] + [
            f"{node.attrs.get('datetime')} {node.text()}" for node in one.find("time")]

    if len({agency["as_of"] for agency in truth.pages[path]["agencies"]}) > 1:
        report.fail("V7", path, "the page shows agencies fetched on different days under one as-of date (SPEC V-D12)")
    said, due = (dated(one) + [text for _, text in for_programs(one)[0] if DATED.search(text)] for one in (page, want))
    for text in [t for t in due if t not in said][:3]:
        report.fail("V7", path, f"the page does not say: {text[:300]}")
    for text in [t for t in said if t not in due][:3]:
        report.fail("V7", path, f"the page says and no file backs: {text[:300]}")


# -- V8 -------------------------------------------------------------------------------------------

def check_page_rules(report: Report, truth: Truth, path: str, page, problems: list[str], ids: dict[str, set]) -> None:
    def fail(why: str) -> None:
        report.fail("V8", path, why)

    for problem in dict.fromkeys(problems):
        fail(f"the page is not well formed: {problem}")
    form, body = page.find("form"), page.find("body")
    for node in page.walk():
        if node.tag == "#page":
            continue
        if node.tag not in ATTRIBUTES:
            fail(f"a <{node.tag}> is not one of the tags a page is made of")
            continue
        extra = set(node.attrs) - set(ATTRIBUTES[node.tag].split()) - {"class", "id"}
        if extra:
            fail(f"a <{node.tag}> carries {', '.join(sorted(extra))}")
    if [node.attrs.get("class") for node in form] not in ([], ["filters"]) or any("hidden" not in node.attrs for node in form):
        fail("a form that is not the filter form, or one that shows with scripts off")
    if any(node.tag not in ("label", "input", "select", "option", "button", "p", "span") or (node.tag == "p" and node.attrs.get("class") != "shown")
           for one in form for node in one.walk()[1:]):
        fail("a part of the page that must always show is inside the hidden form")
    if any(node.under("form") is None for node in page.find("label", "input", "select", "button")):
        fail("a control outside the filter form, where no script answers it")
    scripts = [node for node in page.find("script") if node.attrs.get("type") != wording.FOR_PROGRAMS]
    if [node.attrs for node in scripts] != ([{"src": "/filter.js", "defer": None}] if form else []) or any(node.children for node in scripts):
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
    first = next((node for node in body[0].children if isinstance(node, htmlread.Node) or node.strip()), None)
    foot = [node for node in page.find("footer")[0].find("p") if node.text().startswith(NOTICE)]
    if not isinstance(first, htmlread.Node) or first.tag != "p" or not first.text().startswith(NOTICE) or not foot:
        fail("the notice that this is not a government site is missing")
    banner = page.find(cls="banner")
    if truth.under_review and (len(banner) != 1 or not banner[0].under("header") or not banner[0].text().startswith("Under review. ")):
        fail("reviews/status.json is not clear and the page does not say it is under review")
    if not truth.under_review and (banner or "under review" in page.find("header")[0].text().lower()):
        fail("the page says it is under review and reviews/status.json does not")
    # Links.
    seen = [node.attrs["id"] for node in page.walk() if "id" in node.attrs]
    if len(seen) != len(set(seen)):
        fail("two elements share an id")
    files = {f"{record['source_url']}{at}" for record, _ in truth.of.values() for at in ("", f"#page={record['row']['page']}")}
    for node in page.find("a"):
        href = node.attrs.get("href") or ""
        to, _, part = href.partition("#")
        if to.startswith("/") or not to:
            if (to or path) not in ids or (part and part not in ids[to or path]) or href in ("", "#"):
                fail(f"a link leads nowhere: {href}")
        elif to.startswith(REPO):
            kept = re.fullmatch(r"(?:/(?:issues|(?:blob|tree)/main/(.+)))?", to[len(REPO):])
            if not kept or (kept.group(1) and (".." in kept.group(1) or not (truth.root / kept.group(1)).exists())):
                fail(f"a link to a file the repo does not hold: {href}")
        elif href not in files:
            fail(f"a link to an address that is no source: {href}")
        if not node.text():
            fail(f"a link with no text: {href}")
    told, broken = for_programs(page)
    if broken:
        fail(broken)
    shown = [wording.without_row_link(node).removesuffix(" Report an error.") for node in body[0].find("p", "h1", "a", "caption") if node.under("form") is None]
    lines = {line for text in shown for line in text.split("\n")}
    for key, text in told:
        if key not in PROGRAM_KEYS:
            fail(f"the JSON-LD block holds a key it should not: {key}")
        elif key in ("url", "item"):
            if text not in files | {SITE + one for one in ids}:
                fail(f"the JSON-LD block gives an address that is no page and no source: {text}")
        elif not (any(text in one for one in shown) if key == "name" else set(text.split("\n")) <= lines if key in ("text", "description")
                  else re.fullmatch(PROGRAM_KEYS[key], text)):
            fail(f"the JSON-LD block says what the page does not show: {key} {text[:200]}")
    for _, text in pieces(page, truth):
        if ALERTS.search(text):
            fail(f"the page speaks of alerts or their price, and alerts are not built: \"{ALERTS.search(text).group(0)}\"")


def contacts(text: str) -> str | None:
    """Read twice: each line break as a space, and as nothing, because a list may wrap inside a word or a number."""
    spaced, joined = text.replace("\n", " "), text.replace("\n", "")
    if SPACED_EMAIL.search(spaced) or EMAIL.search(spaced) or EMAIL.search(joined):
        return "an email address"
    return "a phone number" if PHONE.search(spaced) or PHONE.search(joined) else None


def check_contacts(report: Report, path: str, page) -> None:
    """Block by block, so two cells side by side do not read as one number. A contract number and a record ID are not
    phones, whatever their digits."""
    def number(node) -> bool:
        return (node.attrs.get("data-q") == "contract_number" or node.attrs.get("data-field") == "record_id") and bool(
            CONTRACT_NUMBER.fullmatch(node.text().replace("\n", "")))

    texts = [node.text(skip=lambda n: n.tag in BLOCKS or n.tag == "script" or number(n)) for node in page.walk() if node.tag != "script" and not number(node)]
    texts += [text for key, text in for_programs(page)[0] if key not in ("url", "item")]
    texts += [value or "" for node in page.walk() for name, value in node.attrs.items() if name in ("alt", "aria-label", "placeholder", "content")]
    found = next((what for what in map(contacts, texts) if what), None)
    if found or re.search(r"\b(?:mailto|tel|sms):", " ".join(node.attrs.get("href") or "" for node in page.find("a")), re.I):
        report.fail("V8", path, f"the page holds {found or 'a link to a mail or phone'}")


def check_site_files(report: Report, truth: Truth, files: dict[str, bytes], titles: dict[str, str]) -> None:
    def fail(name: str, why: str) -> None:
        report.fail("V8", name, why)

    def text(name: str) -> str:
        return files.get(name, b"").decode("utf-8", "replace")

    for name, sha in APPROVED.items():
        if hashlib.sha256(files.get(name, b"")).hexdigest() != sha:
            fail(name, "missing, or not the approved file (SPEC V-D13)")
    # robots.txt: every named crawler is let in, and nothing is closed.
    if sorted(text("robots.txt").strip().split("\n\n")) != sorted([*(f"User-agent: {bot}\nAllow: /" for bot in (*BOTS, "*")), f"Sitemap: {SITE}/sitemap.xml"]):
        fail("robots.txt", "does not let in each crawler SPEC A8 names, or closes something")
    # sitemap.xml: every page once, dated by the fetch behind it, and nothing else.
    space = "{http://www.sitemaps.org/schemas/sitemap/0.9}"
    newest = max(agency["as_of"] for agency in truth.agencies)
    try:
        tree = ET.fromstring(files.get("sitemap.xml", b""))
        said = {url.findtext(space + "loc"): url.findtext(space + "lastmod") for url in tree}
        if tree.tag != space + "urlset" or len(said) != len(tree) or set(said) != {SITE + path for path in truth.pages} or any(
                [url.tag, *(one.tag for one in url)] != [space + "url", space + "loc", space + "lastmod"] for url in tree):
            fail("sitemap.xml", "does not list every page once, each with its address and its date")
        for path, page in truth.pages.items():
            day = max([agency["as_of"] for agency in page["agencies"]] or [newest])
            if said.get(SITE + path, day) != day:
                report.fail("V7", "sitemap.xml", f"{path} is dated {said[SITE + path]} and its file was fetched on {day}")
    except (ET.ParseError, LookupError) as exc:
        fail("sitemap.xml", f"is not a sitemap. {type(exc).__name__}: {exc}")
    # llms.txt: the title, the notice and the working line first, then every page by its title.
    said, want = text("llms.txt").split("\n"), wording.llms(truth, titles).split("\n")
    if said[:4] != want[:4] or sorted(said[4:]) != sorted(want[4:]):
        report.fail("V6", "llms.txt", "is not the notice, the working line and every page by its title")
    if contacts(text("llms.txt")):
        fail("llms.txt", f"holds {contacts(text('llms.txt'))}")


def once(pairs: list[tuple]) -> dict:
    """A key given twice says two things, and a reader may see either. Python takes true for 1, and no file read here holds a true."""
    if len(dict(pairs)) != len(pairs) or any(isinstance(value, bool) for _, value in pairs):
        raise ValueError("a key is given twice, or a value is true or false")
    return dict(pairs)


def check_manifest(report: Report, truth: Truth, manifest: dict) -> None:
    """site-manifest.json is served, so what it says about each page must be true too."""
    said = {page.get("path"): page for page in manifest["pages"]}
    if manifest.get("run_id") != truth.run_id:
        report.fail("V7", "site-manifest.json", f"built from run {manifest.get('run_id')}. The last daily run is {truth.run_id}")
    if set(manifest) != {"run_id", "images", "pages"} or len(said) != len(manifest["pages"]):
        report.fail("V6", "site-manifest.json", "holds a key it should not, or lists a page twice")
    for path in {**truth.pages, **said}:
        want, text = truth.pages.get(path), path in wording.TEXT
        if want is None or said.get(path) != {
                "path": path, "kind": want["kind"], "records": [record["record_id"] for record, _ in want["rows"]],
                "counts": {} if text else {name: n for name, n in want["counts"].items() if name in ("agencies", "contracts", "open", "rebids")},
                "as_of": None if text else max(agency["as_of"] for agency in want["agencies"]),
                "run_id": None if text else truth.run_id if path == "/" else max(agency["fetch_run"] for agency in want["agencies"])}:
            report.fail("V6", str(path), "site-manifest.json does not say of this page what the records give")


# -- V9 -------------------------------------------------------------------------------------------

def steps_of(manifest: dict) -> dict[str, tuple[int, int]]:
    """Each step a run with this manifest takes by the time the site is built, with the fewest and the most times it may."""
    steps = dict.fromkeys(IN_ORDER, (1, 1))
    for source in manifest["sources"]:
        name, files, staged = source["id"], max(1, len(source["documents"])), source["state"] == "staged"
        if source["state"] != "no parser yet":  # a source that failed stops at some step after its last request
            read = sum("text" in document for document in source["documents"])  # a file whose text was read was then parsed
            steps.update({f"source:{name}": (1, 1), f"fetch:{name}": (files, files), f"text:{name}": (read, files), f"parse:{name}": (read, read),
                          f"second-reading:{name}": (read if staged else 0, read), f"stage:{name}": (int(staged), 1)})
    return steps


def git(root: Path, *command: str) -> str:
    return subprocess.run(["git", "-C", str(root), *command], capture_output=True, text=True, check=True).stdout.strip()


def check_log(root: Path, run_id: str) -> list[str]:
    """What is wrong with the run's log. Empty when each step has a start and then an end, and the manifest's commit is the code here."""
    folder, wrong, begun, done, ended = root / "runs" / run_id, [], [], [], {}
    manifest, results = (json.loads((folder / name).read_text("utf-8")) for name in ("manifest.json", "checks.json"))
    for event in jsonl(folder / "events.jsonl"):
        step, what = event["step"], event["event"]
        if event["run_id"] != run_id or what not in ("start", "end"):
            wrong.append(f"a line of the log is of another run, or no start and no end: {step}")
        elif what == "start":
            begun.append(step)
        elif step in begun:
            begun.remove(step)
            done.append(step)
            ended.setdefault(step, set()).add((event.get("detail") or {}).get("status"))
        else:
            wrong.append(f"the step {step} ends and has not started")
    wrong += [f"the step {step} has no end" for step in begun if step != STEP]
    steps = steps_of(manifest)
    wrong += [f"the step {step} was taken {done.count(step)} times, and the manifest gives {fewest} to {most}"
              for step, (fewest, most) in steps.items() if not fewest <= done.count(step) <= most]
    wrong += [f"the log holds a step this run does not take: {step}" for step in sorted(set(done) - set(steps))]
    if [step for step in done if step in IN_ORDER] != list(IN_ORDER):
        wrong.append("the steps manifest, daily, verify and build did not end once each in that order")
    held = {source["id"] for source in manifest["sources"] if source["state"] != "staged"}
    if ended.pop("verify", None) != {results["result"]}:
        wrong.append("the log and the checks file give the verifier two results")
    wrong += [f"the step {step} failed, and the manifest does not say so" for step, how in ended.items()
              if how != {"ok"} and step.partition(":")[2] not in held]
    listed = yaml.safe_load((root / "config" / "sources.yaml").read_text("utf-8"))["sources"]
    if [source["id"] for source in manifest["sources"]] != [source["id"] for source in listed if source.get("status") == "launch"]:
        wrong.append("the manifest's sources are not the launch sources of config/sources.yaml")
    wrong += [f"{file['path']} is not the file the manifest lists" for file in manifest["config"] + manifest["outputs"]
              if hashlib.sha256((root / file["path"]).read_bytes()).hexdigest() != file["sha256"]]
    if (manifest["run_id"], results["run_id"]) != (run_id, run_id):
        wrong.append("the manifest or the checks file is of another run")
    if hashlib.sha256((folder / "manifest.json").read_bytes()).hexdigest() != results["manifest_sha256"]:
        wrong.append("the manifest is not the one the verifier read")
    if {manifest["code_commit"], results["code_commit"]} != {git(root, "rev-parse", "HEAD")}:
        wrong.append("the manifest or the checks file names another commit than the code that ran")
    changed = [line for line in git(root, "status", "--porcelain", "--", *COMMITTED).splitlines() if not line.startswith(NEW)]
    if changed:
        wrong.append(f"a file that no run changes is not the commit's: {', '.join(changed)[:200]}")
    return wrong


# -- in a browser ---------------------------------------------------------------------------------

def in_a_browser(root: Path, folder: Path) -> dict[str, str]:
    """What each browser check says of the site (SPEC V-D13). Anything but PASS is a failure of V8."""
    said = {}
    for name in BROWSER_CHECKS:
        try:
            run = subprocess.run(["node", str(root / "tests" / "browser" / name), str(folder)], capture_output=True, text=True, timeout=300)
            words = (run.stdout.strip() or run.stderr.strip() or "it said nothing")[:1000]
            said[name] = "PASS" if run.returncode == 0 and words.split()[-1] == "PASS" else words
        except (OSError, subprocess.TimeoutExpired) as exc:
            said[name] = f"could not run: {type(exc).__name__}"
    return said


# -- V11 ------------------------------------------------------------------------------------------

def check_bar(tr_cell, record: dict, as_of: str) -> str | None:
    """None when the term bar is the record's two dates on the table's scale. Otherwise the reason."""
    start, end = ((record.get(name) or {}).get("value") for name in ("term_start", "term_end"))
    drawings = tr_cell.find("svg")
    year = int(as_of[:4])
    first, last = datetime.date(year - 1, 1, 1), datetime.date(year + 3, 12, 31)
    if not start or not end or end < start or end < first.isoformat() or start > last.isoformat():
        return "a term bar where the record gives no term to draw on this scale" if tr_cell.children else None
    if len(drawings) != 1 or tr_cell.children != drawings:
        return "the row has two dates and its cell does not hold one term bar and nothing else"
    svg = drawings[0]

    def at(day: str) -> float:
        return max(0, min((last - first).days, (datetime.date.fromisoformat(day) - first).days)) * 180 / (last - first).days

    want = {"class": "term", "viewbox": "0 0 180 16", "width": "180", "height": "16", "role": "img",
            "aria-label": f"Term from {start} to {end}", "data-start": start, "data-end": end}
    if svg.attrs != want or svg.text():
        return "the term bar does not carry its record's two dates"
    shapes = [(node.tag, node.attrs) for node in svg.walk() if node is not svg]
    ticks = [f"M{round(at(f'{y}-01-01'), 1)} 0V16" for y in range(first.year + 1, last.year + 1)]
    bars = [a for tag, a in shapes if tag == "rect"]
    if [a for tag, a in shapes if tag == "path"] != [{"class": "tick", "d": d} for d in ticks] + [{"class": "now", "d": f"M{round(at(as_of), 1)} 0V16"}]:
        return "the term bar's year lines or as-of line are in the wrong place"
    if [a.get("class") for a in bars] not in (["gone"], ["left"], ["gone", "left"]) or any((a.get("y"), a.get("height")) != ("4", "8") for a in bars):
        return "the term bar is not drawn as the part gone and the part left"
    if not all(re.fullmatch(r"[0-9]+\.[0-9]", a.get(name) or "") for a in bars for name in ("x", "width")):  # as a browser reads it
        return "the term bar has no size"
    edges = [(a["class"], float(a["x"]), float(a["x"]) + float(a["width"])) for a in bars]
    if [tag for tag, _ in shapes] != ["path"] * len(ticks) + ["rect"] * len(bars) + ["path"]:
        return "the as-of line is not drawn over the bar"
    if not all(0 <= x0 <= x1 <= 180.05 for _, x0, x1 in edges) or edges[-1][2] - edges[0][1] < 1.4:
        return "the term bar is too small to see, or outside its drawing"
    now, slack = at(as_of), 0.16 if at(end) - at(start) >= 1.5 else 1.66  # a very short term is drawn 1.5 wide
    if abs(edges[0][1] - at(start)) > slack or abs(edges[-1][2] - at(end)) > slack:
        return "the term bar does not run from its begin date to its end date"
    if any((x1 > now + 0.16) if kind == "gone" else (x0 < now - 0.16) for kind, x0, x1 in edges) or (
            len(edges) == 2 and abs(edges[0][2] - edges[1][1]) > 0.11):
        return "the term bar does not change at the as-of date"
    if end < as_of and edges[-1][0] == "left":
        return "the term bar shows time left on a term that has ended"
    return None


class StoredPage:
    """One page of a stored file, read by the verifier's own reader and drawn once for every clipping made from it."""

    def __init__(self, path: Path, number: int, spans: tuple[int, ...], resolution: int) -> None:
        self.document = pdfium.PdfDocument(str(path))
        self.document.init_forms()
        self.page = self.document[number - 1]
        self.height, (self.xs, self.ys) = self.page.get_size()[1], gridread.grid_lines(self.page)
        self.rows = {}  # row number to (its place in the grid, its cells), by the numbering of SPEC R14: no header, no section row
        grid, _ = gridread.read_page(self.page, list(spans))
        self.heads = ["".join("".join(cell).split()) for cell in grid[0]]
        for index, cells in enumerate(grid):
            if index and any(cells[1:]):
                self.rows[len(self.rows) + 1] = (index, [[] if " ".join(cell) in EMPTY_CELL_MARKS else cell for cell in cells])
        self.picture = self.page.render(scale=resolution / 72).to_pil().convert("RGB")
        self.unseen, grey = [], self.picture.convert("L")  # the center of each letter the file holds and does not show
        words, scale = self.page.get_textpage(), resolution / 72
        for index in range(words.count_chars()):
            left, low, right, high = words.get_charbox(index)
            if right > left and high > low and words.get_text_range(index, 1).strip():
                dark, light = grey.crop((int(left * scale) - 1, int((self.height - high) * scale) - 1,
                                         int(right * scale) + 2, int((self.height - low) * scale) + 2)).getextrema()
                if light - dark < 60:
                    self.unseen.append(((left + right) / 2, self.height - (low + high) / 2))


def check_clip(truth: Truth, entry: dict, data: bytes | None, open_page) -> str | None:
    """None when the clipping is the record's row, drawn from the stored file. Otherwise the reason."""
    record, agency = truth.of.get(entry.get("record_id"), (None, None))
    if data is None or hashlib.sha256(data).hexdigest() != entry.get("sha256"):
        return "the image file is missing or is not the one listed"
    if record is None:
        return "the image names no published record"
    if {name: value for name, value in entry.items() if name not in ("box", "marked", "resolution", "columns", "width", "height", "sha256")} != {
            "kind": "clipping", "path": f"/clips/{record['record_id']}.png", "record_id": record["record_id"], "agency": agency["name"],
            **{name: record[name] for name in ("source_sha256", "source_path", "source_url", "fetched_at")}, "page": record["row"]["page"]}:
        return "the image's source is not its record's"
    stored = truth.root / record["source_path"]
    if not stored.is_file() or hashlib.sha256(stored.read_bytes()).hexdigest() != record["source_sha256"]:
        return "the stored file behind the image is missing or changed"
    columns = truth.registers[agency["source_id"]]["columns"]
    spans = [int(column.get("grid_columns", 1)) for column in columns]
    names = [column.get("field") for column in columns]
    if not 300 <= entry.get("resolution", 0) <= 600:
        return "the image is not drawn at 300 to 600 dots an inch"
    page = open_page(stored, record["row"]["page"], tuple(spans), entry["resolution"])
    if page.heads != ["".join(column["name"].split()) for column in columns]:
        return "the file does not head its columns as config/registers.yaml says"
    at, cells = page.rows.get(record["row"]["row"], (None, []))
    printed = dict(zip(names, cells))
    if at is None or any(name and (record[name]["quote"].split("\n") if record.get(name) else []) != printed[name] for name in names):
        return "the file's row does not print the record's quotes"
    marked = entry.get("marked")
    if marked != ({"field": "amount", "box": (marked or {}).get("box")} if record.get("amount") else None):
        return "the mark is not on the amount, or the record has no amount to mark"
    fields = [column["field"] for column in truth.crop(agency["source_id"])]
    if entry.get("columns") != fields:
        return "the entry does not name the columns the image shows"
    height, scale = page.height, entry["resolution"] / 72

    def across(first: str, last: str) -> tuple[float, float, float, float]:
        """The part of the row from one column to another, in points from the page's top left corner."""
        left, right = names.index(first), names.index(last) + 1
        return page.xs[sum(spans[:left])], height - page.ys[at], page.xs[sum(spans[:right])], height - page.ys[at + 1]

    box, mark = entry.get("box"), marked["box"] if marked else None
    for said, want in ((box, across(fields[0], fields[-1])), *([(mark, across("amount", "amount"))] if marked else [])):
        if not isinstance(said, list) or len(said) != 4 or not all(abs(a - b) <= 0.7 for a, b in zip(said, want)):
            return "the crop is not the record's row, or takes in a column that is never read"
    if any(box[0] < x < box[2] and box[1] < y < box[3] for x, y in page.unseen):
        return "the file does not show a word the record quotes"
    found = next((what for what in (contacts("\n".join(printed[name])) for name in fields if not (
        name == "contract_number" and CONTRACT_NUMBER.fullmatch("".join(printed[name])))) if what), None)
    if found:
        return f"the crop holds {found}"
    try:
        shown = Image.open(io.BytesIO(data))
        if shown.format != "PNG" or getattr(shown, "n_frames", 1) != 1 or shown.mode != "RGB" or shown.info:
            return "the image is not one plain PNG"
        plain = io.BytesIO()  # saved again by the Pillow that requirements.txt pins, the picture alone gives the same bytes
        shown.save(plain, "PNG")
        if plain.getvalue() != data:
            return "the image file holds more than the picture"
        sides = ((box[2] - box[0]) * scale, (box[3] - box[1]) * scale)
        if shown.size != (entry.get("width"), entry.get("height")) or any(abs(a - b) > 1 for a, b in zip(shown.size, sides)):
            return "the image is not the size of its crop"
        left, up = int(box[0] * scale), int(box[1] * scale)
        want, ink = page.picture.crop((left, up, left + shown.size[0], up + shown.size[1])), Image.new("RGB", shown.size, "white")
        if mark:
            ImageDraw.Draw(ink).rectangle([round((mark[0] - box[0]) * scale) + INSET, round((mark[1] - box[1]) * scale) + INSET,
                                           round((mark[2] - box[0]) * scale) - INSET, round((mark[3] - box[1]) * scale) - INSET], fill=MARK)
        if ImageChops.difference(shown, ImageChops.multiply(want, ink)).point(lambda v: 255 if v > 2 else 0).getbbox():
            return "the image is not what the stored file shows there"
    except Exception as exc:
        return f"the image cannot be read: {type(exc).__name__}"
    return None


def check_images(report: Report, truth: Truth, files: dict[str, bytes], pages: dict, images: list[dict]) -> None:
    opened: dict[tuple, StoredPage] = {}

    def open_page(*key) -> StoredPage:  # the entries run page by page, so the last page is the only one worth keeping
        if key not in opened:
            opened.clear()
            opened[key] = StoredPage(*key)
        return opened[key]

    listed = [str(entry.get("path")) for entry in images]
    used = {image.attrs.get("src") for page in pages.values() for image in page.find("img")}
    for entry in images:
        try:
            why = check_clip(truth, entry, files.get(str(entry.get("path")).lstrip("/")), open_page)
        except Exception as exc:  # a value of the wrong kind, or a page the file does not have
            why = f"the image cannot be checked: {type(exc).__name__}"
        if why:
            report.fail("V11", str(entry.get("path")), why, entry.get("record_id"))
    if len(set(listed)) != len(listed):
        report.fail("V11", "site-manifest.json", "a clipping is listed twice")
    for rid in truth.of:  # SPEC W18
        if f"/clips/{rid}.png" not in listed:
            report.fail("V11", "site-manifest.json", "a published row has no clipping", rid)
    for src in used - set(listed):
        report.fail("V11", str(src), "an image with no provenance entry")
    for path, page in pages.items():
        want, shown = truth.pages[path], [image.attrs.get("src") for image in page.find("img")]
        due = [f"/clips/{record['record_id']}.png" for record, _ in want["rows"]] if want["kind"] in ("agency", "trade") else []
        if want["kind"] == "home":  # SPEC W18. The first row of its table that has an amount
            due = [f"/clips/{record['record_id']}.png" for record, _ in want["rows"] if record.get("amount")][:1]
        if shown != due:
            report.fail("V11", path, "the page does not show the clipping of each row that should have one, in order")
        lines = page.find("tr")
        for above, line in zip([None, *lines], lines):
            for image in line.find("img"):
                if above is None or image.attrs.get("src") != f"/clips/{above.attrs.get('data-record')}.png":
                    report.fail("V11", path, "a clipping that is not under its own row", above.attrs.get("data-record") if above else None)
        if any(image.under("figure") is None and image.under("tr") is None for image in page.find("img")):
            report.fail("V11", path, "an image with no caption")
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
        if drawn:
            year = int(max(agency["as_of"] for agency in truth.pages[path]["agencies"])[:4])
            years = [[node.text() for node in span.find("span")] for span in page.find("span", cls="years")]
            if years != [[str(y) for y in range(year - 1, year + 4)]]:
                report.fail("V11", path, "the years over the term bars are not the scale they are drawn on")
    for name in files:
        if name.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg", ".ico", ".bmp")) or name.startswith("clips/"):
            if "/" + name not in listed or "/" + name not in used:
                report.fail("V11", name, "an image file no page shows, or with no provenance entry")


# -- the run --------------------------------------------------------------------------------------

def check_site(root: Path, folder: Path, run_id: str | None = None) -> dict:
    """run_id: the daily run that has just built the site. Without it V9 and the browser checks are not run, and the result says so."""
    root, folder, report = Path(root).resolve(), Path(folder).resolve(), Report()
    files = {path.relative_to(folder).as_posix(): path.read_bytes() for path in sorted(folder.rglob("*")) if path.is_file()}
    browser = None
    if run_id:
        try:
            wrong = check_log(root, run_id)
        except Exception as exc:  # a file of the log is missing or cannot be read
            wrong = [f"the log cannot be read. {type(exc).__name__}: {exc}"[:300]]
        for why in wrong:
            report.fail("V9", f"runs/{run_id}", why)
        browser = in_a_browser(root, folder)
        for name, said in browser.items():
            if said != "PASS":
                report.fail("V8", name, said)
    try:
        truth = Truth(root)
    except Exception as exc:  # the repo's own files do not hang together, so no page can be checked
        report.fail("V6", "the repo's files", f"cannot be read as one set. {type(exc).__name__}: {exc}")
        return result(report, run_id, 0, browser)
    for wrong in truth.wrong:
        report.fail(*wrong)
    if run_id and truth.run_id != run_id:
        report.fail("V7", f"runs/{run_id}", f"the last daily run with a checks file is {truth.run_id}")
    try:
        manifest = json.loads(files.get("site-manifest.json", b""), object_pairs_hook=once)
        images = [dict(entry) for entry in manifest["images"]]
        check_manifest(report, truth, manifest)
    except Exception:
        images = []
        report.fail("V6", "site-manifest.json", "missing, or not a list of pages and images")

    read, due, titles, clips = {}, {}, {}, {str(entry.get("record_id")): entry for entry in images}
    for path in truth.pages:
        name = f"{path.strip('/')}/index.html".lstrip("/")
        try:
            titles[path], page = wording.page(truth, path, clips)
        except Exception as exc:  # an entry in site-manifest.json or a file of the repo lacks what the page must say
            report.fail("V6", path, f"the page cannot be written from the repo's files. {type(exc).__name__}: {exc}")
            titles[path], page = "", ""
        due[path] = htmlread.parse(page)[0]
        if name in files:
            read[path] = htmlread.parse(files[name].decode("utf-8", "replace"))
        else:
            report.fail("V6", path, "the page is missing")
    ids = {path: {node.attrs["id"] for node in page.walk() if node.attrs.get("id")} for path, (page, _) in read.items()}
    for path, (page, problems) in read.items():
        check_fidelity(report, page, due[path], path)
        check_freshness(report, truth, page, due[path], path)
        check_page_rules(report, truth, path, page, problems, ids)
        check_contacts(report, path, page)
        for why in lint_page(truth, path, page):
            report.fail("V10", path, why)
    llms = [("heading" if part.startswith("#") else "text", flat(re.sub(r"\]\(\S+\)|^[#>-]+ \[?", " ", part, flags=re.M)))
            for part in re.split(r"\n\n|\n(?=[-#])", files.get("llms.txt", b"").decode("utf-8", "replace"))]
    for why in style.lint(llms, proper_names(truth), []):
        report.fail("V10", "llms.txt", why)
    for why in style.lint_style_sheet(files.get("style.css", b"").decode("utf-8", "replace")):
        report.fail("V10", "style.css", why)
    check_site_files(report, truth, files, titles)
    check_images(report, truth, files, {path: page for path, (page, _) in read.items()}, images)
    known = ({f"{path.strip('/')}/index.html".lstrip("/") for path in truth.pages}
             | {"robots.txt", "sitemap.xml", "llms.txt", "site-manifest.json", *APPROVED})
    for name in files:
        if name not in known and not name.startswith("clips/"):
            report.fail("V6" if name.endswith((".html", ".htm")) else "V8", name, "a file no check accounts for")
    return result(report, truth.run_id, len(read), browser)


def result(report: Report, run_id: str | None, pages: int, browser: dict | None) -> dict:
    checks = {check: {"name": name, "status": "fail" if report.failed[check] else "pass", "failed_count": len(report.failed[check]),
                      "failed": report.failed[check][:LISTED]} for check, name in CHECKS.items()}
    if browser is None:
        checks["V9"]["status"] = "not run"
    return {"run_id": run_id, "result": "fail" if any(report.failed.values()) else "pass", "pages": pages, "checks": checks,
            "browser": browser or "not run"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Rebid Radar page checks")
    parser.add_argument("--root", default=".")
    parser.add_argument("--site", default="public")
    parser.add_argument("--run-id", default=None)
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if args.run_id == "":  # the daily run gave no ID. That is no check by hand
        parser.error("--run-id is empty")
    if args.run_id:
        out_path = root / "runs" / args.run_id / "site-checks.json"
        if out_path.exists():
            raise FileExistsError(f"{out_path} already written; run logs are append-only")
        log_event(root, args.run_id, STEP, "start")
    body = check_site(root, Path(args.site), args.run_id)
    if args.run_id:
        with open(out_path, "x", encoding="utf-8") as handle:
            json.dump({**body, "run_id": args.run_id, "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")},
                      handle, indent=2, sort_keys=True)
            handle.write("\n")
        log_event(root, args.run_id, STEP, "end", status=body["result"])
    print(f"Page checks on {body['pages']} pages from run {body['run_id']}: {body['result'].upper()}")
    for check, entry in body["checks"].items():
        print(f"{check} {entry['name']}: {entry['status']}" + (f", {entry['failed_count']} failures" if entry["failed_count"] else ""))
        for item in entry["failed"][:10]:
            print("  " + " ".join(str(item[key]) for key in ("page", "record_id", "why") if item.get(key)))
    return 0 if body["result"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
