from pydantic import BaseModel

class Event(BaseModel):
    event_id: str
    user_id: str
    event_type: str
    amount: float