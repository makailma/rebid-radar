"""Daily run tests: fetch, read, stage, log. The verifier then decides what is published."""
from __future__ import annotations

import json

from pipeline import daily
from tests.conftest import ARLINGTON_ID, ARLINGTON_SHA, BASE_RUN, write_config
from tests.test_probe import make_pdf


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_run_stages_rows_and_logs_every_count(baseline):
    manifest = load(baseline / "runs" / BASE_RUN / "manifest.json")
    assert manifest["kind"] == "daily" and manifest["checks"] == f"runs/{BASE_RUN}/checks.json"
    assert [c["path"] for c in manifest["config"]] == ["config/sources.yaml", "config/registers.yaml", "config/trades.yaml"]
    by_id = {s["id"]: s for s in manifest["sources"]}
    assert set(by_id) == {ARLINGTON_ID, "dallas-par"}  # a paused source is not part of the run
    assert by_id["dallas-par"]["state"] == "no parser yet" and by_id["dallas-par"]["documents"] == []

    source = by_id[ARLINGTON_ID]
    assert source["state"] == "staged" and source["parser"] == "arlington_v1"
    document = source["documents"][0]
    assert document["http_status"] == 200 and document["sha256"] == ARLINGTON_SHA and document["bytes"] == 376285
    assert document["stored_path"] == f"raw/{ARLINGTON_ID}/{ARLINGTON_SHA}.pdf"
    assert document["first_run_id"] == BASE_RUN and document["text"]["pages"] == 12
    rows = source["rows"]
    assert (rows["in"], rows["emitted"], rows["dropped"], rows["section_rows"]) == (339, 338, 1, 31)
    assert rows["dropped_by_reason"] == {"a second reading of the file does not show this row's cells in order": 1}
    assert rows["drops"][0]["page"] == 1 and rows["drops"][0]["hint"].startswith("25-0267 Oracle Elevator")

    staged = baseline / source["records_file"]
    lines = staged.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 338 and all(json.loads(line)["verified"] is False for line in lines)
    outputs = {o["path"]: o["sha256"] for o in manifest["outputs"]}
    assert outputs[source["records_file"]] == source["records_sha256"]
    assert outputs[document["stored_path"]] == ARLINGTON_SHA
    assert f"text/{ARLINGTON_ID}/{ARLINGTON_SHA}/page-0012.txt" in outputs


def test_the_pipeline_never_writes_published_records(baseline):
    assert (baseline / "data" / "staging").is_dir()
    assert not (baseline / "data" / "records").exists()


def test_every_step_has_a_start_and_an_end(baseline):
    events = [json.loads(line) for line in (baseline / "runs" / BASE_RUN / "events.jsonl").read_text().splitlines()]
    starts = [e["step"] for e in events if e["event"] == "start"]
    ends = [e["step"] for e in events if e["event"] == "end"]
    assert sorted(starts) == sorted(ends)
    for step in ("daily", f"source:{ARLINGTON_ID}", f"fetch:{ARLINGTON_ID}", f"text:{ARLINGTON_ID}",
                 f"parse:{ARLINGTON_ID}", f"second-reading:{ARLINGTON_ID}", f"stage:{ARLINGTON_ID}", "manifest"):
        assert step in starts, step


def test_an_unchanged_file_stages_the_same_records_and_keeps_its_first_fetch(case, site):
    before = case.staged.read_bytes()
    daily.run(case.root, run_id="2026-01-02T0000Z")
    assert case.staged.read_bytes() == before
    source = next(s for s in load(case.root / "runs" / "2026-01-02T0000Z" / "manifest.json")["sources"]
                  if s["id"] == ARLINGTON_ID)
    assert source["documents"][0]["already_stored"] is True
    assert source["documents"][0]["first_run_id"] == BASE_RUN
    assert case.records()[0]["run_id"] == BASE_RUN
    index = [json.loads(line) for line in (case.root / "raw" / "index.jsonl").read_text().splitlines()]
    assert [entry["run_id"] for entry in index] == [BASE_RUN, "2026-01-02T0000Z"]


def test_a_failed_fetch_holds_the_source(case, site):
    from verify import verify

    case.verify()
    good = case.published.read_bytes()
    staged = case.staged.read_bytes()
    write_config(case.root, site.url, path="/gone.pdf")
    daily.run(case.root, run_id="2026-01-02T0000Z")
    source = next(s for s in load(case.root / "runs" / "2026-01-02T0000Z" / "manifest.json")["sources"]
                  if s["id"] == ARLINGTON_ID)
    assert source["state"] == "fetch failed" and source["error"] == "http_404" and source["rows"] is None
    assert case.staged.read_bytes() == staged
    body = verify.verify_run(case.root, "2026-01-02T0000Z")
    held = next(s for s in body["sources"] if s["id"] == ARLINGTON_ID)
    assert body["result"] == "fail" and held["verdict"] == "held" and held["reason"] == "fetch failed: http_404"
    assert case.published.read_bytes() == good


def test_a_file_in_another_layout_stops_the_parser_and_holds_the_source(case, site):
    from verify import verify

    case.verify()
    good = case.published.read_bytes()
    site.files["/other.pdf"] = (200, "application/pdf", make_pdf(["CONTRACT 24-0001 MOWING", "Example Lawn Co. $80,000.00"]))
    write_config(case.root, site.url, path="/other.pdf")
    daily.run(case.root, run_id="2026-01-02T0000Z")
    source = next(s for s in load(case.root / "runs" / "2026-01-02T0000Z" / "manifest.json")["sources"]
                  if s["id"] == ARLINGTON_ID)
    assert source["state"] == "parse failed" and "expected 1 table" in source["error"]
    events = [json.loads(line) for line in (case.root / "runs" / "2026-01-02T0000Z" / "events.jsonl").read_text().splitlines()]
    assert sorted(e["step"] for e in events if e["event"] == "start") == sorted(e["step"] for e in events if e["event"] == "end")
    body = verify.verify_run(case.root, "2026-01-02T0000Z")
    assert body["result"] == "fail"
    assert next(s for s in body["sources"] if s["id"] == ARLINGTON_ID)["verdict"] == "held"
    assert case.published.read_bytes() == good
