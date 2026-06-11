"""
Devio - GMP Investigation Report Agent
FastAPI application entrypoint.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, chat, sessions, reports
from app.knowledge.loader import get_examples, get_sop_text
from app.knowledge.rubric_loader import get_rubrics
from app.core.rubric_config import check_mapping_integrity


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Pre-load documents on startup."""
    print("Loading deviation examples...")
    examples = get_examples()
    print(f"  Loaded {len(examples)} deviation examples")
    for ex in examples:
        print(f"    - {ex.filename} ({len(ex.full_text)} chars)")

    sop = get_sop_text()
    print(f"  Loaded SOP ({len(sop)} chars)")

    rubrics = get_rubrics()
    if rubrics:
        for rid, rubric in rubrics.items():
            print(f"  Loaded scorecard rubric '{rid}' ({len(rubric.elements)} elements)")
        for problem in check_mapping_integrity(rubrics):
            print(f"  [RUBRIC WARNING] {problem}")
    else:
        print("  No scorecard rubrics loaded — scorecard features disabled")
    print("Ready.")
    yield


app = FastAPI(
    title="Devio",
    description="GMP Investigation Report Agent - Conversational assistant for FORM-GMP-QA-0504",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS - allow any frontend during development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routes
app.include_router(auth.router, prefix="/api")
app.include_router(sessions.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(reports.router, prefix="/api")


@app.get("/")
def root():
    return {
        "app": "Devio",
        "description": "GMP Investigation Report Agent",
        "docs": "/docs",
    }


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/models")
def list_models():
    """List available LLM models the user can switch between."""
    from app.generation.llm import AVAILABLE_MODELS
    return {"models": AVAILABLE_MODELS}
