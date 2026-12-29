"""Builds the site from verified records. Plain files, no scripts.

    python -m web.build --out public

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
import shutil
from datetime import date, timedelta
from pathlib import Path

import yaml

SITE_URL = "https://makaiacquisitions.com"
REPO_URL = "https://github.com/makailma/rebid-radar"
REBID_DAYS = 180
TRADE_MIN_ROWS = 5
NOTICE = "This is not a government site. Makai Acquisitions is not part of any city or county."
WORKING_LINE = "Who holds each city and county contract in Dallas-Fort Worth, what it pays, and when it ends."
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December")
BOTS = ("OAI-SearchBot", "ChatGPT-User", "GPTBot", "Claude-SearchBot", "Claude-User", "ClaudeBot", "PerplexityBot",
        "Perplexity-User", "Googlebot", "Bingbot")


class BuildError(Exception):
    pass


def esc(text) -> str:
    return html.escape(str(text), quote=True)


def lines(text: str) -> str:
    """A quote as printed: one line of the page per line of the cell."""
    return "<br>".join(esc(line) for line in text.split("\n"))


def long_date(iso: str) -> str:
    year, month, day = (int(part) for part in iso[:10].split("-"))
    return f"{MONTHS[month - 1]} {day}, {year}"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]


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

    agencies = []
    for path in sorted((root / "data" / "records").glob("*.jsonl")):
        records = read_jsonl(path)
        if not records:
            continue
        if any(record.get("verified") is not True for record in records):
            raise BuildError(f"{path.name} holds a record that is not verified")
        source_id = records[0]["source_id"]
        sha = records[0]["source_sha256"]
        fetch = None  # the last time the agency's site answered with this same file
        for manifest in daily:
            for entry in manifest["sources"]:
                for document in entry.get("documents") or []:
                    if entry["id"] == source_id and document.get("http_status") == 200 and document.get("sha256") == sha:
                        fetch = dict(document, run_id=manifest["run_id"])
        if fetch is None:
            raise BuildError(f"no daily run fetched the file behind {path.name}")
        run_source = next((s for s in last_run["sources"] if s["id"] == source_id), {})
        agencies.append({
            "source_id": source_id, "name": sources[source_id]["agency"], "slug": registers[source_id]["record_prefix"],
            "url": records[0]["source_url"], "records": records, "as_of": fetch["fetched_at"][:10],
            "fetch_run": fetch["run_id"], "file_date": fetch.get("last_modified"), "rows": run_source.get("rows") or {},
        })
    if not agencies:
        raise BuildError("no verified records to build from")
    status = json.loads((root / "reviews" / "status.json").read_text("utf-8")) if (root / "reviews" / "status.json").is_file() else {}
    corrections = read_jsonl(root / "data" / "corrections.jsonl") if (root / "data" / "corrections.jsonl").is_file() else []
    waiting = [s["agency"] for s in sources.values() if s.get("status") == "launch" and s["agency"] not in {a["name"] for a in agencies}]
    return {"agencies": agencies, "trades": trades, "run": last_run, "checks": checks, "status": status,
            "corrections": corrections, "waiting": sorted(set(waiting))}


def days_left(record: dict, as_of: str) -> int | None:
    end = (record.get("term_end") or {}).get("value")
    return (date.fromisoformat(end) - date.fromisoformat(as_of)).days if end else None


def is_open(record: dict, as_of: str) -> bool:
    """Open means only this: the end date read from the list is on or after the as-of date."""
    left = days_left(record, as_of)
    return left is not None and left >= 0


def in_sentence(name: str) -> str:
    return name if name.isupper() else name[0].lower() + name[1:]


# -- pieces of a page ---------------------------------------------------------------

def cell(record: dict, name: str, missing: str = "not stated") -> str:
    field = record.get(name)
    if not field:
        return f'<td data-field="{name}" class="none">{missing}</td>'
    mono = " mono" if name in ("amount", "contract_number") else ""
    return f'<td data-field="{name}" class="q{mono}">{lines(field["quote"])}</td>'


def date_cell(record: dict, name: str) -> str:
    field = record.get(name)
    if not field:
        return f'<td data-field="{name}" class="none">not stated</td>'
    read = esc(field["value"]) if field["value"] else "not a calendar date"
    return f'<td data-field="{name}" class="mono"><span class="q">{lines(field["quote"])}</span> <span class="read">{read}</span></td>'


def left_cell(record: dict, as_of: str) -> str:
    left = days_left(record, as_of)
    text = "no end date read" if left is None else "end date passed" if left < 0 else f"{left} days"
    return f'<td data-field="days_left" class="mono">{text}</td>'


def row(record: dict, agency: dict, with_agency: bool) -> str:
    page = record["row"]["page"]
    head = f'<td data-field="agency">{esc(agency["name"])}</td>' if with_agency else ""
    return (f'<tr id="{esc(record["record_id"])}" data-record="{esc(record["record_id"])}">{head}'
            + cell(record, "vendor") + cell(record, "amount") + cell(record, "bid_name")
            + date_cell(record, "term_start") + date_cell(record, "term_end") + left_cell(record, agency["as_of"])
            + cell(record, "renewals_left") + cell(record, "contract_number")
            + f'<td data-field="source"><a href="{esc(record["source_url"])}#page={page}">page {page}</a></td></tr>')


def table(pairs: list[tuple[dict, dict]], with_agency: bool, caption: str) -> str:
    head = ("<th>Agency</th>" if with_agency else "") + (
        "<th>Supplier, as printed</th><th>Amount, as listed</th><th>What it covers</th><th>Begins</th><th>Ends</th>"
        "<th>Days to end date</th><th>Renewals left</th><th>Contract number</th><th>Source</th>")
    body = "\n".join(row(record, agency, with_agency) for record, agency in pairs)
    return (f'<table class="ledger"><caption>{esc(caption)}</caption>\n<thead><tr>{head}</tr></thead>\n'
            f'<tbody>\n{body}\n</tbody></table>')


def count(name: str, number: int) -> str:
    return f'<span data-count="{name}" class="mono">{number}</span>'


def stamp(agency: dict) -> str:
    file_date = f' The file itself is dated {esc(agency["file_date"])}.' if agency.get("file_date") else ""
    return (f'<p class="stamp">As of <time datetime="{agency["as_of"]}">{long_date(agency["as_of"])}</time>, run '
            f'<span class="mono">{esc(agency["fetch_run"])}</span>. Read from the '
            f'<a href="{esc(agency["url"])}">{esc(agency["name"])} contract list</a>.{file_date} A past end date does '
            f'not prove a contract ended. A renewal may not be in the file yet. '
            f'<a href="/corrections/">Report an error</a>.</p>')


def page(data: dict, path: str, title: str, body: str, meta: dict) -> dict:
    status = data["status"]
    banner = ""
    if status.get("status") == "under review":
        banner = (f'<p class="banner">Under review. A review of this site\'s records on {long_date(status["since"])} '
                  f'did not pass. <a href="/proof/">See the proof page</a>.</p>')
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<link rel="canonical" href="{SITE_URL}{path}">
<link rel="stylesheet" href="/style.css">
</head>
<body>
<header>
<p class="name"><a href="/">Makai Acquisitions</a> <span class="product">Rebid Radar</span></p>
<p class="notice">{NOTICE}</p>
{banner}
<nav><a href="/agencies/">Agencies</a> <a href="/trades/">Trades</a> <a href="/rebids/">Rebid calendar</a></nav>
</header>
<main>
{body}
</main>
<footer><nav><a href="/method/">Method</a> <a href="/proof/">Proof</a> <a href="/corrections/">Corrections</a> <a href="/about/">About</a></nav>
<p class="notice">{NOTICE}</p></footer>
</body>
</html>
"""
    return {"path": path, "html": doc, **meta}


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


def agency_page(data: dict, agency: dict) -> dict:
    records, still_open = agency["records"], open_rows(agency)
    answer = (f'As of {long_date(agency["as_of"])}, the {esc(agency["name"])} contract list shows '
              f'{count("contracts", len(records))} contracts on this site. {count("open", len(still_open))} have an end '
              f'date on or after that day.')
    priced = [r for r in still_open if (r.get("amount") or {}).get("value") is not None]
    if priced:
        top = max(priced, key=lambda r: (r["amount"]["value"], r["record_id"]))
        answer += (f' The largest of those by listed amount is <span class="q">{lines(top["vendor"]["quote"])}</span> at '
                   f'<b class="q mono">{lines(top["amount"]["quote"])}</b>, with an end date of '
                   f'<span class="q mono">{lines(top["term_end"]["quote"])}</span> '
                   f'(<a href="#{esc(top["record_id"])}">row</a>).')
    rows = agency["rows"]
    missing = ""
    if rows.get("dropped"):
        missing = (f'<p>The list has {rows["in"]} contract rows. {rows["dropped"]} are not shown here. '
                   f'<a href="/method/">The method page says why</a>.</p>')
    body = (f'<h1>Who holds {esc(agency["name"])} contracts, and when do they end?</h1>\n<p class="answer">{answer}</p>\n'
            f'{missing}{stamp(agency)}\n'
            + table([(r, agency) for r in records], False, f'{agency["name"]} contract list, every row read, in the order printed'))
    return page(data, f'/agencies/{agency["slug"]}/', f'Who holds {agency["name"]} contracts, and when do they end?', body,
                {"kind": "agency", "agency": agency["source_id"], "records": [r["record_id"] for r in records],
                 "counts": {"contracts": len(records), "open": len(still_open)}, "as_of": agency["as_of"],
                 "run_id": agency["fetch_run"]})


def trade_page(data: dict, trade: dict, pairs: list[tuple[dict, dict]]) -> dict:
    name = trade["name"]
    read = ", ".join(sorted({a["name"] for _, a in pairs}))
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
            + table(pairs, True, f"{name}: every matching row, by end date"))
    return page(data, f'/trades/{trade["slug"]}/', question,
                body, {"kind": "trade", "trade": trade["slug"], "records": [r["record_id"] for r, _ in pairs],
                       "counts": {"contracts": len(pairs), "open": len(still_open)}, "as_of": as_of,
                       "run_id": max(a["fetch_run"] for _, a in pairs)})


def rebid_page(data: dict, pairs: list[tuple[dict, dict]]) -> dict:
    as_of = max(a["as_of"] for a in data["agencies"])
    until = (date.fromisoformat(as_of) + timedelta(days=REBID_DAYS)).isoformat()
    body = (f'<h1>Which Dallas-Fort Worth city contracts end in the next {REBID_DAYS} days?</h1>\n'
            f'<p class="answer">As of {long_date(as_of)}, {count("contracts", len(pairs))} contracts on this site have an '
            f'end date from that day through {long_date(until)}. A contract whose end date has passed is not listed. '
            f'An end date is when the listed term ends. The record does not say when the agency will take bids again.</p>\n'
            + "".join(stamp(a) for a in data["agencies"]) + "\n" + table(pairs, True, "Contracts by end date, soonest first"))
    return page(data, "/rebids/", f"Which Dallas-Fort Worth city contracts end in the next {REBID_DAYS} days?", body,
                {"kind": "rebids", "records": [r["record_id"] for r, _ in pairs], "counts": {"contracts": len(pairs)},
                 "as_of": as_of, "run_id": max(a["fetch_run"] for a in data["agencies"])})


def links(items: list[tuple[str, str]]) -> str:
    return "<ul>" + "".join(f'<li><a href="{esc(href)}">{esc(text)}</a></li>' for href, text in items) + "</ul>"


def home_page(data: dict, trade_pages: list[dict], rebids: list[tuple[dict, dict]]) -> dict:
    total = sum(len(a["records"]) for a in data["agencies"])
    checks = data["checks"]
    waiting = ""
    if data["waiting"]:
        waiting = f' Not read yet: {esc(", ".join(data["waiting"]))}.'
    body = (f'<h1>Makai Acquisitions</h1>\n<p class="working">{WORKING_LINE}</p>\n'
            f'<p>Free to read. Made for trade contractors who bid on city and county work.</p>\n'
            f'<h2>Look up by agency</h2>\n' + links([(f'/agencies/{a["slug"]}/', a["name"]) for a in data["agencies"]])
            + f'<h2>Look up by trade</h2>\n' + links([(p["path"], p["name"]) for p in trade_pages])
            + f'<h2>Counts today</h2>\n<p>Agencies covered: {count("agencies", len(data["agencies"]))}.{waiting} Contracts tracked: '
              f'{count("contracts", total)}. Contracts with an end date in the next {REBID_DAYS} days: '
              f'{count("rebids", len(rebids))}. Last checked {esc(checks["checked_at"])}, run '
              f'<span class="mono">{esc(checks["run_id"])}</span>, result {esc(checks["result"])}.</p>\n'
            + '<h2>Next 10 contracts by end date</h2>\n' + table(rebids[:10], True, "The 10 soonest end dates")
            + '\n<p><a href="/rebids/">The full rebid calendar</a></p>\n'
              '<h2>Awards and renewals found this week</h2>\n<p>None. This site does not read council agendas yet.</p>')
    return page(data, "/", "Makai Acquisitions: who holds Dallas-Fort Worth city contracts and when they end", body,
                {"kind": "home", "records": [r["record_id"] for r, _ in rebids[:10]],
                 "counts": {"agencies": len(data["agencies"]), "contracts": total, "rebids": len(rebids)},
                 "as_of": max(a["as_of"] for a in data["agencies"]), "run_id": checks["run_id"]})


def text_pages(data: dict) -> list[dict]:
    checks, run = data["checks"], data["run"]
    rows = "".join(f'<tr><td class="mono">{esc(k)}</td><td>{esc(v["name"])}</td><td>{esc(v["status"])}</td></tr>'
                   for k, v in sorted(checks["checks"].items(), key=lambda kv: int(kv[0][1:])))
    status = data["status"]
    review = "No review yet."
    if status:
        review = (f'Last review: {long_date(status["since"])}, gate {esc(status.get("gate", ""))}, verdict '
                  f'{esc(status.get("verdict", status.get("status", "")))}. '
                  f'<a href="{REPO_URL}/blob/main/{esc(status.get("review", "reviews/"))}">Read the review</a>.')
    proof = (f'<h1>What was checked, and when</h1>\n<p>Last run: <span class="mono">{esc(run["run_id"])}</span>, checked '
             f'{esc(checks["checked_at"])}, result {esc(checks["result"])}. '
             f'<a href="{REPO_URL}/blob/main/runs/{esc(run["run_id"])}/checks.json">The checks file</a>. '
             f'<a href="{REPO_URL}/blob/main/runs/{esc(run["run_id"])}/manifest.json">The run log</a>. '
             f'<a href="{REPO_URL}/tree/main/raw">The stored source files</a>.</p>\n'
             f'<table class="ledger"><caption>Checks in the last run</caption><thead><tr><th>Check</th><th>What it checks</th>'
             f'<th>Result</th></tr></thead><tbody>{rows}</tbody></table>\n<p>{review}</p>')
    shown = "".join(
        f'<p>{esc(a["name"])}: the list has {a["rows"].get("in", "?")} contract rows, {len(a["records"])} are shown and '
        f'{a["rows"].get("dropped", "?")} are not. ' + " ".join(f"{n}: {esc(reason)}." for reason, n in sorted((a["rows"].get("dropped_by_reason") or {}).items())) + "</p>"
        for a in data["agencies"])
    method = ("<h1>How the records are read and checked</h1>\n"
              "<p>Software and AI do the reading. No person retypes a figure. The software was written by Claude, an AI "
              "model, for Makai Acquisitions. A separate AI session reviews samples against the original files.</p>\n"
              "<ol><li>Once a day a program asks each agency's own site for its public contract list. It obeys robots.txt "
              "and stores the file under its SHA-256 hash.</li>"
              "<li>A parser reads the list row by row and cell by cell. A cell's text is kept line for line as printed. "
              "Two lines are never joined, so a word the list wraps stays wrapped here.</li>"
              "<li>A second program, the verifier, reads the same file with a different PDF reader. It checks each "
              "field against the cell of its own row, each number against its quote, and each row against the count. "
              "If one check fails, the agency's pages stay at their last good date.</li>"
              "<li>Staff names in the list are never read. A row whose supplier is printed as a person's name with no "
              "business name is held back. A row the readers do not agree on is dropped and counted.</li></ol>\n" + shown
              + "<p>A trade label is computed from words in the bid name. An end date is the one printed in the list. "
                "This site reports records. It does not say what to bid.</p>")
    fixed = "".join(
        f'<tr><td class="mono">{esc(c["logged_at"])}</td><td class="mono">{esc(c["record_id"])}</td><td>{esc(c["field"])}</td>'
        f'<td>{lines(c["value_was"])}</td><td class="q">{lines(c["value"])}</td><td>{esc(c["cause"])}</td></tr>' for c in data["corrections"])
    corrections = (f'<h1>How to report an error</h1>\n<p>Open an issue on <a href="{REPO_URL}/issues">the public repository</a> '
                   f'and name the row\'s contract number and what the record shows. Each correction is logged below.</p>\n'
                   f'<table class="ledger"><caption>Corrections to date</caption><thead><tr><th>Logged</th><th>Record</th>'
                   f'<th>Field</th><th>Was</th><th>Now, as printed</th><th>Cause</th></tr></thead><tbody>{fixed}</tbody></table>')
    about = ("<h1>About</h1>\n<p>Rebid Radar is a product of Makai Acquisitions. It lists who holds city and county "
             "contracts in Dallas-Fort Worth, what each pays and when each ends, read from the agencies' own public "
             f"records. It is free to read. {NOTICE}</p>")
    index = [("/agencies/", "Agencies", "<h1>Agencies</h1>\n" + links([(f'/agencies/{a["slug"]}/', a["name"]) for a in data["agencies"]])
              + (f'<p>Not read yet: {esc(", ".join(data["waiting"]))}.</p>' if data["waiting"] else ""))]
    out = [page(data, path, title, body, {"kind": "text", "records": [], "counts": {}, "as_of": None, "run_id": None})
           for path, title, body in index + [("/proof/", "What was checked, and when", proof),
                                             ("/method/", "How the records are read and checked", method),
                                             ("/corrections/", "How to report an error", corrections),
                                             ("/about/", "About Makai Acquisitions and Rebid Radar", about)]]
    return out


def build(root: Path, out: Path) -> dict:
    data = load(root)
    rebids = rebid_rows(data)
    trade_pages = []
    for trade in data["trades"]:
        pairs = trade_rows(data, trade["slug"])
        if len(pairs) >= TRADE_MIN_ROWS:
            trade_pages.append(dict(trade_page(data, trade, pairs), name=trade["name"]))
    trades_index = page(data, "/trades/", "Trades", "<h1>Trades</h1>\n" + links([(p["path"], p["name"]) for p in trade_pages])
                        + f"<p>A trade has a page once {TRADE_MIN_ROWS} rows match it.</p>",
                        {"kind": "text", "records": [], "counts": {}, "as_of": None, "run_id": None})
    pages = ([home_page(data, trade_pages, rebids)] + [agency_page(data, a) for a in data["agencies"]] + trade_pages
             + [trades_index, rebid_page(data, rebids)] + text_pages(data))

    if out.exists():
        shutil.rmtree(out)
    for item in pages:
        target = out / item["path"].strip("/") / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(item["html"], encoding="utf-8")
    shutil.copy(Path(__file__).parent / "style.css", out / "style.css")
    newest = max(a["as_of"] for a in data["agencies"])
    (out / "robots.txt").write_text("".join(f"User-agent: {bot}\nAllow: /\n\n" for bot in BOTS)
                                    + f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n", encoding="utf-8")
    (out / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"<url><loc>{SITE_URL}{p['path']}</loc><lastmod>{p['as_of'] or newest}</lastmod></url>\n" for p in pages)
        + "</urlset>\n", encoding="utf-8")
    (out / "llms.txt").write_text(
        f"# Makai Acquisitions: Rebid Radar\n\n> {WORKING_LINE} Read from the agencies' own public records. {NOTICE}\n\n"
        + "".join(f"- [{p['html'].split('<title>')[1].split('</title>')[0]}]({SITE_URL}{p['path']})\n" for p in pages),
        encoding="utf-8")
    manifest = {"run_id": data["checks"]["run_id"], "pages": [{k: v for k, v in p.items() if k not in ("html", "match")} for p in pages]}
    (out / "site-manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--out", default="public")
    args = parser.parse_args(argv)
    manifest = build(Path(args.root).resolve(), Path(args.out).resolve())
    print(f"built {len(manifest['pages'])} pages from run {manifest['run_id']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
