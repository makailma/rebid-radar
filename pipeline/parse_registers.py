"""Parse step for structured contract lists (registers). Rule-based. No AI.

Each parser reads one stored PDF and the page text stored beside it, and returns candidate records.
A field is never guessed. A cell that cannot be read under its rule keeps its quote and gets no value.
A text cell is kept line for line as printed. Nothing joins two lines, because a wrap can fall inside a word.
A row whose text is not in the stored page text is dropped, with a reason.

Nothing here decides what is published. verify/verify.py does that, and it shares no code with this file.
"""
from __future__ import annotations

import hashlib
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

    def drop(self, page: int, row: int, reason: str, hint: str) -> None:
        self.dropped.append({"page": page, "row": row, "reason": reason, "hint": hint[:80]})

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


def on_page(lines: list[str], fragment: str) -> bool:
    return any(on_line(line, fragment) for line in lines)


# -- building fields --------------------------------------------------------------

def text_field(fragments: list[str], page: int) -> dict:
    """A cell kept as printed. The value is the quote, line breaks and all."""
    quote = "\n".join(fragments)
    return {"value": quote, "quote": quote, "page": page, "rule": "TEXT"}


def ruled_field(quote: str, rule: str, page: int) -> dict:
    """A one-line cell read under a rule. When the rule cannot read it, the value is null and the quote stands."""
    return {"value": RULES[rule](quote), "quote": quote, "page": page, "rule": rule}


def match_trades(bid_name: str, trades: list[dict]) -> dict:
    """Trade slugs whose match words appear in the bid name as whole words, without regard to case.

    The bid name's line breaks are read as spaces here. A label, not a quote: it is marked computed and names
    its input.
    """
    text = norm(bid_name)
    found, matched = [], {}
    for trade in trades:
        for word in trade["match"]:
            if re.search(r"(?<![A-Za-z0-9])" + re.escape(word) + r"(?![A-Za-z0-9])", text, re.IGNORECASE):
                found.append(trade["slug"])
                matched[trade["slug"]] = word
                break
    return {"value": found, "computed": True, "inputs": ["bid_name"], "rule": "MATCH WORDS", "matched": matched}


def squash(text: str) -> str:
    """The text with all white space removed, so a different wrap of the same text gives the same result."""
    return "".join(text.split())


def record_id(prefix: str, contract_number: str, vendor: str, bid_name: str) -> str:
    number = squash(contract_number)
    slug = re.sub(r"[^A-Za-z0-9]+", "-", number).strip("-") or "none"
    digest = hashlib.sha256("|".join([number, squash(vendor), squash(bid_name)]).encode("utf-8")).hexdigest()[:8]
    return f"{prefix}-{slug}-{digest}"


# -- City of Arlington, goods and services contracts ----------------------------

ARLINGTON_HEADER = [
    "Department", "Contract\nNumber", "BID\nMethod", "Agent", "Contract\nAdministrator", "Bid Name",
    "Supplier Name", "State", "Contract Amt.", "Contract\nOrigin Date", "BEGIN", None, None, "END", None, None,
    "Renewals\nRemaining",
]
# Columns 3 and 4 hold staff initials and names. They are never read into a record, only seen to be filled.
ARLINGTON_WRAPPING = {"department": 0, "contract_number": 1, "bid_method": 2, "bid_name": 5, "vendor": 6}
ARLINGTON_ONE_LINE = {"vendor_state": (7,), "amount": (8,), "origin_date": (9,), "term_start": (10, 11, 12),
                      "term_end": (13, 14, 15), "renewals_left": (16,)}
# Every contract row fills these: department, staff, bid name, supplier and origin date (always_filled in config/registers.yaml).
ARLINGTON_FILLED = (0, 3, 4, 5, 6, 9)
ARLINGTON_RULES = {"amount": "USD", "origin_date": "M/D/YYYY", "term_start": "M D YY", "term_end": "M D YY"}


CLOSE = 3.0  # points. Letters on one line closer than this are one text (SPEC R18).
PART = "this row, or the row it meets at a page break, lacks a cell that every whole row fills"
RUNS_OVER = "a text in this row runs past the edge of its cell"


def _logical_rows(table: list[list], over: list[bool]) -> list[tuple[list[str], bool]]:
    """(cells, a text runs past its cell). A table row whose first cell is missing continues the row above it."""
    rows: list[tuple[list[str], bool]] = []
    for raw, runs_over in zip(table, over):
        cells = [cell or "" for cell in raw]
        if raw[0] is None and rows:
            above, above_over = rows[-1]
            rows[-1] = [a + ("\n" if a and b else "") + b for a, b in zip(above, cells)], above_over or runs_over
        else:
            rows.append((cells, runs_over))
    return rows


def _runs_over(page, table) -> list[bool]:
    """For each row of the table: a column line runs through a text in it, or a text stands beside the table."""
    edges = sorted({x for x0, _, x1, _ in table.cells for x in (x0, x1)})
    letters = page.filter(lambda one: one["object_type"] != "char" or one["text"].strip())
    crossing = []
    for run in letters.extract_words(x_tolerance=CLOSE):
        at = (run["top"] + run["bottom"]) / 2
        if not table.bbox[1] <= at < table.bbox[3]:
            raise ParseError(f"page {page.page_number}: text stands above or below the table")
        if run["x0"] < edges[0] or run["x1"] > edges[-1] or any(run["x0"] < edge < run["x1"] for edge in edges):
            crossing.append(at)
    return [any(row.bbox[1] <= at < row.bbox[3] for at in crossing) for row in table.rows]


def _parts(rows: list[tuple]) -> set[int]:
    """Places of the rows that are no whole row, and of the row each one meets across a page break (SPEC R17)."""
    lacking = {at for at, (_, _, cells, _) in enumerate(rows)
               if any(norm(cells[column]) in ("", *EMPTY_MARKS) for column in ARLINGTON_FILLED)}
    return lacking | {near for at in lacking for near in (at - 1, at + 1)
                      if 0 <= near < len(rows) and rows[near][0] != rows[at][0]}


def parse_arlington_v2(pdf_path: Path, text_dir: Path, context: dict) -> ParseResult:
    """Reads the City of Arlington goods and services contract list.

    context: source_id, agency, action, amount_basis, record_prefix, source_url, source_sha256, source_path,
    fetched_at, run_id, trades, withhold ({contract number: reason}).
    """
    result = ParseResult()
    rows: list[tuple[int, int, list[str], bool]] = []  # page, row number, cells, a text runs past its cell
    text: dict[int, list[str]] = {}
    with pdfplumber.open(pdf_path) as pdf:
        for page_number, page in enumerate(pdf.pages, start=1):
            tables = page.find_tables()
            if len(tables) != 1:
                raise ParseError(f"page {page_number}: expected 1 table, found {len(tables)}")
            table = tables[0].extract()
            if table[0] != ARLINGTON_HEADER:
                raise ParseError(f"page {page_number}: the header row changed")
            text_path = Path(text_dir) / f"page-{page_number:04d}.txt"
            text[page_number] = [norm(line) for line in text_path.read_text(encoding="utf-8").split("\n")]
            row_number = 0
            for cells, runs_over in _logical_rows(table[1:], _runs_over(page, tables[0])[1:]):
                if len(cells) != len(ARLINGTON_HEADER):
                    raise ParseError(f"page {page_number}: a row has {len(cells)} cells")
                if not any(cells[1:]):
                    if any(cells):
                        result.section_rows += 1
                    continue
                row_number += 1
                rows.append((page_number, row_number, cells, runs_over))

    parts, seen_ids = _parts(rows), set()
    held = {squash(number): why for number, why in context.get("withhold", {}).items()}
    for at, (page_number, row_number, cells, runs_over) in enumerate(rows):
        result.rows_in += 1
        number = norm(cells[1])
        record, reason = None, ""
        if squash(number) in held:
            reason = "held back: " + held[squash(number)]
        elif at in parts:
            reason = PART
        elif runs_over:
            reason = RUNS_OVER
        else:
            record, reason = _arlington_row(cells, page_number, row_number, text[page_number], context)
        if record is None:
            result.drop(page_number, row_number, reason, number)
        elif record["record_id"] in seen_ids:
            result.drop(page_number, row_number, "same contract number, supplier and bid name as an earlier row", number)
        else:
            seen_ids.add(record["record_id"])
            result.records.append(record)
    return result


def _arlington_row(cells: list[str], page: int, row_number: int, lines: list[str], context: dict):
    """Returns (record or None, drop reason)."""
    fields: dict[str, dict] = {}
    for name, column in ARLINGTON_WRAPPING.items():
        fragments = [norm(part) for part in cells[column].split("\n") if part.strip()]
        if not fragments or " ".join(fragments) in EMPTY_MARKS:
            continue
        if not all(on_page(lines, fragment) for fragment in fragments):
            return None, f"the {name.replace('_', ' ')} is not in the stored page text as printed"
        fields[name] = text_field(fragments, page)
    if "vendor" not in fields:
        return None, "no supplier name"

    for name, columns in ARLINGTON_ONE_LINE.items():
        parts = [cells[i] for i in columns if cells[i].strip()]
        if not parts:
            continue
        if any("\n" in part.strip() for part in parts):
            return None, "a date, amount or renewals cell wraps onto a second line"
        quote = " ".join(norm(part) for part in parts)
        if quote in EMPTY_MARKS:
            continue
        if len(parts) < len(columns):
            return None, f"a box of the {name.replace('_', ' ')} is empty"
        if not on_page(lines, quote):
            return None, f"the {name.replace('_', ' ')} is not in the stored page text as printed"
        if name in ARLINGTON_RULES:
            fields[name] = ruled_field(quote, ARLINGTON_RULES[name], page)
        else:
            fields[name] = text_field([quote], page)
    if "amount" in fields:
        fields["amount"]["basis"] = context["amount_basis"]
    if "bid_name" in fields:
        fields["trade"] = match_trades(fields["bid_name"]["quote"], context["trades"])

    record = {
        "record_id": record_id(context["record_prefix"], fields.get("contract_number", {}).get("quote", ""),
                               fields["vendor"]["quote"], fields.get("bid_name", {}).get("quote", "")),
        "source_id": context["source_id"],
        "agency": context["agency"],
        "action": context["action"],
        "row": {"page": page, "row": row_number},
    }
    record.update({name: fields[name] for name in (*ARLINGTON_WRAPPING, *ARLINGTON_ONE_LINE, "trade") if name in fields})
    record.update({
        "source_url": context["source_url"],
        "source_sha256": context["source_sha256"],
        "source_path": context["source_path"],
        "fetched_at": context["fetched_at"],
        "run_id": context["run_id"],
        "method": "parser",
        "parser": "arlington_v2",
        "verified": False,
    })
    return record, ""


PARSERS = {"arlington_v2": parse_arlington_v2}
