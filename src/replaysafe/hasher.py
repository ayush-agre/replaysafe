import hashlib 
from pathlib import Path

def hash_file(file_path: Path) -> str:
    with open(file_path, mode = "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()