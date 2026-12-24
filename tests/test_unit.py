import gzip
import json
from pathlib import Path
import pytest
from replaysafe.hasher import hash_file
from replaysafe.reader import read_batches
from replaysafe.validator import check_dlq_threshold, validate_batch
from decimal import Decimal

def test_hash_file_is_deterministic_and_sensitive(tmp_path: Path) -> None:
    file_a = tmp_path / "a.txt"
    file_b = tmp_path / "b.txt"
    file_c = tmp_path / "c.txt"

    file_a.write_text("hello replaysafe", encoding = "utf-8")
    file_b.write_text("hello replaysafe", encoding = "utf-8")
    file_c.write_text("hello different", encoding = "utf-8")

    hash_a = hash_file(file_a)
    assert len(hash_a) == 64
    assert hash_a == hash_file(file_b)
    assert hash_a != hash_file(file_c)

def test_read_batches_splits_and_skips_blank_lines(tmp_path: Path) -> None:
    sample_gz = tmp_path / "sample.jsonl.gz"
    content = "line1\n\nline2\n  \nline3\n"
    with gzip.open(sample_gz, mode = "wt", encoding = "utf-8") as file:
        file.write(content)

    batches = list(read_batches(sample_gz, batch_size = 2))

    assert batches == [["line1", "line2"], ["line3"]]

def test_validate_batch_seprates_valid_and_invalid() -> None:
    good_line = json.dumps(
        {"event_id": "evt_1", "user_id": "u_1", "event_type": "purchase", "amount": 100.5}
    )

    bad_line = json.dumps(
        {"event_id": "evt_2", "user_id": "u_1", "event_type": "purchase", "amount": "not a number"}
    )

    valid_rows, dlq_count = validate_batch([good_line, bad_line])

    assert len(valid_rows) == 1
    assert valid_rows[0].event_id == "evt_1"
    assert valid_rows[0].amount == 100.5

    assert len(dlq_count) == 1
    assert dlq_count[0]["raw_payload"] == bad_line
    assert "error_reason" in dlq_count[0]

def test_check_dlq_threshold() -> None:
    check_dlq_threshold(total_rows = 0, dlq_count = 0)
    check_dlq_threshold(total_rows = 100, dlq_count = 5)

    with pytest.raises(ValueError, match = "DLQ threshold exceeded"):
        check_dlq_threshold(total_rows = 100, dlq_count = 6)

def test_validate_batch_cleans_messy_inr_and_text() -> None:
    messy_valid = json.dumps(
        {
            "event_id": "  evt_clean_1  ",
            "user_id": "  u_99 ",
            "event_type": "  Flash  Sale  ",
            "amount": "  ₹1,250.50  ",
        }
    )
            
    valid_rows, dlq_rows = validate_batch([messy_valid])

    assert len(dlq_rows) == 0
    assert len(valid_rows) == 1
    assert valid_rows[0].event_id == "evt_clean_1"
    assert valid_rows[0].user_id == "u_99"
    assert valid_rows[0].event_type == "flash_sale"
    assert valid_rows[0].amount == Decimal("1250.50")

def test_validate_batch_quarantines_foreign_currency_null_byte_and_nan() -> None:
    bad_rows = [
        json.dumps({"event_id": "e1", "user_id": "u1", "event_type": "sale", "amount": "$50.00"}),
        json.dumps({"event_id": "e2", "user_id": "u\x00bad", "event_type": "sale", "amount": 10}),
        json.dumps({"event_id": "e3", "user_id": "u1", "event_type": "sale", "amount": "NAN"}),
        json.dumps({"event_id": "e4", "user_id": "u1", "event_type": "sale", "amount": "Infinity"}),
        json.dumps({"event_id": "e5", "user_id": "u1", "event_type": "   ", "amount": 10}),
        json.dumps({"event_id": "e6", "user_id": "u1", "event_type": "sale", "amount": "N/A"})
    ]

    valid_rows, dlq_rows = validate_batch(bad_rows)

    assert len(valid_rows) == 0
    assert len(dlq_rows) == len(bad_rows)