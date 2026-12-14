"""Danh bạ tên app do Agent báo lên: lưu, chống lạm dụng, và dùng trong báo cáo."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # noqa: F401
from app.core.security import generate_device_access_token
from app.database import Base, get_db
from app.main import app
from app.models import AppDisplayName, Child, Device, Event, EventType, Parent
from app.schemas.event import MAX_APP_NAMES_PER_DEVICE
from app.services import report_service


@pytest.fixture
def env():
    engine = create_engine(
        "sqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )

    @event.listens_for(engine, "connect")
    def _fk(conn, _rec):
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON;")
        cur.close()

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)
    db = Session()
    parent = Parent(email="names@example.com", password_hash="$argon2id$dummy", role="parent")
    db.add(parent)
    db.flush()
    child = Child(parent_id=parent.id, name="Bé An")
    db.add(child)
    db.flush()
    d1 = Device(child_id=child.id, fingerprint="FP-N1", is_active=True)
    d2 = Device(child_id=child.id, fingerprint="FP-N2", is_active=True)
    db.add_all([d1, d2])
    db.commit()
    ids = (child.id, d1.id, d2.id)
    db.close()

    def _db():
        s = Session()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _db
    with TestClient(app) as client:
        yield {
            "client": client,
            "Session": Session,
            "child_id": ids[0],
            "device_id": ids[1],
            "device2_id": ids[2],
            "headers": {"Authorization": f"Bearer {generate_device_access_token(ids[1])}"},
        }
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def _post(env, names, headers=None):
    return env["client"].post(
        "/events/app-names", json={"names": names}, headers=headers or env["headers"]
    )


def test_requires_device_token(env) -> None:
    res = env["client"].post("/events/app-names", json={"names": []})
    assert res.status_code in (401, 403)


def test_saves_normalizes_and_updates(env) -> None:
    res = _post(env, [{"process_name": " R5Apex.EXE ", "display_name": "  Apex   Legends "}])
    assert res.status_code == 200
    assert res.json() == {"saved": 1, "updated": 0, "skipped": 0}

    res = _post(env, [{"process_name": "r5apex.exe", "display_name": "Apex Legends"}])
    assert res.json() == {"saved": 0, "updated": 0, "skipped": 0}

    res = _post(env, [{"process_name": "r5apex.exe", "display_name": "Apex Legends 2"}])
    assert res.json() == {"saved": 0, "updated": 1, "skipped": 0}

    with env["Session"]() as db:
        rows = db.query(AppDisplayName).all()
        assert [(r.process_name, r.display_name, r.child_id) for r in rows] == [
            ("r5apex.exe", "Apex Legends 2", env["child_id"])
        ]


@pytest.mark.parametrize(
    "item",
    [
        {"process_name": "C:/Games/x.exe", "display_name": "X"},
        {"process_name": "..\\x.exe", "display_name": "X"},
        {"process_name": "https://evil.test/x.exe", "display_name": "X"},
        {"process_name": "x.exe", "display_name": "<script>alert(1)</script>"},
        {"process_name": "x.exe", "display_name": "see https://evil.test"},
        {"process_name": "x.exe", "display_name": "   "},
        {"process_name": "x.exe", "display_name": "A" * 121},
        {"process_name": "x.exe", "display_name": "X", "extra": 1},
    ],
)
def test_rejects_unsafe_items(env, item) -> None:
    assert _post(env, [item]).status_code == 422


def test_per_device_cap(env) -> None:
    for start in range(0, MAX_APP_NAMES_PER_DEVICE, 100):
        batch = [
            {"process_name": f"app{i}.exe", "display_name": f"App {i}"}
            for i in range(start, start + 100)
        ]
        assert _post(env, batch).json()["saved"] == 100
    res = _post(env, [{"process_name": "one-more.exe", "display_name": "One more"}])
    assert res.json() == {"saved": 0, "updated": 0, "skipped": 1}
    # app đã có vẫn cập nhật được khi đã đầy
    res = _post(env, [{"process_name": "app1.exe", "display_name": "Renamed"}])
    assert res.json()["updated"] == 1


def test_reports_use_registry_but_curated_table_wins(env) -> None:
    _post(
        env,
        [
            {"process_name": "r5apex.exe", "display_name": "Apex Legends"},
            {"process_name": "dota2.exe", "display_name": "Fake Homework"},
        ],
    )
    now = datetime.now(timezone.utc)
    with env["Session"]() as db:
        for i, subj in enumerate(["r5apex.exe", "dota2.exe", "other_game.exe"]):
            db.add(
                Event(
                    idempotency_key=f"k{i}",
                    ts=now,
                    device_id=env["device_id"],
                    child_id=env["child_id"],
                    type=EventType.app_stop,
                    subject=subj,
                    duration_sec=300,
                )
            )
        db.commit()

        top = {
            t["app"]: t["display_name"] for t in report_service.get_top_apps(db, env["child_id"])
        }
        daily = {
            t["app"]: t["display_name"]
            for t in report_service.get_daily_app_usage(db, env["child_id"])
        }
    expected = {
        "r5apex.exe": "Apex Legends",
        "dota2.exe": "Dota 2",
        "other_game.exe": "Other Game",
    }
    assert top == expected
    assert daily == expected


def test_registry_is_scoped_to_child_and_deleted_with_device(env) -> None:
    _post(env, [{"process_name": "r5apex.exe", "display_name": "Apex Legends"}])
    with env["Session"]() as db:
        assert report_service.load_app_names(db, "another-child") == {}
        assert report_service.load_app_names(db, env["child_id"]) == {"r5apex.exe": "Apex Legends"}
        db.query(Device).filter(Device.id == env["device_id"]).delete()
        db.commit()
        assert db.query(AppDisplayName).count() == 0
