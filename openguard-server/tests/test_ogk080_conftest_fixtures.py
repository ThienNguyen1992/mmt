"""Tests for OGK-080: standardized server db_session fixture isolation."""

from __future__ import annotations

from app.core.security import hash_password
from app.models.parent import Parent


def test_db_session_fixture_uses_isolated_in_memory_db(db_session) -> None:
    assert db_session.get_bind().url.database == ":memory:"
    db_session.add(
        Parent(email="iso-080@example.com", password_hash=hash_password("Pass123!"), role="parent")
    )
    db_session.commit()
    assert db_session.query(Parent).filter(Parent.email == "iso-080@example.com").count() == 1
