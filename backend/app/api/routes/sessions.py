"""Session management + field update endpoints."""

from __future__ import annotations

from datetime import datetime
from fastapi import APIRouter, HTTPException, Header
from pydantic import BaseModel
from typing import Optional

from app.storage.db import store
from app.models.template import FieldStatus
from app.generation.llm import AVAILABLE_MODELS, PROVIDERS
from app.api.routes.auth import get_user_from_token
from app.config import settings

router = APIRouter(prefix="/sessions", tags=["sessions"])


class CreateSessionRequest(BaseModel):
    model_id: str = ""


class FieldUpdateRequest(BaseModel):
    value: str


def _get_user(authorization: str = "") -> dict:
    """Extract user from Authorization header."""
    token = authorization.replace("Bearer ", "") if authorization else ""
    user = get_user_from_token(token)
    if not user:
        raise HTTPException(401, "Not authenticated. Login first.")
    return {**user, "token": token}


@router.post("/")
def create_session(req: CreateSessionRequest = CreateSessionRequest(),
                   authorization: Optional[str] = Header(None)):
    user = _get_user(authorization or "")
    session = store.create()
    model = req.model_id or settings.default_model
    if model not in PROVIDERS:
        raise HTTPException(400, f"Unknown model: {model}")
    session.model_id = model
    session.owner_name = user["name"]
    session.owner_employee_id = user["employee_id"]
    session.owner_department = user.get("department", "")
    session.owner_token = user["token"]
    return {
        "session_id": session.id,
        "model_id": session.model_id,
        "phase": session.phase.value,
        "coverage_pct": session.coverage_pct(),
    }


@router.get("/")
def list_sessions(authorization: Optional[str] = Header(None)):
    """List sessions for the logged-in user."""
    user = _get_user(authorization or "")
    all_sessions = store.list_all()
    # Filter to user's sessions
    user_sessions = []
    for s in all_sessions:
        full = store.get(s.id)
        if full and full.owner_token == user["token"]:
            user_sessions.append(s)
    return user_sessions


@router.get("/{session_id}")
def get_session(session_id: str):
    session = store.get(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    return {
        "session_id": session.id,
        "model_id": session.model_id,
        "phase": session.phase.value,
        "coverage_pct": session.coverage_pct(),
        "coverage": session.coverage_snapshot(),
        "owner": {
            "name": session.owner_name,
            "employee_id": session.owner_employee_id,
            "department": session.owner_department,
        },
        "fields": {
            fid: {
                "label": f.label,
                "section": f.section,
                "status": f.status.value,
                "value": f.value,
                "confidence": f.confidence,
                "gaps": f.gaps,
                "last_edited_by": f.last_edited_by,
            }
            for fid, f in session.fields.items()
        },
        "messages": [
            {
                "id": m.id,
                "role": m.role.value,
                "content": m.content,
                "timestamp": m.timestamp.isoformat(),
                "fields_updated": m.fields_updated,
                "attachments": [{"filename": a.filename, "size": a.size} for a in m.attachments],
            }
            for m in session.messages
        ],
    }


@router.get("/{session_id}/progress")
def get_progress(session_id: str):
    session = store.get(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    filled, partial, empty = [], [], []
    for fid, f in session.fields.items():
        entry = {"field_id": fid, "label": f.label, "section": f.section}
        if f.status.value == "filled":
            filled.append(entry)
        elif f.status.value == "partial":
            partial.append(entry)
        elif f.priority.value in ("required", "conditional"):
            empty.append(entry)
    return {"coverage_pct": session.coverage_pct(), "phase": session.phase.value,
            "model_id": session.model_id, "filled": filled, "partial": partial, "empty": empty}


@router.put("/{session_id}/fields/{field_id}")
def update_field(session_id: str, field_id: str, req: FieldUpdateRequest):
    session = store.get(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if field_id not in session.fields:
        raise HTTPException(400, f"Unknown field: {field_id}")
    field = session.fields[field_id]
    old_value = field.value
    field.value = req.value
    field.status = FieldStatus.FILLED if req.value.strip() else FieldStatus.EMPTY
    field.last_edited_by = "user"
    field.last_edited_at = datetime.utcnow().isoformat()
    session.record_field_edit(field_id, old_value, req.value, "user")
    return {"field_id": field_id, "status": field.status.value, "coverage_pct": session.coverage_pct()}


@router.put("/{session_id}/model")
def switch_model(session_id: str, model_id: str):
    session = store.get(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if model_id not in PROVIDERS:
        raise HTTPException(400, f"Unknown model: {model_id}")
    session.model_id = model_id
    return {"session_id": session.id, "model_id": session.model_id}


@router.delete("/{session_id}")
def delete_session(session_id: str):
    if store.delete(session_id):
        return {"status": "deleted"}
    raise HTTPException(404, "Session not found")
