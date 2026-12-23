import json
from datetime import datetime, timezone

import psutil

def get_ram_mb() -> float:
    ram_bytes = psutil.Process().memory_info().rss
    return round(ram_bytes / (1024*1024), 2)

def log_event(event: str, **fields: object) -> None:
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event": event,
        "ram_mb": get_ram_mb(),
        **fields,
    }
    print(json.dumps(payload))
