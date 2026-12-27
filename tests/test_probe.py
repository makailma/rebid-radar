"""Probe tests. A local HTTP server stands in for agency sites. No test touches the network."""
from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

from pipeline import probe
from pipeline.fetch import BotConfig, Fetcher, extract_links, guess_ext
from pipeline.runlog import RunLog


def make_pdf(lines: list[str]) -> bytes:
    """A one-page PDF with a text layer, built by hand so the tests need no PDF writer."""
    ops = ["BT", "/F1 12 Tf", "72 720 Td", "14 TL"]
    for line in lines:
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        ops.append(f"({escaped}) Tj T*")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


PDF = make_pdf(["CONTRACT 24-0001 MOWING SERVICES", "Example Lawn Co.  $80,000.00  2 28 27  1",
                "Questions: buyer@example.gov or 972-555-0199"])
PAGE = b"""<html><body>
<a href="/docs/closed-solicitations.pdf">Closed solicitations</a>
<a href="/docs/awarded-contracts.pdf">Awarded contracts</a>
<a href="/docs/bid-tab-3.pdf">Bid tab three</a>
<a href="/calendar.pdf">Meeting calendar</a>
<a href="/private/contract.pdf">Contract in a private folder</a>
<a href="mailto:clerk@example.gov">Email the clerk</a> Call (214) 555-0100
</body></html>"""
ROBOTS = b"User-agent: *\nDisallow: /private/\n"


class Site(BaseHTTPRequestHandler):
    hits: list[tuple[str, str]] = []
    flaky_left = 1

    def log_message(self, *args):
        pass

    def _send(self, status: int, body: bytes = b"", ctype: str = "text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        Site.hits.append((self.path, self.headers.get("User-Agent", "")))
        if self.path == "/robots.txt":
            return self._send(200, ROBOTS)
        if self.path == "/list.pdf" or self.path.startswith("/docs/"):
            return self._send(200, PDF, "application/pdf")
        if self.path == "/page":
            return self._send(200, PAGE, "text/html; charset=utf-8")
        if self.path == "/blocked":
            return self._send(403, b"no")
        if self.path == "/flaky":
            if Site.flaky_left > 0:
                Site.flaky_left -= 1
                return self._send(503, b"busy")
            return self._send(200, b'{"ok": true}', "application/json")
        if self.path == "/big":
            return self._send(200, b"x" * 5000, "text/plain")
        return self._send(404, b"missing")


@pytest.fixture()
def site():
    Site.hits = []
    Site.flaky_left = 1
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


BOT = {"user_agent": "RebidRadarBot/test (+https://example.invalid/)", "robots_agent": "RebidRadarBot",
       "delay_seconds": 0, "timeout_seconds": 5, "max_bytes": 4096}


def write_config(root: Path, base: str, sources: list[dict], bot: dict | None = None) -> Path:
    for source in sources:
        source["urls"] = [base + path for path in source["urls"]]
        source.setdefault("agency", "Test Agency")
    path = root / "config" / "sources.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump({"bot": bot or BOT, "sources": sources}), encoding="utf-8")
    return path


def load(manifest: Path) -> dict:
    return json.loads(manifest.read_text(encoding="utf-8"))


def paths_hit() -> list[str]:
    return [path for path, _ in Site.hits]


def test_pdf_is_stored_under_its_hash_and_split_into_page_text(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "list", "urls": ["/list.pdf"]}])
    manifest = load(probe.run(tmp_path, config, run_id="t1"))

    request = manifest["sources"][0]["requests"][0]
    digest = hashlib.sha256(PDF).hexdigest()
    assert request["sha256"] == digest
    assert request["stored_path"] == f"raw/list/{digest}.pdf"
    assert (tmp_path / request["stored_path"]).read_bytes() == PDF
    assert request["http_status"] == 200 and request["bytes"] == len(PDF)

    page = tmp_path / "text" / "list" / digest / "page-0001.txt"
    assert request["text"]["pages"] == 1 and request["text"]["pages_without_text"] == 0
    assert "$80,000.00" in page.read_text(encoding="utf-8")
    assert "2 28 27" in page.read_text(encoding="utf-8")

    listed = {item["path"]: item["sha256"] for item in manifest["outputs"]}
    assert listed[request["stored_path"]] == digest
    assert page.relative_to(tmp_path).as_posix() in listed
    assert manifest["summary"]["sources_stored"] == 1

    index = [json.loads(line) for line in (tmp_path / "raw" / "index.jsonl").read_text().splitlines()]
    assert index[-1]["sha256"] == digest and index[-1]["url"].endswith("/list.pdf") and index[-1]["run_id"] == "t1"


def test_bot_names_itself_on_every_request(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "list", "urls": ["/list.pdf"]}])
    probe.run(tmp_path, config, run_id="t1")
    assert Site.hits and all(agent == BOT["user_agent"] for _, agent in Site.hits)


def test_robots_is_read_first_and_a_disallowed_path_is_never_requested(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "private", "urls": ["/private/contract.pdf"]}])
    manifest = load(probe.run(tmp_path, config, run_id="t1"))
    request = manifest["sources"][0]["requests"][0]
    assert request["robots"] == "disallowed" and request["error"] == "robots_disallowed"
    assert request["stored_path"] is None
    assert paths_hit() == ["/robots.txt"]
    assert manifest["summary"]["sources_failed_ids"] == ["private"]


def test_a_refusal_is_recorded_and_not_retried(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "blocked", "urls": ["/blocked"]}])
    manifest = load(probe.run(tmp_path, config, run_id="t1"))
    request = manifest["sources"][0]["requests"][0]
    assert request["http_status"] == 403 and request["error"] == "refused_http_403"
    assert list(manifest["robots"].values()) == [{"state": "rules", "detail": "http_200"}]
    assert paths_hit().count("/blocked") == 1
    assert not (tmp_path / "raw" / "blocked").exists()


def test_a_server_error_is_retried_once(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "flaky", "urls": ["/flaky"]}])
    manifest = load(probe.run(tmp_path, config, run_id="t1"))
    request = manifest["sources"][0]["requests"][0]
    assert request["http_status"] == 200 and request["stored_path"].endswith(".json")
    assert paths_hit().count("/flaky") == 2


def test_a_missing_page_and_an_oversize_file_store_nothing(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "gone", "urls": ["/nope"]}, {"id": "big", "urls": ["/big"]}])
    manifest = load(probe.run(tmp_path, config, run_id="t1"))
    errors = {s["id"]: s["requests"][0]["error"] for s in manifest["sources"]}
    assert errors == {"gone": "http_404", "big": "too_large_over_4096_bytes"}
    assert manifest["summary"]["sources_stored"] == 0


def test_follow_takes_matching_same_host_links_up_to_max_and_obeys_robots(site, tmp_path):
    source = {"id": "page", "urls": ["/page"], "follow": {"match": "(?i)solicit|contract|award|bid tab", "max": 3}}
    config = write_config(tmp_path, site, [source])
    manifest = load(probe.run(tmp_path, config, run_id="t1"))
    requests_made = manifest["sources"][0]["requests"]
    followed = [r for r in requests_made if r["role"] == "followed"]
    assert [r["url"].rsplit("/", 1)[1] for r in followed] == [
        "closed-solicitations.pdf", "awarded-contracts.pdf", "bid-tab-3.pdf"]
    assert "/calendar.pdf" not in paths_hit()
    assert "/private/contract.pdf" not in paths_hit()

    page = requests_made[0]
    assert page["links_total"] == 5
    assert {link["text"] for link in page["document_links"]} >= {"Closed solicitations", "Meeting calendar"}
    # Same bytes at three URLs are stored once.
    assert len(list((tmp_path / "raw" / "page").glob("*.pdf"))) == 1
    assert [r["already_stored"] for r in followed] == [False, True, True]


def test_contact_details_are_counted_and_never_copied_into_the_log(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "page", "urls": ["/page"]}])
    manifest_path = probe.run(tmp_path, config, run_id="t1")
    request = load(manifest_path)["sources"][0]["requests"][0]
    assert request["contact_patterns"] == {"emails": 1, "phones": 1}
    logged = manifest_path.read_text() + (manifest_path.parent / "events.jsonl").read_text()
    assert "clerk@example.gov" not in logged and "555-0100" not in logged


def test_a_pdf_contact_count_comes_from_its_page_text(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "list", "urls": ["/list.pdf"]}])
    manifest_path = probe.run(tmp_path, config, run_id="t1")
    request = load(manifest_path)["sources"][0]["requests"][0]
    assert request["contact_patterns"] == {"emails": 1, "phones": 1}
    assert "contact_patterns" not in request["text"]
    assert "buyer@example.gov" not in manifest_path.read_text()


def test_every_step_has_a_start_and_an_end_event(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "list", "urls": ["/list.pdf"]}, {"id": "blocked", "urls": ["/blocked"]}])
    manifest_path = probe.run(tmp_path, config, run_id="t1")
    events = [json.loads(line) for line in (manifest_path.parent / "events.jsonl").read_text().splitlines()]
    starts = sorted(e["step"] for e in events if e["event"] == "start")
    ends = sorted(e["step"] for e in events if e["event"] == "end")
    assert starts == ends == sorted(["probe", "fetch:list", "fetch:blocked", "manifest"])
    assert all(e["run_id"] == "t1" for e in events)


def test_a_run_folder_is_never_reused_and_a_manifest_is_written_once(site, tmp_path):
    config = write_config(tmp_path, site, [{"id": "list", "urls": ["/list.pdf"]}])
    first = probe.run(tmp_path, config, run_id="same")
    before = first.read_bytes()
    second = probe.run(tmp_path, config, run_id="same")
    assert second.parent.name == "same-2" and first.read_bytes() == before
    assert load(second)["sources"][0]["requests"][0]["already_stored"] is True

    log = RunLog(tmp_path, kind="probe", run_id="once")
    log.write_manifest({})
    with pytest.raises(FileExistsError):
        log.write_manifest({})


def test_an_unreadable_robots_file_keeps_the_bot_out(tmp_path):
    fetcher = Fetcher(tmp_path, BotConfig(**BOT), "t1")
    result, data = fetcher.fetch("dead", "http://127.0.0.1:9/list.pdf")
    assert data is None and result.robots == "unreachable" and result.error == "robots_unreachable"
    assert list(fetcher.robots_state().values()) == [{"state": "unreachable", "detail": "request_failed: ConnectionError"}]


def test_link_and_extension_helpers():
    links = extract_links(b'<a href="a.pdf#p2">A</a><a href="a.pdf">A again</a><a href="javascript:x()">J</a>',
                          "https://example.gov/dir/")
    assert links == [{"url": "https://example.gov/dir/a.pdf", "text": "A"}]
    assert guess_ext("application/pdf", "https://example.gov/x") == "pdf"
    assert guess_ext("application/octet-stream", "https://example.gov/x.PDF") == "pdf"
    assert guess_ext(None, "https://example.gov/x") == "bin"


def test_the_real_config_loads_and_names_at_least_three_agencies():
    root = Path(__file__).resolve().parents[1]
    bot, sources = probe.load_config(root / "config" / "sources.yaml")
    assert bot.user_agent.startswith("RebidRadarBot/") and "+https://" in bot.user_agent
    assert bot.delay_seconds >= 1
    assert len({s["agency"] for s in sources}) >= 3
    assert all(url.startswith("https://") for s in sources for url in s["urls"])
