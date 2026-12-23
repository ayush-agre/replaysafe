CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS gold.dim_users(
    user_key INTEGER PRIMARY KEY,
    user_id TEXT UNIQUE NOT NULL,
    total_events INTEGER NOT NULL,
    total_amount DOUBLE PRECISION NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

TRUNCATE TABLE gold.dim_users CASCADE;

INSERT INTO gold.dim_users(user_key, user_id, total_events, total_amount)
SELECT 
    ROW_NUMBER() OVER(ORDER BY user_id) AS user_key,
    user_id,
    COUNT(*) AS total_events,
    SUM(amount) AS total_amount
FROM silver_events
GROUP BY user_id;

CREATE TABLE IF NOT EXISTS gold.fact_events(
    event_id TEXT PRIMARY KEY,
    user_key INTEGER NOT NULL REFERENCES gold.dim_users(user_key),
    event_type TEXT NOT NULL,
    amount DOUBLE PRECISION NOT NULL
);

TRUNCATE TABLE gold.fact_events;

INSERT INTO gold.fact_events(event_id, user_key, event_type, amount)
SELECT 
    s.event_id,
    d.user_key,
    s.event_type,
    s.amount
FROM silver_events s INNER JOIN gold.dim_users d ON s.user_id = d.user_id;