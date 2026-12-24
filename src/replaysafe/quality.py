from pathlib import Path
import psycopg

def run_gold_sql(conn: psycopg.Connection, sql_path: Path) -> None:
    sql = sql_path.read_text(encoding="utf-8")
    with conn.transaction():
        conn.execute(sql)

def check_silver_quality(conn: psycopg.Connection) -> None:
    row = conn.execute("SELECT COUNT(*), COUNT(DISTINCT  event_id) FROM silver_events").fetchone()
    total_rows, unique_ids = row[0], row[1]

    if not total_rows:
        raise ValueError("Silver quality gate failed: silver_events is empty")
    if total_rows != unique_ids:
        raise ValueError("Silver quality gate failed: duplicate event_ids found")    

def check_gold_quality(conn:psycopg.Connection) -> None:
    silver = conn.execute("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM silver_events;").fetchone()
    gold = conn.execute("SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM gold.fact_events;").fetchone()

    silver_count, silver_sum = silver[0], silver[1]
    gold_count, gold_sum = gold[0], gold[1]

    if silver_count != gold_count:
        raise ValueError(f"Gold quality gate failed: row count mismatch (silver = {silver_count}, gold = {gold_count})")
    if abs(silver_sum - gold_sum) > 0.01:
        raise ValueError(f"Gold quality gate failed: amount mismatch (silver = {silver_sum}, gold = {gold_sum})")

    if silver_sum != gold_sum:
        raise ValueError(
            f"Gold quality gate failed: sum mismatch (silver = {silver_sum}, gold = {gold_sum})"
        )