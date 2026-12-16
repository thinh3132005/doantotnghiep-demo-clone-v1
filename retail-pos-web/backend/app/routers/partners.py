from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers.tills import post as till_post
from app.models import Customer, DebtPayment, Supplier, User
from app.schemas import (
    CustomerCreate,
    CustomerOut,
    CustomerUpdate,
    DebtPaymentCreate,
    SupplierCreate,
    SupplierOut,
    SupplierUpdate,
)
from app.security import get_store_owner_id, require_permission, require_store_owner

router = APIRouter(prefix="/api", tags=["Customers & Suppliers"])


def _next_code(db: Session, model, owner_id: int, prefix: str) -> str:
    count = db.scalar(select(func.count(model.id)).where(model.owner_id == owner_id)) or 0
    num = count + 1
    while True:
        code = f"{prefix}{num:04d}"
        if not db.scalar(select(model).where(model.owner_id == owner_id, model.code == code)):
            return code
        num += 1


# ---------- CUSTOMERS ----------
@router.get("/customers", response_model=list[CustomerOut])
def list_customers(
    search: str | None = Query(default=None),
    group_name: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customers", "pos")),
):
    oid = get_store_owner_id(current_user)
    stmt = select(Customer).where(Customer.owner_id == oid)
    if search:
        q = f"%{search.strip()}%"
        stmt = stmt.where(or_(Customer.name.ilike(q), Customer.phone.ilike(q), Customer.code.ilike(q)))
    if group_name:
        stmt = stmt.where(Customer.group_name == group_name)
    stmt = stmt.order_by(Customer.id.desc())
    return [CustomerOut.model_validate(c) for c in db.scalars(stmt).all()]


@router.post("/customers", response_model=CustomerOut, status_code=201)
def create_customer(
    body: CustomerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customers", "pos")),
):
    oid = get_store_owner_id(current_user)
    customer = Customer(
        owner_id=oid,
        code=_next_code(db, Customer, oid, "KH"),
        name=body.name.strip(),
        phone=body.phone.strip() if body.phone else None,
        email=body.email.strip() if body.email else None,
        address=body.address,
        group_name=body.group_name or "Khách lẻ",
        note=body.note,
    )
    db.add(customer)
    db.commit()
    db.refresh(customer)
    return CustomerOut.model_validate(customer)


@router.put("/customers/{customer_id}", response_model=CustomerOut)
def update_customer(
    customer_id: int,
    body: CustomerUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customers")),
):
    oid = get_store_owner_id(current_user)
    customer = db.scalar(select(Customer).where(Customer.id == customer_id, Customer.owner_id == oid))
    if not customer:
        raise HTTPException(status_code=404, detail="Không tìm thấy khách hàng")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(customer, k, v)
    db.commit()
    db.refresh(customer)
    return CustomerOut.model_validate(customer)


@router.post("/customers/{customer_id}/pay-debt", response_model=CustomerOut)
def pay_customer_debt(
    customer_id: int,
    body: DebtPaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customers")),
):
    oid = get_store_owner_id(current_user)
    customer = db.scalar(select(Customer).where(Customer.id == customer_id, Customer.owner_id == oid))
    if not customer:
        raise HTTPException(status_code=404, detail="Không tìm thấy khách hàng")
    if customer.debt <= 0:
        raise HTTPException(status_code=400, detail="Khách hàng hiện không có công nợ")
    pay = min(body.amount, customer.debt)
    till_post(db,current_user,"DEBT_IN",body.payment_method,customer.code,pay)
    customer.debt = max(0.0, round(customer.debt - pay, 0))
    db.add(
        DebtPayment(
            owner_id=oid,
            partner_type="CUSTOMER",
            partner_id=customer.id,
            amount=pay,
            payment_method=body.payment_method,
            note=body.note or "Thu công nợ khách hàng",
            staff_id=current_user.id,
        )
    )
    db.commit()
    db.refresh(customer)
    return CustomerOut.model_validate(customer)


@router.delete("/customers/{customer_id}")
def delete_customer(
    customer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    customer = db.scalar(select(Customer).where(Customer.id == customer_id, Customer.owner_id == current_user.id))
    if not customer:
        raise HTTPException(status_code=404, detail="Không tìm thấy khách hàng")
    db.delete(customer)
    db.commit()
    return {"message": "Đã xóa khách hàng"}


# ---------- SUPPLIERS ----------
@router.get("/suppliers", response_model=list[SupplierOut])
def list_suppliers(
    search: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    stmt = select(Supplier).where(Supplier.owner_id == current_user.id)
    if search:
        q = f"%{search.strip()}%"
        stmt = stmt.where(or_(Supplier.name.ilike(q), Supplier.phone.ilike(q), Supplier.code.ilike(q)))
    stmt = stmt.order_by(Supplier.id.desc())
    return [SupplierOut.model_validate(s) for s in db.scalars(stmt).all()]


@router.post("/suppliers", response_model=SupplierOut, status_code=201)
def create_supplier(
    body: SupplierCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    supplier = Supplier(
        owner_id=current_user.id,
        code=_next_code(db, Supplier, current_user.id, "NCC"),
        name=body.name.strip(),
        phone=body.phone.strip() if body.phone else None,
        email=body.email.strip() if body.email else None,
        address=body.address,
        tax_code=body.tax_code,
        note=body.note,
    )
    db.add(supplier)
    db.commit()
    db.refresh(supplier)
    return SupplierOut.model_validate(supplier)


@router.put("/suppliers/{supplier_id}", response_model=SupplierOut)
def update_supplier(
    supplier_id: int,
    body: SupplierUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    supplier = db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.owner_id == current_user.id))
    if not supplier:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(supplier, k, v)
    db.commit()
    db.refresh(supplier)
    return SupplierOut.model_validate(supplier)


@router.post("/suppliers/{supplier_id}/pay-debt", response_model=SupplierOut)
def pay_supplier_debt(
    supplier_id: int,
    body: DebtPaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    supplier = db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.owner_id == current_user.id))
    if not supplier:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp")
    if supplier.debt <= 0:
        raise HTTPException(status_code=400, detail="Nhà cung cấp hiện không có công nợ")
    pay = min(body.amount, supplier.debt)
    till_post(db,current_user,"DEBT_OUT",body.payment_method,supplier.code,-pay)
    supplier.debt = max(0.0, round(supplier.debt - pay, 0))
    db.add(
        DebtPayment(
            owner_id=current_user.id,
            partner_type="SUPPLIER",
            partner_id=supplier.id,
            amount=pay,
            payment_method=body.payment_method,
            note=body.note or "Thanh toán công nợ nhà cung cấp",
            staff_id=current_user.id,
        )
    )
    db.commit()
    db.refresh(supplier)
    return SupplierOut.model_validate(supplier)


@router.delete("/suppliers/{supplier_id}")
def delete_supplier(
    supplier_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    supplier = db.scalar(select(Supplier).where(Supplier.id == supplier_id, Supplier.owner_id == current_user.id))
    if not supplier:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp")
    db.delete(supplier)
    db.commit()
    return {"message": "Đã xóa nhà cung cấp"}
