"""Parser tests. The Arlington cases read the real file the probe stored."""
from __future__ import annotations

import shutil

import pdfplumber
import pytest
import yaml

from pipeline import crossread, parse_registers
from pipeline.parse_registers import (ParseError, match_trades, on_line, parse_arlington_v2, read_m_d_yy, read_mdy4,
                                      read_usd, record_id)
from tests.conftest import (ARLINGTON_ID, ARLINGTON_PDF, ARLINGTON_SHA, ARLINGTON_TEXT, REPO, edited_list, staff_name_past_its_cell,
                            text_below_the_table)

TRADES = yaml.safe_load((REPO / "config" / "trades.yaml").read_text(encoding="utf-8"))["trades"]
REGISTERS = yaml.safe_load((REPO / "config" / "registers.yaml").read_text(encoding="utf-8"))["registers"]
REGISTER = REGISTERS[0]
CONTEXT = {
    "source_id": ARLINGTON_ID, "agency": "City of Arlington", "action": REGISTER["action"],
    "amount_basis": REGISTER["amount_basis"], "record_prefix": REGISTER["record_prefix"],
    "source_url": "https://example.org/list.pdf", "source_sha256": ARLINGTON_SHA,
    "source_path": f"raw/{ARLINGTON_ID}/{ARLINGTON_SHA}.pdf", "fetched_at": "2026-12-27T06:33:37Z",
    "run_id": "2026-12-27T0633Z", "trades": TRADES,
}


@pytest.fixture(scope="module")
def parsed():
    return parse_arlington_v2(ARLINGTON_PDF, ARLINGTON_TEXT, CONTEXT)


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


def test_trade_match_is_whole_words_without_case():
    assert match_trades("ARC for Mowing Services", TRADES)["value"] == ["mowing-and-grounds"]
    assert match_trades("Snowmowing study", TRADES)["value"] == []
    label = match_trades("HVAC and Plumbing Repair", TRADES)
    assert label["value"] == ["hvac", "plumbing"]
    assert label["computed"] is True and label["inputs"] == ["bid_name"]
    # A match word may sit across a line break of the bid name.
    assert match_trades("Annual Contract for Grounds\nMaintenance of Medians", TRADES)["value"] == ["mowing-and-grounds"]


def test_record_id_ignores_where_the_text_wraps():
    one = record_id("arlington", "24-0169", "Acme Paving\nCompany, LLC", "Street Repair")
    assert one == record_id("arlington", "24-0169", "Acme\nPaving Company, LLC", "Street\nRepair")
    assert one.startswith("arlington-24-0169-") and len(one.rsplit("-", 1)[1]) == 8
    assert one != record_id("arlington", "24-0169", "Acme Paving Company, Inc.", "Street Repair")
    assert record_id("arlington", "", "Acme", "Repair").startswith("arlington-none-")


def test_a_row_with_no_first_cell_continues_the_row_above():
    rows = parse_registers._logical_rows([["Dept", "1", "Name"], [None, None, "second line"], ["Dept", "2", ""]], [False, True, False])
    assert rows == [(["Dept", "1", "Name\nsecond line"], True), (["Dept", "2", ""], False)]
    assert parse_registers._logical_rows([["Dept"], [None]], [True, False])[0][1] is True


def test_the_filled_columns_are_the_config_s_and_both_programs_find_the_same_parts():
    """SPEC R17. Each filled column alone shows a part, and so does a dash. A part takes the row across the page break with it."""
    from verify.verify import parts_of_rows

    assert all(any(column.get("always_filled") for column in register["columns"]) for register in REGISTERS)
    filled = [at for at, column in enumerate(REGISTER["columns"]) if column.get("always_filled")]
    heads = [at for at, name in enumerate(parse_registers.ARLINGTON_HEADER) if name]
    assert tuple(heads[at] for at in filled) == parse_registers.ARLINGTON_FILLED and filled == [0, 3, 4, 5, 6, 9]
    whole = ["x"] * len(parse_registers.ARLINGTON_HEADER)
    for at in filled:
        for mark in ("", "-"):
            part = [mark if i == at else "x" for i in range(len(whole))]
            for order, parts in (([(1, whole), (1, part), (1, whole), (2, whole)], {1}), ([(1, whole), (1, part), (2, whole)], {1, 2}),
                                 ([(1, whole), (2, part), (2, whole)], {0, 1}), ([(1, whole), (1, whole), (2, part)], {1, 2})):
                assert parse_registers._parts([(page, n, cells, False) for n, (page, cells) in enumerate(order)]) == parts
                rows = {(page, n): [[cell] if cell else [] for cell in cells] for n, (page, cells) in enumerate(order)}
                assert {n for _, n in parts_of_rows(rows, filled)} == parts


def test_a_held_back_row_is_held_back_whatever_else_is_wrong_with_it(tmp_path, monkeypatch):
    """SPEC R16. The list's reason comes first, and a number that wraps in its cell is the same number."""
    (tmp_path / "a.pdf").write_bytes(edited_list(staff_name_past_its_cell))
    read = parse_registers._logical_rows
    monkeypatch.setattr(parse_registers, "_logical_rows", lambda table, over: [
        ([cell.replace("24-0172R1", "24-\n0172R1") for cell in cells], runs_over) for cells, runs_over in read(table, over)])
    held = parse_arlington_v2(tmp_path / "a.pdf", ARLINGTON_TEXT, {**CONTEXT, "withhold": {"25-0321": "why", "24-0172R1": "why"}})
    assert {(d["page"], d["row"]): d["reason"] for d in held.dropped} == {(2, 2): "held back: why", (2, 22): "held back: why"}


def test_text_below_the_table_stops_the_parser(tmp_path):
    """SPEC R13. It can be a row whose last line the file does not draw. The last good records stay up."""
    (tmp_path / "a.pdf").write_bytes(edited_list(text_below_the_table))
    with pytest.raises(ParseError, match="page 2: text stands above or below the table"):
        parse_arlington_v2(tmp_path / "a.pdf", ARLINGTON_TEXT, CONTEXT)


# -- the stored Arlington file ----------------------------------------------------------

def test_every_row_of_the_stored_file_is_counted(parsed):
    assert parsed.rows_in == 339
    assert parsed.section_rows == 31
    assert len(parsed.records) + len(parsed.dropped) == parsed.rows_in
    assert parsed.dropped == []
    assert len({r["record_id"] for r in parsed.records}) == 339
    assert len({(r["row"]["page"], r["row"]["row"]) for r in parsed.records}) == 339
    assert parsed.records[0]["row"] == {"page": 1, "row": 1}


def test_a_plain_row_is_read_as_written(parsed):
    record = by_vendor(parsed, "TXU Energy")
    assert record["contract_number"]["value"] == "16-0134"
    assert record["bid_name"]["value"] == "Electricity Supply"
    assert record["amount"] == {"value": 55000000.0, "quote": "$55,000,000.00", "page": 3, "rule": "USD",
                                "basis": "as listed"}
    assert record["vendor"] == {"value": "TXU Energy", "quote": "TXU Energy", "page": 3, "rule": "TEXT"}
    assert record["row"]["page"] == 3 and record["parser"] == "arlington_v2"
    assert record["origin_date"]["value"] == "2016-06-30" and record["origin_date"]["quote"] == "6/30/2016"
    assert record["term_start"]["value"] == "2017-06-01" and record["term_start"]["quote"] == "6 1 17"
    assert record["term_end"]["value"] == "2026-12-31" and record["term_end"]["quote"] == "12 31 26"
    assert record["renewals_left"]["value"] == "NONE"
    assert record["action"] == "listed contract" and record["method"] == "parser" and record["verified"] is False
    assert record["fetched_at"] == CONTEXT["fetched_at"] and record["run_id"] == CONTEXT["run_id"]


def test_a_wrapped_name_keeps_each_line(parsed):
    record = by_vendor(parsed, "Oracle Elevator Holdco, Inc.,\ndba Elevated Facility Services")
    assert record["vendor"]["quote"] == "Oracle Elevator Holdco, Inc.,\ndba Elevated Facility Services"
    stored = [" ".join(line.split()) for line in (ARLINGTON_TEXT / "page-0001.txt").read_text(encoding="utf-8").split("\n")]
    for line in record["vendor"]["quote"].split("\n"):
        assert any(line in stored_line for stored_line in stored)


def test_a_word_split_by_a_wrap_is_not_joined(parsed):
    """Review 2026-12-27, finding F1. The list prints Resolution as "Resoluti" and "on", and ESRI and Unisys
    each over two lines. A value joined with spaces said "Resoluti on", "E SRI" and "U nisys"."""
    by_number = {r["contract_number"]["quote"]: r for r in parsed.records if "contract_number" in r}
    assert by_number["24-0169"]["bid_method"] == {"value": "Resoluti\non", "quote": "Resoluti\non", "page": 4,
                                                  "rule": "TEXT"}
    vendor = by_number["26-0201a-k"]["vendor"]
    assert vendor["value"] == vendor["quote"] == ("Dell/SHI/CDW/Insight/NetSync/E\nSRI/PTG\n"
                                                  "/Carasoft/CyberOne/Microsoft/U\nnisys")
    wrapped = 0
    for record in parsed.records:
        for name, field in record.items():
            if isinstance(field, dict) and field.get("rule") == "TEXT":
                assert field["value"] == field["quote"], (record["record_id"], name)
                wrapped += "\n" in field["quote"]
    assert wrapped == 184  # every wrapped cell of the stored file keeps its line breaks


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
            assert not isinstance(field.get("value"), str) or " ".join(field["value"].split()) not in staff
            assert "lines" not in field


def test_a_row_the_stored_text_does_not_show_is_dropped_with_a_reason(tmp_path):
    text_dir = tmp_path / "text"
    shutil.copytree(ARLINGTON_TEXT, text_dir)
    page = text_dir / "page-0003.txt"
    body = page.read_text(encoding="utf-8")
    assert body.count("$55,000,000.00") == 1
    page.write_text(body.replace("$55,000,000.00", "$55,000,000.01"), encoding="utf-8")
    result = parse_arlington_v2(ARLINGTON_PDF, text_dir, CONTEXT)
    assert result.rows_in == 339 and len(result.records) == 338
    assert len(result.dropped) == 1
    dropped = result.dropped[0]
    assert dropped["page"] == 3 and dropped["hint"] == "16-0134"
    assert dropped["reason"] == "the amount is not in the stored page text as printed"
    assert (3, dropped["row"]) not in {(r["row"]["page"], r["row"]["row"]) for r in result.records}


def test_a_held_back_contract_is_dropped_with_its_reason_and_no_name():
    context = dict(CONTEXT, withhold={"16-0134": "a test reason"})
    result = parse_arlington_v2(ARLINGTON_PDF, ARLINGTON_TEXT, context)
    assert result.rows_in == 339 and len(result.records) == 338
    assert [(d["reason"], d["hint"]) for d in result.dropped] == [("held back: a test reason", "16-0134")]


def test_a_changed_header_stops_the_parser(monkeypatch):
    header = list(parse_registers.ARLINGTON_HEADER)
    header[8] = "Contract Amount"
    monkeypatch.setattr(parse_registers, "ARLINGTON_HEADER", header)
    with pytest.raises(ParseError, match="header row changed"):
        parse_arlington_v2(ARLINGTON_PDF, ARLINGTON_TEXT, CONTEXT)


# -- second reading ------------------------------------------------------------------

def test_second_reading_drops_only_rows_the_other_reader_does_not_show_in_order(parsed):
    kept, unconfirmed = crossread.confirm(parsed.records, ARLINGTON_PDF, REGISTER)
    assert len(kept) == 338
    assert [r["vendor"]["quote"] for r in unconfirmed] == ["Oracle Elevator Holdco, Inc.,\ndba Elevated Facility Services"]


def test_second_reading_refuses_a_supplier_moved_to_another_row(parsed):
    import copy

    first, second = (copy.deepcopy(r) for r in parsed.records[5:7])
    assert first["row"]["page"] == second["row"]["page"]
    first["vendor"], second["vendor"] = second["vendor"], first["vendor"]
    kept, unconfirmed = crossread.confirm([first, second], ARLINGTON_PDF, REGISTER)
    assert kept == [] and len(unconfirmed) == 2
