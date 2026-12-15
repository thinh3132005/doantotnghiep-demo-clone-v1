from fastapi import Request
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import ActivityLog, AppUser, SIARole
from app.routers.sia_router import get_admin


def test_archive_is_distinct_from_lock_and_survives_log_pagination():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        admin = AppUser(username="admin", password_hash="unused", role=SIARole.ADMIN)
        other = AppUser(username="staff", password_hash="unused", role=SIARole.ADMIN, is_active=False)
        db.add_all([admin, other])
        request = Request({"type": "http", "query_string": b"", "headers": []})

        def check(action, active, archived):
            other.is_active = active
            db.add(ActivityLog(action_type=action, target_summary="staff"))
            db.flush()
            db.add_all(ActivityLog(action_type="LOGIN", target_summary="staff") for _ in range(151))
            db.commit()
            users = get_admin(request, db, admin)["users"]
            assert len(users) == 2
            assert next(u for u in users if u["username"] == "staff")["is_archived"] is archived

        check("TOGGLE_USER_STATUS", False, False)
        check("ARCHIVE_USER", False, True)
        check("ARCHIVE_USER", False, True)
        check("SAVE_USER", True, False)
        check("TOGGLE_USER_STATUS", False, False)
    engine.dispose()
