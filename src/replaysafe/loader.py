import psycopg
from replaysafe.models import Event

def load_batch(conn: psycopg.Connection, valid_rows: list[Event], file_hash: str, dlq_rows: list[dict[str, str]]) -> None:
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute("""
            CREATE TEMP TABLE staging_events(
            event_id TEXT,
            user_id TEXT,
            event_type TEXT,
            amount DOUBLE PRECISION
            )
            ON COMMIT DROP;
            """)

            with cur.copy(
                "COPY staging_events (event_id, user_id, event_type, amount) FROM STDIN"
            ) as copy:
                for event in valid_rows:
                    copy.write_row((
                        event.event_id,
                        event.user_id,
                        event.event_type,
                        event.amount
                    ))

            cur.execute(
                """
                INSERT INTO silver_events(event_id, user_id, event_type, amount)
                SELECT DISTINCT ON (event_id) event_id, user_id, event_type, amount FROM staging_events
                ON CONFLICT (event_id) DO UPDATE SET
                    user_id = EXCLUDED.user_id,
                    event_type = EXCLUDED.event_type,
                    amount = EXCLUDED.amount; 
                """)

            for row in dlq_rows:
                cur.execute(
                    """
                    INSERT INTO dead_letter_records(file_hash, raw_payload, error_reason)
                    VALUES(%s, %s, %s)
                    """
                    ,
                    (file_hash, row["raw_payload"], row["error_reason"])
                )

            rows_written = len(valid_rows)
            rows_rejected = len(dlq_rows)
            rows_read = rows_written + rows_rejected

            cur.execute(
                """
                UPDATE manifest
                SET rows_read = rows_read + %s,
                    rows_written = rows_written + %s,
                    rows_rejected = rows_rejected + %s,
                    updated_at = NOW()
                WHERE file_hash = %s;
                """,
                (rows_read, rows_written, rows_rejected, file_hash)
                )