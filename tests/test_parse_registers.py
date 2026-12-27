"""Parser tests. The Arlington cases read the real file the probe stored."""
from __future__ import annotations

import shutil

import pdfplumber
import pytest
import yaml

from pipeline import crossread, parse_registers
from pipeline.parse_registers import (ParseError, match_trades, on_line, parse_arlington_v1, place_fragments,
                                      read_m_d_yy, read_mdy4, read_usd)
from tests.conftest import ARLINGTON_ID, ARLINGTON_PDF, ARLINGTON_SHA, ARLINGTON_TEXT, REPO

TRADES = yaml.safe_load((REPO / "config" / "trades.yaml").read_text(encoding="utf-8"))["trades"]
REGISTER = yaml.safe_load((REPO / "config" / "registers.yaml").read_text(encoding="utf-8"))["registers"][0]
CONTEXT = {
    "source_id": ARLINGTON_ID, "agency": "City of Arlington", "action": REGISTER["action"],
    "amount_basis": REGISTER["amount_basis"], "record_prefix": REGISTER["record_prefix"],
    "source_url": "https://example.org/list.pdf", "source_sha256": ARLINGTON_SHA,
    "source_path": f"raw/{ARLINGTON_ID}/{ARLINGTON_SHA}.pdf", "fetched_at": "2026-12-27T06:33:37Z",
    "run_id": "2026-12-27T0633Z", "trades": TRADES,
}


@pytest.fixture(scope="module")
def parsed():
    return parse_arlington_v1(ARLINGTON_PDF, ARLINGTON_TEXT, CONTEXT)


def by_vendor(parsed, name):
    found = [r for r in parsed.records if r["vendor"]["value"] == name]
    assert len(found) == 1, name
    return found[0]


# -- rules ------------------------------------------------------------------------

@pytest.mark.parametrize("quote, value", [
    ("$1,019,655.00", 1019655.0), ("$41,937.20", 41937.2), ("$150,000", 150000.0), ("$0.99", 0.99),
    ("$30K Annually", None), ("Revenue", None), ("$-", None), ("-", None), ("1,000.00", None), ("$1,00", None),
    ("$1,000.0", None), ("$ 1,000", None), ("$1,000.000", None), ("$12,34,567", None), ("", None),
])
def test_usd_reads_every_digit_or_nothing(quote, value):
    assert read_usd(quote) == value


@pytest.mark.parametrize("quote, value", [
    ("8 31 26", "2026-08-31"), ("12 1 25", "2025-12-01"), ("2 29 28", "2028-02-29"),
    ("9 31 28", None), ("13 1 26", None), ("8 31 2026", None), ("8/31/26", None), ("8 31", None), ("-", None),
])
def test_m_d_yy(quote, value):
    assert read_m_d_yy(quote) == value


@pytest.mark.parametrize("quote, value", [
    ("9/2/2025", "2025-09-02"), ("12/31/2026", "2026-12-31"), ("2/30/2025", None), ("9/2/25", None),
    ("9 2 2025", None), ("2025/9/2", None),
])
def test_m_d_yyyy(quote, value):
    assert read_mdy4(quote) == value


def test_on_line_matches_whole_words_only():
    assert on_line("Finance 16-0134 PS Electricity Supply TXU Energy TX $55,000,000.00", "TX")
    assert not on_line("Electricity Supply TXU Energy $55,000,000.00", "TX")
    assert not on_line("total $155,000.00", "$55,000.00")
    assert on_line("a b c", "a b c")


def test_place_fragments_balances_around_the_row_and_refuses_a_missing_line():
    lines = ["Acme Paving", "Finance 1 SB Street Repair TX $5.00", "Company, LLC", "Other 2 SB Roof TX $6.00"]
    assert place_fragments(lines, ["Acme Paving", "Company, LLC"], anchor=1) == [0, 2]
    assert place_fragments(lines, ["Street Repair"], anchor=1) == [1]
    assert place_fragments(lines, ["Acme Paving", "Not There"], anchor=1) is None
    assert place_fragments(lines, ["Company, LLC", "Acme Paving"], anchor=1) is None  # out of order


def test_trade_match_is_whole_words_without_case():
    assert match_trades("ARC for Mowing Services", TRADES)["value"] == ["mowing-and-grounds"]
    assert match_trades("Snowmowing study", TRADES)["value"] == []
    label = match_trades("HVAC and Plumbing Repair", TRADES)
    assert label["value"] == ["hvac", "plumbing"]
    assert label["computed"] is True and label["inputs"] == ["bid_name"]


def test_a_row_with_no_first_cell_continues_the_row_above():
    rows = parse_registers._logical_rows([["Dept", "1", "Name"], [None, None, "second line"], ["Dept", "2", ""]])
    assert rows == [["Dept", "1", "Name\nsecond line"], ["Dept", "2", ""]]


# -- the stored Arlington file ----------------------------------------------------------

def test_every_row_of_the_stored_file_is_counted(parsed):
    assert parsed.rows_in == 339
    assert parsed.section_rows == 31
    assert len(parsed.records) + len(parsed.dropped) == parsed.rows_in
    assert parsed.dropped == []
    assert len({r["record_id"] for r in parsed.records}) == 339
    assert len({(r["row"]["page"], r["row"]["line"]) for r in parsed.records}) == 339


def test_a_plain_row_is_read_as_written(parsed):
    record = by_vendor(parsed, "TXU Energy")
    assert record["contract_number"]["value"] == "16-0134"
    assert record["bid_name"]["value"] == "Electricity Supply"
    assert record["amount"] == {"value": 55000000.0, "quote": "$55,000,000.00", "page": 3,
                                "lines": record["amount"]["lines"], "rule": "USD", "basis": "as listed"}
    assert record["origin_date"]["value"] == "2016-06-30" and record["origin_date"]["quote"] == "6/30/2016"
    assert record["term_start"]["value"] == "2017-06-01" and record["term_start"]["quote"] == "6 1 17"
    assert record["term_end"]["value"] == "2026-12-31" and record["term_end"]["quote"] == "12 31 26"
    assert record["renewals_left"]["value"] == "NONE"
    assert record["action"] == "listed contract" and record["method"] == "parser" and record["verified"] is False
    assert record["fetched_at"] == CONTEXT["fetched_at"] and record["run_id"] == CONTEXT["run_id"]


def test_a_wrapped_name_keeps_each_line_and_its_line_number(parsed):
    record = by_vendor(parsed, "Oracle Elevator Holdco, Inc., dba Elevated Facility Services")
    vendor = record["vendor"]
    assert vendor["quote"] == "Oracle Elevator Holdco, Inc.,\ndba Elevated Facility Services"
    assert len(vendor["lines"]) == 2 and vendor["lines"][0] < record["row"]["line"] < vendor["lines"][1]
    stored = (ARLINGTON_TEXT / "page-0001.txt").read_text(encoding="utf-8").split("\n")
    for fragment, number in zip(vendor["quote"].split("\n"), vendor["lines"]):
        assert fragment in " ".join(stored[number - 1].split())


def test_an_empty_cell_leaves_the_field_out(parsed):
    record = by_vendor(parsed, "Bracewell & Giuliani, LLP")
    assert "contract_number" not in record and "amount" not in record and "term_end" not in record
    assert record["term_start"]["value"] == "2012-05-15"
    assert record["record_id"].startswith("arlington-none-")


def test_an_amount_that_is_not_dollars_is_kept_as_printed_with_no_value(parsed):
    printed = {r["amount"]["quote"] for r in parsed.records if "amount" in r and r["amount"]["value"] is None}
    assert printed == {"Revenue", "$30K Annually"}
    assert all(r["amount"]["rule"] == "USD" for r in parsed.records if "amount" in r)


def test_a_date_that_is_not_a_real_day_gets_no_value(parsed):
    odd = [r["term_end"] for r in parsed.records if "term_end" in r and r["term_end"]["value"] is None]
    assert [field["quote"] for field in odd] == ["9 31 28"]


def test_staff_columns_never_reach_a_record(parsed):
    with pdfplumber.open(ARLINGTON_PDF) as pdf:
        staff = {" ".join(row[4].split()) for page in pdf.pages for row in page.extract_tables()[0][1:]
                 if row[4] and len(row[4].split()) >= 2}
    assert len(staff) > 10
    allowed = {c["field"] for c in REGISTER["columns"] if c.get("field")} | {"trade"}
    for record in parsed.records:
        fields = {k: v for k, v in record.items() if isinstance(v, dict) and k != "row"}
        assert set(fields) <= allowed
        for field in fields.values():
            assert not isinstance(field.get("value"), str) or field["value"] not in staff


def test_a_row_the_stored_text_does_not_show_is_dropped_with_a_reason(tmp_path):
    text_dir = tmp_path / "text"
    shutil.copytree(ARLINGTON_TEXT, text_dir)
    page = text_dir / "page-0003.txt"
    body = page.read_text(encoding="utf-8")
    assert body.count("$55,000,000.00") == 1
    page.write_text(body.replace("$55,000,000.00", "$55,000,000.01"), encoding="utf-8")
    result = parse_arlington_v1(ARLINGTON_PDF, text_dir, CONTEXT)
    assert result.rows_in == 339 and len(result.records) == 338
    assert result.dropped == [{"page": 3, "reason": "the row's amount and dates are not on one line of the stored text",
                               "hint": "16-0134 TXU Energy"}]


def test_a_changed_header_stops_the_parser(monkeypatch):
    header = list(parse_registers.ARLINGTON_HEADER)
    header[8] = "Contract Amount"
    monkeypatch.setattr(parse_registers, "ARLINGTON_HEADER", header)
    with pytest.raises(ParseError, match="header row changed"):
        parse_arlington_v1(ARLINGTON_PDF, ARLINGTON_TEXT, CONTEXT)


# -- second reading ------------------------------------------------------------------

def test_second_reading_drops_only_rows_the_other_reader_does_not_show_in_order(parsed):
    kept, unconfirmed = crossread.confirm(parsed.records, ARLINGTON_PDF, REGISTER)
    assert len(kept) == 338
    assert [r["vendor"]["value"] for r in unconfirmed] == ["Oracle Elevator Holdco, Inc., dba Elevated Facility Services"]


def test_second_reading_refuses_a_supplier_moved_to_another_row(parsed):
    import copy

    first, second = (copy.deepcopy(r) for r in parsed.records[5:7])
    assert first["row"]["page"] == second["row"]["page"]
    first["vendor"], second["vendor"] = second["vendor"], first["vendor"]
    kept, unconfirmed = crossread.confirm([first, second], ARLINGTON_PDF, REGISTER)
    assert kept == [] and len(unconfirmed) == 2
