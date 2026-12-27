"""Parse step for structured contract lists (registers). Rule-based. No AI.

Each parser reads one stored PDF and the page text stored beside it, and returns candidate records.
A field is never guessed. A cell that cannot be read under its rule is kept as printed, with no value.
A row that cannot be tied to one line of the stored text is dropped, with a reason.

Nothing here decides what is published. verify/verify.py does that, and it shares no code with this file.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pdfplumber

# A cell that holds only one of these is an empty cell. The field is left out of the record.
EMPTY_MARKS = ("-", "$-", "(-)")


class ParseError(Exception):
    """The file no longer looks like the format this parser was written for. The source fails loudly."""


@dataclass
class ParseResult:
    records: list[dict] = field(default_factory=list)
    rows_in: int = 0
    section_rows: int = 0
    dropped: list[dict] = field(default_factory=list)

    def drop(self, page: int, reason: str, hint: str) -> None:
        self.dropped.append({"page": page, "reason": reason, "hint": hint[:80]})

    def dropped_by_reason(self) -> dict[str, int]:
        counts: dict[str, int] = {}
        for item in self.dropped:
            counts[item["reason"]] = counts.get(item["reason"], 0) + 1
        return counts


def norm(text: str) -> str:
    return " ".join(text.split())


# -- rules: quote to value ------------------------------------------------------

USD_RE = re.compile(r"^\$(\d{1,3}(?:,\d{3})+|\d+)(\.\d{2})?$")
M_D_YY_RE = re.compile(r"^(\d{1,2}) (\d{1,2}) (\d{2})$")
MDY4_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def read_usd(quote: str) -> float | None:
    """`$1,019,655.00` to 1019655.0. Every digit is kept. Anything else is not a dollar amount."""
    match = USD_RE.match(quote)
    if not match:
        return None
    return float(match.group(1).replace(",", "") + (match.group(2) or ""))


def _iso(year: int, month: int, day: int) -> str | None:
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def read_m_d_yy(quote: str) -> str | None:
    """`8 31 26` to 2026-08-31. The two-digit year is read as 20YY and nothing else."""
    match = M_D_YY_RE.match(quote)
    return _iso(2000 + int(match.group(3)), int(match.group(1)), int(match.group(2))) if match else None


def read_mdy4(quote: str) -> str | None:
    """`9/2/2025` to 2025-09-02."""
    match = MDY4_RE.match(quote)
    return _iso(int(match.group(3)), int(match.group(1)), int(match.group(2))) if match else None


RULES = {"USD": read_usd, "M D YY": read_m_d_yy, "M/D/YYYY": read_mdy4}


# -- finding a quote in the stored text -----------------------------------------

def on_line(line: str, fragment: str) -> bool:
    """True when the fragment sits on the line as whole words: bounded by spaces or the line's ends."""
    start = 0
    while True:
        index = line.find(fragment, start)
        if index < 0:
            return False
        end = index + len(fragment)
        if (index == 0 or line[index - 1] == " ") and (end == len(line) or line[end] == " "):
            return True
        start = index + 1


def place_fragments(lines: list[str], fragments: list[str], anchor: int, window: int = 5) -> list[int] | None:
    """Line index for each fragment of one cell, top to bottom.

    The list centers a wrapped cell on its row, so the lines are chosen to balance around the anchor line.
    Returns None when the fragments cannot be placed in order near the anchor.
    """
    low, high = max(0, anchor - window), min(len(lines) - 1, anchor + window)
    options = [[i for i in range(low, high + 1) if on_line(lines[i], fragment)] for fragment in fragments]
    if any(not choice for choice in options):
        return None
    best: tuple[tuple[int, int], list[int]] | None = None
    for combo in itertools.product(*options):
        if any(b <= a for a, b in zip(combo, combo[1:])):
            continue
        offsets = [i - anchor for i in combo]
        score = (abs(sum(offsets)), max(abs(o) for o in offsets))
        if best is None or score < best[0]:
            best = (score, list(combo))
    return best[1] if best else None


# -- building fields --------------------------------------------------------------

def text_field(fragments: list[str], page: int, line_indexes: list[int]) -> dict:
    return {
        "value": " ".join(fragments),
        "quote": "\n".join(fragments),
        "page": page,
        "lines": [i + 1 for i in line_indexes],
        "rule": "TEXT",
    }


def ruled_field(quote: str, rule: str, page: int, line_index: int) -> dict:
    """A one-line cell read under a rule. When the rule cannot read it, the value is null and the quote stands."""
    return {"value": RULES[rule](quote), "quote": quote, "page": page, "lines": [line_index + 1], "rule": rule}


def match_trades(bid_name: str, trades: list[dict]) -> dict:
    """Trade slugs whose match words appear in the bid name as whole words, without regard to case.

    A label, not a quote: it is marked computed and names its input.
    """
    found, matched = [], {}
    for trade in trades:
        for word in trade["match"]:
            if re.search(r"(?<![A-Za-z0-9])" + re.escape(word) + r"(?![A-Za-z0-9])", bid_name, re.IGNORECASE):
                found.append(trade["slug"])
                matched[trade["slug"]] = word
                break
    return {"value": found, "computed": True, "inputs": ["bid_name"], "rule": "MATCH WORDS", "matched": matched}


def record_id(prefix: str, contract_number: str, vendor: str, bid_name: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "-", contract_number).strip("-") or "none"
    digest = hashlib.sha256("|".join([contract_number, vendor, bid_name]).encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{slug}-{digest}"


# -- City of Arlington, goods and services contracts ----------------------------

ARLINGTON_HEADER = [
    "Department", "Contract\nNumber", "BID\nMethod", "Agent", "Contract\nAdministrator", "Bid Name",
    "Supplier Name", "State", "Contract Amt.", "Contract\nOrigin Date", "BEGIN", None, None, "END", None, None,
    "Renewals\nRemaining",
]
# Columns 3 and 4 hold staff initials and names. They are never read into a record.
ARLINGTON_WRAPPING = {"department": 0, "contract_number": 1, "bid_method": 2, "bid_name": 5, "vendor": 6}
ARLINGTON_ONE_LINE = {"vendor_state": (7,), "amount": (8,), "origin_date": (9,), "term_start": (10, 11, 12),
                      "term_end": (13, 14, 15), "renewals_left": (16,)}
ARLINGTON_RULES = {"amount": "USD", "origin_date": "M/D/YYYY", "term_start": "M D YY", "term_end": "M D YY"}


def _logical_rows(table: list[list]) -> list[list[str]]:
    """A table row whose first cell is missing continues the row above it."""
    rows: list[list[str]] = []
    for raw in table:
        cells = [cell or "" for cell in raw]
        if raw[0] is None and rows:
            rows[-1] = [a + ("\n" if a and b else "") + b for a, b in zip(rows[-1], cells)]
        else:
            rows.append(cells)
    return rows


def parse_arlington_v1(pdf_path: Path, text_dir: Path, context: dict) -> ParseResult:
    """Reads the City of Arlington goods and services contract list.

    context: source_id, agency, action, amount_basis, record_prefix, source_url, source_sha256, source_path,
    fetched_at, run_id, trades.
    """
    result = ParseResult()
    seen_ids: set[str] = set()
    with pdfplumber.open(pdf_path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables()
            if len(tables) != 1:
                raise ParseError(f"page {page_number}: expected 1 table, found {len(tables)}")
            if tables[0][0] != ARLINGTON_HEADER:
                raise ParseError(f"page {page_number}: the header row changed")
            text_path = Path(text_dir) / f"page-{page_number:04d}.txt"
            lines = [norm(line) for line in text_path.read_text(encoding="utf-8").split("\n")]
            cursor = 0
            for cells in _logical_rows(tables[0][1:]):
                if len(cells) != len(ARLINGTON_HEADER):
                    raise ParseError(f"page {page_number}: a row has {len(cells)} cells")
                if not any(cells[1:]):
                    result.section_rows += 1
                    continue
                result.rows_in += 1
                hint = norm(cells[1] + " " + cells[6])
                record, cursor, reason = _arlington_row(cells, page_number, lines, cursor, context)
                if record is None:
                    result.drop(page_number, reason, hint)
                elif record["record_id"] in seen_ids:
                    result.drop(page_number, "same contract number, supplier and bid name as an earlier row", hint)
                else:
                    seen_ids.add(record["record_id"])
                    result.records.append(record)
    return result


def _arlington_row(cells: list[str], page: int, lines: list[str], cursor: int, context: dict):
    """Returns (record or None, cursor for the next row, drop reason)."""
    printed = {name: " ".join(cells[i] for i in columns if cells[i]) for name, columns in ARLINGTON_ONE_LINE.items()}
    if any("\n" in quote for quote in printed.values()):
        return None, cursor, "a date, amount or renewals cell wraps onto a second line"
    printed = {name: norm(quote) for name, quote in printed.items() if quote.strip()}
    if not printed:
        return None, cursor, "no amount, date or renewals cell"

    # The row's own line: the one that holds its state, amount, dates and renewals, in that order.
    tail = " ".join(printed.values())
    anchor = next((i for i in range(cursor, len(lines)) if on_line(lines[i], tail)), None)
    if anchor is None:
        return None, cursor, "the row's amount and dates are not on one line of the stored text"

    fields: dict[str, dict] = {}
    for name, column in ARLINGTON_WRAPPING.items():
        fragments = [norm(part) for part in cells[column].split("\n") if part.strip()]
        if not fragments or " ".join(fragments) in EMPTY_MARKS:
            continue
        placed = place_fragments(lines, fragments, anchor)
        if placed is None:
            return None, anchor + 1, f"the {name.replace('_', ' ')} is not near its row in the stored text"
        fields[name] = text_field(fragments, page, placed)
    if "vendor" not in fields:
        return None, anchor + 1, "no supplier name"

    for name, quote in printed.items():
        if quote in EMPTY_MARKS:
            continue
        if name in ARLINGTON_RULES:
            fields[name] = ruled_field(quote, ARLINGTON_RULES[name], page, anchor)
        else:
            fields[name] = text_field([quote], page, [anchor])
    if "amount" in fields:
        fields["amount"]["basis"] = context["amount_basis"]
    if "bid_name" in fields:
        fields["trade"] = match_trades(fields["bid_name"]["value"], context["trades"])

    number = fields.get("contract_number", {}).get("value", "")
    record = {
        "record_id": record_id(context["record_prefix"], number, fields["vendor"]["value"],
                               fields.get("bid_name", {}).get("value", "")),
        "source_id": context["source_id"],
        "agency": context["agency"],
        "action": context["action"],
        "row": {"page": page, "line": anchor + 1},
    }
    record.update(fields)
    record.update({
        "source_url": context["source_url"],
        "source_sha256": context["source_sha256"],
        "source_path": context["source_path"],
        "fetched_at": context["fetched_at"],
        "run_id": context["run_id"],
        "method": "parser",
        "parser": "arlington_v1",
        "verified": False,
    })
    return record, anchor + 1, ""


PARSERS = {"arlington_v1": parse_arlington_v1}
