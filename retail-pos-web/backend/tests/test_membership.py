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
