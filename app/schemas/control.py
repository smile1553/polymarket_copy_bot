from datetime import datetime

from pydantic import BaseModel


class ControlActionResponse(BaseModel):
    status: str
    message: str
    updated_at: datetime
