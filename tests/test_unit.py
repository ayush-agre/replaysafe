import gzip
import json
from pathlib import Path
import pytest
from replaysafe.hasher import hash_file
from replaysafe.reader import read_batches
from replaysafe.validator import check_dlq_threshold, validate_batch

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
