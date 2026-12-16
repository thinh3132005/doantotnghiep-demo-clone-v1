import pytest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from sqlalchemy import create_engine,select,func
from sqlalchemy.orm import Session
from app.database import Base
from app.routers import invoices as api
from app.models import Product,User,Invoice,StockLedger
from app.schemas import InvoiceCreate
from fastapi import HTTPException

@pytest.mark.parametrize('case',['duplicate','transfer','short','race','retry','different'])
def test_guard(case,tmp_path,monkeypatch):
    engine=create_engine('sqlite:///'+str(tmp_path/'pos.db'))
    Base.metadata.create_all(engine)
    monkeypatch.setattr(api.wh,'binding',lambda oid:None)
    for k in ['sync_sale_to_warehouse','sync_sale_to_sialite']:
        monkeypatch.setattr(api,k,lambda *a,**kw:None)
    with Session(engine) as db:
        db.add_all([User(id=1,username='test',full_name='test',password_hash='unused'),Product(owner_id=1,sku='A',name='A',sale_price=10000,stock_qty=1)])
        db.commit()
    gate=Barrier(2)
    def buy(key,amount=10000):
        body=InvoiceCreate(event_id=key,items=[dict(product_id=1,quantity=1)]*(2 if case=='duplicate' else 1),
            paid_amount=amount,payment_method='TRANSFER' if case=='transfer' else 'CASH')
        with Session(engine) as db:
            u=db.get(User,1)
            if case in ('race','retry'):gate.wait(timeout=5)
            try:return api.create_invoice(body,db,u).id
            except HTTPException as e:return -e.status_code
    if case in ('race','retry'):
        with ThreadPoolExecutor(2) as pool:
            result=list(pool.map(buy,['a','b' if case=='race' else 'a']))
        assert result==[1,1] if case=='retry' else sum(x>0 for x in result)==1
    elif case=='different':
        assert buy('a')==1 and buy('a',20000)==-409
    else:assert buy('a',5000 if case=='short' else 20000)<0
    with Session(engine) as db:
        sold=int(case in ('race','retry','different'))
        assert db.get(Product,1).stock_qty==1-sold
        for model in [Invoice,StockLedger]:assert db.scalar(select(func.count()).select_from(model))==sold
