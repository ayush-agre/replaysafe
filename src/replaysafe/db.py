from dotenv import load_dotenv
import psycopg
import os

def get_connection() -> psycopg.connection:
    load_dotenv()
    db_url = os.environ["DATABASE_URL"]

    return psycopg.connect(db_url, autocommit=True)

def init_db(conn: psycopg.connection) -> None:
    with conn.transaction():
        conn.execute("""
        CREATE TABLE IF NOT EXISTS manifest(
            file_hash TEXT PRIMARY KEY,
            file_name TEXT NOT NULL,
            status TEXT NOT NULL,
            rows_read INT NOT NULL DEFAULT 0,
            rows_written INT NOT NULL DEFAULT 0,
            rows_rejected INT NOT NULL DEFAULT 0,
            error_reason TEXT,
            updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
     """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS silver_events(
            event_id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            amount DOUBLE PRECISION NOT NULL
        );
     """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS dead_letter_records(
            id SERIAL PRIMARY KEY,
            file_hash TEXT NOT NULL,
            raw_payload TEXT NOT NULL,
            error_reason TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
        );
     """)