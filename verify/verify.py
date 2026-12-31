"""Verifier. Proves each staged record against the stored files, then publishes the sources that passed.

Usage: python -m verify.verify --run-id ID [--root .]

Reads files only: runs/<run_id>/manifest.json, data/staging/, raw/, text/ and config/.
Writes runs/<run_id>/checks.json, and data/records/<source_id>.jsonl for each source that passed every check.
A source that fails any check is not written, so its last good records stay in place.
Exit code 0 means every staged source passed. 1 means at least one source failed or could not be checked.

This package imports nothing from pipeline/. It has its own code to read the source file cell by cell
(verify/gridread.py, with a PDF reader the pipeline does not use), to find a quote in the stored text, and to
turn a quote into a number or a date. tests/test_verify.py fails if that changes.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml

from verify import gridread

BUILT = ("V1", "V2", "V3", "V4", "V5")
AFTER_BUILD = ("V6", "V7", "V8", "V9", "V10", "V11")  # verify/site.py runs these and writes site-checks.json
NAMES = {
    "V1": "Source stored", "V2": "Quote exists", "V3": "Number matches quote", "V4": "No bare values",
    "V5": "Rows reconcile", "V6": "Page fidelity", "V7": "Freshness", "V8": "Site rules", "V9": "Log complete",
    "V10": "Style lint", "V11": "Image provenance",
}
META = ("record_id", "source_id", "agency", "action", "row", "source_url", "source_sha256", "source_path",
        "fetched_at", "run_id", "method", "parser", "verified")
COMPUTED = ("trade",)
EMPTY_CELL_MARKS = gridread.EMPTY_CELL_MARKS
DROP_KEYS = {"page", "row", "reason", "hint", "source_sha256"}  # all a drop entry may hold (R16)
LISTED = 50  # failures listed per check and source. The count is always exact.


class Report:
    """Failures for one source, by check."""

    def __init__(self) -> None:
        self.failed: dict[str, list[dict]] = {check: [] for check in BUILT}

    def fail(self, check: str, why: str, record_id: str | None = None, field: str | None = None,
             file: str | None = None) -> None:
        item = {"why": why}
        if record_id is not None:
            item["record_id"] = record_id
        if field is not None:
            item["field"] = field
        if file is not None:
            item["file"] = file
        self.failed[check].append(item)

    def as_dict(self) -> dict:
        out = {}
        for check in BUILT:
            items = self.failed[check]
            out[check] = {"name": NAMES[check], "status": "fail" if items else "pass", "failed_count": len(items),
                          "failed": items[:LISTED]}
        return out

    @property
    def passed(self) -> bool:
        return not any(self.failed.values())


# -- reading files ----------------------------------------------------------------

def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def squeeze(text: str) -> str:
    """Runs of white space become one space. Used on one line at a time, and for the trade label's input."""
    return re.sub(r"\s+", " ", text).strip()


def bare(text) -> str:
    """The text with all white space removed."""
    return "".join(str(text).split())


def is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


class StoredText:
    """Page text as stored under text/<source_id>/<sha256>/, read once per page."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self._pages: dict[tuple[str, int], list[str] | None] = {}

    def lines(self, text_dir: str, page: int) -> list[str] | None:
        key = (text_dir, page)
        if key not in self._pages:
            path = self.root / text_dir / f"page-{page:04d}.txt"
            self._pages[key] = ([squeeze(line) for line in path.read_text(encoding="utf-8").split("\n")]
                                if path.is_file() else None)
        return self._pages[key]


def holds_words(line: str, fragment: str) -> bool:
    """True when the fragment is on the line as whole words."""
    return bool(fragment) and f" {fragment} " in f" {line} "


def quote_lines(quote) -> list[str] | None:
    """The quote's lines, or None when it is not written line for line with single spaces."""
    if not isinstance(quote, str) or not quote:
        return None
    lines = quote.split("\n")
    if any(not line or line != squeeze(line) for line in lines):
        return None
    return lines


# -- rules: this file's own reading of a quote ----------------------------------------

def usd(quote: str) -> Decimal | None:
    if not quote.startswith("$"):
        return None
    whole, dot, cents = quote[1:].partition(".")
    if dot and not (len(cents) == 2 and cents.isdigit()):
        return None
    groups = whole.split(",")
    if not all(group.isdigit() and group.isascii() for group in groups):
        return None
    if len(groups) > 1 and not (1 <= len(groups[0]) <= 3 and all(len(group) == 3 for group in groups[1:])):
        return None
    return Decimal("".join(groups) + (dot + cents if dot else ""))


def _date(year: str, month: str, day: str) -> str | None:
    try:
        return datetime.date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


def _digits(parts: list[str], sizes: list[tuple[int, int]]) -> bool:
    return len(parts) == len(sizes) and all(
        part.isdigit() and part.isascii() and low <= len(part) <= high for part, (low, high) in zip(parts, sizes))


def m_d_yy(quote: str) -> str | None:
    parts = quote.split(" ")
    if not _digits(parts, [(1, 2), (1, 2), (2, 2)]):
        return None
    return _date("20" + parts[2], parts[0], parts[1])


def m_d_yyyy(quote: str) -> str | None:
    parts = quote.split("/")
    if not _digits(parts, [(1, 2), (1, 2), (4, 4)]):
        return None
    return _date(parts[2], parts[0], parts[1])


def value_matches(rule: str, quote: str, value) -> str | None:
    """None when the value is what the quote says under the rule. Otherwise the reason."""
    if rule == "TEXT":
        # The value is the quote, line breaks kept. A wrap can fall inside a word, so nothing joins two lines.
        return None if isinstance(value, str) and value == quote else "the value is not the quote, line for line"
    if rule == "USD":
        read = usd(quote)
        if read is None:
            return None if value is None else "the quote is not a dollar amount, so the value must be empty"
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return "the quote is a dollar amount and the value is not a number"
        try:
            return None if Decimal(repr(value)) == read else "the value is not the quote's amount"
        except InvalidOperation:
            return "the value is not a number"
    if rule in ("M D YY", "M/D/YYYY"):
        read = m_d_yy(quote) if rule == "M D YY" else m_d_yyyy(quote)
        if read is None:
            return None if value is None else "the quote is not a date under this rule, so the value must be empty"
        return None if value == read else "the value is not the quote's date"
    return f"no rule named {rule}"


def trade_slugs(bid_name: str, trades: list[dict]) -> tuple[list[str], dict]:
    """This file's own trade match: a slug for each trade with a match word in the bid name as whole words."""
    lowered = re.sub(r"[^a-z0-9]+", " ", bid_name.lower()).split()
    found, matched = [], {}
    for trade in trades:
        for phrase in trade["match"]:
            wanted = re.sub(r"[^a-z0-9]+", " ", phrase.lower()).split()
            if any(lowered[i:i + len(wanted)] == wanted for i in range(len(lowered) - len(wanted) + 1)):
                found.append(trade["slug"])
                matched[trade["slug"]] = phrase
                break
    return found, matched


def is_quoted(field) -> bool:
    return isinstance(field, dict) and "quote" in field


def expected_id(prefix: str, record: dict) -> str:
    """This file's own record ID: prefix, contract number, and a hash of number, vendor and bid name with all
    white space removed."""
    def printed(name: str) -> str:
        field = record.get(name)
        return bare(field["quote"]) if is_quoted(field) and isinstance(field["quote"], str) else ""

    number = printed("contract_number")
    slug = "-".join(part for part in re.split(r"[^A-Za-z0-9]+", number) if part) or "none"
    digest = hashlib.sha256(f"{number}|{printed('vendor')}|{printed('bid_name')}".encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{slug}-{digest}"


def parts_of_rows(rows: dict[tuple[int, int], list], filled: list[int]) -> set[tuple[int, int]]:
    """The rows that are no whole contract row (SPEC R17): one with a cell empty that every row fills, and the row it
    meets across a page break. rows: this file's own reading, in the order of the list. filled: those cells' places."""
    places = list(rows)
    lacking = {place for place in places if any(" ".join(rows[place][at]) in ("", *EMPTY_CELL_MARKS) for at in filled)}
    across = [pair for pair in zip(places, places[1:]) if pair[0][0] != pair[1][0]]
    return lacking | {place for pair in across if lacking & set(pair) for place in pair}


# -- the checks ---------------------------------------------------------------------

def check_source(root: Path, source: dict, register: dict, trades: list[dict],
                 listed: dict | None) -> tuple[Report, list[dict]]:
    """listed: this source's entry in config/sources.yaml. The link and the agency are held to it, not to the run log."""
    report = Report()
    source_id = source["id"]
    listed = listed or {}
    if source.get("agency") != listed.get("agency"):
        report.fail("V4", "the run log's agency is not the one config/sources.yaml gives this source")
    columns = register["columns"]
    names = [column["name"] for column in columns]
    spans = [int(column.get("grid_columns", 1)) for column in columns]
    field_rules = {c["field"]: c.get("rule", "TEXT") for c in columns if c.get("field")}
    held = {bare(item["contract_number"]): str(item["reason"]) for item in register.get("withhold") or []}
    number_at = next((i for i, c in enumerate(columns) if c.get("field") == "contract_number"), None)
    filled = [i for i, c in enumerate(columns) if c.get("always_filled")]

    # The staged file is the one the run logged.
    staged = root / source["records_file"]
    if not staged.is_file():
        report.fail("V5", "the staged record file is missing", file=source["records_file"])
        return report, []
    if file_sha256(staged) != source.get("records_sha256"):
        report.fail("V5", "the staged record file is not the one the run logged", file=source["records_file"])
    records = []
    for number, line in enumerate(staged.read_text(encoding="utf-8").split("\n"), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except ValueError:
            report.fail("V4", f"line {number} of the staged file is not JSON", file=source["records_file"])
            continue
        if not isinstance(record, dict) or not isinstance(record.get("record_id"), str):
            report.fail("V4", f"line {number} of the staged file has no record_id", file=source["records_file"])
            continue
        records.append(record)

    # V1. Each source file exists and its hash matches the manifest.
    documents, first_seen = {}, {}
    index = root / "raw" / "index.jsonl"
    if index.is_file():
        for line in index.read_text(encoding="utf-8").split("\n"):
            if line.strip():
                entry = json.loads(line)
                first_seen.setdefault((entry.get("source_id"), entry.get("sha256")), entry)
    for document in source.get("documents", []):
        path, sha = document.get("stored_path"), document.get("sha256")
        if not path or not sha:
            report.fail("V1", "the manifest names no stored file for a source document")
            continue
        full = root / path
        if not full.is_file():
            report.fail("V1", "the source file is missing", file=path)
        elif file_sha256(full) != sha:
            report.fail("V1", "the source file's hash is not the manifest's", file=path)
        elif full.stem != sha:
            report.fail("V1", "the source file is not stored under its hash", file=path)
        else:
            documents[sha] = document

    # This file's own reading of each source file, cell by cell.
    grids = {}
    for sha, document in documents.items():
        try:
            grids[sha] = gridread.read_list(root / document["stored_path"], names, spans)
        except Exception as exc:
            report.fail("V2", f"the verifier could not read the file's table: {type(exc).__name__}: {exc}"[:200],
                        file=document["stored_path"])

    parts = {sha: parts_of_rows(grid["rows"], filled) for sha, grid in grids.items()}

    text = StoredText(root)
    seen_ids: set[str] = set()
    used_rows: set[tuple] = set()

    for record in records:
        rid = record["record_id"]

        # V5. One record per ID.
        if rid in seen_ids:
            report.fail("V5", "two records share this ID", rid)
        seen_ids.add(rid)

        # V4. Nothing bare: a field has a quote, or is labeled computed with its inputs.
        for key in META:
            if key not in record:
                report.fail("V4", f"the record has no {key}", rid)
        if record.get("source_id") != source_id:
            report.fail("V4", "the record names another source", rid, "source_id")
        if record.get("agency") != listed.get("agency"):
            report.fail("V4", "the agency is not the one config/sources.yaml gives this source", rid, "agency")
        if record.get("action") != register.get("action"):
            report.fail("V4", "the action is not the one set for this list", rid, "action")
        if record.get("method") != "parser" or record.get("parser") != register.get("parser"):
            report.fail("V4", "the method or parser is not the one set for this list", rid, "method")
        if record.get("verified") is not False:
            report.fail("V4", "a staged record must not call itself verified", rid, "verified")
        if not is_quoted(record.get("vendor")):
            report.fail("V4", "the record has no quoted vendor", rid, "vendor")
        row = record.get("row")
        row_ok = (isinstance(row, dict) and set(row) == {"page", "row"} and is_int(row["page"]) and is_int(row["row"]))
        if not row_ok:
            report.fail("V4", "the record does not say which page and row it comes from", rid, "row")

        quoted = {}
        for key, field in record.items():
            if key in META:
                continue
            if key in COMPUTED:
                inputs = field.get("inputs") if isinstance(field, dict) else None
                if not (isinstance(field, dict) and field.get("computed") is True and "quote" not in field
                        and isinstance(inputs, list) and inputs and field.get("rule")):
                    report.fail("V4", "a computed field must say computed, name its rule and list its inputs", rid, key)
                elif any(not is_quoted(record.get(name)) for name in inputs):
                    report.fail("V4", "a computed field lists an input the record does not quote", rid, key)
                continue
            if key not in field_rules:
                report.fail("V4", "this field is not a column the list is read for", rid, key)
                continue
            if not (isinstance(field, dict) and isinstance(field.get("quote"), str) and field["quote"].strip()
                    and "value" in field and "page" in field and "rule" in field):
                report.fail("V4", "the field has no quote, page or rule", rid, key)
                continue
            if set(field) - {"value", "quote", "page", "rule"} - ({"basis"} if key == "amount" else set()):
                report.fail("V4", "the field carries a key the checks do not cover", rid, key)
                continue
            if squeeze(field["quote"]) in EMPTY_CELL_MARKS:
                report.fail("V4", "a mark for an empty cell is not a value", rid, key)
                continue
            quoted[key] = field
        if is_quoted(record.get("amount")) and record["amount"].get("basis") != register.get("amount_basis"):
            report.fail("V4", "the amount does not say what it covers", rid, "amount")
        if is_quoted(record.get("bid_name")) and isinstance(record["bid_name"]["quote"], str):
            found, matched = trade_slugs(squeeze(record["bid_name"]["quote"]), trades)
            label = {"value": found, "computed": True, "inputs": ["bid_name"], "rule": "MATCH WORDS", "matched": matched}
            if record.get("trade") != label:
                report.fail("V4", "the trade label is not what the match words give for the quoted bid name", rid, "trade")
        number = record.get("contract_number")
        if is_quoted(number) and isinstance(number["quote"], str) and bare(number["quote"]) in held:
            report.fail("V4", "the record carries a contract number on the hold-back list", rid, "contract_number")
        if rid != expected_id(str(register.get("record_prefix")), record):
            report.fail("V4", "the record ID is not the one its contract number, vendor and bid name give", rid,
                        "record_id")

        # V1. The record points at a stored source file, and says when that file was first fetched.
        document = documents.get(record.get("source_sha256"))
        if document is None:
            report.fail("V1", "the record's source hash is not a stored file of this run", rid)
            continue
        sha = document["sha256"]
        if record.get("source_path") != document["stored_path"] or record.get("source_url") != document.get("url"):
            report.fail("V1", "the record's source path or link is not the manifest's", rid)
        if record.get("source_url") not in (listed.get("urls") or []):
            report.fail("V1", "the record's link is not one config/sources.yaml lists for this source", rid)
        first = first_seen.get((source_id, sha))
        if first is None or record.get("fetched_at") != first.get("fetched_at") or record.get("run_id") != first.get("run_id"):
            report.fail("V1", "the fetch time or run is not the first fetch of this file in raw/index.jsonl", rid)

        # V2. Each line of each quote is on the stated page of the stored text.
        text_dir = (document.get("text") or {}).get("text_dir") or f"text/{source_id}/{sha}"
        for key, field in quoted.items():
            lines = quote_lines(field["quote"])
            if lines is None:
                report.fail("V2", "the quote is not written line for line", rid, key)
                continue
            if not row_ok or field["page"] != row["page"]:
                report.fail("V2", "the field is not on its row's page", rid, key)
                continue
            stored = text.lines(text_dir, row["page"])
            if stored is None:
                report.fail("V2", "there is no stored text for the stated page", rid, key)
                continue
            for line in lines:
                if not any(holds_words(stored_line, line) for stored_line in stored):
                    report.fail("V2", f"a line of the quote is not on page {row['page']} of the stored text", rid, key)
                    break

        # V2, cell by cell. In this file's own reading of the source, every cell of the record's row that the
        # list is read for equals the record's quote, line for line. A cell the record leaves out is empty.
        grid = grids.get(sha)
        if grid is not None and row_ok:
            place = (sha, row["page"], row["row"])
            cells = grid["rows"].get((row["page"], row["row"]))
            if cells is None:
                report.fail("V2", f"the file has no contract row {row['row']} on page {row['page']}", rid)
            else:
                if place in used_rows:
                    report.fail("V5", "two records come from the same row", rid)
                used_rows.add(place)
                if place[1:] in parts[sha]:
                    report.fail("V5", "the row is part of a contract row that a page break cuts in two", rid)
                if place[1:] in grid["runs_over"]:
                    report.fail("V2", "a text in this row runs past the edge of its cell", rid)
                for column, cell in zip(columns, cells):
                    name = column.get("field")
                    if name is None:
                        continue
                    if name in quoted:
                        if cell != quoted[name]["quote"].split("\n"):
                            report.fail("V2", "the cell does not read as the quote, line for line", rid, name)
                    elif name in record:
                        continue  # already failed V4
                    elif cell and " ".join(cell) not in EMPTY_CELL_MARKS:
                        report.fail("V2", "the record leaves out a cell that the file fills", rid, name)

        # V3. The value is what the quote says under the rule set for the column.
        for key, field in quoted.items():
            if field["rule"] != field_rules[key]:
                report.fail("V3", f"the rule is not the one set for this column ({field_rules[key]})", rid, key)
                continue
            why = value_matches(field["rule"], field["quote"], field["value"])
            if why:
                report.fail("V3", why, rid, key)

    # V5. Rows in equal rows staged plus rows dropped, each drop with a reason.
    rows = source.get("rows") or {}
    drops = rows.get("drops")
    if not all(is_int(rows.get(key)) for key in ("in", "emitted", "dropped")) or not isinstance(drops, list):
        report.fail("V5", "the manifest does not give rows in, staged and dropped")
    else:
        if rows["in"] != rows["emitted"] + rows["dropped"]:
            report.fail("V5", f"rows in ({rows['in']}) are not rows staged ({rows['emitted']}) plus rows dropped "
                              f"({rows['dropped']})")
        if len(drops) != rows["dropped"] or sum((rows.get("dropped_by_reason") or {}).values()) != rows["dropped"]:
            report.fail("V5", "the list of dropped rows does not match the dropped count")
        if any(not (isinstance(d, dict) and isinstance(d.get("reason"), str) and d["reason"].strip()) for d in drops):
            report.fail("V5", "a dropped row has no reason")
        if len(records) != rows["emitted"]:
            report.fail("V5", f"the staged file holds {len(records)} records and the manifest says {rows['emitted']}")
        # Every contract row this file finds in the source is one record or one dropped row.
        if documents and len(grids) == len(documents):
            found = {(sha, page, number) for sha, grid in grids.items() for page, number in grid["rows"]}
            if len(found) != rows["in"]:
                report.fail("V5", f"the verifier finds {len(found)} contract rows in the source and the manifest says "
                                  f"{rows['in']}")
            sections = sum(grid["section_rows"] for grid in grids.values())
            if rows.get("section_rows") != sections:
                report.fail("V5", f"the verifier finds {sections} section rows and the manifest says "
                                  f"{rows.get('section_rows')}")
            dropped_rows, unread = set(), 0
            for drop in drops:
                place = (drop.get("source_sha256"), drop.get("page"), drop.get("row")) if isinstance(drop, dict) else None
                if place is None or place not in found:
                    report.fail("V5", "a dropped row does not name a contract row of the source")
                    continue
                if place in dropped_rows or place in used_rows:
                    report.fail("V5", "a dropped row is also a record or is dropped twice")
                    continue
                dropped_rows.add(place)
                if set(drop) != DROP_KEYS:
                    report.fail("V5", "a dropped row is logged with a key the checks do not cover, or without one")
                reason = drop.get("reason") if isinstance(drop.get("reason"), str) else ""
                # The row's contract number, as this file reads the cell. Two readers can put a space in different places.
                cells = grids[place[0]]["rows"][place[1:]]
                number = bare("".join(cells[number_at])) if number_at is not None else ""
                if bare(drop.get("hint")) != number:
                    report.fail("V5", "a dropped row is logged with more than its contract number")
                if number in held:  # on the list: the list's reason, whatever the log calls it
                    if reason != f"held back: {held[number]}":
                        report.fail("V5", "a row on the hold-back list is logged under another reason")
                elif reason.startswith("held back"):
                    report.fail("V5", "a row is logged as held back and the hold-back list does not name it")
                else:
                    unread += 1
            unread_max = int(register.get("dropped_rows_max", 0))
            if unread > unread_max:
                report.fail("V5", f"{unread} rows were dropped for a reason other than the hold-back list. "
                                  f"The list allows {unread_max}")
            missing = found - used_rows - dropped_rows
            if missing:
                page, number = sorted((page, number) for _, page, number in missing)[0]
                report.fail("V5", f"{len(missing)} contract rows of the source are neither a record nor a dropped row. "
                                  f"First: page {page}, row {number}")
    return report, records


# -- the run ------------------------------------------------------------------------

def publish(root: Path, source_id: str, records: list[dict]) -> dict:
    """Writes the verified records. This is the only code that sets verified, and the only writer of data/records/."""
    body = "".join(json.dumps({**record, "verified": True}, ensure_ascii=False) + "\n" for record in records)
    path = root / "data" / "records" / f"{source_id}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    changed = not path.is_file() or path.read_text(encoding="utf-8") != body
    if changed:
        path.write_text(body, encoding="utf-8")
    return {"path": path.relative_to(root).as_posix(), "sha256": file_sha256(path), "records": len(records),
            "changed": changed}


def log_event(root: Path, run_id: str, step: str, event: str, **detail) -> None:
    line = {"ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "run_id": run_id,
            "step": step, "event": event}
    if detail:
        line["detail"] = detail
    with open(root / "runs" / run_id / "events.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps(line, sort_keys=True) + "\n")


def verify_run(root: Path, run_id: str, write: bool = True) -> dict:
    root = Path(root).resolve()
    run_dir = root / "runs" / run_id
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    out_path = run_dir / "checks.json"
    if write and out_path.exists():
        raise FileExistsError(f"{out_path} already written; run logs are append-only")
    registers = {r["source_id"]: r for r in
                 yaml.safe_load((root / "config" / "registers.yaml").read_text(encoding="utf-8"))["registers"]}
    trades = yaml.safe_load((root / "config" / "trades.yaml").read_text(encoding="utf-8"))["trades"]
    listed = {s["id"]: s for s in
              yaml.safe_load((root / "config" / "sources.yaml").read_text(encoding="utf-8"))["sources"]}
    if write:
        log_event(root, run_id, "verify", "start")

    sources, totals = [], {check: {"failed_count": 0, "sources_failed": []} for check in BUILT}
    for source in manifest.get("sources", []):
        entry = {"id": source["id"], "agency": source.get("agency")}
        state = source.get("state")
        if state == "no parser yet":
            entry.update({"verdict": "not checked", "reason": state})
        elif state != "staged" or source["id"] not in registers:
            reason = state if state != "staged" else "no layout is set for this source"
            entry.update({"verdict": "held", "reason": reason + (f": {source['error']}" if source.get("error") else "")})
        else:
            report, records = check_source(root, source, registers[source["id"]], trades, listed.get(source["id"]))
            entry["records_checked"] = len(records)
            entry["checks"] = report.as_dict()
            for check in BUILT:
                if report.failed[check]:
                    totals[check]["failed_count"] += len(report.failed[check])
                    totals[check]["sources_failed"].append(source["id"])
            if report.passed:
                entry["verdict"] = "pass"
                entry["published"] = publish(root, source["id"], records) if write else None
            else:
                entry.update({"verdict": "held", "reason": "failed " + ", ".join(c for c in BUILT if report.failed[c])})
        sources.append(entry)

    checked = [s for s in sources if s["verdict"] != "not checked"]
    result = "pass" if checked and all(s["verdict"] == "pass" for s in checked) else "fail"
    checks = {}
    for check in BUILT:
        ran = any("checks" in s for s in sources)
        status = "fail" if totals[check]["sources_failed"] else ("pass" if ran else "not run")
        checks[check] = {"name": NAMES[check], "status": status, **totals[check]}
    for check in AFTER_BUILD:
        checks[check] = {"name": NAMES[check], "status": "after the build"}
    body = {
        "run_id": run_id,
        "result": result,
        "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "code_commit": manifest.get("code_commit"),
        "manifest_sha256": file_sha256(run_dir / "manifest.json"),
        "checks": checks,
        "sources": sources,
    }
    if write:
        with open(out_path, "x", encoding="utf-8") as handle:
            json.dump(body, handle, indent=2, sort_keys=True)
            handle.write("\n")
        log_event(root, run_id, "verify", "end", status=result)
    return body


def summary(body: dict) -> str:
    lines = [f"## Verifier {body['run_id']}: {body['result'].upper()}", "", "| Source | Verdict | Records | Detail |",
             "|---|---|---|---|"]
    for source in body["sources"]:
        lines.append(f"| {source['id']} | {source['verdict']} | {source.get('records_checked', '')} | "
                     f"{source.get('reason', '')} |")
    lines += ["", "| Check | Status | Failures |", "|---|---|---|"]
    for check, entry in body["checks"].items():
        lines.append(f"| {check} {entry['name']} | {entry['status']} | {entry.get('failed_count', '')} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    import os

    parser = argparse.ArgumentParser(description="Rebid Radar verifier")
    parser.add_argument("--root", default=".")
    parser.add_argument("--run-id", required=True)
    args = parser.parse_args(argv)
    body = verify_run(Path(args.root), args.run_id)
    text = summary(body)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
            handle.write(text)
    return 0 if body["result"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
