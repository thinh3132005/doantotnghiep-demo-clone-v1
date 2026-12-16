from app.routers.tills import *
from app.database import Base
from sqlalchemy import create_engine
from app.routers import tills, invoices
from app.models import Product
from app.schemas import InvoiceCreate
from datetime import datetime
import pytest

def test_till(monkeypatch):
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(tills,"clock",lambda:datetime(2026,12,16,9))
    monkeypatch.setattr(invoices.wh,"binding",lambda oid:None)
    monkeypatch.setattr(invoices,"sync_sale_to_sialite",lambda *a,**k:None)
    with Session(engine) as db:
        o,a,b,c=[User(id=i,username=str(i),full_name=str(i),password_hash="x",parent_owner_id=1 if i in [2,3] else None,role="CASHIER" if i in [2,3] else "ADMIN",permissions_json='["pos"]') for i in range(1,5)]
        db.add_all([o,a,b,c,Product(owner_id=1,sku='A',name='A',sale_price=10000,stock_qty=5)])
        for i in [2,3]:db.add(SalesShift(id=i,staff_id=i,owner_id=1,staff_name=str(i),registered_by="x",work_date=clock().date(),slot="morning"))
        db.commit()
        def run(u,action,amount,**kw):change(Action(action=action,amount=amount,**kw),db,u)
        def fail(u,*args,**kw):
            with pytest.raises(HTTPException):run(u,*args,**kw)
            db.rollback()
        run(a,"open",100000,shift=2)
        fail(a,"open",100000,shift=2)
        for method in ["CASH","TRANSFER"]:
            req=InvoiceCreate(items=[dict(product_id=1,quantity=1)],event_id=method,paid_amount=20000 if method=="CASH" else 10000,payment_method=method,transfer_verified=True)
            for _ in range(2):
                result=invoices.create_invoice(req,db,a)
                assert (result.till_id,result.shift_id,result.cashier_id)==(1,2,a.id)
                assert result.cashier_name==a.full_name
            assert overview(db,o)["rows"][0]["lines"][-1]["invoice_id"]==result.id
        post(db,a,"REFUND","CASH","R",-3000)
        post(db,a,"DEBT_IN","CASH","C",2000)
        post(db,a,"DEBT_OUT","CASH","S",-1000)
        db.commit()
        assert overview(db,a)["rows"][0]["expected"]==108000
        assert not overview(db,b)["rows"] and not overview(db,c)["rows"]
        for u,rev in [(b,5),(c,5),(a,4)]:fail(u,"close",108000,id=1,receiver=3,revision=rev)
        fail(a,"close",107000,id=1,receiver=3,revision=5)
        run(a,"close",107000,id=1,receiver=3,revision=5,note="missing")
        assert overview(db,o)["rows"][0]["difference"]==-1000
        fail(a,"accept",107000,id=1)
        fail(b,"accept",108000,id=1)
        run(b,"accept",107000,id=1)
        fail(b,"accept",107000,id=1)
        run(b,"open",107000,id=1,shift=3)
        assert overview(db,b)["rows"][0]["expected"]==107000

        a.full_name="new name"
        db.commit()
        saved=invoices.get_invoice(result.id,db,o)
        assert saved.cashier_name=="2" and saved.till_id==1
        with pytest.raises(HTTPException):invoices.get_invoice(result.id,db,c)
        outside=invoices.create_invoice(req.model_copy(update={"event_id":"another"}),db,a)
        assert outside.till_id is None and outside.shift_label=="Ngoài ca"
