"""Report generation and download endpoints."""

from __future__ import annotations

import re
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.storage.db import store
from app.generation.report import generate_docx

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get("/{session_id}/download")
def download_report(session_id: str):
    session = store.get(session_id)
    if not session:
        raise HTTPException(404, "Session not found")

    buffer = generate_docx(session)

    # Build a SAFE filename - only use short alphanumeric ref, fallback to session ID
    ref = session.fields.get("document_ref_number")
    if ref and ref.value:
        # Extract just PR number or short ref (e.g. "PR# 102068" -> "PR-102068")
        clean = ref.value.split("\n")[0][:50]  # first line, max 50 chars
        clean = re.sub(r"[^a-zA-Z0-9#\-_]", "_", clean)
        clean = re.sub(r"_+", "_", clean).strip("_")
        ref_str = clean if clean else session.id[:8]
    else:
        ref_str = session.id[:8]

    filename = f"Investigation_Report_{ref_str}.docx"

    return StreamingResponse(
        buffer,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
