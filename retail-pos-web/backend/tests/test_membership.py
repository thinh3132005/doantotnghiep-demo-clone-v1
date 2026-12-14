from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import Base
from app.models import Customer, Invoice, ReturnOrder, User
from app.routers.invoices import reward_history
from app.services.ai_sales_service import customer_tier, segment_customers_rfm_kmeans


@pytest.mark.parametrize("count,spent,tier", [
    (0, 0, "NEW"), (1, 499999, "POTENTIAL"), (1, 500000, "LOYAL"),
    (2, 10000, "LOYAL"), (4, 1999999, "LOYAL"), (1, 2000000, "VIP"), (5, 10000, "VIP"),
])
def test_tier(count, spent, tier):
    assert customer_tier(count, spent) == tier


def test_membership():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        a, b = [User(username=n, full_name=n, password_hash="test") for n in ("a","b")]
        db.add_all([a,b])
        db.flush()
        cs = [Customer(owner_id=a.id, name=str(i), code=str(i), points=30) for i in range(7)]
        db.add_all(cs)
        db.flush()
        for i, value in enumerate([100000, 600000, 2000000, 4000000, 480000, 400000]):
            inv = Invoice(owner_id=a.id, customer_id=cs[i].id, code=str(i), total_amount=value,
                          earned_points=value//10000, redeemed_points=20 if i==1 else 0,
                          created_at=datetime.now()-timedelta(days=46 if i==3 else 45))
            db.add(inv)
            db.flush()
            if i in (0,1):
                for j in range(2):
                    db.add(ReturnOrder(owner_id=a.id, invoice_id=inv.id, code=f"R{i}-{j}",
                                       refund_amount=50000 if i==0 else 60000))
        db.add(Invoice(owner_id=a.id, customer_id=cs[6].id, code="X", total_amount=3000000, status="CANCELLED"))
        db.commit()
        result=segment_customers_rfm_kmeans(db,a.id)
        rows=result["segments_by_customer_id"]
        assert result["active_customers_clustered"] == 5
        assert rows[cs[0].id]["frequency"] == 0
        assert rows[cs[0].id]["fully_returned"] == 1
        assert rows[cs[0].id]["returned_amount"] == 100000
        assert rows[cs[1].id]["gross_amount"] == 600000
        assert rows[cs[1].id]["returned_amount"] == 120000
        assert rows[cs[1].id]["next_tier"] == dict(label="Trung thành", orders_left=1, amount_left=20000)
        assert rows[cs[2].id]["next_tier"] is None
        assert "2.000.000đ" in rows[cs[2].id]["tier_reason"]
        assert rows[cs[1].id]["monetary"] == 480000
        assert rows[cs[1].id]["segment"] == "POTENTIAL"
        assert rows[cs[2].id]["segment"] == "VIP"
        assert rows[cs[3].id]["segment"] == "AT_RISK" and rows[cs[3].id]["tier"] == "VIP"
        assert rows[cs[6].id]["segment"] == "NEW"
        assert segment_customers_rfm_kmeans(db,b.id)["total_customers"] == 0
        events=reward_history(cs[1].id, db, a)["events"]
        assert len(events)==3
        assert sum(e["change"] for e in events)==48-16
        with pytest.raises(HTTPException) as denied:
            reward_history(cs[1].id,db,b)
        assert denied.value.status_code==404


def test_care_flag_follows_last_retained_purchase():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(User(id=1, username="owner", full_name="Test", password_hash="unused"))
        db.add(Customer(id=1, owner_id=1, name="Test", code="KH"))
        for i, days in enumerate([46, 0], 1):
            db.add(Invoice(id=i, owner_id=1, customer_id=1, code=str(i), total_amount=300000,
                           created_at=datetime.now()-timedelta(days=days)))
        ret = ReturnOrder(owner_id=1, invoice_id=2, code="R", refund_amount=300000,
                          status="PENDING_RECEIPT")
        db.add(ret)
        db.commit()

        def profile():
            return segment_customers_rfm_kmeans(db, 1)["segments_by_customer_id"][1]

        assert profile()["segment"] == "LOYAL"
        assert profile()["returned_amount"] == 0
        ret.status = "COMPLETED"
        db.commit()
        row = profile()
        assert (row["tier"], row["segment"]) == ("POTENTIAL", "AT_RISK")
        assert row["recency_days"] >= 46
        assert row["frequency"] == 1 and row["monetary"] == 300000
        assert row["fully_returned"] == 1
