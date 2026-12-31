"""Shared test setup. A local HTTP server stands in for the agency site. No test touches the network.

The Arlington tests read the real file stored by the M0 probe under raw/. Stored files are never changed,
so it is a stable fixture.
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
# The site tests read this frozen copy of config/, data/records/, data/corrections.jsonl, raw/index.jsonl,
# reviews/status.json and each run's manifest and checks file, as they stood after run 2026-12-29T0312Z. The live
# folders change with every daily run, and a test that names a date or a count must not. The stored PDF and the
# two reviews are append-only, so they are links to the real files.
SITE_REPO = REPO / "tests" / "site_repo"
ARLINGTON_ID = "arlington-contract-list"
ARLINGTON_SHA = "991377cd84fe876e2d58380c36ada4f7420b3f5e3e55c4e20a91a81d885b6503"
ARLINGTON_PDF = REPO / "raw" / ARLINGTON_ID / f"{ARLINGTON_SHA}.pdf"
ARLINGTON_TEXT = REPO / "text" / ARLINGTON_ID / ARLINGTON_SHA
BASE_RUN = "2026-01-01T0000Z"


@pytest.fixture(scope="session", autouse=True)
def each_clipping_drawn_once():
    """A built site holds a clipping of all 333 rows, and hundreds of tests build or check one. Each distinct clipping is
    drawn once and checked once here, by the real code. The same work asked for again gets the same answer.
    Gives the two real functions, for a test that needs one."""
    from verify import site as checks
    from web import clip

    made, opened, checked = {}, {}, {}
    real_open, real_clip, real_check = clip.open_page, clip.clip, checks.check_clip

    def of(path) -> tuple:
        path = Path(path).resolve()
        return str(path), path.stat().st_mtime_ns, path.stat().st_size

    def clip_once(page, record, columns, out_path):
        key = (page["of"], page["number"], json.dumps([record, columns], sort_keys=True))
        if key not in made:
            if key[:2] not in opened:
                opened.clear()
                opened[key[:2]] = real_open(page["path"], page["number"])
            told = real_clip(opened[key[:2]], record, columns, out_path)
            made[key] = told, out_path.read_bytes() if told else b""
        told, drawn = made[key]
        if told:
            out_path.write_bytes(drawn)
        return copy.deepcopy(told)

    def check_once(truth, entry, data, open_page):
        record, agency = truth.of.get(entry.get("record_id"), (None, None))
        stored = record and truth.root / record["source_path"]
        if not stored or not stored.is_file() or data is None:
            return real_check(truth, entry, data, open_page)
        key = (of(stored), hashlib.sha256(data).digest(), checks.PHONE.pattern,
               json.dumps([entry, record, agency["name"], truth.registers[agency["source_id"]]["columns"]], sort_keys=True))
        if key not in checked:
            checked[key] = real_check(truth, entry, data, open_page)
        return checked[key]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(clip, "open_page", lambda path, number: {"of": of(path), "path": path, "number": number})
        patch.setattr(clip, "clip", clip_once)
        patch.setattr(checks, "check_clip", check_once)
        yield SimpleNamespace(open_page=real_open, check_clip=real_check)


class _Site(BaseHTTPRequestHandler):
    files: dict[str, tuple[int, str, bytes]] = {}
    hits: list[str] = []

    def log_message(self, *args):
        pass

    def do_GET(self):
        self.hits.append(self.path)
        status, content_type, body = self.files.get(self.path, (404, "text/plain", b"not found"))
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture(scope="session")
def site():
    """Base URL of a local site. Tests set what it serves through site.files."""
    _Site.files = {
        "/robots.txt": (200, "text/plain", b"User-agent: *\nAllow: /\n"),
        "/list.pdf": (200, "application/pdf", ARLINGTON_PDF.read_bytes()),
    }
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    class Handle:
        url = f"http://127.0.0.1:{server.server_port}"
        files = _Site.files
        hits = _Site.hits

    yield Handle
    server.shutdown()


def edited_list(change) -> bytes:
    """The stored Arlington list with the texts of its second page changed, as the city could print it one day.
    change(row, column) gets a text's row (0 is the header) and drawn column. It gives None to keep the text where it is,
    False to take it off the page, or a number of points to move it to the right."""
    import io

    import pypdfium2 as pdfium
    import pypdfium2.raw as raw
    from verify import gridread

    document = pdfium.PdfDocument(str(ARLINGTON_PDF))
    page = document[1]
    xs, ys = gridread.grid_lines(page)
    for text in [one for one in page.get_objects(max_depth=1) if one.type == raw.FPDF_PAGEOBJ_TEXT]:
        left, low, right, high = text.get_bounds()
        told = change(gridread._slot(ys, (low + high) / 2, descending=True), gridread._slot(xs, (left + right) / 2))
        if told is False:
            page.remove_obj(text)
        elif told is not None:
            raw.FPDFPageObj_Transform(text, 1, 0, 0, 1, told, 0)
    page.gen_content()
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def second_part_of_a_row(row: int, column: int):
    """The first row of the page keeps its bid name and its supplier alone, as if a page break had cut a wrapped row."""
    return False if row == 1 and column not in (5, 6) else None


def staff_name_past_its_cell(row: int, column: int):
    """The staff name of the second row is printed 23.8 points to the right, so its last word stands in the bid name's cell."""
    return 23.8 if row == 2 and column == 4 else None


def write_config(root: Path, base_url: str, path: str = "/list.pdf", gap_hours: float = 0) -> None:
    (root / "config").mkdir(parents=True, exist_ok=True)
    for name in ("registers.yaml", "trades.yaml"):
        shutil.copy(REPO / "config" / name, root / "config" / name)
    config = {
        "bot": {"user_agent": "RebidRadarBot/test (+https://example.org/)", "robots_agent": "RebidRadarBot",
                "delay_seconds": 0, "timeout_seconds": 10, "max_bytes": 52428800,
                "min_hours_between_asks": gap_hours},
        "sources": [
            {"id": ARLINGTON_ID, "agency": "City of Arlington", "kind": "register", "status": "launch",
             "urls": [base_url + path]},
            {"id": "dallas-par", "agency": "City of Dallas", "kind": "report", "status": "launch",
             "urls": [base_url + "/never-fetched.pdf"]},
            {"id": "paused-list", "agency": "Example County", "kind": "register", "status": "paused",
             "urls": [base_url + "/paused.pdf"]},
        ],
    }
    (root / "config" / "sources.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")


@pytest.fixture(scope="session")
def baseline(tmp_path_factory, site):
    """One daily run of the real Arlington file, staged and not yet verified."""
    from pipeline import daily

    root = tmp_path_factory.mktemp("baseline")
    write_config(root, site.url)
    daily.run(root, run_id=BASE_RUN)
    return root


class Case:
    """A private copy of the baseline run that a test may damage."""

    def __init__(self, root: Path):
        self.root = root
        self.run_id = BASE_RUN
        self.staged = root / "data" / "staging" / f"{ARLINGTON_ID}.jsonl"
        self.published = root / "data" / "records" / f"{ARLINGTON_ID}.jsonl"
        self.manifest_path = root / "runs" / BASE_RUN / "manifest.json"
        self.raw = root / "raw" / ARLINGTON_ID / f"{ARLINGTON_SHA}.pdf"

    def records(self) -> list[dict]:
        return [json.loads(line) for line in self.staged.read_text(encoding="utf-8").splitlines() if line.strip()]

    def manifest(self) -> dict:
        return json.loads(self.manifest_path.read_text(encoding="utf-8"))

    def source(self, manifest: dict) -> dict:
        return next(s for s in manifest["sources"] if s["id"] == ARLINGTON_ID)

    def write_manifest(self, manifest: dict) -> None:
        self.manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def write_records(self, records: list[dict], relog: bool = True) -> None:
        """Rewrites the staged file. relog also updates the hash the manifest logged for it."""
        import hashlib

        body = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records)
        self.staged.write_text(body, encoding="utf-8")
        if relog:
            manifest = self.manifest()
            self.source(manifest)["records_sha256"] = hashlib.sha256(body.encode("utf-8")).hexdigest()
            self.write_manifest(manifest)

    def verify(self, write: bool = True) -> dict:
        from verify import verify

        return verify.verify_run(self.root, self.run_id, write=write)

    def failed_checks(self) -> set[str]:
        body = self.verify(write=False)
        source = next(s for s in body["sources"] if s["id"] == ARLINGTON_ID)
        return {check for check, entry in source["checks"].items() if entry["status"] == "fail"}


@pytest.fixture
def case(baseline, tmp_path):
    root = tmp_path / "case"
    shutil.copytree(baseline, root)
    return Case(root)
