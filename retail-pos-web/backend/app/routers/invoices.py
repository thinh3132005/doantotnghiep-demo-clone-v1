from datetime import datetime, timedelta, timezone
import re
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Customer, Invoice, InvoiceItem, Product, ReturnItem, ReturnOrder, StockLedger, User
from app.schemas import (
    InvoiceCreate,
    InvoiceItemOut,
    InvoiceOut,
    ReturnItemOut,
    ReturnOrderCreate,
    ReturnOrderOut,
    ReturnRefundUpdate,
)
from app.security import (
    get_store_owner,
    get_store_owner_id,
    is_store_owner,
    require_permission,
    require_store_owner,
)
from app.sialite_sync import sync_return_to_sialite, sync_sale_to_sialite
from app.warehouse_sync import sync_return_to_warehouse, sync_sale_to_warehouse

VN_TZ = timezone(timedelta(hours=7))


def _store_code_for_user(user: User) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "", (user.username or "STORE").upper())[:10]
    return f"POS_{clean or 'STORE'}"

router = APIRouter(prefix="/api", tags=["Invoices & Returns"])


def _gen_doc_code(db: Session, model, owner_id: int, prefix: str) -> str:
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


def _serialize_invoice(inv: Invoice, mask_cost: bool = False) -> InvoiceOut:
    items_out = []
    for i in inv.items:
        item_out = InvoiceItemOut.model_validate(i)
        if mask_cost:
            item_out.cost_price = 0.0
        items_out.append(item_out)
    return InvoiceOut(
        id=inv.id,
        code=inv.code,
        customer_id=inv.customer_id,
        customer_name=inv.customer.name if inv.customer else "Khách lẻ",
        cashier_name=inv.cashier.full_name if inv.cashier else "",
        subtotal=inv.subtotal,
        discount_amount=inv.discount_amount,
        total_amount=inv.total_amount,
        paid_amount=inv.paid_amount,
        change_amount=inv.change_amount,
        debt_amount=inv.debt_amount,
        cogs_total=0.0 if mask_cost else inv.cogs_total,
        payment_method=inv.payment_method,
        transfer_verified=bool(getattr(inv, "transfer_verified", False)),
        event_id=getattr(inv, "event_id", None),
        status=inv.status,
        note=inv.note,
        created_at=inv.created_at,
        items=items_out,
    )


def _serialize_return(ret: ReturnOrder) -> ReturnOrderOut:
    return ReturnOrderOut(
        id=ret.id,
        code=ret.code,
        invoice_id=ret.invoice_id,
        invoice_code=ret.invoice.code if ret.invoice else "",
        customer_name=ret.customer.name if ret.customer else "Khách lẻ",
        staff_name=ret.staff.full_name if ret.staff else "",
        refund_amount=ret.refund_amount,
        refund_status=getattr(ret, "refund_status", "PENDING") or "PENDING",
        refund_ref=getattr(ret, "refund_ref", None),
        event_id=getattr(ret, "event_id", None),
        reason=ret.reason,
        status=ret.status,
        created_at=ret.created_at,
        items=[ReturnItemOut.model_validate(i) for i in ret.items],
    )


@router.get("/invoices", response_model=list[InvoiceOut])
def list_invoices(
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    payment_method: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("invoices", "pos")),
):
    oid = get_store_owner_id(current_user)
    mask_cost = not is_store_owner(current_user)
    stmt = (
        select(Invoice)
        .options(joinedload(Invoice.customer), joinedload(Invoice.cashier), joinedload(Invoice.items))
        .where(Invoice.owner_id == oid)
        .order_by(Invoice.created_at.desc(), Invoice.id.desc())
    )
    if search:
        q = f"%{search.strip()}%"
        stmt = stmt.outerjoin(Customer, Invoice.customer_id == Customer.id).where(
            Invoice.code.ilike(q) | Customer.name.ilike(q) | Customer.phone.ilike(q)
        )
    if status:
        stmt = stmt.where(Invoice.status == status)
    if payment_method:
        stmt = stmt.where(Invoice.payment_method == payment_method)
    if date_from and date_to and date_from > date_to:
        raise HTTPException(status_code=400, detail="Từ ngày không được lớn hơn Đến ngày")
    if date_from:
        stmt = stmt.where(Invoice.created_at >= datetime.fromisoformat(f"{date_from}T00:00:00"))
    if date_to:
        stmt = stmt.where(Invoice.created_at <= datetime.fromisoformat(f"{date_to}T23:59:59"))

    invoices = db.scalars(stmt).unique().all()
    return [_serialize_invoice(inv, mask_cost=mask_cost) for inv in invoices]


@router.get("/invoices/{invoice_id}", response_model=InvoiceOut)
def get_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("invoices", "pos")),
):
    oid = get_store_owner_id(current_user)
    mask_cost = not is_store_owner(current_user)
    inv = db.scalar(
        select(Invoice)
        .options(joinedload(Invoice.customer), joinedload(Invoice.cashier), joinedload(Invoice.items))
        .where(Invoice.id == invoice_id, Invoice.owner_id == oid)
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Không tìm thấy hóa đơn")
    return _serialize_invoice(inv, mask_cost=mask_cost)


@router.post("/invoices", response_model=InvoiceOut, status_code=201)
def create_invoice(
    body: InvoiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("pos")),
):
    oid = get_store_owner_id(current_user)
    owner_user = get_store_owner(db, current_user)
    mask_cost = not is_store_owner(current_user)
    # v0.74 FR-07 / 8.2: Idempotency by event_id — never double-issue stock or duplicate sale
    clean_event_id = (body.event_id or "").strip() or None
    if clean_event_id:
        dup_inv = db.scalar(
            select(Invoice)
            .options(joinedload(Invoice.customer), joinedload(Invoice.cashier), joinedload(Invoice.items))
            .where(Invoice.owner_id == oid, Invoice.event_id == clean_event_id)
        )
        if dup_inv:
            return _serialize_invoice(dup_inv, mask_cost=mask_cost)

    customer = (
        db.scalar(select(Customer).where(Customer.id == body.customer_id, Customer.owner_id == oid))
        if body.customer_id
        else None
    )
    if body.customer_id and not customer:
        raise HTTPException(status_code=404, detail="Không tìm thấy khách hàng")

    resolved_items: list[tuple[Product, int, float, float]] = []
    subtotal = 0.0
    cogs_total = 0.0
    for item_in in body.items:
        prod = db.scalar(select(Product).where(Product.id == item_in.product_id, Product.owner_id == oid))
        if not prod:
            raise HTTPException(status_code=404, detail=f"Sản phẩm ID={item_in.product_id} không tồn tại")
        if not prod.is_active:
            raise HTTPException(status_code=400, detail=f"Sản phẩm '{prod.name}' đã ngừng kinh doanh")
        if prod.stock_qty < item_in.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Sản phẩm '{prod.name}' không đủ tồn kho (còn {prod.stock_qty}, cần {item_in.quantity})",
            )
        price = item_in.unit_price if item_in.unit_price is not None else prod.sale_price
        line_total = max(0.0, round(price * item_in.quantity - item_in.discount, 0))
        subtotal += line_total
        cogs_total += round(prod.cost_price * item_in.quantity, 0)
        resolved_items.append((prod, item_in.quantity, price, item_in.discount))

    total_amount = max(0.0, round(subtotal - body.discount_amount, 0))
    if body.payment_method == "DEBT":
        if not customer:
            raise HTTPException(status_code=400, detail="Bán ghi nợ yêu cầu phải chọn khách hàng cụ thể")
        paid_amount = min(body.paid_amount, total_amount)
    else:
        paid_amount = body.paid_amount if body.paid_amount > 0 else total_amount

    change_amount = max(0.0, round(paid_amount - total_amount, 0))
    debt_amount = max(0.0, round(total_amount - paid_amount, 0))
    if debt_amount > 0 and not customer:
        raise HTTPException(status_code=400, detail="Khách lẻ cần thanh toán đủ tiền hóa đơn")

    code = _gen_doc_code(db, Invoice, oid, "HD")
    inv = Invoice(
        owner_id=oid,
        code=code,
        customer_id=customer.id if customer else None,
        cashier_id=current_user.id,
        subtotal=subtotal,
        discount_amount=body.discount_amount,
        total_amount=total_amount,
        paid_amount=paid_amount,
        change_amount=change_amount,
        debt_amount=debt_amount,
        cogs_total=cogs_total,
        payment_method=body.payment_method,
        transfer_verified=bool(body.transfer_verified) if body.payment_method == "TRANSFER" else False,
        event_id=clean_event_id,
        status="COMPLETED",
        note=body.note,
    )
    db.add(inv)
    db.flush()

    for prod, qty, price, disc in resolved_items:
        line_total = max(0.0, round(price * qty - disc, 0))
        db.add(
            InvoiceItem(
                invoice_id=inv.id,
                product_id=prod.id,
                product_name=prod.name,
                sku=prod.sku,
                unit=prod.unit,
                quantity=qty,
                unit_price=price,
                cost_price=prod.cost_price,
                discount=disc,
                line_total=line_total,
            )
        )
        prod.stock_qty -= qty
        db.add(
            StockLedger(
                owner_id=oid,
                product_id=prod.id,
                ref_type="SALE",
                ref_code=code,
                qty_change=-qty,
                qty_after=prod.stock_qty,
                unit_cost=prod.cost_price,
                note=f"Bán hàng hóa đơn {code}",
                staff_id=current_user.id,
            )
        )

    if customer:
        customer.total_spent = round(customer.total_spent + total_amount, 0)
        customer.points += int(total_amount // 10_000)
        if debt_amount > 0:
            customer.debt = round(customer.debt + debt_amount, 0)

    db.commit()
    sync_sale_to_sialite(
        owner_user,
        [
            {
                "sku": prod.sku,
                "name": prod.name,
                "unit": prod.unit,
                "category_name": prod.category.name if prod.category else "Hàng hóa POS",
                "sale_price": price,
                "cost_price": prod.cost_price,
                "stock_qty": prod.stock_qty,
                "qty_out_delta": qty,
                "quantity_sold": qty,
                "gross_revenue": round(price * qty, 0),
                "discount_amount": disc,
                "net_revenue": max(0.0, round(price * qty - disc, 0)),
                "cogs": round(prod.cost_price * qty, 0),
                "orders_delta": 1 if idx == 0 else 0,
            }
            for idx, (prod, qty, price, disc) in enumerate(resolved_items)
        ],
    )
    sync_sale_to_warehouse(
        store_code=_store_code_for_user(owner_user),
        event_id=inv.event_id or f"pos-sale-{inv.code}",
        sale_ref=inv.code,
        lines=[
            {"line_ref": f"{inv.code}-L{idx + 1}", "sku": prod.sku, "quantity": str(qty)}
            for idx, (prod, qty, _price, _disc) in enumerate(resolved_items)
        ],
    )
    return get_invoice(inv.id, db, current_user)


@router.post("/invoices/{invoice_id}/cancel", response_model=InvoiceOut)
def cancel_invoice(
    invoice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("invoices")),
):
    oid = get_store_owner_id(current_user)
    mask_cost = not is_store_owner(current_user)
    inv = db.scalar(
        select(Invoice)
        .options(joinedload(Invoice.customer), joinedload(Invoice.cashier), joinedload(Invoice.items))
        .where(Invoice.id == invoice_id, Invoice.owner_id == oid)
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Không tìm thấy hóa đơn")
    if inv.status == "CANCELLED":
        raise HTTPException(status_code=400, detail="Hóa đơn đã được hủy trước đó")

    inv.status = "CANCELLED"
    for item in inv.items:
        if item.product_id:
            prod = db.scalar(
                select(Product).where(Product.id == item.product_id, Product.owner_id == oid)
            )
            if prod:
                prod.stock_qty += item.quantity
                db.add(
                    StockLedger(
                        owner_id=oid,
                        product_id=prod.id,
                        ref_type="SALE_CANCEL",
                        ref_code=inv.code,
                        qty_change=item.quantity,
                        qty_after=prod.stock_qty,
                        unit_cost=prod.cost_price,
                        note=f"Hoàn tồn do hủy hóa đơn {inv.code}",
                        staff_id=current_user.id,
                    )
                )

    if inv.customer:
        inv.customer.total_spent = max(0.0, round(inv.customer.total_spent - inv.total_amount, 0))
        inv.customer.points = max(0, inv.customer.points - int(inv.total_amount // 10_000))
        if inv.debt_amount > 0:
            inv.customer.debt = max(0.0, round(inv.customer.debt - inv.debt_amount, 0))

    db.commit()
    db.refresh(inv)
    return _serialize_invoice(inv, mask_cost=mask_cost)


# ---------- RETURNS ----------
@router.get("/returns", response_model=list[ReturnOrderOut])
def list_returns(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("invoices")),
):
    oid = get_store_owner_id(current_user)
    rows = db.scalars(
        select(ReturnOrder)
        .options(
            joinedload(ReturnOrder.invoice),
            joinedload(ReturnOrder.customer),
            joinedload(ReturnOrder.staff),
            joinedload(ReturnOrder.items),
        )
        .where(ReturnOrder.owner_id == oid)
        .order_by(ReturnOrder.created_at.desc(), ReturnOrder.id.desc())
    ).unique().all()
    return [_serialize_return(r) for r in rows]


@router.post("/returns", response_model=ReturnOrderOut, status_code=201)
def create_return_order(
    body: ReturnOrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("invoices")),
):
    oid = get_store_owner_id(current_user)
    owner_user = get_store_owner(db, current_user)
    clean_event_id = (body.event_id or "").strip() or None
    if clean_event_id:
        dup_ret = db.scalar(
            select(ReturnOrder)
            .options(
                joinedload(ReturnOrder.invoice),
                joinedload(ReturnOrder.customer),
                joinedload(ReturnOrder.staff),
                joinedload(ReturnOrder.items),
            )
            .where(ReturnOrder.owner_id == oid, ReturnOrder.event_id == clean_event_id)
        )
        if dup_ret:
            return _serialize_return(dup_ret)

    inv = db.scalar(
        select(Invoice)
        .options(joinedload(Invoice.items), joinedload(Invoice.customer))
        .where(Invoice.id == body.invoice_id, Invoice.owner_id == oid)
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Không tìm thấy hóa đơn gốc")
    if inv.status != "COMPLETED":
        raise HTTPException(status_code=400, detail="Chỉ được trả hàng từ hóa đơn đã hoàn thành")

    inv_item_map = {it.product_id: it for it in inv.items if it.product_id is not None}

    existing_returns = db.scalars(
        select(ReturnOrder)
        .options(joinedload(ReturnOrder.items))
        .where(ReturnOrder.invoice_id == inv.id, ReturnOrder.owner_id == oid)
    ).unique().all()
    returned_qty_map: dict[int, int] = {}
    for er in existing_returns:
        for ri in er.items:
            if ri.product_id is not None:
                returned_qty_map[ri.product_id] = returned_qty_map.get(ri.product_id, 0) + ri.quantity

    code = _gen_doc_code(db, ReturnOrder, oid, "TH")
    refund_amount = 0.0
    return_items_data = []

    for r_in in body.items:
        orig = inv_item_map.get(r_in.product_id)
        if not orig:
            raise HTTPException(status_code=400, detail=f"Sản phẩm ID={r_in.product_id} không có trong hóa đơn {inv.code}")
        already = returned_qty_map.get(r_in.product_id, 0)
        if r_in.quantity + already > orig.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Sản phẩm '{orig.product_name}' chỉ còn có thể trả tối đa {orig.quantity - already}",
            )
        effective_unit_price = round(orig.line_total / orig.quantity, 0)
        line_total = round(effective_unit_price * r_in.quantity, 0)
        refund_amount += line_total
        return_items_data.append((orig, r_in.quantity, effective_unit_price, line_total, r_in.condition))

    ret = ReturnOrder(
        owner_id=oid,
        code=code,
        invoice_id=inv.id,
        customer_id=inv.customer_id,
        staff_id=current_user.id,
        refund_amount=refund_amount,
        refund_status=body.refund_status,
        refund_ref=(body.refund_ref or "").strip() or None,
        event_id=clean_event_id,
        reason=body.reason,
        status="COMPLETED",
    )
    db.add(ret)
    db.flush()

    sync_ret_items: list[dict] = []
    for orig, qty, price, line_total, cond in return_items_data:
        db.add(
            ReturnItem(
                return_order_id=ret.id,
                product_id=orig.product_id,
                product_name=orig.product_name,
                sku=orig.sku,
                quantity=qty,
                unit_price=price,
                line_total=line_total,
                condition=cond,
            )
        )
        prod = db.scalar(select(Product).where(Product.id == orig.product_id, Product.owner_id == oid))
        if prod:
            if cond == "SELLABLE":
                prod.stock_qty += qty
                db.add(
                    StockLedger(
                        owner_id=oid,
                        product_id=prod.id,
                        ref_type="RETURN",
                        ref_code=code,
                        qty_change=qty,
                        qty_after=prod.stock_qty,
                        unit_cost=prod.cost_price,
                        note=f"Khách trả hàng đạt điều kiện từ {inv.code}",
                        staff_id=current_user.id,
                    )
                )
            else:
                # v0.74 FR-22 / 8.2: Quarantined return does NOT increase sellable stock
                db.add(
                    StockLedger(
                        owner_id=oid,
                        product_id=prod.id,
                        ref_type="RETURN_QUARANTINE",
                        ref_code=code,
                        qty_change=0,
                        qty_after=prod.stock_qty,
                        unit_cost=prod.cost_price,
                        note=f"Hàng trả cách ly ({qty} {prod.unit}) từ {inv.code}",
                        staff_id=current_user.id,
                    )
                )
            sync_ret_items.append(
                {
                    "sku": prod.sku,
                    "name": prod.name,
                    "unit": prod.unit,
                    "category_name": prod.category.name if prod.category else "Hàng hóa POS",
                    "sale_price": prod.sale_price,
                    "cost_price": prod.cost_price,
                    "stock_qty": prod.stock_qty,
                    "qty_in_delta": qty if cond == "SELLABLE" else 0,
                    "return_quantity": qty,
                    "condition": cond,
                }
            )

    if inv.customer:
        inv.customer.total_spent = max(0.0, round(inv.customer.total_spent - refund_amount, 0))

    db.commit()
    sync_return_to_sialite(owner_user, sync_ret_items)
    sync_return_to_warehouse(
        store_code=_store_code_for_user(owner_user),
        event_id=ret.event_id or f"pos-ret-{ret.code}",
        return_ref=ret.code,
        sale_ref=inv.code,
        lines=[
            {"line_ref": f"{ret.code}-L{idx + 1}", "sku": orig.sku, "quantity": str(qty)}
            for idx, (orig, qty, _price, _lt, _cond) in enumerate(return_items_data)
        ],
    )
    ret_full = db.scalar(
        select(ReturnOrder)
        .options(
            joinedload(ReturnOrder.invoice),
            joinedload(ReturnOrder.customer),
            joinedload(ReturnOrder.staff),
            joinedload(ReturnOrder.items),
        )
        .where(ReturnOrder.id == ret.id)
    )
    return _serialize_return(ret_full)


@router.put("/returns/{return_id}/refund", response_model=ReturnOrderOut)
def update_return_refund(
    return_id: int,
    body: ReturnRefundUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("invoices")),
):
    """v0.74 FR-22: Manual refund tracking (PENDING / REFUNDED / RECONCILE) + optional reference."""
    oid = get_store_owner_id(current_user)
    ret = db.scalar(
        select(ReturnOrder)
        .options(
            joinedload(ReturnOrder.invoice),
            joinedload(ReturnOrder.customer),
            joinedload(ReturnOrder.staff),
            joinedload(ReturnOrder.items),
        )
        .where(ReturnOrder.id == return_id, ReturnOrder.owner_id == oid)
    )
    if not ret:
        raise HTTPException(status_code=404, detail="Không tìm thấy phiếu trả hàng")
    ret.refund_status = body.refund_status
    if body.refund_ref is not None:
        ret.refund_ref = body.refund_ref.strip() or None
    db.commit()
    db.refresh(ret)
    return _serialize_return(ret)


@router.get("/integration/v074/completed-sales")
def export_v074_completed_sales(
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    """v0.74 COUNTER_INTEGRATION contract for Warehouse import_counter_demand & Analytics read."""
    oid = current_user.id
    store_code = _store_code_for_user(current_user)
    today_vn = datetime.now(VN_TZ).date()
    d_from = date_from or (today_vn - timedelta(days=29)).isoformat()
    d_to = date_to or today_vn.isoformat()
    if d_from > d_to:
        raise HTTPException(status_code=400, detail="Từ ngày không được lớn hơn Đến ngày")

    invs = db.scalars(
        select(Invoice)
        .options(joinedload(Invoice.items))
        .where(
            Invoice.owner_id == oid,
            Invoice.status == "COMPLETED",
            Invoice.created_at >= datetime.fromisoformat(f"{d_from}T00:00:00"),
            Invoice.created_at <= datetime.fromisoformat(f"{d_to}T23:59:59"),
        )
        .order_by(Invoice.created_at.asc(), Invoice.id.asc())
    ).unique().all()

    rows = []
    pair_set: set[tuple[str, str]] = set()
    for inv in invs:
        completed_iso = inv.created_at.replace(tzinfo=VN_TZ).isoformat()
        for idx, it in enumerate(inv.items, start=1):
            pair_set.add((it.sku, store_code))
            rows.append(
                {
                    "kind": "sale",
                    "status": "COMPLETED",
                    "sale_ref": inv.code,
                    "line_ref": str(idx),
                    "sku": it.sku,
                    "store_code": store_code,
                    "quantity": str(it.quantity),
                    "unit_price": str(int(round(it.unit_price))),
                    "line_total": str(int(round(it.line_total))),
                    "payment_method": inv.payment_method,
                    "completed_at": completed_iso,
                }
            )

    return {
        "contract_version": "v0.74",
        "cutoff": d_to,
        "covered_from": d_from,
        "covered_through": d_to,
        "snapshot_version": f"{store_code}-{d_to}-v1",
        "pairs": [{"sku": sku, "store_code": sc} for sku, sc in sorted(pair_set)],
        "rows": rows,
    }


@router.get("/integration/v074/returns")
def export_v074_returns(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_store_owner),
):
    """v0.74 FR-08 & FR-22: Separate counter return feed for Warehouse & Analytics reconciliation."""
    oid = current_user.id
    store_code = _store_code_for_user(current_user)
    rets = db.scalars(
        select(ReturnOrder)
        .options(joinedload(ReturnOrder.invoice), joinedload(ReturnOrder.items))
        .where(ReturnOrder.owner_id == oid)
        .order_by(ReturnOrder.created_at.desc(), ReturnOrder.id.desc())
    ).unique().all()
    return {
        "contract_version": "v0.74",
        "store_code": store_code,
        "returns": [
            {
                "return_ref": r.code,
                "sale_ref": r.invoice.code if r.invoice else "",
                "event_id": r.event_id,
                "refund_amount": str(int(round(r.refund_amount))),
                "refund_status": r.refund_status,
                "refund_ref": r.refund_ref,
                "created_at": r.created_at.replace(tzinfo=VN_TZ).isoformat(),
                "lines": [
                    {
                        "line_ref": str(idx),
                        "sku": it.sku,
                        "quantity": str(it.quantity),
                        "condition": it.condition,
                    }
                    for idx, it in enumerate(r.items, start=1)
                ],
            }
            for r in rets
        ],
    }
