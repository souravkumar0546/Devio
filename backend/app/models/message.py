"""Chat message models."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from pydantic import BaseModel, Field
import uuid


class MessageRole(str, Enum):
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"


class Attachment(BaseModel):
    filename: str
    size: int = 0  # bytes
    content_type: str = ""


class Message(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    # Fields that were extracted/updated from this message
    fields_updated: list[str] = Field(default_factory=list)
    # File attachments (metadata only, not content)
    attachments: list[Attachment] = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    message: Message
    coverage: dict  # field_id -> status snapshot
    coverage_pct: float
    phase: str
