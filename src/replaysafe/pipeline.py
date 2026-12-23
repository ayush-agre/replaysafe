from pathlib import Path
from replaysafe.db import get_connection, init_db
from replaysafe.hasher import hash_file
from replaysafe.manifest import should_skip_file, mark_running, mark_failed, mark_success
from replaysafe.reader import read_batches
from replaysafe.validator import validate_batch
from replaysafe.loader import load_batch
from replaysafe.quality import run_gold_sql, check_gold_quality, check_silver_quality
import time
from replaysafe.logger import log_event


def run(file_path: Path, batch_size: int = 5000) -> None:
    start_time = time.perf_counter()
    conn = get_connection()
    init_db(conn)
    file_hash = hash_file(file_path)
    if should_skip_file(conn, file_hash) == True:
        log_event(
            "pipeline_skipped",
            file = file_path.name,
            elapsed_s = round(time.perf_counter() - start_time, 3),
        )
        conn.close()
        return
    mark_running(conn, file_hash, file_path.name)
    log_event("pipeline_started", file = file_path.name, batch_size = batch_size)

    try:
        for batch in read_batches(file_path, batch_size):
            valid_rows, dlq_rows = validate_batch(batch)
            if len(dlq_rows)/len(batch) > 0.05:
                reason = "Batch DLQ threshold exceeded (>5%)"
                mark_failed(conn, file_hash, reason)
                log_event(
                    "pipeline_failed",
                    file = file_path.name,
                    reason = reason,
                    elapsed_S = round(time.perf_counter() - start_time, 3),
                )
                raise SystemExit(1)
            load_batch(conn, valid_rows, file_hash, dlq_rows)
        check_silver_quality(conn)
        run_gold_sql(conn, Path("sql/gold.sql"))
        check_gold_quality(conn)
        mark_success(conn, file_hash)
        log_event(
            "pipeline_completed",
            file = file_path.name,
            elapsed_s = round(time.perf_counter() - start_time, 3),
        )
    except ValueError as e:
        mark_failed(conn, file_hash, str(e))
        log_event(
            "pipeline_failed",
            file = file_path.name,
            reason = str(e),
            elapsed_S = round(time.perf_counter() - start_time, 3),
        )
        raise SystemExit(1)
    finally:
        conn.close()


