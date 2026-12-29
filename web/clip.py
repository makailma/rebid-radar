"""Clippings (SPEC W18): one row of a stored record, cropped from the PDF, with one cell marked in yellow.

The crop never takes in a column the register config marks as never read, so no staff name reaches an image.
A clipping is made only when exactly one row on the page prints the record's quotes, field for field.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import pdfplumber
from PIL import Image, ImageChops, ImageDraw

RESOLUTION = 400  # dots per inch. The list prints small, and the page shows the clipping at about half this.
MARK = (255, 232, 92)  # the --mark color in style.css
EDGE = 0.5  # points kept outside the row so its own ruled lines show


def grid_fields(columns: list[dict]) -> list[str | None]:
    """The field each drawn column fills, left to right. None for a column that is never read."""
    return [column.get("field") for column in columns for _ in range(column.get("grid_columns", 1))]


def printed(texts: list, fields: list[str | None], name: str) -> str:
    return " ".join(text for text, field in zip(texts, fields) if field == name and text)


def clip(pdf_path: Path, record: dict, columns: list[dict], marked: str, out_path: Path) -> dict | None:
    """Writes the clipping and returns what check V11 needs to draw it again. None when the row cannot be pinned."""
    fields = grid_fields(columns)
    names = [name for name in dict.fromkeys(fields) if name]
    if marked not in record or marked not in names:
        return None
    with pdfplumber.open(pdf_path) as pdf:
        page = pdf.pages[record["row"]["page"] - 1]
        tables = page.find_tables()
        if len(tables) != 1:
            return None
        table = tables[0]
        rows = [row for row, texts in zip(table.rows, table.extract()) if len(texts) == len(fields) and all(
            printed(texts, fields, name) == (record[name]["quote"] if name in record else "") for name in names)]
        if len(rows) != 1 or any(cell is None for cell in rows[0].cells):
            return None
        cells = rows[0].cells
        at = [i for i, field in enumerate(fields) if field == marked]
        first, last = at[0], at[-1]
        while first > 0 and fields[first - 1]:  # widen over read columns only
            first -= 1
        while last < len(fields) - 1 and fields[last + 1]:
            last += 1
        # Rounded before the crop, so the numbers written down are the numbers used and check V11 can crop again.
        box = tuple(round(v, 3) for v in (cells[first][0], rows[0].bbox[1] - EDGE, cells[last][2], rows[0].bbox[3] + EDGE))
        mark = tuple(round(v, 3) for v in (cells[at[0]][0], cells[at[0]][1], cells[at[-1]][2], cells[at[0]][3]))
        image = page.crop(box).to_image(resolution=RESOLUTION, antialias=True).original.convert("RGB")
    scale = RESOLUTION / 72
    ink = Image.new("RGB", image.size, "white")  # multiplied in, so the printed text stays as dark as it is
    ImageDraw.Draw(ink).rectangle([round((mark[0] - box[0]) * scale) + 3, round((mark[1] - box[1]) * scale) + 3,
                                   round((mark[2] - box[0]) * scale) - 3, round((mark[3] - box[1]) * scale) - 3], fill=MARK)
    image = ImageChops.multiply(image, ink)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    image.save(out_path, format="PNG", optimize=True)
    return {"kind": "clipping", "record_id": record["record_id"], "source_sha256": record["source_sha256"],
            "source_path": record["source_path"], "page": record["row"]["page"], "box": list(box),
            "marked": {"field": marked, "box": list(mark)}, "resolution": RESOLUTION,
            "columns": [name for name in dict.fromkeys(fields[first:last + 1])],
            "width": image.size[0], "height": image.size[1], "sha256": hashlib.sha256(out_path.read_bytes()).hexdigest()}
