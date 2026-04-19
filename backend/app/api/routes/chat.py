"""Chat endpoint."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.storage.db import store
from app.models.message import ChatRequest, ChatResponse
from app.core.agent import process_user_message

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/{session_id}", response_model=ChatResponse)
async def chat(session_id: str, req: ChatRequest):
    session = store.get(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if not req.message.strip():
        raise HTTPException(400, "Message cannot be empty")

    await process_user_message(session, req.message)

    last_msg = session.messages[-1]
    return ChatResponse(
        message=last_msg,
        coverage=session.coverage_snapshot(),
        coverage_pct=session.coverage_pct(),
        phase=session.phase.value,
    )