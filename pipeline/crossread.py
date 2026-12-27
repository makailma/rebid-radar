"""Second reading. A different PDF reader (pypdf) reads the same stored file.

The parser reads the table's cells with pdfplumber. This step asks pypdf for the page's text in the order the
file holds it, and keeps a row only when its cells appear there as one run, in column order. A row the second
reader does not show that way is dropped, with a reason. Nothing is repaired.

The verifier does its own second reading with its own code. This one keeps unconfirmed rows from reaching it.
"""
from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader

LONE_MARKS = {"-", "$-", "(-)"}
REASON = "a second reading of the file does not show this row's cells in order"


def words(text: str) -> list[str]:
    """Words of a text, with marks for an empty cell left out."""
    return [word for word in text.split() if word not in LONE_MARKS]


def page_runs(pdf_path: Path) -> list[str]:
    """One string per page: the second reader's words, single-spaced, with a space at each end."""
    reader = PdfReader(str(pdf_path))
    return [" " + " ".join(words(page.extract_text() or "")) + " " for page in reader.pages]


def row_pattern(record: dict, columns: list[dict], unread_max_words: int) -> re.Pattern:
    """The row as the second reader should show it: read cells in column order, unread cells as a short gap."""
    parts, gap_open = [], False
    for column in columns:
        name = column.get("field")
        if name is None:
            gap_open = True
            continue
        if name not in record:
            continue
        cell = " ".join(words(record[name]["quote"]))
        if not cell:
            continue
        if gap_open:
            parts.append(r"(?:\S+ ){0,%d}?" % unread_max_words)
            gap_open = False
        parts.append(re.escape(cell + " "))
    return re.compile(" " + "".join(parts))


def confirm(records: list[dict], pdf_path: Path, register: dict) -> tuple[list[dict], list[dict]]:
    """Returns (rows the second reading shows in order, rows it does not)."""
    runs = page_runs(pdf_path)
    kept, unconfirmed = [], []
    for record in records:
        page = record["row"]["page"]
        pattern = row_pattern(record, register["columns"], int(register["unread_max_words"]))
        if 1 <= page <= len(runs) and pattern.search(runs[page - 1]):
            kept.append(record)
        else:
            unconfirmed.append(record)
    return kept, unconfirmed
