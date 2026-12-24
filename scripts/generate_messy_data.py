import argparse
import gzip
import json
import random
from pathlib import Path

VALID_EVENT_TYPES = [
    "purchase",
    "refund",
    "signup",
    "click",
    "flash sale",
    'promo "vip"',
    "reward_₹",
    "order_café",
]


def make_valid_line(
    valid_seq: int, rng: random.Random, dup_rate: float
) -> tuple[bytes, int]:
    # Reuse a recent event_id without storing past IDs in RAM
    if valid_seq >= 1 and rng.random() < dup_rate:
        event_num = rng.randint(max(1, valid_seq - 10_000), valid_seq)
    else:
        valid_seq += 1
        event_num = valid_seq

    record = {
        "event_id": f"m_{event_num}",
        "user_id": f"u_m_{rng.randint(1, 50_000)}",
        "event_type": rng.choice(VALID_EVENT_TYPES),
        "amount": round(rng.uniform(1.0, 5000.0), 2),
    }
    return (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8"), valid_seq


def make_bad_line(row_num: int, rng: random.Random) -> bytes:
    kind = rng.choice(["syntax", "bad_amount", "missing_field", "null_amount"])
    if kind == "syntax":
        return f"broken_json_line_{row_num}_{{unclosed\n".encode("utf-8")
    if kind == "bad_amount":
        record = {
            "event_id": f"m_bad_{row_num}",
            "user_id": f"u_m_{rng.randint(1, 50_000)}",
            "event_type": "purchase",
            "amount": "not_a_number",
        }
        return (json.dumps(record) + "\n").encode("utf-8")
    if kind == "missing_field":
        record = {
            "event_id": f"m_bad_{row_num}",
            "event_type": "purchase",
            "amount": 10.0,
        }
        return (json.dumps(record) + "\n").encode("utf-8")
    record = {
        "event_id": f"m_bad_{row_num}",
        "user_id": f"u_m_{rng.randint(1, 50_000)}",
        "event_type": "refund",
        "amount": None,
    }
    return (json.dumps(record) + "\n").encode("utf-8")


def generate(
    output_path: Path,
    target_mb: float,
    bad_rate: float,
    dup_rate: float,
    batch_align: int,
    compress_level: int,
    seed: int,
    include_null_byte: bool,
    include_nan: bool,
    include_bad_utf8: bool,
    truncate_gzip: bool,
) -> None:
    if not 0.0 <= bad_rate <= 1.0:
        raise ValueError("--bad-rate must be between 0.0 and 1.0")
    if not 0.0 <= dup_rate <= 1.0:
        raise ValueError("--dup-rate must be between 0.0 and 1.0")
    if target_mb <= 0:
        raise ValueError("--target-mb must be greater than 0")
    if batch_align <= 0:
        raise ValueError("--batch-align must be greater than 0")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    target_bytes = int(target_mb * 1024 * 1024)
    rng = random.Random(seed)

    chaos_pending: list[bytes] = []
    if include_null_byte:
        chaos_pending.append(
            b'{"event_id": "m_chaos_null", "user_id": "u_null\\u0000x", "event_type": "purchase", "amount": 10.0}\n'
        )
    if include_nan:
        chaos_pending.append(
            b'{"event_id": "m_chaos_nan", "user_id": "u_nan", "event_type": "purchase", "amount": "NaN"}\n'
        )
    if include_bad_utf8:
        chaos_pending.append(
            b'{"event_id": "m_chaos_utf8", "user_id": "u_utf8", "event_type": "bad_\xff\xfe", "amount": 10.0}\n'
        )

    total_lines = 0
    valid_seq = 0
    bad_count = 0
    chaos_count = 0
    raw_bytes = 0
    batches = 0

    with open(output_path, "wb") as raw_file:
        with gzip.GzipFile(
            fileobj=raw_file, mode="wb", compresslevel=compress_level
        ) as gz:
            while raw_file.tell() < target_bytes:
                batch_written = 0
                if chaos_pending:
                    for line in chaos_pending:
                        gz.write(line)
                        raw_bytes += len(line)
                        total_lines += 1
                        chaos_count += 1
                        batch_written += 1
                    chaos_pending.clear()

                for _ in range(max(0, batch_align - batch_written)):
                    total_lines += 1
                    if rng.random() < bad_rate:
                        line = make_bad_line(total_lines, rng)
                        bad_count += 1
                    else:
                        line, valid_seq = make_valid_line(valid_seq, rng, dup_rate)

                    gz.write(line)
                    raw_bytes += len(line)

                batches += 1
                if batches % 20 == 0:
                    print(
                        f"  ... {total_lines:,} rows | "
                        f"{raw_file.tell() / (1024 * 1024):.2f} MB compressed"
                    )

    compressed_bytes = output_path.stat().st_size
    if truncate_gzip and compressed_bytes > 100:
        with open(output_path, "r+b") as raw_file:
            raw_file.truncate(compressed_bytes - 50)
        compressed_bytes -= 50

    actual_bad_pct = (bad_count / total_lines * 100) if total_lines else 0.0
    print(f"\nCreated: {output_path}")
    print(f"Total rows:        {total_lines:,} ({batches} batches of {batch_align:,})")
    print(f"Unique valid IDs:  {valid_seq:,} (prefix: m_*)")
    print(f"Normal bad rows:   {bad_count:,} ({actual_bad_pct:.2f}%)")
    if chaos_count:
        print(f"Chaos rows added:  {chaos_count}")
    print(f"Uncompressed size: {raw_bytes / (1024 * 1024):.2f} MB")
    print(f"Compressed size:   {compressed_bytes / (1024 * 1024):.2f} MB")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate messy .jsonl.gz test files for ReplaySafe"
    )
    parser.add_argument(
        "--output", type=Path, default=Path("data/messy_15mb.jsonl.gz")
    )
    parser.add_argument("--target-mb", type=float, default=15.0)
    parser.add_argument("--bad-rate", type=float, default=0.015)
    parser.add_argument("--dup-rate", type=float, default=0.05)
    parser.add_argument("--batch-align", type=int, default=5000)
    parser.add_argument(
        "--compress-level", type=int, default=1, choices=range(1, 10)
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--include-null-byte", action="store_true")
    parser.add_argument("--include-nan", action="store_true")
    parser.add_argument("--include-bad-utf8", action="store_true")
    parser.add_argument("--truncate-gzip", action="store_true")
    args = parser.parse_args()

    generate(
        output_path=args.output,
        target_mb=args.target_mb,
        bad_rate=args.bad_rate,
        dup_rate=args.dup_rate,
        batch_align=args.batch_align,
        compress_level=args.compress_level,
        seed=args.seed,
        include_null_byte=args.include_null_byte,
        include_nan=args.include_nan,
        include_bad_utf8=args.include_bad_utf8,
        truncate_gzip=args.truncate_gzip,
    )


if __name__ == "__main__":
    main()