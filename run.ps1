param(
    [Parameter(Position = 0)][string]$Task = "help",
    [Parameter(Position = 1)][string]$Arg = "",
    [int]$BatchSize = 5000
)

switch ($Task) {
    "up"     { docker compose up -d; docker compose ps }
    "stop"   { docker compose stop }
    "build"  { docker compose build pipeline }
    "ingest" {
        if (-not $Arg) { Write-Error "Usage: .\run.ps1 ingest data/your_file.jsonl.gz [-BatchSize 5000]"; exit 1 }
        docker compose run --rm pipeline $Arg --batch-size $BatchSize
    }
    "test"   { uv run pytest -v }
    "status" {
        docker exec -it replaysafe_postgres psql -U replaysafe -d replaysafe_db -c "SELECT file_name, status, rows_read, rows_written, rows_rejected, error_reason FROM manifest ORDER BY updated_at DESC LIMIT 10;"
    }
    "counts" {
        docker exec -it replaysafe_postgres psql -U replaysafe -d replaysafe_db -c "SELECT 'silver' AS layer, COUNT(*) FROM silver_events UNION ALL SELECT 'dlq', COUNT(*) FROM dead_letter_records UNION ALL SELECT 'gold_users', COUNT(*) FROM gold.dim_users UNION ALL SELECT 'gold_facts', COUNT(*) FROM gold.fact_events;"
    }
    "total"  {
        docker exec -it replaysafe_postgres psql -U replaysafe -d replaysafe_db -c "SELECT SUM(amount) AS silver_total FROM silver_events; SELECT SUM(amount) AS gold_total FROM gold.fact_events;"
    }
    "sql"    { docker exec -it replaysafe_postgres psql -U replaysafe -d replaysafe_db -c $Arg }
    "psql"   { docker exec -it replaysafe_postgres psql -U replaysafe -d replaysafe_db }
    default  {
        Write-Host "  .\run.ps1 up | stop | build | test | status | counts | total | psql"
        Write-Host "  .\run.ps1 ingest data/your_file.jsonl.gz [-BatchSize 2]"
        Write-Host "  .\run.ps1 sql `"SELECT * FROM silver_events LIMIT 5;`""
    }
}