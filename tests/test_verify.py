"""Verifier tests. Each built check has fixtures that must fail it. A check that cannot fail is a defect.

A fixture is a function that damages a private copy of one good run. The good run is the real Arlington
file, staged by the daily pipeline and passing every built check.
"""
from __future__ import annotations

import ast
import copy
import json

import pytest

from tests.conftest import (ARLINGTON_ID, REPO, digit_in_the_next_box, edited_list, first_part_of_a_row, last_cell_past_the_table,
                            second_part_of_a_row, staff_name_past_its_cell, text_below_the_table, write_config)
from verify import gridread, verify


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

def link_changed_in_every_record_and_the_run_log(case):
    """Review 2026-12-29, F3. The record and the run log agree with each other and not with config/sources.yaml."""
    other = "https://example.org/another-list.pdf"

    def change(records):
        for record in records:
            record["source_url"] = other
    edit_records(case, change)

    def relink(source):
        for document in source["documents"]:
            document["url"] = other
    edit_source(case, relink)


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

def txu(records):
    return pick(records, lambda r: r["vendor"]["quote"] == "TXU Energy")


def set_text(field, text):
    field["quote"] = field["value"] = text


def quote_with_one_character_changed(case):
    def change(records):
        set_text(records[txu(records)]["renewals_left"], "NONF")
    edit_records(case, change)


def vendor_with_one_character_changed(case):
    def change(records):
        set_text(records[txu(records)]["vendor"], "TXV Energy")
    edit_records(case, change)


def right_quote_on_the_wrong_page(case):
    def change(records):
        record = records[txu(records)]
        record["row"]["page"] += 1
        for field in record.values():
            if isinstance(field, dict) and "quote" in field:
                field["page"] += 1
    edit_records(case, change)


def field_on_another_page_than_its_row(case):
    def change(records):
        records[txu(records)]["amount"]["page"] += 1
    edit_records(case, change)


def two_rows_with_their_suppliers_swapped(case):
    """Every quote is still on its stated page. Only the cell reading can see the swap."""
    def change(records):
        i = txu(records)
        assert records[i]["row"]["page"] == records[i + 1]["row"]["page"]
        records[i]["vendor"], records[i + 1]["vendor"] = records[i + 1]["vendor"], records[i]["vendor"]
    edit_records(case, change)


def amount_taken_from_the_row_above(case):
    def change(records):
        i = txu(records)
        assert records[i - 1]["amount"]["quote"] != records[i]["amount"]["quote"]
        records[i]["amount"] = copy.deepcopy(records[i - 1]["amount"])
    edit_records(case, change)


def wrapped_quote_joined_into_one_line(case):
    def change(records):
        field = records[pick(records, lambda r: r.get("contract_number", {}).get("quote") == "26-0201a-k")]["vendor"]
        set_text(field, field["quote"].replace("\n", " "))
    edit_records(case, change)


def wrapped_quote_with_its_lines_in_another_order(case):
    def change(records):
        field = records[pick(records, lambda r: r["bid_name"]["quote"].count("\n") == 1)]["bid_name"]
        set_text(field, "\n".join(reversed(field["quote"].split("\n"))))
    edit_records(case, change)


# The ten kinds of damage that review 2026-12-27, finding F2, got past the first verifier.

def last_cell_cut_short(case):
    def change(records):
        field = records[pick(records, lambda r: r["renewals_left"]["quote"] == "(2) 1 Year")]["renewals_left"]
        set_text(field, "(2) 1")
    edit_records(case, change)


def last_cell_left_out(case):
    def change(records):
        del records[pick(records, lambda r: r["renewals_left"]["quote"] == "(2) 1 Year")]["renewals_left"]
    edit_records(case, change)


def first_cell_cut_short(case):
    def change(records):
        set_text(records[pick(records, lambda r: r["department"]["quote"] == "ASMGT - Facilities")]["department"],
                 "Facilities")
    edit_records(case, change)


def first_cell_left_out(case):
    def change(records):
        del records[0]["department"]
    edit_records(case, change)


def bid_name_without_its_first_words(case):
    def change(records):
        field = records[pick(records, lambda r: r["bid_name"]["quote"] == "ARC for Overhead Door Repair")]["bid_name"]
        set_text(field, "Overhead Door Repair")
    edit_records(case, change)


def bid_method_left_out(case):
    def change(records):
        del records[pick(records, lambda r: "bid_method" in r)]["bid_method"]
    edit_records(case, change)


def one_row_published_twice_and_another_lost(case):
    def change(records):
        twin = copy.deepcopy(records[0])
        twin["record_id"] += "-twin"
        records[1] = twin
    edit_records(case, change)


def row_number_of_another_row(case):
    def change(records):
        records[txu(records)]["row"]["row"] += 3
    edit_records(case, change)


def row_number_the_page_does_not_have(case):
    def change(records):
        records[txu(records)]["row"]["row"] = 99
    edit_records(case, change)


def cell_filled_from_another_row(case):
    def change(records):
        record = records[pick(records, lambda r: "vendor_state" not in r)]
        record["vendor_state"] = {"value": "TX", "quote": "TX", "page": record["row"]["page"], "rule": "TEXT"}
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


def wrapped_word_joined_with_a_space(case):
    """Review 2026-12-27, finding F1: the value the first build published, "Resoluti on"."""
    def change(records):
        field = records[pick(records, lambda r: r.get("bid_method", {}).get("quote") == "Resoluti\non")]["bid_method"]
        field["value"] = "Resoluti on"
    edit_records(case, change)


def wrapped_word_joined_with_no_space(case):
    """The checks do not guess the other way either. A wrapped value is its lines, as printed."""
    def change(records):
        field = records[pick(records, lambda r: r.get("bid_method", {}).get("quote") == "Resoluti\non")]["bid_method"]
        field["value"] = "Resolution"
    edit_records(case, change)


def wrapped_name_joined_with_spaces(case):
    def change(records):
        field = records[pick(records, lambda r: r.get("contract_number", {}).get("quote") == "26-0201a-k")]["vendor"]
        field["value"] = field["quote"].replace("\n", " ")
        assert "E SRI" in field["value"] and "U nisys" in field["value"]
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


def record_id_that_names_another_contract(case):
    def change(records):
        records[0]["record_id"] = "arlington-99-9999-00000000"
    edit_records(case, change)


def field_with_a_key_no_check_covers(case):
    def change(records):
        records[0]["vendor"]["lines"] = [11]
    edit_records(case, change)


def empty_cell_mark_published_as_a_value(case):
    def change(records):
        record = records[pick(records, lambda r: "term_end" not in r)]
        record["term_end"] = {"value": None, "quote": "-", "page": record["row"]["page"], "rule": "M D YY"}
    edit_records(case, change)


def row_pointer_with_an_extra_claim(case):
    def change(records):
        records[0]["row"]["line"] = 11
    edit_records(case, change)


def agency_changed_in_every_record_and_the_run_log(case):
    """Review 2026-12-29, F3."""
    def change(records):
        for record in records:
            record["agency"] = "City of Dallas"
    edit_records(case, change)
    edit_source(case, lambda source: source.update(agency="City of Dallas"))


def basis_on_a_field_that_is_not_the_amount(case):
    """Review 2026-12-29, F3. A basis is a claim about what an amount covers. No other field may carry one."""
    def change(records):
        records[pick(records, lambda r: "term_end" in r)]["term_end"]["basis"] = "annual"
    edit_records(case, change)


def trade_label_left_out(case):
    """Found by the Builder's sweep on 2026-12-29: the label could be removed and V4 passed."""
    def change(records):
        del records[pick(records, lambda r: r["trade"]["value"])]["trade"]
    edit_records(case, change)


def trade_label_with_other_inputs(case):
    def change(records):
        records[0]["trade"]["inputs"] = ["vendor"]
    edit_records(case, change)


def held_back_contract_in_a_record(case):
    """Hard rule 4. The list says hold this contract back, and a record carries it anyway."""
    import yaml

    number = next(r["contract_number"]["quote"] for r in case.records() if "contract_number" in r)
    path = case.root / "config" / "registers.yaml"
    config = yaml.safe_load(path.read_text(encoding="utf-8"))
    config["registers"][0]["withhold"].append({"contract_number": number, "reason": "a test reason"})
    path.write_text(yaml.safe_dump(config), encoding="utf-8")


def held_back_number_that_wraps_in_a_record(case):
    """The same contract, with its number on two lines of its cell."""
    held_back_contract_in_a_record(case)

    def change(records):
        number = next(r["contract_number"] for r in records if "contract_number" in r)
        number["value"] = number["quote"] = number["quote"][:3] + "\n" + number["quote"][3:]
    edit_records(case, change)


# -- V5 Rows reconcile ---------------------------------------------------------------------

HELD = "held back: the supplier is printed as a person's name with no business name"


def row_logged_as_held_back_that_the_list_does_not_name(case):
    def change(source):
        rows = source["rows"]
        drop = next(d for d in rows["drops"] if not d["reason"].startswith("held back"))
        rows["dropped_by_reason"].pop(drop["reason"])
        rows["dropped_by_reason"][HELD] += 1
        drop["reason"], drop["hint"] = HELD, "25-0267"
    edit_source(case, change)


def held_back_row_logged_with_more_than_its_number(case):
    def change(source):
        drop = next(d for d in source["rows"]["drops"] if d["reason"] == HELD)
        drop["hint"] += " and the words of its supplier cell"
    edit_source(case, change)


def held_back_row_logged_with_an_extra_key(case):
    """Review 2026-12-29, F3. R16: a drop entry holds five keys and no other."""
    def change(source):
        drop = next(d for d in source["rows"]["drops"] if d["reason"] == HELD)
        drop["supplier"] = "the words of its supplier cell"
    edit_source(case, change)


def held_back_row_logged_under_another_reason(case):
    """Review 2026-12-29, F3. Under another reason the hint could carry the name the list holds back."""
    def change(source):
        rows = source["rows"]
        other = next(d["reason"] for d in rows["drops"] if not d["reason"].startswith("held back"))
        drop = next(d for d in rows["drops"] if d["reason"] == HELD)
        rows["dropped_by_reason"][HELD] -= 1
        rows["dropped_by_reason"][other] += 1
        drop["reason"], drop["hint"] = other, drop["hint"] + " and the words of its supplier cell"
    edit_source(case, change)


def dropped_row_logged_with_its_suppliers_words(case):
    """Review 2026-12-29, N17. A row dropped for another reason could carry a person's name into the run log."""
    def change(source):
        drop = next(d for d in source["rows"]["drops"] if not d["reason"].startswith("held back"))
        drop["hint"] += " and the words of its supplier cell"
    edit_source(case, change)


def more_unread_rows_than_the_list_allows(case):
    """Each row is logged, counted and given a reason. Only the cap can stop a run that reads too little."""
    lost = []

    def change(records):
        for _ in range(5):
            lost.append(records.pop())
    edit_records(case, change)

    def recount(source):
        rows = source["rows"]
        rows["emitted"] -= 5
        rows["dropped"] += 5
        rows["dropped_by_reason"]["not read"] = 5
        rows["drops"] += [{"page": r["row"]["page"], "row": r["row"]["row"], "reason": "not read", "hint": "",
                           "source_sha256": r["source_sha256"]} for r in lost]
    edit_source(case, recount)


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
    """The counts still add up. Only the verifier's own reading of the file can see it."""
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


def dropped_row_that_is_also_a_record(case):
    row = case.records()[0]["row"]

    def change(source):
        source["rows"]["drops"][0].update({"page": row["page"], "row": row["row"]})
    edit_source(case, change)


def dropped_row_the_file_does_not_have(case):
    def change(source):
        source["rows"]["drops"][0]["row"] = 99
    edit_source(case, change)


def section_row_count_off_by_one(case):
    def change(source):
        source["rows"]["section_rows"] += 1
    edit_source(case, change)


FIXTURES = {
    "V1": [raw_file_with_one_byte_changed, raw_file_missing, record_naming_a_file_that_is_not_stored,
           record_with_another_fetch_time, link_changed_in_every_record_and_the_run_log],
    "V2": [quote_with_one_character_changed, vendor_with_one_character_changed, right_quote_on_the_wrong_page,
           field_on_another_page_than_its_row, two_rows_with_their_suppliers_swapped, amount_taken_from_the_row_above,
           wrapped_quote_joined_into_one_line, wrapped_quote_with_its_lines_in_another_order, last_cell_cut_short,
           last_cell_left_out, first_cell_cut_short, first_cell_left_out, bid_name_without_its_first_words,
           bid_method_left_out, row_number_of_another_row, row_number_the_page_does_not_have,
           cell_filled_from_another_row],
    "V3": [value_off_by_one_cent, value_with_a_digit_dropped, date_off_by_one_day, day_and_month_swapped,
           readable_amount_with_no_value, unreadable_amount_given_a_value, amount_relabeled_as_text,
           name_that_is_not_its_quote, wrapped_word_joined_with_a_space, wrapped_word_joined_with_no_space,
           wrapped_name_joined_with_spaces],
    "V4": [field_with_a_value_and_no_quote, field_that_is_only_a_value, computed_field_with_no_inputs,
           trade_label_the_match_words_do_not_give, staff_column_in_a_record, staged_record_already_marked_verified,
           amount_that_does_not_say_what_it_covers, record_id_that_names_another_contract,
           field_with_a_key_no_check_covers, empty_cell_mark_published_as_a_value, row_pointer_with_an_extra_claim,
           trade_label_left_out, trade_label_with_other_inputs, held_back_contract_in_a_record,
           held_back_number_that_wraps_in_a_record, agency_changed_in_every_record_and_the_run_log,
           basis_on_a_field_that_is_not_the_amount],
    "V5": [manifest_counts_off_by_one, drop_with_no_reason, record_removed_from_the_staged_file,
           row_left_out_of_every_count, staged_file_changed_after_the_run_logged_it, two_records_from_one_row,
           one_row_published_twice_and_another_lost, dropped_row_that_is_also_a_record,
           dropped_row_the_file_does_not_have, section_row_count_off_by_one,
           row_logged_as_held_back_that_the_list_does_not_name, held_back_row_logged_with_more_than_its_number,
           more_unread_rows_than_the_list_allows, held_back_row_logged_with_an_extra_key,
           held_back_row_logged_under_another_reason, dropped_row_logged_with_its_suppliers_words],
}
# Fixtures that must fail their own check and no other.
ONLY_THAT_CHECK = {
    record_with_another_fetch_time,
    quote_with_one_character_changed, field_on_another_page_than_its_row, amount_taken_from_the_row_above,
    wrapped_quote_joined_into_one_line, last_cell_cut_short,
    last_cell_left_out, first_cell_cut_short, first_cell_left_out, bid_method_left_out, cell_filled_from_another_row,
    value_off_by_one_cent, value_with_a_digit_dropped, date_off_by_one_day, day_and_month_swapped,
    readable_amount_with_no_value, unreadable_amount_given_a_value, amount_relabeled_as_text,
    name_that_is_not_its_quote, wrapped_word_joined_with_a_space, wrapped_word_joined_with_no_space,
    wrapped_name_joined_with_spaces,
    computed_field_with_no_inputs, trade_label_the_match_words_do_not_give, staff_column_in_a_record,
    staged_record_already_marked_verified, amount_that_does_not_say_what_it_covers,
    record_id_that_names_another_contract, empty_cell_mark_published_as_a_value,
    manifest_counts_off_by_one, drop_with_no_reason, record_removed_from_the_staged_file, row_left_out_of_every_count,
    staged_file_changed_after_the_run_logged_it, dropped_row_that_is_also_a_record,
    dropped_row_the_file_does_not_have, section_row_count_off_by_one,
    trade_label_left_out, trade_label_with_other_inputs, held_back_contract_in_a_record,
    row_logged_as_held_back_that_the_list_does_not_name, held_back_row_logged_with_more_than_its_number,
    more_unread_rows_than_the_list_allows,
    link_changed_in_every_record_and_the_run_log, agency_changed_in_every_record_and_the_run_log,
    basis_on_a_field_that_is_not_the_amount, held_back_row_logged_with_an_extra_key,
    held_back_row_logged_under_another_reason, dropped_row_logged_with_its_suppliers_words,
}
# The fixtures SPEC.md section 5 names for each check.
SPEC_FIXTURES = {
    "V1": {raw_file_with_one_byte_changed, link_changed_in_every_record_and_the_run_log},
    "V2": {quote_with_one_character_changed, right_quote_on_the_wrong_page, two_rows_with_their_suppliers_swapped,
           wrapped_quote_joined_into_one_line, first_cell_cut_short, first_cell_left_out, last_cell_cut_short,
           last_cell_left_out, bid_name_without_its_first_words, bid_method_left_out},
    "V3": {value_off_by_one_cent, date_off_by_one_day, readable_amount_with_no_value, amount_relabeled_as_text,
           wrapped_name_joined_with_spaces},
    "V4": {field_with_a_value_and_no_quote, computed_field_with_no_inputs, staff_column_in_a_record,
           record_id_that_names_another_contract, trade_label_left_out, trade_label_with_other_inputs,
           held_back_contract_in_a_record, held_back_number_that_wraps_in_a_record,
           agency_changed_in_every_record_and_the_run_log, basis_on_a_field_that_is_not_the_amount},
    "V5": {manifest_counts_off_by_one, drop_with_no_reason, row_left_out_of_every_count,
           one_row_published_twice_and_another_lost, row_logged_as_held_back_that_the_list_does_not_name,
           held_back_row_logged_with_more_than_its_number, more_unread_rows_than_the_list_allows,
           held_back_row_logged_with_an_extra_key, held_back_row_logged_under_another_reason,
           dropped_row_logged_with_its_suppliers_words},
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


IS_A_PART = "the row is part of a contract row that a page break cuts in two"
RUNS_OVER = "a text in this row runs past the edge of its cell"


@pytest.mark.parametrize("change, check, why, failures", [
    (second_part_of_a_row, "V5", IS_A_PART, 2), (first_part_of_a_row, "V5", IS_A_PART, 2),
    (staff_name_past_its_cell, "V2", RUNS_OVER, 1), (last_cell_past_the_table, "V2", RUNS_OVER, 1),
], ids=lambda v: getattr(v, "__name__", ""))
def test_a_row_the_pipeline_should_have_dropped_fails_its_check(case, site, monkeypatch, change, check, why, failures):
    """SPEC R17 and R18. The city prints a list with the fault, and a pipeline without the rule stages the row. Every quote
    is on its page and equals its cell, so only this check can see it."""
    from pipeline import daily, parse_registers

    monkeypatch.setattr(parse_registers, "_parts", lambda rows: set())
    monkeypatch.setattr(parse_registers, "_runs_over", lambda page, table: [False] * len(table.rows))
    site.files["/edited.pdf"] = (200, "application/pdf", edited_list(change))
    write_config(case.root, site.url, "/edited.pdf")
    daily.run(case.root, run_id="2026-01-02T0000Z")
    body = verify.verify_run(case.root, "2026-01-02T0000Z")
    source = next(s for s in body["sources"] if s["id"] == ARLINGTON_ID)
    assert {name for name, entry in source["checks"].items() if entry["status"] == "fail"} == {check}
    assert [f["why"] for f in source["checks"][check]["failed"]] == [why] * failures and source["verdict"] == "held"


def columns() -> tuple[list[str], list[int]]:
    import yaml

    listed = yaml.safe_load((REPO / "config" / "registers.yaml").read_text(encoding="utf-8"))["registers"][0]["columns"]
    return [column["name"] for column in listed], [column.get("grid_columns", 1) for column in listed]


@pytest.mark.parametrize("change, reads", [
    (digit_in_the_next_box, "31 26\n"), (lambda row, column: False if row == 1 and column in (13, 15) else None, "31\n"),
    (lambda row, column: False if row == 1 and column in (13, 14, 15) else None, None)], ids=["one box", "two boxes", "all three"])
def test_a_date_with_an_empty_box_reads_as_no_quote(tmp_path, change, reads):
    """SPEC R19. No line of a quote ends in a line break, so V2 fails a record of this row. An empty date is no date."""
    (tmp_path / "a.pdf").write_bytes(edited_list(change))
    assert gridread.read_list(tmp_path / "a.pdf", *columns())["rows"][(2, 1)][11] == ([reads] if reads else [])


def test_a_line_that_ends_in_a_hyphen_reads_as_printed(tmp_path):
    """PDFium gives a sign of its own for a hyphen that ends a line."""
    printed = ["Annual Contract for On-", "Call Plumbing Repair"]
    texts = iter(printed)
    (tmp_path / "a.pdf").write_bytes(edited_list(lambda row, column: next(texts) if (row, column) == (3, 5) else None))
    assert gridread.read_list(tmp_path / "a.pdf", *columns())["rows"][(2, 3)][5] == printed


def test_text_below_the_table_cannot_be_read(tmp_path):
    """SPEC R13. The verifier stops by itself, and its caller holds the source under V2."""
    (tmp_path / "a.pdf").write_bytes(edited_list(text_below_the_table))
    with pytest.raises(gridread.GridError, match="text stands above or below the table"):
        gridread.read_list(tmp_path / "a.pdf", *columns())


def test_a_held_back_row_whose_number_wraps_is_still_the_list_s(case, monkeypatch):
    real = gridread.read_list

    def wrapped(*of):
        grid = real(*of)
        for cells in grid["rows"].values():
            cells[1] = ["22-", "0003AR4"] if cells[1] == ["22-0003AR4"] else cells[1]
        return grid
    monkeypatch.setattr(gridread, "read_list", wrapped)
    assert case.failed_checks() == set()


def test_every_built_check_has_a_fixture_that_fails_it():
    assert set(FIXTURES) == set(verify.BUILT)
    for check in verify.BUILT:
        assert FIXTURES[check], check
        assert SPEC_FIXTURES[check] <= set(FIXTURES[check]), check


def test_every_check_is_listed_and_one_that_runs_later_is_never_passed(case):
    body = case.verify()
    assert list(body["checks"]) == [f"V{n}" for n in range(1, 12)]
    assert set(verify.BUILT) | set(verify.AFTER_BUILD) == set(body["checks"])
    for check in verify.AFTER_BUILD:
        assert body["checks"][check]["status"] == "after the build"
    for check in verify.BUILT:
        assert body["checks"][check]["status"] == "pass"


def test_the_verifier_imports_nothing_from_the_pipeline():
    files = sorted((REPO / "verify").glob("*.py"))
    assert {path.name for path in files} >= {"verify.py", "gridread.py"}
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
    assert source["verdict"] == "pass" and source["records_checked"] == 333
    assert source["published"]["records"] == 333 and source["published"]["changed"] is True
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


def test_the_verifier_and_the_pipeline_use_different_pdf_readers():
    def imports(folder):
        found = set()
        for path in (REPO / folder).glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Import):
                    found |= {alias.name.split(".")[0] for alias in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    found.add(node.module.split(".")[0])
        return found

    readers = {"pdfplumber", "pdfminer", "pypdf", "pypdfium2", "fitz", "pymupdf"}
    assert imports("verify") & readers == {"pypdfium2"}
    assert imports("pipeline") & readers == {"pdfplumber", "pypdf"}


# -- the verifier's own reading of the file ---------------------------------------------------

def test_the_grid_reading_finds_every_row_and_keeps_each_line():
    import yaml

    from tests.conftest import ARLINGTON_PDF
    from verify import gridread

    register = yaml.safe_load((REPO / "config" / "registers.yaml").read_text(encoding="utf-8"))["registers"][0]
    names = [c["name"] for c in register["columns"]]
    spans = [c.get("grid_columns", 1) for c in register["columns"]]
    grid = gridread.read_list(ARLINGTON_PDF, names, spans)
    assert len(grid["rows"]) == 339 and grid["section_rows"] == 31
    first = grid["rows"][(1, 1)]  # the row a short extra rule runs through. It is still one row.
    assert first[1] == ["25-0267"] and first[6] == ["Oracle Elevator Holdco, Inc.,", "dba Elevated Facility Services"]
    assert first[8] == ["$150,000.00"] and first[10] == ["9 2 25"] and first[11] == ["8 31 26"]
    resolution = next(cells for cells in grid["rows"].values() if cells[1] == ["24-0169"])
    assert resolution[2] == ["Resoluti", "on"]
    assert grid["rows"][(3, 31)][1] == ["25-0074R1"]  # commas and an apostrophe stay on their line
    assert grid["rows"][(3, 31)][6] == ["JDB Towing, LLC, dba Beard's", "Towing"]

    with pytest.raises(gridread.GridError, match="header"):
        gridread.read_list(ARLINGTON_PDF, ["Agency"] + names[1:], spans)
    with pytest.raises(gridread.GridError, match="columns"):
        gridread.read_list(ARLINGTON_PDF, names[:-1], spans[:-1])
