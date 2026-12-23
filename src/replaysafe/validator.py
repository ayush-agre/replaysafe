from pydantic import ValidationError 
from replaysafe.models import Event

def validate_batch(raw_lines: list[str]) -> tuple[list[Event], list[dict[str, str]]]:
    valid_rows: list[Event] = []
    dlq_rows: list[dict[str, str]] = []

    for line in raw_lines:
        try:
            valid: Event = Event.model_validate_json(line)
            valid_rows.append(valid)
        except ValidationError as err:
            error_dict: dict[str, str] = {"raw_payload" : line, "error_reason" : str(err)}
            dlq_rows.append(error_dict)
    return valid_rows, dlq_rows


def check_dlq_threshold(total_rows: int, dlq_count: int, max_rate: float = 0.05):
    if total_rows == 0:
        return

    failure_rate: float = dlq_count/total_rows
    if failure_rate > max_rate:
        raise ValueError(f"DLQ threshold exceeded: {failure_rate:.1%} > {max_rate:.1%}")
    