"""
In-memory session storage for MVP.
Replace with SQLite/Postgres when needed.
"""
from __future__ import annotations

from typing import Optional
from app.models.session import Session, SessionSummary


class SessionStore:
    def __init__(self):
        self._sessions: dict[str, Session] = {}

    def create(self) -> Session:
        session = Session()
        self._sessions[session.id] = session
        return session

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def list_all(self) -> list[SessionSummary]:
        summaries = []
        for s in self._sessions.values():
            desc_field = s.fields.get("description")
            preview = (desc_field.value[:100] + "...") if desc_field and desc_field.value else ""
            summaries.append(SessionSummary(
                id=s.id,
                created_at=s.created_at,
                phase=s.phase.value,
                coverage_pct=s.coverage_pct(),
                description_preview=preview,
            ))
        return summaries

    def delete(self, session_id: str) -> bool:
        return self._sessions.pop(session_id, None) is not None


# Singleton
store = SessionStore()
