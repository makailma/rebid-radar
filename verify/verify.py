"""Verifier. Proves each staged record against the stored files, then publishes the sources that passed.

Usage: python -m verify.verify --run-id ID [--root .]

Reads files only: runs/<run_id>/manifest.json, data/staging/, raw/, text/ and config/.
Writes runs/<run_id>/checks.json, and data/records/<source_id>.jsonl for each source that passed every check.
A source that fails any check is not written, so its last good records stay in place.
Exit code 0 means every staged source passed. 1 means at least one source failed or could not be checked.

This file imports nothing from pipeline/. It has its own code to read text, find a quote, read a PDF a
second time, and turn a quote into a number or a date. tests/test_verify.py fails if that changes.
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
from pypdf import PdfReader

BUILT = ("V1", "V2", "V3", "V4", "V5")
NOT_BUILT = ("V6", "V7", "V8", "V9", "V10", "V11")
NAMES = {
    "V1": "Source stored", "V2": "Quote exists", "V3": "Number matches quote", "V4": "No bare values",
    "V5": "Rows reconcile", "V6": "Page fidelity", "V7": "Freshness", "V8": "Site rules", "V9": "Log complete",
    "V10": "Style lint", "V11": "Image provenance",
}
META = ("record_id", "source_id", "agency", "action", "row", "source_url", "source_sha256", "source_path",
        "fetched_at", "run_id", "method", "parser", "verified")
COMPUTED = ("trade",)
EMPTY_CELL_MARKS = ("-", "$-", "(-)")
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
    """The one normalization V2 allows: runs of spaces and line breaks become one space."""
    return re.sub(r"\s+", " ", text).strip()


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


def second_reading(pdf_path: Path) -> list[list[str]]:
    """Words of each page in the order the file holds them, read with pypdf. Empty-cell marks are left out."""
    pages = []
    for page in PdfReader(str(pdf_path)).pages:
        pages.append([word for word in (page.extract_text() or "").split() if word not in EMPTY_CELL_MARKS])
    return pages


def cell_words(quote: str) -> list[str]:
    return [word for word in quote.split() if word not in EMPTY_CELL_MARKS]


def run_found(page_words: list[str], segments: list, max_gap: int) -> bool:
    """True when the segments appear in order as one run. A segment is a list of words, or None for a gap of
    0 to max_gap words (the unread columns)."""
    def follows(position: int, index: int) -> bool:
        if index == len(segments):
            return True
        segment = segments[index]
        if segment is None:
            return any(follows(position + skip, index + 1) for skip in range(max_gap + 1))
        end = position + len(segment)
        return page_words[position:end] == segment and follows(end, index + 1)

    first = segments[0]
    if first is None:
        return False
    return any(page_words[start] == first[0] and follows(start, 0) for start in range(len(page_words)))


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
        return None if isinstance(value, str) and value == squeeze(quote) else "the value is not the quoted text"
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


# -- the checks ---------------------------------------------------------------------

def is_quoted(field) -> bool:
    return isinstance(field, dict) and "quote" in field


def check_source(root: Path, source: dict, register: dict, trades: list[dict]) -> tuple[Report, list[dict]]:
    report = Report()
    source_id = source["id"]
    columns = register["columns"]
    field_rules = {c["field"]: c.get("rule", "TEXT") for c in columns if c.get("field")}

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
    readings = {}
    for sha, document in documents.items():
        try:
            readings[sha] = second_reading(root / document["stored_path"])
        except Exception as exc:
            report.fail("V2", f"the second reader could not open the source file: {type(exc).__name__}",
                        file=document["stored_path"])

    text = StoredText(root)
    max_gap = int(register.get("unread_max_words", 0))
    seen_ids: set[str] = set()
    seen_rows: set[tuple] = set()

    for record in records:
        rid = record["record_id"]

        # V5. One record per row and per ID.
        if rid in seen_ids:
            report.fail("V5", "two records share this ID", rid)
        seen_ids.add(rid)

        # V4. Nothing bare: a field has a quote, or is labeled computed with its inputs.
        for key in META:
            if key not in record:
                report.fail("V4", f"the record has no {key}", rid)
        if record.get("source_id") != source_id:
            report.fail("V4", "the record names another source", rid, "source_id")
        if record.get("agency") != source.get("agency"):
            report.fail("V4", "the agency is not the source's agency", rid, "agency")
        if record.get("action") != register.get("action"):
            report.fail("V4", "the action is not the one set for this list", rid, "action")
        if record.get("method") != "parser" or record.get("parser") != register.get("parser"):
            report.fail("V4", "the method or parser is not the one set for this list", rid, "method")
        if record.get("verified") is not False:
            report.fail("V4", "a staged record must not call itself verified", rid, "verified")
        if not is_quoted(record.get("vendor")):
            report.fail("V4", "the record has no quoted vendor", rid, "vendor")
        row = record.get("row")
        row_ok = (isinstance(row, dict) and isinstance(row.get("page"), int) and isinstance(row.get("line"), int)
                  and not isinstance(row.get("page"), bool))
        if not row_ok:
            report.fail("V4", "the record does not say which page and line its row is on", rid, "row")
        else:
            place = (record.get("source_sha256"), row["page"], row["line"])
            if place in seen_rows:
                report.fail("V5", "two records come from the same row", rid)
            seen_rows.add(place)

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
                    and "value" in field and "page" in field and "lines" in field and "rule" in field):
                report.fail("V4", "the field has no quote, page, lines or rule", rid, key)
                continue
            quoted[key] = field
        if is_quoted(record.get("amount")) and record["amount"].get("basis") != register.get("amount_basis"):
            report.fail("V4", "the amount does not say what it covers", rid, "amount")
        if "trade" in record and isinstance(record["trade"], dict) and is_quoted(record.get("bid_name")):
            found, matched = trade_slugs(squeeze(record["bid_name"]["quote"]), trades)
            if record["trade"].get("value") != found or record["trade"].get("matched") != matched:
                report.fail("V4", "the trade label is not what the match words give for the quoted bid name", rid, "trade")

        # V1. The record points at a stored source file, and says when that file was first fetched.
        document = documents.get(record.get("source_sha256"))
        if document is None:
            report.fail("V1", "the record's source hash is not a stored file of this run", rid)
            continue
        if record.get("source_path") != document["stored_path"] or record.get("source_url") != document.get("url"):
            report.fail("V1", "the record's source path or link is not the manifest's", rid)
        first = first_seen.get((source_id, document["sha256"]))
        if first is None or record.get("fetched_at") != first.get("fetched_at") or record.get("run_id") != first.get("run_id"):
            report.fail("V1", "the fetch time or run is not the first fetch of this file in raw/index.jsonl", rid)

        # V2. Each quote is on its stated page and lines of the stored text.
        text_dir = (document.get("text") or {}).get("text_dir") or f"text/{source_id}/{document['sha256']}"
        for key, field in quoted.items():
            page, lines = field["page"], field["lines"]
            fragments = field["quote"].split("\n")
            if not row_ok or page != row["page"]:
                report.fail("V2", "the field is not on its row's page", rid, key)
                continue
            if not (isinstance(lines, list) and len(lines) == len(fragments)
                    and all(isinstance(n, int) and not isinstance(n, bool) for n in lines)
                    and all(b > a for a, b in zip(lines, lines[1:]))):
                report.fail("V2", "the field does not give one line number for each line of its quote", rid, key)
                continue
            stored = text.lines(text_dir, page) if isinstance(page, int) and not isinstance(page, bool) else None
            if stored is None:
                report.fail("V2", "there is no stored text for the stated page", rid, key)
                continue
            for fragment, number in zip(fragments, lines):
                if fragment != squeeze(fragment) or not (1 <= number <= len(stored)) \
                        or not holds_words(stored[number - 1], fragment):
                    report.fail("V2", f"the quote is not on page {page}, line {number} of the stored text", rid, key)
                    break

        # V2, second reading. A different PDF reader shows the row's cells as one run, in column order.
        reading = readings.get(document["sha256"])
        if reading is not None and row_ok:
            segments, gap = [], False
            for column in columns:
                name = column.get("field")
                if name is None:
                    gap = True
                    continue
                if name in quoted:
                    cell = cell_words(quoted[name]["quote"])
                    if cell:
                        if gap and segments:
                            segments.append(None)
                        gap = False
                        segments.append(cell)
            on_page = 1 <= row["page"] <= len(reading)
            if not segments or not on_page or not run_found(reading[row["page"] - 1], segments, max_gap):
                report.fail("V2", "a second reading of the file does not show this row's cells in order", rid)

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
    if not all(isinstance(rows.get(key), int) for key in ("in", "emitted", "dropped")) or not isinstance(drops, list):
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
        # This file's own count of rows in the source, from the second reading.
        marker = register.get("row_marker")
        if marker and len(readings) == len(documents) and documents:
            counted = sum(len(re.findall(marker, " " + " ".join(words) + " "))
                          for reading in readings.values() for words in reading)
            if counted != rows["in"]:
                report.fail("V5", f"the verifier counts {counted} rows in the source and the manifest says {rows['in']}")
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


def log_event(root: Path, run_id: str, event: str, **detail) -> None:
    line = {"ts": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "run_id": run_id,
            "step": "verify", "event": event}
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
    if write:
        log_event(root, run_id, "start")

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
            report, records = check_source(root, source, registers[source["id"]], trades)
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
    for check in NOT_BUILT:
        checks[check] = {"name": NAMES[check], "status": "not built"}
    body = {
        "run_id": run_id,
        "result": result,
        "checked_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "code_commit": manifest.get("code_commit"),
        "checks": checks,
        "sources": sources,
    }
    if write:
        with open(out_path, "x", encoding="utf-8") as handle:
            json.dump(body, handle, indent=2, sort_keys=True)
            handle.write("\n")
        log_event(root, run_id, "end", status=result)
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
