"""To-text step. PDF to text, one file per page, under text/<source_id>/<sha256>/page-NNNN.txt.

No OCR here. A page with no text layer is counted and reported so a later step can decide.
"""
from __future__ import annotations

from pathlib import Path

import pdfplumber

from pipeline.fetch import count_contacts


def pdf_to_text(root: Path, source_id: str, sha256: str, pdf_path: Path) -> dict:
    out_dir = Path(root) / "text" / source_id / sha256
    summary = {"text_dir": out_dir.relative_to(root).as_posix(), "pages": 0, "pages_without_text": 0, "text_chars": 0,
               "contact_patterns": {"emails": 0, "phones": 0}}
    out_dir.mkdir(parents=True, exist_ok=True)
    with pdfplumber.open(pdf_path) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            text = page.extract_text(layout=True) or ""
            summary["pages"] += 1
            summary["text_chars"] += len(text.strip())
            if not text.strip():
                summary["pages_without_text"] += 1
            found = count_contacts(text.encode("utf-8"))
            summary["contact_patterns"]["emails"] += found["emails"]
            summary["contact_patterns"]["phones"] += found["phones"]
            target = out_dir / f"page-{number:04d}.txt"
            if not target.exists():
                with open(target, "x", encoding="utf-8") as handle:
                    handle.write(text)
    return summary
