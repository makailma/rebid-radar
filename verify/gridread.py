"""The verifier's own reading of a contract list: cell by cell, by the grid the file draws.

It uses PDFium (pypdfium2), a PDF reader the pipeline does not use, and imports nothing from pipeline/.

How it reads a page:
1. Every thin filled box the page draws is a rule. An upright rule is a column line. A flat rule that crosses
   the whole table is a row line. A flat rule that stops short does not split a row.
2. Each character goes to the cell that holds its center.
3. Inside a cell, characters on one baseline make a line, left to right. Lines run top to bottom.
"""
from __future__ import annotations

import ctypes
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw

RULE_MAX = 1.5      # points. A drawn rule is thinner than this.
RULE_MIN_LENGTH = 5.0
SAME_RULE = 1.0     # points. Rules closer than this are one line of the grid.
CLOSE = 3.0         # points. Letters on one line closer than this are one text (SPEC R18).
EMPTY_CELL_MARKS = ("-", "$-", "(-)")


class GridError(Exception):
    """The page's drawn grid is not the table the layout describes."""


def _boxes(page):
    """Bounding box of each closed shape in each path the page draws, in page units."""
    for obj in page.get_objects(max_depth=8):
        if obj.type != pdfium_raw.FPDF_PAGEOBJ_PATH:
            continue
        matrix = obj.get_matrix()
        points: list[tuple[float, float]] = []
        for index in range(pdfium_raw.FPDFPath_CountSegments(obj.raw)):
            segment = pdfium_raw.FPDFPath_GetPathSegment(obj.raw, index)
            x, y = ctypes.c_float(), ctypes.c_float()
            pdfium_raw.FPDFPathSegment_GetPoint(segment, x, y)
            if pdfium_raw.FPDFPathSegment_GetType(segment) == pdfium_raw.FPDF_SEGMENT_MOVETO and points:
                yield _bounds(points)
                points = []
            points.append(matrix.on_point(x.value, y.value))
        if points:
            yield _bounds(points)


def _bounds(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def _merge(values: list[float]) -> list[float]:
    groups: list[list[float]] = []
    for value in sorted(values):
        if groups and value - groups[-1][-1] <= SAME_RULE:
            groups[-1].append(value)
        else:
            groups.append([value])
    return [sum(group) / len(group) for group in groups]


def grid_lines(page) -> tuple[list[float], list[float]]:
    """(column lines left to right, row lines top to bottom)."""
    upright, flat = [], []
    for x0, y0, x1, y1 in _boxes(page):
        width, height = x1 - x0, y1 - y0
        if width < RULE_MAX and height >= RULE_MIN_LENGTH:
            upright.append((x0 + x1) / 2)
        elif height < RULE_MAX and width >= RULE_MIN_LENGTH:
            flat.append(((y0 + y1) / 2, x0, x1))
    xs = _merge(upright)
    if len(xs) < 2:
        raise GridError("the page draws no column lines")
    left, right = xs[0], xs[-1]
    crossing = [y for y, x0, x1 in flat if x0 <= left + 2 * SAME_RULE and x1 >= right - 2 * SAME_RULE]
    ys = sorted(_merge(crossing), reverse=True)
    if len(ys) < 2:
        raise GridError("the page draws no row lines")
    return xs, ys


def _slot(lines: list[float], value: float, descending: bool = False) -> int | None:
    for index in range(len(lines) - 1):
        low, high = (lines[index + 1], lines[index]) if descending else (lines[index], lines[index + 1])
        if low <= value < high:
            return index
    return None


def _printed_lines(chars: list[dict]) -> list[list[dict]]:
    """The characters by printed line, top to bottom, each line left to right."""
    lines: list[list[dict]] = []
    for char in sorted(chars, key=lambda c: -c["y"]):
        if lines and abs(lines[-1][0]["y"] - char["y"]) < 0.45 * char["height"]:
            lines[-1].append(char)
        else:
            lines.append([char])
    return [sorted(line, key=lambda c: c["x"]) for line in lines]


def _cell_lines(chars: list[dict]) -> list[str]:
    """Text of one grid cell, one string per printed line."""
    out = []
    for line in _printed_lines(chars):
        text = "".join(char["text"] + (" " if char["space_after"] else "") for char in line)
        out.append(" ".join(text.split()))
    return [line for line in out if line]


def _runs_over(chars: list[dict], xs: list[float]) -> bool:
    """True when a column line runs through a text, in the characters of one row (SPEC R18)."""
    for line in _printed_lines(chars):
        for at, char in enumerate(line):
            if at == 0 or char["x"] - line[at - 1]["right"] >= CLOSE:
                left = char["x"]  # a new text begins
            if any(left < x < char["right"] for x in xs):
                return True
    return False


def read_page(page, spans: list[int]) -> tuple[list[list[list[str]]], set[int]]:
    """(every row of the page's table, top to bottom, and the places in it of the rows where a text runs past its cell).
    A row is a list of cells, and a cell is a list of lines.

    spans: how many grid columns each column of the list covers. The parts of a cell that covers several grid
    columns are read one by one and joined by a space, so a date printed in three boxes reads as "8 31 26".
    """
    xs, ys = grid_lines(page)
    if sum(spans) != len(xs) - 1:
        raise GridError(f"the page draws {len(xs) - 1} columns and the layout names {sum(spans)}")
    textpage = page.get_textpage()
    cells: dict[tuple[int, int | None], list[dict]] = {}  # by row and column. Column None is beside the table
    previous = None
    for index in range(textpage.count_chars()):
        text = textpage.get_text_range(index, 1).replace("\ufffe", "-")  # PDFium's sign for a hyphen that ends a line
        if not text.strip():
            if previous is not None:
                previous["space_after"] = True
            continue
        left, bottom, right, top = textpage.get_charbox(index, loose=True)
        column = _slot(xs, (left + right) / 2)
        row = _slot(ys, (bottom + top) / 2, descending=True)
        if row is None:
            raise GridError("text stands above or below the table")
        previous = {"text": text, "x": left, "right": right, "y": (bottom + top) / 2, "height": max(top - bottom, 1.0),
                    "space_after": False}
        cells.setdefault((row, column), []).append(previous)

    table, over = [], set()
    for row in range(len(ys) - 1):
        if (row, None) in cells or _runs_over([char for (at, _), chars in cells.items() if at == row for char in chars], xs):
            over.add(row)
        out, column = [], 0
        for span in spans:
            parts = [_cell_lines(cells.get((row, column + offset), [])) for offset in range(span)]
            column += span
            if span == 1:
                out.append(parts[0])
            else:
                filled = [part for part in parts if part]
                printed = " ".join(line for part in filled for line in part)
                if any(len(part) > 1 for part in filled) or (len(filled) < span and printed not in ("", *EMPTY_CELL_MARKS)):
                    printed += "\n"  # a box wraps, or is empty (R19). Never equal to a quote line
                out.append([printed] if filled else [])
        table.append(out)
    return table, over


def read_list(pdf_path: Path, names: list[str], spans: list[int]) -> dict:
    """Reads every page of a contract list.

    Returns {"rows": {(page, row number): cells}, "section_rows": count, "runs_over": {(page, row number)}}.
    The first row of each page must be the header, equal to names once white space is removed.
    A row with text in its first cell only is a section row. Every other row is a contract row, numbered from
    1 on each page.
    """
    wanted = ["".join(name.split()) for name in names]
    rows: dict[tuple[int, int], list[list[str]]] = {}
    section_rows, runs_over = 0, set()
    document = pdfium.PdfDocument(str(pdf_path))
    try:
        for page_number in range(1, len(document) + 1):
            table, over = read_page(document[page_number - 1], spans)
            header = ["".join("".join(cell).split()) for cell in table[0]]
            if header != wanted:
                raise GridError(f"page {page_number}: the header is not the one set for this list")
            number = 0
            for place, cells in enumerate(table[1:], start=1):
                if not any(cells):
                    continue
                if not any(cells[1:]):
                    section_rows += 1
                    continue
                number += 1
                rows[(page_number, number)] = cells
                if place in over:
                    runs_over.add((page_number, number))
    finally:
        document.close()
    return {"rows": rows, "section_rows": section_rows, "runs_over": runs_over}
