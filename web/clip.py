"""Clippings (SPEC W18): one row of a stored record, cropped from the PDF, with one cell marked in yellow.

The crop never takes in a column the register config marks as never read, so no staff name reaches an image.
A clipping is made only when the row the record names prints the record's quotes, field for field.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pdfplumber
from PIL import Image, ImageChops, ImageDraw

RESOLUTION = 400  # dots per inch. The list prints small, and the page shows the clipping at about half this.
MARK = (255, 232, 92)  # the --mark color in style.css
MARKED = "amount"  # the field a clipping marks
EMPTY_MARKS = ("-", "$-", "(-)")
EDGE = 0.5  # points kept outside the row so its own ruled lines show


def grid_fields(columns: list[dict]) -> list[str | None]:
    """The field each drawn column fills, left to right. None for a column that is never read."""
    return [column.get("field") for column in columns for _ in range(column.get("grid_columns", 1))]


def printed(texts: list, fields: list[str | None], name: str) -> str:
    """What the row prints for one field. A cell that holds only a dash mark is an empty cell (SPEC R10)."""
    text = " ".join(text for text, field in zip(texts, fields) if field == name and text)
    return "" if text in EMPTY_MARKS else text


def open_page(pdf_path: Path, number: int) -> dict:
    """One page of a stored file, read and drawn once for every clipping made from it."""
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[number - 1]
        tables = page.find_tables()
        rows, edges = [], []
        if len(tables) == 1:
            edges = sorted({x for x0, _, x1, _ in tables[0].cells for x in (x0, x1)})
            for row, texts in zip(tables[0].rows, tables[0].extract()):
                if texts[0] is None and rows:  # it continues the row above it, as the parser reads it
                    rows[-1]["bottom"] = row.bbox[3]
                    rows[-1]["texts"] = ["\n".join(filter(None, both)) for both in zip(rows[-1]["texts"], texts)]
                else:
                    rows.append({"top": row.bbox[1], "bottom": row.bbox[3], "texts": texts})
        rows = [row for row in rows[1:] if any(row["texts"][1:])]  # no header and no section row, so row 1 is SPEC R14's row 1
        return {"number": number, "rows": rows, "edges": edges,
                "image": page.to_image(resolution=RESOLUTION, antialias=True).original.convert("RGB")}


def clip(page: dict, record: dict, columns: list[dict], out_path: Path) -> dict | None:
    """Writes the clipping and returns what check V11 needs to draw it again. None when the row cannot be pinned.
    The amount is marked. A row with no amount read has no mark."""
    fields, at = grid_fields(columns), record["row"]
    names = [name for name in dict.fromkeys(fields) if name]
    if at["page"] != page["number"] or not 0 < at["row"] <= len(page["rows"]) or len(page["edges"]) != len(fields) + 1:
        return None
    row, edges = page["rows"][at["row"] - 1], page["edges"]
    if any(printed(row["texts"], fields, name) != (record[name]["quote"] if name in record else "") for name in names):
        return None
    amount = fields.index(MARKED), len(fields) - fields[::-1].index(MARKED)  # its first column line and its last
    first, last = amount
    while first > 0 and fields[first - 1]:  # widen over read columns only
        first -= 1
    while last < len(fields) and fields[last]:
        last += 1
    # Rounded before the crop, so the numbers written down are the numbers used and check V11 can crop again.
    box = tuple(round(v, 3) for v in (edges[first], row["top"] - EDGE, edges[last], row["bottom"] + EDGE))
    scale = RESOLUTION / 72
    image = page["image"].crop(tuple(int(v * scale) for v in box))
    marked = None
    if MARKED in record:
        mark = tuple(round(v, 3) for v in (edges[amount[0]], row["top"], edges[amount[1]], row["bottom"]))
        ink = Image.new("RGB", image.size, "white")  # multiplied in, so the printed text stays as dark as it is
        ImageDraw.Draw(ink).rectangle([round((mark[0] - box[0]) * scale) + 3, round((mark[1] - box[1]) * scale) + 3,
                                       round((mark[2] - box[0]) * scale) - 3, round((mark[3] - box[1]) * scale) - 3], fill=MARK)
        image = ImageChops.multiply(image, ink)
        marked = {"field": MARKED, "box": list(mark)}
    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path, format="PNG")
    return {"kind": "clipping", "record_id": record["record_id"], "source_sha256": record["source_sha256"],
            "source_path": record["source_path"], "page": record["row"]["page"], "box": list(box), "marked": marked,
            "resolution": RESOLUTION, "columns": [name for name in dict.fromkeys(fields[first:last])],
            "width": image.size[0], "height": image.size[1], "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest()}
