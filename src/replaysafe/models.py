from pydantic import BaseModel, Field, field_validator
from decimal import Decimal
from typing import Any

FOREIGN_CURRENCY_SYMBOLS = ("$", "€", "£", "¥")
MISSING_TOKENS = {"", "n/a", "null", "none", "nan", "inf", "-inf", "infinity", "-infinity"}

class Event(BaseModel):
    """Cleaned, validated event contract (amounts are INR-only)"""

    event_id: str
    user_id: str
    event_type: str
    amount: Decimal = Field(allow_inf_nan = False, max_digit = 18)

    @field_validator("event_id", "user_id", "event_type", mode = "before")
    @classmethod
    def clean_text(cls, v: Any) -> Any:
        if isinstance(v, str):
            if "\x00" in v:
                raise ValueError("Null byte not allowed")
            cleaned = " ".join(v.strip().split())
            if not cleaned:
                raise ValueError("Field cannot be blank")
            return cleaned
        return v

    @field_validator("event_type", mode = "after")
    @classmethod
    def normalize_event_type(cls, v: str) -> str:
        return v.lower().replace(" ", "_")

    @field_validator("amount", mode = "after")
    @classmethod
    def quantize_amount(cls, v: Decimal) -> Decimal:
        if not v.is_finite():
            raise ValueError("Amount must be finite (no NAN/infinity)")
        return v.quantize(Decimal("0.01"))