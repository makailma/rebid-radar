"""Verifier tests. Each built check has fixtures that must fail it. A check that cannot fail is a defect.

A fixture is a function that damages a private copy of one good run. The good run is the real Arlington
file, staged by the daily pipeline and passing every built check.
"""
from __future__ import annotations

import ast
import copy
import json

import pytest

from tests.conftest import ARLINGTON_ID, REPO
from verify import verify


def pick(records, where):
    return next(i for i, r in enumerate(records) if where(r))


def edit_records(case, change, relog=True):
    records = case.records()
    change(records)
    case.write_records(records, relog=relog)


def edit_source(case, change):
    manifest = case.manifest()
    change(case.source(manifest))
    case.write_manifest(manifest)


# -- V1 Source stored -------------------------------------------------------------------

def raw_file_with_one_byte_changed(case):
    data = bytearray(case.raw.read_bytes())
    data[len(data) // 2] ^= 0x01
    case.raw.write_bytes(bytes(data))


def raw_file_missing(case):
    case.raw.rename(case.raw.with_suffix(".gone"))


def record_naming_a_file_that_is_not_stored(case):
    def change(records):
        records[0]["source_sha256"] = "0" * 64
    edit_records(case, change)


def record_with_another_fetch_time(case):
    def change(records):
        records[0]["fetched_at"] = "2026-01-02T00:00:00Z"
    edit_records(case, change)


# -- V2 Quote exists --------------------------------------------------------------------

def quote_with_one_character_changed(case):
    def change(records):
        field = records[pick(records, lambda r: r["vendor"]["value"] == "TXU Energy")]["vendor"]
        field["quote"] = field["value"] = "TXU Energy".replace("U", "V")
    edit_records(case, change)


def right_quote_on_the_wrong_page(case):
    def change(records):
        record = records[pick(records, lambda r: r["vendor"]["value"] == "TXU Energy")]
        record["row"]["page"] += 1
        for field in record.values():
            if isinstance(field, dict) and "quote" in field:
                field["page"] += 1
    edit_records(case, change)


def right_quote_on_the_wrong_line(case):
    def change(records):
        field = records[pick(records, lambda r: r["vendor"]["value"] == "TXU Energy")]["amount"]
        field["lines"] = [field["lines"][0] + 1]
    edit_records(case, change)


def two_rows_with_their_suppliers_swapped(case):
    """Every quote is still on its stated page and line. Only the second reading can see the swap."""
    def change(records):
        i = pick(records, lambda r: r["vendor"]["value"] == "TXU Energy")
        j = i + 1
        assert records[i]["row"]["page"] == records[j]["row"]["page"]
        records[i]["vendor"], records[j]["vendor"] = records[j]["vendor"], records[i]["vendor"]
    edit_records(case, change)


def amount_taken_from_the_row_above(case):
    def change(records):
        i = pick(records, lambda r: r["vendor"]["value"] == "TXU Energy")
        assert records[i - 1]["amount"]["quote"] != records[i]["amount"]["quote"]
        records[i]["amount"] = copy.deepcopy(records[i - 1]["amount"])
    edit_records(case, change)


# -- V3 Number matches quote ---------------------------------------------------------------

def value_off_by_one_cent(case):
    def change(records):
        field = records[pick(records, lambda r: r.get("amount", {}).get("quote") == "$41,937.20")]["amount"]
        field["value"] = 41937.21
    edit_records(case, change)


def value_with_a_digit_dropped(case):
    def change(records):
        field = records[pick(records, lambda r: r.get("amount", {}).get("quote") == "$55,000,000.00")]["amount"]
        field["value"] = 5500000.0
    edit_records(case, change)


def date_off_by_one_day(case):
    def change(records):
        field = records[pick(records, lambda r: r.get("term_end", {}).get("quote") == "12 31 26")]["term_end"]
        field["value"] = "2026-12-30"
    edit_records(case, change)


def day_and_month_swapped(case):
    def change(records):
        field = records[pick(records, lambda r: r["origin_date"]["quote"] == "9/2/2025")]["origin_date"]
        field["value"] = "2025-02-09"
    edit_records(case, change)


def readable_amount_with_no_value(case):
    def change(records):
        records[pick(records, lambda r: r.get("amount", {}).get("value"))]["amount"]["value"] = None
    edit_records(case, change)


def unreadable_amount_given_a_value(case):
    def change(records):
        field = records[pick(records, lambda r: r.get("amount", {}).get("quote") == "$30K Annually")]["amount"]
        field["value"] = 30000.0
    edit_records(case, change)


def amount_relabeled_as_text(case):
    def change(records):
        field = records[pick(records, lambda r: r.get("amount", {}).get("value"))]["amount"]
        field["rule"], field["value"] = "TEXT", field["quote"]
    edit_records(case, change)


def name_that_is_not_its_quote(case):
    def change(records):
        records[0]["vendor"]["value"] += " LLC"
    edit_records(case, change)


# -- V4 No bare values ---------------------------------------------------------------------

def field_with_a_value_and_no_quote(case):
    def change(records):
        del records[0]["amount"]["quote"]
    edit_records(case, change)


def field_that_is_only_a_value(case):
    def change(records):
        records[0]["amount"] = 150000.0
    edit_records(case, change)


def computed_field_with_no_inputs(case):
    def change(records):
        del records[0]["trade"]["inputs"]
    edit_records(case, change)


def trade_label_the_match_words_do_not_give(case):
    def change(records):
        records[0]["trade"]["value"] = ["roofing"]
    edit_records(case, change)


def staff_column_in_a_record(case):
    def change(records):
        records[0]["contract_administrator"] = copy.deepcopy(records[0]["vendor"])
    edit_records(case, change)


def staged_record_already_marked_verified(case):
    def change(records):
        records[0]["verified"] = True
    edit_records(case, change)


def amount_that_does_not_say_what_it_covers(case):
    def change(records):
        del records[pick(records, lambda r: "amount" in r)]["amount"]["basis"]
    edit_records(case, change)


# -- V5 Rows reconcile ---------------------------------------------------------------------

def manifest_counts_off_by_one(case):
    def change(source):
        source["rows"]["in"] += 1
    edit_source(case, change)


def drop_with_no_reason(case):
    def change(source):
        assert source["rows"]["drops"], "the baseline run must drop at least one row"
        source["rows"]["drops"][0]["reason"] = ""
    edit_source(case, change)


def record_removed_from_the_staged_file(case):
    edit_records(case, lambda records: records.pop())


def row_left_out_of_every_count(case):
    """The counts still add up. Only the verifier's own count of rows in the file can see it."""
    edit_records(case, lambda records: records.pop())

    def change(source):
        source["rows"]["in"] -= 1
        source["rows"]["emitted"] -= 1
    edit_source(case, change)


def staged_file_changed_after_the_run_logged_it(case):
    def change(records):
        records[0], records[1] = records[1], records[0]
    edit_records(case, change, relog=False)


def two_records_from_one_row(case):
    def change(records):
        twin = copy.deepcopy(records[0])
        twin["record_id"] += "-twin"
        records.append(twin)
    edit_records(case, change)

    def recount(source):
        source["rows"]["in"] += 1
        source["rows"]["emitted"] += 1
    edit_source(case, recount)


FIXTURES = {
    "V1": [raw_file_with_one_byte_changed, raw_file_missing, record_naming_a_file_that_is_not_stored,
           record_with_another_fetch_time],
    "V2": [quote_with_one_character_changed, right_quote_on_the_wrong_page, right_quote_on_the_wrong_line,
           two_rows_with_their_suppliers_swapped, amount_taken_from_the_row_above],
    "V3": [value_off_by_one_cent, value_with_a_digit_dropped, date_off_by_one_day, day_and_month_swapped,
           readable_amount_with_no_value, unreadable_amount_given_a_value, amount_relabeled_as_text,
           name_that_is_not_its_quote],
    "V4": [field_with_a_value_and_no_quote, field_that_is_only_a_value, computed_field_with_no_inputs,
           trade_label_the_match_words_do_not_give, staff_column_in_a_record, staged_record_already_marked_verified,
           amount_that_does_not_say_what_it_covers],
    "V5": [manifest_counts_off_by_one, drop_with_no_reason, record_removed_from_the_staged_file,
           row_left_out_of_every_count, staged_file_changed_after_the_run_logged_it, two_records_from_one_row],
}
# Fixtures that must fail their own check and no other.
ONLY_THAT_CHECK = {
    quote_with_one_character_changed, right_quote_on_the_wrong_line, two_rows_with_their_suppliers_swapped,
    amount_taken_from_the_row_above, value_off_by_one_cent, value_with_a_digit_dropped, date_off_by_one_day,
    day_and_month_swapped, readable_amount_with_no_value, unreadable_amount_given_a_value, name_that_is_not_its_quote,
    computed_field_with_no_inputs, trade_label_the_match_words_do_not_give, staff_column_in_a_record,
    staged_record_already_marked_verified, amount_that_does_not_say_what_it_covers, manifest_counts_off_by_one,
    drop_with_no_reason, record_removed_from_the_staged_file, row_left_out_of_every_count,
    staged_file_changed_after_the_run_logged_it, record_with_another_fetch_time,
}
# The fixtures SPEC.md section 5 names for each check.
SPEC_FIXTURES = {
    "V1": {raw_file_with_one_byte_changed},
    "V2": {quote_with_one_character_changed, right_quote_on_the_wrong_page},
    "V3": {value_off_by_one_cent, date_off_by_one_day},
    "V4": {field_with_a_value_and_no_quote},
    "V5": {manifest_counts_off_by_one, drop_with_no_reason},
}


def test_the_good_run_passes_every_built_check(case):
    assert case.failed_checks() == set()


@pytest.mark.parametrize("check, fixture", [(c, f) for c, fixtures in FIXTURES.items() for f in fixtures],
                         ids=lambda v: v if isinstance(v, str) else v.__name__)
def test_fixture_fails_its_check(case, check, fixture):
    fixture(case)
    failed = case.failed_checks()
    assert check in failed
    if fixture in ONLY_THAT_CHECK:
        assert failed == {check}


def test_every_built_check_has_a_fixture_that_fails_it():
    assert set(FIXTURES) == set(verify.BUILT)
    for check in verify.BUILT:
        assert FIXTURES[check], check
        assert SPEC_FIXTURES[check] <= set(FIXTURES[check]), check


def test_every_check_is_listed_and_an_unbuilt_one_is_never_passed(case):
    body = case.verify()
    assert list(body["checks"]) == [f"V{n}" for n in range(1, 12)]
    assert set(verify.BUILT) | set(verify.NOT_BUILT) == set(body["checks"])
    for check in verify.NOT_BUILT:
        assert body["checks"][check]["status"] == "not built"
    for check in verify.BUILT:
        assert body["checks"][check]["status"] == "pass"


def test_the_verifier_imports_nothing_from_the_pipeline():
    files = sorted((REPO / "verify").glob("*.py"))
    assert files
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
                assert node.level == 0, f"{path.name} uses a relative import"
            for name in names:
                assert name.split(".")[0] not in ("pipeline", "tests"), f"{path.name} imports {name}"


# -- publishing ---------------------------------------------------------------------------

def test_a_passing_source_is_published_with_only_the_flag_changed(case):
    assert not case.published.exists()
    body = case.verify()
    assert body["result"] == "pass"
    source = next(s for s in body["sources"] if s["id"] == ARLINGTON_ID)
    assert source["verdict"] == "pass" and source["records_checked"] == 338
    assert source["published"]["records"] == 338 and source["published"]["changed"] is True
    published = [json.loads(line) for line in case.published.read_text(encoding="utf-8").splitlines()]
    assert all(record["verified"] is True for record in published)
    assert [{**record, "verified": False} for record in published] == case.records()
    assert next(s for s in body["sources"] if s["id"] == "dallas-par")["verdict"] == "not checked"


def test_a_failing_source_keeps_its_last_good_records(case):
    case.published.parent.mkdir(parents=True)
    case.published.write_text('{"record_id": "last-good"}\n', encoding="utf-8")
    value_off_by_one_cent(case)
    body = case.verify()
    assert body["result"] == "fail"
    source = next(s for s in body["sources"] if s["id"] == ARLINGTON_ID)
    assert source["verdict"] == "held" and source["reason"] == "failed V3" and "published" not in source
    failure = source["checks"]["V3"]["failed"][0]
    assert failure["field"] == "amount" and failure["record_id"].startswith("arlington-")
    assert case.published.read_text(encoding="utf-8") == '{"record_id": "last-good"}\n'


def test_checks_are_written_once_and_the_step_is_logged(case):
    case.verify()
    checks = case.root / "runs" / case.run_id / "checks.json"
    assert json.loads(checks.read_text(encoding="utf-8"))["result"] == "pass"
    events = [json.loads(line) for line in (checks.parent / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [(e["step"], e["event"]) for e in events[-2:]] == [("verify", "start"), ("verify", "end")]
    with pytest.raises(FileExistsError):
        case.verify()


def test_exit_code_follows_the_result(case):
    value_off_by_one_cent(case)
    assert verify.main(["--root", str(case.root), "--run-id", case.run_id]) == 1


# -- the verifier's own rules -------------------------------------------------------------------

@pytest.mark.parametrize("quote, value", [
    ("$1,019,655.00", "1019655.00"), ("$150,000", "150000"), ("$0.99", "0.99"), ("$30K Annually", None),
    ("Revenue", None), ("1,000.00", None), ("$1,00", None), ("$1,000.0", None), ("$ 1,000", None), ("$", None),
    ("$12,34,567", None), ("$1,000.000", None),
])
def test_verifier_usd(quote, value):
    read = verify.usd(quote)
    assert (str(read) if read is not None else None) == value


@pytest.mark.parametrize("quote, value", [("8 31 26", "2026-08-31"), ("9 31 28", None), ("8 31 2026", None),
                                          ("8  31 26", None), ("a 31 26", None)])
def test_verifier_m_d_yy(quote, value):
    assert verify.m_d_yy(quote) == value


@pytest.mark.parametrize("quote, value", [("9/2/2025", "2025-09-02"), ("2/30/2025", None), ("9/2/25", None)])
def test_verifier_m_d_yyyy(quote, value):
    assert verify.m_d_yyyy(quote) == value


def test_run_found_needs_the_cells_in_order_with_a_bounded_gap():
    page = "Finance 16-0134 PS DA Pat Doe Electricity Supply TXU Energy TX $5.00".split()
    row = [["Finance"], ["16-0134"], ["PS"], None, ["Electricity", "Supply"], ["TXU", "Energy"], ["TX"], ["$5.00"]]
    assert verify.run_found(page, row, max_gap=6)
    assert not verify.run_found(page, row, max_gap=2)
    assert not verify.run_found(page, row[:5] + [["TX"], ["TXU", "Energy"], ["$5.00"]], max_gap=6)
    assert not verify.run_found(page, row[:-1] + [["$5.01"]], max_gap=6)
