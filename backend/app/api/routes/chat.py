"""Chat endpoint with file attachment support."""

from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, HTTPException, File, Form, UploadFile

from app.storage.db import store
from app.models.message import ChatResponse, Attachment
from app.core.agent import process_user_message
from app.knowledge.loader import extract_uploaded_file

router = APIRouter(prefix="/chat", tags=["chat"])

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".txt", ".csv", ".log"}


@router.post("/{session_id}", response_model=ChatResponse)
async def chat(
    session_id: str,
    message: str = Form(...),
    files: list[UploadFile] = File(default=[]),
):
    session = store.get(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    if not message.strip() and not files:
        raise HTTPException(400, "Message or files required")

    # Extract text from uploaded files
    file_contexts = []
    attachment_meta = []
    for f in files:
        ext = "." + f.filename.rsplit(".", 1)[-1].lower() if "." in f.filename else ""
        if ext not in ALLOWED_EXTENSIONS:
            continue

        filename, text = await extract_uploaded_file(f)
        if text and not text.startswith("[Unsupported"):
            # Truncate very large files to avoid blowing up the LLM context
            truncated = text[:15000]
            file_contexts.append(f"[Attached file: {filename}]\n{truncated}")
            attachment_meta.append(Attachment(
                filename=filename,
                size=f.size or 0,
                content_type=f.content_type or "",
            ))

    # Combine message with file content
    full_message = message.strip()
    if file_contexts:
        full_message += "\n\n--- ATTACHED DOCUMENTS ---\n\n" + "\n\n---\n\n".join(file_contexts)

    await process_user_message(session, full_message, attachments=attachment_meta)

    last_msg = session.messages[-1]
    return ChatResponse(
        message=last_msg,
        coverage=session.coverage_snapshot(),
        coverage_pct=session.coverage_pct(),
        phase=session.phase.value,
    )
