import argparse
from pathlib import Path

from replaysafe.pipeline import run


def main() -> None:
    parser = argparse.ArgumentParser(description="ReplaySafe ingestion pipeline")
    parser.add_argument("file_path", type=Path, help="Path to the .jsonl.gz file")
    parser.add_argument("--batch-size", type=int, default=5000, help="Rows per batch")
    args = parser.parse_args()

    run(file_path=args.file_path, batch_size=args.batch_size)


if __name__ == "__main__":
    main()