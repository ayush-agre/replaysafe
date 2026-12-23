import psycopg

def should_skip_file(conn:psycopg.Connection, file_hash: str) -> bool:
    row = conn.execute("SELECT status FROM manifest WHERE file_hash = %s", (file_hash,)).fetchone()
    return row is not None and row[0] == 'SUCCESS'

def mark_running(conn:psycopg.Connection, file_hash: str, file_name: str) -> None:
    with conn.transaction():
        conn.execute("""
        INSERT INTO manifest (file_hash, file_name, status)
        VALUES (%s, %s, 'RUNNING')
        ON CONFLICT (file_hash) DO UPDATE SET 
        status = 'RUNNING',
        error_reason = NULL,
        rows_read = 0,
        rows_written = 0,
        rows_rejected = 0,
        updated_at = NOW();
        """,
        (file_hash, file_name),
                     )

def mark_failed(conn:psycopg.Connection, file_hash: str, error_reason: str) -> None:
    conn.execute("""
        UPDATE manifest
        SET status = 'FAILED',
            error_reason = %s,
            updated_at = NOW()
            WHERE file_hash = %s""", (error_reason, file_hash))

def mark_success(conn:psycopg.Connection, file_hash: str) -> None:
    conn.execute("""
        UPDATE manifest
        SET status = 'SUCCESS',
            error_reason = NULL,
            updated_at = NOW()
            WHERE file_hash = %s""", (file_hash,))