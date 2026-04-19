"""Investigation session state."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field
import uuid

from app.models.template import TemplateField, FieldStatus, build_template_fields
from app.models.message import Message


class Phase(str, Enum):
    INTAKE = "intake"
    GAP_ANALYSIS = "gap_analysis"
    TARGETED_QA = "targeted_qa"
    DRAFTING = "drafting"
    REVIEW = "review"
    COMPLETE = "complete"


class ExtractedFact(BaseModel):
    """A single fact extracted from a user message, with provenance."""
    fact_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    field_id: str
    raw_value: str
    source_quote: str  # exact text from user message
    source_message_id: str
    confidence: float = 0.8
    entities: list[str] = Field(default_factory=list)  # SOPs, emp IDs, dates found
    created_at: datetime = Field(default_factory=datetime.utcnow)


class FieldEdit(BaseModel):
    """Record of a user or agent edit to a template field."""
    field_id: str
    old_value: str
    new_value: str
    edited_by: str  # "user" or "agent"
    edited_at: datetime = Field(default_factory=datetime.utcnow)


class Session(BaseModel):
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    phase: Phase = Phase.INTAKE
    model_id: str = "azure-gpt5.3"
    # Owner info
    owner_name: str = ""
    owner_employee_id: str = ""
    owner_department: str = ""
    owner_token: str = ""
    fields: dict[str, TemplateField] = Field(default_factory=build_template_fields)
    messages: list[Message] = Field(default_factory=list)
    raw_context: str = ""

    # Fact store: field_id -> list of facts from user messages
    facts: dict[str, list[ExtractedFact]] = Field(default_factory=dict)
    # All entities (SOPs, emp IDs, dates, PRs) mentioned by user - for validation
    user_entities: list[str] = Field(default_factory=list)
    # History of field edits (user + agent) for context awareness
    field_edit_history: list[FieldEdit] = Field(default_factory=list)

    def coverage_pct(self) -> float:
        countable = [
            f for f in self.fields.values()
            if f.priority.value in ("required", "conditional")
        ]
        if not countable:
            return 0.0
        filled = sum(
            1 for f in countable
            if f.status in (FieldStatus.FILLED, FieldStatus.NEEDS_REVIEW)
        )
        partial = sum(1 for f in countable if f.status == FieldStatus.PARTIAL)
        return round((filled + partial * 0.5) / len(countable) * 100, 1)

    def coverage_snapshot(self) -> dict[str, str]:
        return {fid: f.status.value for fid, f in self.fields.items()}

    def filled_fields(self) -> list[TemplateField]:
        return [f for f in self.fields.values() if f.status == FieldStatus.FILLED]

    def missing_fields(self) -> list[TemplateField]:
        return [
            f for f in self.fields.values()
            if f.status in (FieldStatus.EMPTY, FieldStatus.PARTIAL)
            and f.priority.value in ("required", "conditional")
        ]

    def add_message(self, msg: Message):
        self.messages.append(msg)
        if msg.role.value == "user":
            self.raw_context += f"\n{msg.content}"
        self.updated_at = datetime.utcnow()

    def add_entity(self, entity: str):
        normalized = entity.upper().replace(" ", "-")
        if normalized not in self.user_entities:
            self.user_entities.append(normalized)

    def record_field_edit(self, field_id: str, old_value: str, new_value: str, edited_by: str):
        self.field_edit_history.append(FieldEdit(
            field_id=field_id,
            old_value=old_value[:200],
            new_value=new_value[:200],
            edited_by=edited_by,
        ))

    def recent_edits_summary(self, count: int = 5) -> str:
        recent = self.field_edit_history[-count:]
        if not recent:
            return ""
        lines = ["Recent edits to template:"]
        for e in recent:
            lines.append(f"- [{e.edited_by}] {e.field_id}: '{e.new_value[:80]}...'")
        return "\n".join(lines)


class SessionSummary(BaseModel):
    id: str
    created_at: datetime
    phase: str
    coverage_pct: float
    description_preview: str = ""
