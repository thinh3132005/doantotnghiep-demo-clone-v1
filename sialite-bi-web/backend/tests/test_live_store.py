from datetime import datetime, timedelta, timezone
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from app.database import Base
from app.models import DimStore, FactSalesDaily, FactInventoryDaily, SIAAlert, ReplenishmentProposal
from app.services import live_store as live


def test_pos_reconciliation(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    when = (datetime.now(timezone.utc)-timedelta(hours=1)).isoformat()
    owners = [dict(id=1,username="shop",is_active=True)]
    products = [dict(id=k,owner_id=1,sku=f"A{k}",name="Fruit",unit="kg",stock_qty=qty,
        cost_price=5,sale_price=10,lead_time_days=3,moq=1,pack_size=1,min_stock=10,
        is_active=True,created_at=when,category="Food") for k,qty in [(1,10),(2,30)]]
    sales = [dict(doc=4,owner_id=1,created_at=when,amount=19,cogs_total=10,product_id=k,
        quantity=1,line_total=10,cost_price=5,unit_price=10) for k in (1,2)]
    returns = [dict(sales[0],doc=6,amount=9)]
    monkeypatch.setenv("MARTVI_POS_FILE","test")
    monkeypatch.setenv("MARTVI_BINDINGS","{}")
    monkeypatch.setattr(live,"read_pos",lambda path:(owners,products,sales,returns,[]))
    with Session(engine) as db:
        db.add(DimStore(code="POS_SHOP",name="Shop"))
        db.commit()
        for _ in range(2):
            live.sync_live(db)
        rows = db.query(FactSalesDaily).all()
        assert sum(x.orders_count for x in rows)==1
        assert sum(x.net_revenue for x in rows)==10
        assert sum(x.return_quantity for x in rows)==1
        assert sum(x.cogs for x in rows)==5
        assert db.query(FactInventoryDaily).count()==2
        assert db.query(SIAAlert).one().alert_type=="LOW_STOCK"
        assert db.query(ReplenishmentProposal).one().final_qty==1
        products[0]["stock_qty"]=0
        live.sync_live(db)
        assert db.query(SIAAlert).one().alert_type=="STOCKOUT"
        assert db.query(ReplenishmentProposal).one().final_qty==11
        products[0]["stock_qty"]=12
        live.sync_live(db)
        assert db.query(SIAAlert).one().status=="RESOLVED"
        assert not db.query(ReplenishmentProposal).count()
        assert all(r.source_kind==live.LIVE for r in db.scalars(select(FactInventoryDaily)))


def test_new_item_alert_and_minimum(monkeypatch):
    from app.models import ForecastOverride, LiveItem
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    item = dict(id=4,owner_id=1,sku="NEW",name="Fresh",unit="kg",stock_qty=0,
        cost_price=10,sale_price=20,lead_time_days=4,moq=1,pack_size=1,min_stock=3,
        is_active=True,created_at=datetime.now(timezone.utc).isoformat(),category="Food")
    monkeypatch.setenv("MARTVI_POS_FILE","test")
    monkeypatch.setenv("MARTVI_BINDINGS","{}")
    monkeypatch.setattr(live,"read_pos",lambda path:([dict(id=1,username="shop",is_active=True)],[item],[],[],[]))
    with Session(engine) as db:
        db.add(DimStore(code="POS_SHOP",name="shop"))
        db.commit()
        live.sync_live(db)
        assert db.query(SIAAlert).one().alert_type=="STOCKOUT"
        line=db.query(LiveItem).one()
        db.add(ForecastOverride(location_id=line.location_id,product_id=line.product_id,week_start=live.vn_today(),adjusted_qty=100))
        db.commit()
        item["stock_qty"]=4
        live.sync_live(db)
        assert line.threshold==3
        assert db.query(SIAAlert).one().status=="RESOLVED"
        item["min_stock"]=4
        live.sync_live(db)
        assert db.query(SIAAlert).filter_by(status="NEW").one().alert_type=="LOW_STOCK"
        assert line.threshold==4
        assert not db.query(FactSalesDaily).filter(FactSalesDaily.quantity_sold>0).count()
    engine.dispose()


def test_sale_wakes_reconciliation(monkeypatch):
    import asyncio
    from app import main
    async def check():
        wake,stop,done=asyncio.Event(),asyncio.Event(),asyncio.Event()
        loop=asyncio.get_running_loop()
        monkeypatch.setattr(main,"_run_warehouse_sync_once",lambda:loop.call_soon_threadsafe(done.set))
        task=asyncio.create_task(main._warehouse_auto_sync_loop(stop,wake))
        try:
            for _ in range(2):
                done.clear()
                wake.set()
                await asyncio.wait_for(done.wait(),timeout=1)
        finally:
            stop.set()
            wake.set()
            await task
    asyncio.run(check())
