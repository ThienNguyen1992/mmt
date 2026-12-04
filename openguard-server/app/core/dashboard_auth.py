"""Session and role authentication helpers for Jinja2 HTML dashboard routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session as DBSession

from app.core.csrf import generate_csrf_token
from app.database import get_db
from app.models.misc import Session as SessionModel
from app.models.parent import Parent

SESSION_COOKIE_NAME = "ogk_session"


def get_optional_session(
    request: Request, db: DBSession = Depends(get_db)
) -> Optional[SessionModel]:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    sess = (
        db.query(SessionModel)
        .filter(
            SessionModel.session_token == token,
            SessionModel.revoked == False,  # noqa: E712
        )
        .first()
    )
    if sess is None:
        return None
    exp = (
        sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=timezone.utc)
    )
    if exp < datetime.now(timezone.utc):
        return None
    return sess


def get_optional_parent(request: Request, db: DBSession = Depends(get_db)) -> Optional[Parent]:
    sess = get_optional_session(request, db)
    if not sess or sess.role not in ("parent", "admin"):
        return None
    return db.query(Parent).filter(Parent.id == sess.parent_id).first()


def get_current_viewer(request: Request, db: DBSession = Depends(get_db)) -> SessionModel:
    """Allow authenticated parent, admin, or read-only child-view session."""
    sess = get_optional_session(request, db)
    if not sess:
        raise HTTPException(status_code=401, detail="Chưa đăng nhập")
    return sess


def get_form_csrf(request: Request) -> str:
    return generate_csrf_token(request.cookies.get(SESSION_COOKIE_NAME, ""))
