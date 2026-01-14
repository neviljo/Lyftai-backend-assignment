from datetime import datetime
from typing import Optional
from sqlalchemy import String, DateTime, Text, Index
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from pydantic import BaseModel, Field, field_validator
import re

# --- SQLAlchemy Models ---
class Base(DeclarativeBase):
    pass

class Message(Base):
    __tablename__ = "messages"

    message_id: Mapped[str] = mapped_column(String, primary_key=True)
    from_msisdn: Mapped[str] = mapped_column(String, nullable=False)
    to_msisdn: Mapped[str] = mapped_column(String, nullable=False)
    ts: Mapped[datetime] = mapped_column(DateTime, nullable=False) # Store as native datetime
    text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    # Index for filtering/ordering if needed (though SQLite handles PK well)
    __table_args__ = (
        Index("idx_messages_ts", "ts"),
    )

# --- Pydantic Schemas ---

class WebhookRequest(BaseModel):
    message_id: str = Field(min_length=1)
    from_: str = Field(alias="from")
    to: str
    ts: datetime
    text: Optional[str] = Field(None, max_length=4096)

    # Validation: E.164-like (start with +, digits only)
    @field_validator('from_', 'to')
    @classmethod
    def validate_e164(cls, v: str) -> str:
        if not re.match(r"^\+\d+$", v):
            raise ValueError("Must be in E.164 format (e.g., +1234567890)")
        return v
    
    class ConfigDict:
        populate_by_name = True

class MessageResponse(BaseModel):
    message_id: str
    from_: str = Field(alias="from", serialization_alias="from") # Output as "from"
    to: str
    ts: datetime
    text: Optional[str]

    class ConfigDict:
        from_attributes = True

class StatsResponse(BaseModel):
    total_messages: int
    senders_count: int
    messages_per_sender: list[dict]
    first_message_ts: Optional[datetime]
    last_message_ts: Optional[datetime]
