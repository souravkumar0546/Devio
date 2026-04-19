"""Simple auth - login with name/employee ID, get a token back."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
import hashlib
import time

router = APIRouter(prefix="/auth", tags=["auth"])

# In-memory user tokens (replace with DB later)
_tokens: dict[str, dict] = {}


class LoginRequest(BaseModel):
    name: str
    employee_id: str
    department: str = ""


class LoginResponse(BaseModel):
    token: str
    user: dict


@router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest):
    if not req.name.strip() or not req.employee_id.strip():
        raise HTTPException(400, "Name and Employee ID are required")

    # Generate a simple token from name + emp_id + timestamp
    raw = f"{req.employee_id}:{req.name}:{time.time()}"
    token = hashlib.sha256(raw.encode()).hexdigest()[:32]

    user = {
        "name": req.name.strip(),
        "employee_id": req.employee_id.strip(),
        "department": req.department.strip(),
    }
    _tokens[token] = user

    return LoginResponse(token=token, user=user)


@router.get("/me")
def get_me(token: str = ""):
    """Get current user from token."""
    if not token or token not in _tokens:
        raise HTTPException(401, "Not authenticated")
    return _tokens[token]


def get_user_from_token(token: str) -> dict | None:
    """Helper for other routes to verify token."""
    return _tokens.get(token)