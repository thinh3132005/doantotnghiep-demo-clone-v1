from app.models import InvoiceDuty,Invoice,Till,TillLine
from app.database import engine,SessionLocal
from sqlalchemy import select
from app.routers.tills import duty_label
from collections import defaultdict

if __name__ == "__main__":
    InvoiceDuty.__table__.create(engine,checkfirst=True)
    with SessionLocal() as db:
        records=defaultdict(list)
        for i,t in db.execute(select(Invoice,Till).select_from(TillLine).join(Till,Till.id==TillLine.till)
                .join(Invoice,(Invoice.code==TillLine.ref)&(Invoice.owner_id==Till.owner)&(Invoice.cashier_id==Till.cashier))
                .where(TillLine.kind=="SALE",~Invoice.duty.has(),TillLine.amount==Invoice.paid_amount-Invoice.change_amount)):
            records[i.id].append(t)
        for iid,ts in records.items():
            if len(ts)==1:
                t=ts[0]
                db.add(InvoiceDuty(invoice_id=iid,seller_id=t.cashier,seller_name=t.name,
                    till_id=t.id,shift_id=t.shift,label=duty_label(t)))
        print("linked",len(db.new))
        db.commit()
