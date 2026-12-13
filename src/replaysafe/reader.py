import gzip
from collections.abc import Iterator
from pathlib import Path

def read_batches(file_path: Path, batch_size: int = 2) -> Iterator[list[str]]:
    batch: list[str] = []

    with gzip.open(file_path, mode = "rt", encoding = "utf-8") as file:
        for line in file:
            line = line.strip()
            if line == "":
                continue
            batch.append(line)
            if len(batch) == batch_size:
                yield batch
                batch = []

    if len(batch) != 0:
        yield batch
            