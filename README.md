# ReplaySafe

[![ReplaySafe CI](https://github.com/ayush-agre/replaysafe/actions/workflows/ci.yml/badge.svg)](https://github.com/ayush-agre/replaysafe/actions/workflows/ci.yml)

A containerized, memory-bounded Python + PostgreSQL ingestion pipeline built to handle replays, dirty records, crashes, and silent join fan-out on compressed `.jsonl.gz` event files.

## Pipeline Flow

```text
.jsonl.gz input
  -> SHA-256 file fingerprint (hasher.py)
  -> Manifest gatekeeper: skip if already SUCCESS (manifest.py)
  -> Streaming gzip reader in fixed batches, default 5,000 rows (reader.py)
  -> Pydantic v2 cleaning + validation (models.py, validator.py)
       |-- valid rows   -> temp staging COPY -> upsert into silver_events (loader.py)
       |-- invalid rows -> dead_letter_records with error_reason
       |-- >5% bad in any batch -> mark FAILED and exit 1
  -> Post-ingestion Silver quality gate (quality.py)
  -> Atomic Gold Star Schema rebuild: gold.dim_users + gold.fact_events (sql/gold.sql)
  -> Post-ingestion Gold reconciliation gate: row count + exact sum match (quality.py)
  -> Mark manifest SUCCESS + structured JSON logs with RAM & timing (logger.py)
```

## Key Safeguards

* **Constant-memory streaming:** Reads `.jsonl.gz` via a Python `yield` generator inside a Docker container capped at `mem_limit: 256m`.
* **Idempotency & crash safety:** File-byte SHA-256 checks in `manifest` skip already-completed files even if renamed; per-batch temp-table `COPY` + `INSERT ... ON CONFLICT (event_id) DO UPDATE`, DLQ writes, and `manifest` progress counters commit inside one PostgreSQL transaction.
* **Data cleaning vs. quarantine (INR-only):** Trims/collapses whitespace, lowercases and snake-cases `event_type`, strips `₹` and commas from INR strings, and enforces `Decimal` / `NUMERIC(18, 2)`. Foreign currency symbols (`$`, `€`, `£`, `¥`), null bytes (`\x00`), `NaN`/`Infinity`, blank fields, malformed JSON, and missing fields are quarantined to `dead_letter_records` rather than guessed.
* **Data quality gates:** Verifies `silver_events` is non-empty and duplicate-free, then verifies exact row count and `SUM(amount)` parity between `silver_events` and `gold.fact_events` before marking `SUCCESS`.

## Measured Benchmark (15 MB Compressed / 1.025M Rows)

Generated with `scripts/generate_messy_data.py` (`--target-mb 15`, 1.50% malformed rows, 5% duplicate `event_id`s, batch size `5,000`) and run inside the `256 MB` RAM-capped Docker container:

| Metric | Measured Result |
| --- | --- |
| Input file | `15.02 MB` compressed / `91.58 MB` uncompressed (~6.1x gzip ratio) |
| Total rows processed | `1,025,000` (205 batches of `5,000`) |
| Valid rows sent to upsert | `1,009,586` (`959,183` unique `m_*` IDs; `50,403` duplicates collapsed) |
| Invalid rows quarantined (DLQ) | `15,414` (`1.50%`) |
| `silver_events` / `gold.fact_events` rows | `959,206` each (incl. 23 baseline rows; exact match) |
| `gold.dim_users` rows | `50,023` (incl. 23 baseline users) |
| Runtime (`elapsed_s`) | `41.946 s` (~`24,436` rows/s, ~`2.18 MB/s` uncompressed) |
| Memory (`ram_mb`) | `53.87 MB` start -> `62.16 MB` end (**+8.29 MB** growth) |

*Note: This benchmark was measured before upgrading `amount` from `DOUBLE PRECISION` to `NUMERIC(18, 2)`. That run surfaced a `0.000017` binary rounding drift in `SUM(amount)` (`2397312943.330017`), which directly motivated the switch to exact `Decimal` / `NUMERIC(18, 2)` and exact sum equality in `check_gold_quality`. Logged `ram_mb` reflects start/end RSS snapshots rather than mid-run peak RSS.*

## Quick Start

### 1. Configure environment

```powershell
Copy-Item .env.example .env
# Edit .env and set your local database credentials
```

*(On Linux/macOS, use `cp .env.example .env`.)*

### 2. Start PostgreSQL and build the pipeline image

```powershell
# Windows (PowerShell helper)
.\run.ps1 up
.\run.ps1 build

# Cross-platform (Docker Compose)
docker compose up -d
docker compose build pipeline
```

### 3. Generate a messy test file & ingest

```powershell
uv run python scripts/generate_messy_data.py --output data/messy_15mb.jsonl.gz --target-mb 15

# Windows
.\run.ps1 ingest data/messy_15mb.jsonl.gz

# Cross-platform
docker compose run --rm pipeline data/messy_15mb.jsonl.gz --batch-size 5000
```

### 4. Inspect results & run tests

```powershell
.\run.ps1 status   # Latest 10 runs from manifest
.\run.ps1 counts   # Row counts across silver, dlq, and gold
.\run.ps1 total    # Silver vs Gold SUM(amount) parity check
.\run.ps1 test     # uv run pytest -v
.\run.ps1 stop     # Stop Postgres (volume data persists)
```

*(For one-off queries: `.\run.ps1 sql "SELECT * FROM silver_events LIMIT 5;"` or `.\run.ps1 psql`. For a local Python run without Docker: `uv run python -m replaysafe.cli data/your_file.jsonl.gz --batch-size 5000`.)*

## Project Structure

```text
replaysafe/
├── .github/workflows/ci.yml      # GitHub Actions unit test workflow
├── scripts/generate_messy_data.py # Streaming synthetic messy .jsonl.gz generator
├── sql/gold.sql                  # Atomic Gold Star Schema rebuild (dim_users, fact_events)
├── src/replaysafe/
│   ├── cli.py                    # argparse entrypoint
│   ├── db.py                     # psycopg v3 connection & DDL initialization
│   ├── hasher.py                 # Streaming SHA-256 file fingerprinter
│   ├── loader.py                 # Atomic staging COPY + upsert, DLQ & manifest update
│   ├── logger.py                 # Structured JSON logger with RSS memory & timing
│   ├── manifest.py               # Run gatekeeper & RUNNING/FAILED/SUCCESS state
│   ├── models.py                 # Pydantic v2 Event cleaning & INR validation contract
│   ├── pipeline.py               # End-to-end orchestration & 5% DLQ brake
│   ├── quality.py                # Silver & Gold reconciliation gates + Gold SQL runner
│   ├── reader.py                 # Streaming gzip batch generator (yield)
│   └── validator.py              # Batch validator & 5% failure-rate threshold check
├── tests/test_unit.py            # Automated unit tests (pytest)
├── .env.example                  # Placeholder environment variable template
├── Dockerfile                    # Python 3.12 + uv production image
├── docker-compose.yml            # Postgres 16 (named volume) + pipeline (256 MB cap)
└── run.ps1                       # PowerShell shortcut commands
```

## Known Limitations (v1 Scope)

* **Single-node PostgreSQL target:** Built for reliable batch ingestion; multi-GB columnar analytics belong on Parquet/Spark/Databricks rather than scaling `silver_events` indefinitely.
* **Row-by-row DLQ inserts & full Gold rebuilds:** Past ~1M rows, per-row `INSERT`s into `dead_letter_records` and full `TRUNCATE ... CASCADE` Gold rebuilds become the primary latency bottlenecks.
* **No event timestamp ordering yet:** `SELECT DISTINCT ON (event_id)` in `loader.py` has no `ORDER BY timestamp`, so duplicate IDs within the same batch keep an arbitrary copy.
* **DLQ deduplication on replay:** `dead_letter_records` has no unique payload hash key yet, so replaying a partially failed file can re-insert rejected rows from earlier batches.
* **Uncaught stream corruption & peak RSS:** Truncated `.gz` tails (`EOFError`/`zlib.error`), invalid UTF-8 bytes, and oversized single lines are not yet trapped before `mark_failed()`, and `logger.py` records start/end RSS rather than mid-run peak RSS.
* **INR-only currency scope:** Amounts are assumed to be INR; `$`, `€`, `£`, and `¥` are quarantined rather than converted.
* **Unit-only CI:** GitHub Actions runs `pytest` on `tests/test_unit.py` without a live PostgreSQL service container.