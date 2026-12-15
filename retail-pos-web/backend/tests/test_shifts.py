from datetime import datetime

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base, get_db
from app.models import User
from app.routers import shifts
from app.security import get_current_user


@pytest.mark.parametrize("hour,states", [
    (6, ["open","open","open"]),
    (7, ["running","open","open"]),
    (12, ["ended","running","open"]),
    (17, ["ended","ended","running"]),
    (23, ["ended","ended","ended"]),
])
def test_hours(hour, states):
    now = datetime(2026,12,14,hour)
    assert [shifts.phase(now.date(), key, now) for key in shifts.SLOTS] == states


def test_signups(tmp_path, monkeypatch):
    app = FastAPI()
    app.include_router(shifts.router)
    engine = create_engine("sqlite:///" + str(tmp_path/"shifts.db"),
                           connect_args={"check_same_thread":False})
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for uid, parent in enumerate([None,1,1,None,4,1,1,1],1):
            db.add(User(id=uid, username=str(uid), full_name=str(uid), password_hash="unused",
                        role="CASHIER" if parent else "ADMIN", parent_owner_id=parent,
                        permissions_json="[]" if uid==6 else '["pos"]', is_active=uid!=7))
        db.commit()
    def current(request: Request):
        with Session(engine) as db:
            return db.get(User, int(request.headers["uid"]))
    def session():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_current_user] = current
    app.dependency_overrides[get_db] = session
    monkeypatch.setattr(shifts, "now_vn", lambda:datetime(2026,12,14,6,59))
    url = "/api/shifts"
    with TestClient(app) as client:
        def send(method, uid, suffix="", **body):
            return client.request(method,url+suffix,headers={"uid":str(uid)},json=body or None)
        def book(uid, slot="morning", day="2026-12-14", **kwargs):
            return send("POST",uid,work_date=day,slot=slot,**kwargs)
        def read(uid):
            return send("GET",uid).json()["slots"]
        assert send("GET",6).status_code==403
        assert book(2,"invalid").status_code==422
        assert book(2,day="2026-12-13").status_code==409
        assert book(2,staff_id=3).status_code==403
        for uid in [5,6,7]:
            assert book(1,staff_id=uid).status_code==404
        assert book(2, "evening", "2026-12-15").status_code == 201
        assert book(3, "evening", "2026-12-15").status_code == 201
        assert book(8, "evening", "2026-12-15").status_code == 409
        assert book(2, "afternoon", "2026-12-15").status_code == 201
        totals = send("GET",2).json()["summary"]
        assert totals["week"]["scheduled_minutes"] == 660
        assert totals["month"]["scheduled_minutes"] == 660
        assert totals["week"]["worked_minutes"] == 0
        assert send("GET",8).json()["summary"]["week"]["scheduled_minutes"] == 0
        first=book(2)
        assert first.status_code==201
        path="/"+str(first.json()["id"])
        assert book(2).status_code==409
        assert book(1,staff_id=3).status_code==201
        assert book(2,"evening").status_code==201
        assert [len(x["registrations"]) for x in read(1)]==[2,0,1]
        assert [len(x["registrations"]) for x in read(2)]==[1,0,1]
        assert read(4)[0]["registrations"]==[]
        assert read(4)[0]["roster"] == []
        assert read(2)[0]["roster"] == [
            {"name": "2", "is_me": True}, {"name": "3", "is_me": False}]
        assert read(8)[0]["registrations"] == []
        assert len(read(8)[0]["roster"]) == 2
        assert send("DELETE",4,path).status_code==404
        assert send("DELETE",3,path).status_code==404
        assert send("DELETE",2,path).status_code==204
        assert book(2).status_code==403
        assert read(2)[0]["self_registration_blocked"] is True
        assert book(4,staff_id=2).status_code==404
        assert book(1,staff_id=2).status_code==201
        monkeypatch.setattr(shifts,"now_vn",lambda:datetime(2026,12,14,7))
        assert book(2).status_code==409
        assert send("DELETE",1,"/"+str(read(1)[0]["registrations"][0]["id"])).status_code==409
        assert send("DELETE",1,"/"+str(read(1)[2]["registrations"][0]["id"])).status_code==204
        assert book(2,day="2026-12-15").status_code==201
        assert len(send("GET",2,"?work_date=2026-12-15").json()["slots"][0]["registrations"])==1

        attendance = "/"+str(read(2)[0]["registrations"][0]["id"])+"/attendance"
        def mark(action, rev, uid=1, **kwargs):
            return send("POST", uid, attendance, action=action, revision=rev, **kwargs)

        assert mark("in",0,2).status_code == 403
        assert mark("in",0,4).status_code == 404
        assert mark("out",0).status_code == 409
        assert mark("in",0).json()["start"] == 420
        assert mark("in",0).status_code == 409
        assert mark("manual",1,start=420,end=500,note="test").status_code == 422
        monkeypatch.setattr(shifts,"now_vn",lambda:datetime(2026,12,14,11,30))
        assert mark("out",1).json()["minutes"] == 270
        assert mark("absent",2).status_code == 422
        assert mark("absent",2,note="correction").json()["minutes"] == 0
        assert mark("clear",3,note="verify").status_code == 200
        monkeypatch.setattr(shifts,"now_vn",lambda:datetime(2026,12,14,12))
        assert mark("manual",4,start=419,end=720).status_code == 422
        assert mark("manual",4,start=430,end=721).status_code == 422
        assert mark("manual",4,start=430,end=720,note="private").json()["minutes"] == 290
        row = read(2)[0]["registrations"][0]
        assert row["history"] == [] and row["attendance"]["note"] == ""
        assert len(next(r for r in read(1)[0]["registrations"] if r["staff_id"]==2)["history"]) == 5
        future=send("GET",2,"?work_date=2026-12-15").json()["slots"][0]["registrations"][0]
        assert send("POST",1,f"/{future['id']}/attendance",action="in",revision=0).status_code==409
