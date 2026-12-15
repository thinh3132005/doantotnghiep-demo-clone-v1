from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app import warehouse_sync as wh
from app.models import (
    Product,
    PurchaseReceipt,
    PurchaseReceiptItem,
    StockLedger,
    Stocktake,
    StocktakeItem,
    Supplier,
    User,
)
from app.schemas import (
    PurchaseReceiptCreate,
    PurchaseReceiptItemOut,
    PurchaseReceiptOut,
    StockLedgerOut,
    StocktakeCreate,
    StocktakeItemOut,
    StocktakeOut,
)
from app.security import require_store_owner
from app.sialite_sync import sync_inventory_snapshot_to_sialite

router = APIRouter(prefix="/api/inventory", tags=["Inventory"])


def _gen_code(db: Session, model, owner_id: int, prefix: str) -> str:
    today = datetime.now().strftime("%Y%m%d")
    base = f"{prefix}{today}"
    count = db.scalar(
        select(func.count(model.id)).where(model.owner_id == owner_id, model.code.like(f"{base}-%"))
    ) or 0
    num = count + 1
    while True:
        code = f"{base}-{num:03d}"
        if not db.scalar(select(model).where(model.owner_id == owner_id, model.code == code)):
            return code
        num += 1


# ---------- PURCHASE RECEIPTS ----------
@router.get("/receipts", response_model=list[PurchaseReceiptOut])
def list_purchase_receipts(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    rows = db.scalars(
        select(PurchaseReceipt)
        .options(
            joinedload(PurchaseReceipt.supplier),
            joinedload(PurchaseReceipt.staff),
            joinedload(PurchaseReceipt.items),
        )
        .where(PurchaseReceipt.owner_id == current_user.id)
        .order_by(PurchaseReceipt.created_at.desc(), PurchaseReceipt.id.desc())
    ).unique().all()
    return [
        PurchaseReceiptOut(
            id=r.id,
            code=r.code,
            supplier_id=r.supplier_id,
            supplier_name=r.supplier.name if r.supplier else "NCC lẻ",
            staff_name=r.staff.full_name if r.staff else "",
            subtotal=r.subtotal,
            discount_amount=r.discount_amount,
            total_amount=r.total_amount,
            paid_amount=r.paid_amount,
            debt_amount=r.debt_amount,
            status=r.status,
            note=r.note,
            created_at=r.created_at,
            items=[PurchaseReceiptItemOut.model_validate(i) for i in r.items],
        )
        for r in rows
    ]


@router.post("/receipts", response_model=PurchaseReceiptOut, status_code=201)
def create_purchase_receipt(
    body: PurchaseReceiptCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    oid = current_user.id
    if wh.binding(oid):
        raise HTTPException(409, "Điểm tồn đã liên kết. Thực hiện nhập và kiểm kê tại Kho.")
    supplier = (
        db.scalar(select(Supplier).where(Supplier.id == body.supplier_id, Supplier.owner_id == oid))
        if body.supplier_id
        else None
    )
    if body.supplier_id and not supplier:
        raise HTTPException(status_code=404, detail="Không tìm thấy nhà cung cấp")

    resolved = []
    subtotal = 0.0
    for it in body.items:
        prod = db.scalar(select(Product).where(Product.id == it.product_id, Product.owner_id == oid))
        if not prod:
            raise HTTPException(status_code=404, detail=f"Sản phẩm ID={it.product_id} không tồn tại")
        line_total = round(it.quantity * it.unit_cost, 0)
        subtotal += line_total
        resolved.append((prod, it.quantity, it.unit_cost, line_total))

    total_amount = max(0.0, round(subtotal - body.discount_amount, 0))
    paid_amount = min(body.paid_amount, total_amount)
    debt_amount = max(0.0, round(total_amount - paid_amount, 0))

    code = _gen_code(db, PurchaseReceipt, oid, "PN")
    receipt = PurchaseReceipt(
        owner_id=oid,
        code=code,
        supplier_id=supplier.id if supplier else None,
        staff_id=current_user.id,
        subtotal=subtotal,
        discount_amount=body.discount_amount,
        total_amount=total_amount,
        paid_amount=paid_amount,
        debt_amount=debt_amount,
        status="COMPLETED",
        note=body.note,
    )
    db.add(receipt)
    db.flush()

    for prod, qty, unit_cost, line_total in resolved:
        old_qty = max(0, prod.stock_qty)
        new_qty = old_qty + qty
        if new_qty > 0:
            prod.cost_price = round(((old_qty * prod.cost_price) + (qty * unit_cost)) / new_qty, 0)
        prod.stock_qty += qty

        db.add(
            PurchaseReceiptItem(
                receipt_id=receipt.id,
                product_id=prod.id,
                product_name=prod.name,
                sku=prod.sku,
                quantity=qty,
                unit_cost=unit_cost,
                line_total=line_total,
            )
        )
        db.add(
            StockLedger(
                owner_id=oid,
                product_id=prod.id,
                ref_type="PURCHASE",
                ref_code=code,
                qty_change=qty,
                qty_after=prod.stock_qty,
                unit_cost=unit_cost,
                note=f"Nhập kho phiếu {code}" + (f" ({supplier.name})" if supplier else ""),
                staff_id=current_user.id,
            )
        )

    if supplier:
        supplier.total_purchased = round(supplier.total_purchased + total_amount, 0)
        if debt_amount > 0:
            supplier.debt = round(supplier.debt + debt_amount, 0)

    db.commit()
    sync_inventory_snapshot_to_sialite(
        current_user,
        [
            {
                "sku": prod.sku,
                "name": prod.name,
                "unit": prod.unit,
                "category_name": prod.category.name if prod.category else "Hàng hóa POS",
                "supplier_name": supplier.name if supplier else "NCC lẻ",
                "sale_price": prod.sale_price,
                "cost_price": prod.cost_price,
                "stock_qty": prod.stock_qty,
                "qty_in_delta": qty,
            }
            for prod, qty, _uc, _lt in resolved
        ],
    )
    full = db.scalar(
        select(PurchaseReceipt)
        .options(
            joinedload(PurchaseReceipt.supplier),
            joinedload(PurchaseReceipt.staff),
            joinedload(PurchaseReceipt.items),
        )
        .where(PurchaseReceipt.id == receipt.id)
    )
    return PurchaseReceiptOut(
        id=full.id,
        code=full.code,
        supplier_id=full.supplier_id,
        supplier_name=full.supplier.name if full.supplier else "NCC lẻ",
        staff_name=full.staff.full_name if full.staff else "",
        subtotal=full.subtotal,
        discount_amount=full.discount_amount,
        total_amount=full.total_amount,
        paid_amount=full.paid_amount,
        debt_amount=full.debt_amount,
        status=full.status,
        note=full.note,
        created_at=full.created_at,
        items=[PurchaseReceiptItemOut.model_validate(i) for i in full.items],
    )


# ---------- STOCKTAKES ----------
@router.get("/stocktakes", response_model=list[StocktakeOut])
def list_stocktakes(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    rows = db.scalars(
        select(Stocktake)
        .options(joinedload(Stocktake.staff), joinedload(Stocktake.items))
        .where(Stocktake.owner_id == current_user.id)
        .order_by(Stocktake.created_at.desc(), Stocktake.id.desc())
    ).unique().all()
    return [
        StocktakeOut(
            id=st.id,
            code=st.code,
            staff_name=st.staff.full_name if st.staff else "",
            total_diff_qty=st.total_diff_qty,
            total_diff_value=st.total_diff_value,
            status=st.status,
            note=st.note,
            created_at=st.created_at,
            items=[StocktakeItemOut.model_validate(i) for i in st.items],
        )
        for st in rows
    ]


@router.post("/stocktakes", response_model=StocktakeOut, status_code=201)
def create_stocktake(
    body: StocktakeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    oid = current_user.id
    if wh.binding(oid):
        raise HTTPException(409, "Điểm tồn đã liên kết. Thực hiện nhập và kiểm kê tại Kho.")
    code = _gen_code(db, Stocktake, oid, "KK")
    total_diff_qty = 0
    total_diff_value = 0.0
    resolved = []

    for it in body.items:
        prod = db.scalar(select(Product).where(Product.id == it.product_id, Product.owner_id == oid))
        if not prod:
            raise HTTPException(status_code=404, detail=f"Sản phẩm ID={it.product_id} không tồn tại")
        sys_qty = prod.stock_qty
        diff_qty = it.actual_qty - sys_qty
        diff_val = round(diff_qty * prod.cost_price, 0)
        total_diff_qty += diff_qty
        total_diff_value += diff_val
        resolved.append((prod, sys_qty, it.actual_qty, diff_qty, diff_val))

    st = Stocktake(
        owner_id=oid,
        code=code,
        staff_id=current_user.id,
        total_diff_qty=total_diff_qty,
        total_diff_value=total_diff_value,
        status="COMPLETED",
        note=body.note,
    )
    db.add(st)
    db.flush()

    for prod, sys_qty, act_qty, diff_qty, diff_val in resolved:
        db.add(
            StocktakeItem(
                stocktake_id=st.id,
                product_id=prod.id,
                product_name=prod.name,
                sku=prod.sku,
                system_qty=sys_qty,
                actual_qty=act_qty,
                diff_qty=diff_qty,
                unit_cost=prod.cost_price,
                diff_value=diff_val,
            )
        )
        if diff_qty != 0:
            prod.stock_qty = act_qty
            db.add(
                StockLedger(
                    owner_id=oid,
                    product_id=prod.id,
                    ref_type="STOCKTAKE",
                    ref_code=code,
                    qty_change=diff_qty,
                    qty_after=act_qty,
                    unit_cost=prod.cost_price,
                    note=f"Cân bằng kiểm kho {code}",
                    staff_id=current_user.id,
                )
            )

    db.commit()
    sync_inventory_snapshot_to_sialite(
        current_user,
        [
            {
                "sku": prod.sku,
                "name": prod.name,
                "unit": prod.unit,
                "category_name": prod.category.name if prod.category else "Hàng hóa POS",
                "sale_price": prod.sale_price,
                "cost_price": prod.cost_price,
                "stock_qty": act_qty,
                "qty_in_delta": max(0, diff_qty),
                "qty_out_delta": max(0, -diff_qty),
            }
            for prod, _sys, act_qty, diff_qty, _dv in resolved
        ],
    )
    full = db.scalar(
        select(Stocktake)
        .options(joinedload(Stocktake.staff), joinedload(Stocktake.items))
        .where(Stocktake.id == st.id)
    )
    return StocktakeOut(
        id=full.id,
        code=full.code,
        staff_name=full.staff.full_name if full.staff else "",
        total_diff_qty=full.total_diff_qty,
        total_diff_value=full.total_diff_value,
        status=full.status,
        note=full.note,
        created_at=full.created_at,
        items=[StocktakeItemOut.model_validate(i) for i in full.items],
    )


# ---------- STOCK LEDGER ----------
@router.get("/ledger", response_model=list[StockLedgerOut])
def list_stock_ledger(
    product_id: int | None = Query(default=None),
    ref_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    stmt = (
        select(StockLedger)
        .options(joinedload(StockLedger.product), joinedload(StockLedger.staff))
        .where(StockLedger.owner_id == current_user.id)
        .order_by(StockLedger.created_at.desc(), StockLedger.id.desc())
        .limit(limit)
    )
    if product_id is not None:
        stmt = stmt.where(StockLedger.product_id == product_id)
    if ref_type:
        stmt = stmt.where(StockLedger.ref_type == ref_type)
    rows = db.scalars(stmt).all()
    return [
        StockLedgerOut(
            id=r.id,
            product_id=r.product_id,
            product_name=r.product.name if r.product else "",
            sku=r.product.sku if r.product else "",
            ref_type=r.ref_type,
            ref_code=r.ref_code,
            qty_change=r.qty_change,
            qty_after=r.qty_after,
            unit_cost=r.unit_cost,
            note=r.note,
            staff_name=r.staff.full_name if r.staff else "",
            created_at=r.created_at,
        )
        for r in rows
    ]
