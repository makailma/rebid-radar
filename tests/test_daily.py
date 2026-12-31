"""Daily run tests: fetch, read, stage, log. The verifier then decides what is published."""
from __future__ import annotations

import json

import pytest

from pipeline import daily, parse_registers
from tests.conftest import (ARLINGTON_ID, ARLINGTON_PDF, ARLINGTON_SHA, BASE_RUN, department_over_the_number, edited_list,
                            first_part_of_a_row, four_texts_out_of_their_cells, second_part_of_a_row, staff_name_past_its_cell,
                            write_config)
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
    assert source["state"] == "staged" and source["parser"] == "arlington_v2"
    document = source["documents"][0]
    assert document["http_status"] == 200 and document["sha256"] == ARLINGTON_SHA and document["bytes"] == 376285
    assert document["stored_path"] == f"raw/{ARLINGTON_ID}/{ARLINGTON_SHA}.pdf"
    assert document["first_run_id"] == BASE_RUN and document["text"]["pages"] == 12
    rows = source["rows"]
    assert (rows["in"], rows["emitted"], rows["dropped"], rows["section_rows"]) == (339, 333, 6, 31)
    held = "held back: the supplier is printed as a person's name with no business name"
    assert rows["dropped_by_reason"] == {"a second reading of the file does not show this row's cells in order": 1,
                                         held: 5}
    second = [d for d in rows["drops"] if d["reason"] != held]
    assert (second[0]["page"], second[0]["row"]) == (1, 1) and second[0]["hint"] == "25-0267"
    # A held-back row is logged by its contract number alone. The name stays out of the log.
    assert sorted(d["hint"] for d in rows["drops"] if d["reason"] == held) == ["22-0003AR4", "26-0023", "26-0043",
                                                                              "26-0101", "26-0110"]
    for drop in rows["drops"]:
        assert drop["source_sha256"] == ARLINGTON_SHA and isinstance(drop["page"], int) and isinstance(drop["row"], int)
    assert len({(d["page"], d["row"]) for d in rows["drops"]}) == 6

    staged = baseline / source["records_file"]
    lines = staged.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 333 and all(json.loads(line)["verified"] is False for line in lines)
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


def arlington(root, run_id):
    return next(s for s in load(root / "runs" / run_id / "manifest.json")["sources"] if s["id"] == ARLINGTON_ID)


def test_a_run_soon_after_reads_the_stored_file_and_asks_the_site_nothing(case, site):
    """Review 2026-12-27, note N9: the list was fetched 12 times in 93 minutes and never changed."""
    from verify import verify

    from pipeline.fetch import BotConfig

    gap = BotConfig(user_agent="x").min_hours_between_asks
    assert gap == 12  # SPEC.md S3a
    write_config(case.root, site.url, gap_hours=gap)
    before, hits = case.staged.read_bytes(), len(site.hits)
    daily.run(case.root, run_id="2026-01-02T0000Z")
    assert len(site.hits) == hits  # no request at all, not even for robots.txt
    document = arlington(case.root, "2026-01-02T0000Z")["documents"][0]
    assert document["reused"] is True and document["http_status"] is None and document["error"] is None
    assert document["last_asked_run"] == BASE_RUN and document["sha256"] == ARLINGTON_SHA
    assert document["first_run_id"] == BASE_RUN and case.staged.read_bytes() == before
    index = [json.loads(line) for line in (case.root / "raw" / "index.jsonl").read_text().splitlines()]
    assert [entry["run_id"] for entry in index] == [BASE_RUN]  # nothing was fetched, so nothing is added
    assert verify.verify_run(case.root, "2026-01-02T0000Z")["result"] == "pass"

    # The time counts from the last real request, not from a run that read the stored file.
    daily.run(case.root, run_id="2026-01-03T0000Z")
    assert len(site.hits) == hits
    assert arlington(case.root, "2026-01-03T0000Z")["documents"][0]["last_asked_run"] == BASE_RUN

    # With the time passed, the next run asks again.
    write_config(case.root, site.url, gap_hours=0)
    daily.run(case.root, run_id="2026-01-04T0000Z")
    assert site.hits[hits:].count("/list.pdf") == 1
    assert arlington(case.root, "2026-01-04T0000Z")["documents"][0]["http_status"] == 200


def test_an_address_that_refused_is_not_asked_again_by_a_later_run(case, site):
    """SPEC S1: a 401, 403 or 429 is recorded and never retried. Note N9: a later run asked again."""
    site.files["/closed.pdf"] = (403, "text/plain", b"no")
    write_config(case.root, site.url, "/closed.pdf")
    asked = site.hits.count("/closed.pdf")
    daily.run(case.root, run_id="2026-01-02T0000Z")
    source = arlington(case.root, "2026-01-02T0000Z")
    assert site.hits.count("/closed.pdf") == asked + 1
    assert source["state"] == "fetch failed" and source["documents"][0]["error"] == "refused_http_403"

    daily.run(case.root, run_id="2026-01-03T0000Z")
    source = arlington(case.root, "2026-01-03T0000Z")
    assert site.hits.count("/closed.pdf") == asked + 1
    assert source["state"] == "fetch failed"
    assert source["documents"][0]["error"] == "not_asked: refused_http_403 in run 2026-01-02T0000Z"
    assert source["documents"][0]["http_status"] is None


def test_a_failed_fetch_holds_the_source(case, site):
    from verify import verify

    case.verify()
    good = case.published.read_bytes()
    staged = case.staged.read_bytes()
    write_config(case.root, site.url, "/gone.pdf")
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
    write_config(case.root, site.url, "/other.pdf")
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


def test_a_changed_file_in_the_same_layout_is_stored_read_and_published_anew(case, site):
    """Review 2026-12-29, N14. The city prints a shorter list: the last page is gone."""
    import io

    from pypdf import PdfReader, PdfWriter
    from verify import verify

    case.verify()
    before = [json.loads(line) for line in case.published.read_text(encoding="utf-8").splitlines()]
    last_page = max(r["row"]["page"] for r in before)
    writer = PdfWriter()
    for page in PdfReader(str(case.raw)).pages[:-1]:
        writer.add_page(page)
    shorter = io.BytesIO()
    writer.write(shorter)
    site.files["/shorter.pdf"] = (200, "application/pdf", shorter.getvalue())
    write_config(case.root, site.url, "/shorter.pdf")
    daily.run(case.root, run_id="2026-01-02T0000Z")

    source = arlington(case.root, "2026-01-02T0000Z")
    document = source["documents"][0]
    assert source["state"] == "staged" and document["sha256"] != ARLINGTON_SHA and document["already_stored"] is False
    assert case.raw.is_file() and (case.root / document["stored_path"]).is_file()  # the old file is kept
    gone = [r for r in before if r["row"]["page"] == last_page]
    assert gone and source["rows"]["in"] == arlington(case.root, BASE_RUN)["rows"]["in"] - len(gone)

    body = verify.verify_run(case.root, "2026-01-02T0000Z")
    assert body["result"] == "pass"
    after = [json.loads(line) for line in case.published.read_text(encoding="utf-8").splitlines()]
    assert [r["record_id"] for r in after] == [r["record_id"] for r in before if r["row"]["page"] != last_page]
    for record in after:  # every record now rests on the new file and names the run that first stored it
        assert record["source_sha256"] == document["sha256"] and record["run_id"] == "2026-01-02T0000Z"
        assert record["source_url"] == site.url + "/shorter.pdf" and record["verified"] is True


PART, RUNS_OVER = parse_registers.PART, parse_registers.RUNS_OVER


@pytest.mark.parametrize("change, places", [
    (second_part_of_a_row, {(1, 25): PART, (2, 1): PART}),
    (first_part_of_a_row, {(2, 27): PART, (3, 1): PART}),
    (staff_name_past_its_cell, {(2, 2): RUNS_OVER}),
    (four_texts_out_of_their_cells, {(2, 1): "a box of the term end is empty", (2, 2): PART, (2, 11): RUNS_OVER, (2, 22): RUNS_OVER}),
    (department_over_the_number, {(2, 1): RUNS_OVER}),
], ids=lambda v: getattr(v, "__name__", ""))
def test_a_row_that_cannot_be_read_whole_is_dropped_and_the_rest_is_published(case, site, change, places):
    """SPEC R17, R18 and R19. Found on 2026-12-30 and 2026-12-31: each file passed every check with a wrong row on it, but
    the last. There the two readers put a space in different places in the number they log."""
    from verify import verify

    case.verify()
    before = [json.loads(line) for line in case.published.read_text(encoding="utf-8").splitlines()]
    old = {(d["page"], d["row"]) for d in arlington(case.root, BASE_RUN)["rows"]["drops"]}
    site.files["/edited.pdf"] = (200, "application/pdf", edited_list(change))
    write_config(case.root, site.url, "/edited.pdf")
    daily.run(case.root, run_id="2026-01-02T0000Z")
    drops = arlington(case.root, "2026-01-02T0000Z")["rows"]["drops"]
    assert {(d["page"], d["row"]): d["reason"] for d in drops if (d["page"], d["row"]) not in old} == places
    assert verify.verify_run(case.root, "2026-01-02T0000Z")["result"] == "pass"
    after = [json.loads(line) for line in case.published.read_text(encoding="utf-8").splitlines()]
    kept = [r for r in before if (r["row"]["page"], r["row"]["row"]) not in places]
    assert [r["record_id"] for r in after] == [r["record_id"] for r in kept] and len(before) - len(after) == len(places)


def test_an_answer_cut_off_part_way_is_a_logged_request(case, site):
    """SPEC S11. The log holds its address and status, so the next run does not ask again inside 12 hours."""
    site.files["/cut.pdf"], asked = (200, "application/pdf", ARLINGTON_PDF.read_bytes()[:100000], 376285), site.hits.count("/cut.pdf")
    write_config(case.root, site.url, "/cut.pdf", gap_hours=12)
    for run_id, error in (("2026-01-02T0000Z", "request_failed: ChunkedEncodingError"), ("2026-01-03T0000Z", "not_asked: asked in run 2026-01-02T0000Z")):
        daily.run(case.root, run_id=run_id)
        source = arlington(case.root, run_id)
        assert source["state"] == "fetch failed" and source["documents"][0]["error"].startswith(error)
    assert arlington(case.root, "2026-01-02T0000Z")["documents"][0]["http_status"] == 200 and site.hits.count("/cut.pdf") == asked + 1


def test_the_contact_count_of_a_pdf_comes_from_its_page_text(baseline):
    """Review 2026-12-29, N15. The stored file's compressed bytes hold a run of digits that is no phone number."""
    from pipeline.fetch import count_contacts
    from tests.conftest import ARLINGTON_PDF

    assert count_contacts(ARLINGTON_PDF.read_bytes())["phones"] == 1  # the false count the daily run used to log
    document = arlington(baseline, BASE_RUN)["documents"][0]
    assert document["contact_patterns"] == {"emails": 0, "phones": 0}
    assert "contact_patterns" not in document["text"]
