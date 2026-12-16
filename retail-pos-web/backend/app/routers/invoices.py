from datetime import datetime, timedelta, timezone
import re
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select, update
from app.services.refunds import calculate_return, allocate_net
from app.services.rewards import validate_reward, reward_limit, points_delta, EARN_STEP, POINT_VALUE
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app import warehouse_sync as wh
from app.routers.tills import post as till_post
from app.models import RefundEvent, Customer, Invoice, InvoiceItem, Product, ReturnItem, ReturnOrder, StockLedger, User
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
    get_user_permissions,
    require_store_owner,
)
from app.sialite_sync import sync_return_to_sialite, sync_sale_to_sialite
from app.warehouse_sync import sync_return_to_warehouse, sync_sale_to_warehouse

VN_TZ = timezone(timedelta(hours=7))


def _store_code_for_user(user: User) -> str:
    if pair := wh.binding(user.id):
        return pair["store_code"]
    clean = re.sub(r"[^A-Za-z0-9]", "", (user.username or "STORE").upper())[:10]
    return f"POS_{clean or 'STORE'}"

router = APIRouter(prefix="/api", tags=["Invoices & Returns"])


@router.get("/integration/warehouse")
def integration_mode(current_user: User = Depends(require_permission("pos", "invoices"))):
    return {"binding": wh.binding(get_store_owner_id(current_user))}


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
        cashier_id=inv.duty.seller_id if inv.duty else inv.cashier_id,
        cashier_name=inv.duty.seller_name if inv.duty else (inv.cashier.full_name if inv.cashier else "Không xác định"),
        till_id=inv.duty.till_id if inv.duty else None,
        shift_id=inv.duty.shift_id if inv.duty else None,
        shift_label=inv.duty.label if inv.duty else "Chưa có dữ liệu ca",
        subtotal=inv.subtotal,
        redeemed_points=inv.redeemed_points,
        earned_points=inv.earned_points,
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
        completed_at=ret.completed_at,
        refund_amount=ret.refund_amount,
        refund_history=ret.refund_history,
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
    if "invoices" not in get_user_permissions(current_user):
        stmt = stmt.where(Invoice.cashier_id == current_user.id)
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
    if not inv or ("invoices" not in get_user_permissions(current_user) and inv.cashier_id != current_user.id):
        raise HTTPException(status_code=404, detail="Không tìm thấy hóa đơn")
    return _serialize_invoice(inv, mask_cost=mask_cost)


@router.post("/rewards/quote")
def quote_rewards(
    body: InvoiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("pos")),
):
    oid = get_store_owner_id(current_user)
    customer = db.scalar(select(Customer).where(Customer.id == body.customer_id, Customer.owner_id == oid))
    if not customer:
        raise HTTPException(404, "Không tìm thấy khách hàng")
    ids = [i.product_id for i in body.items]
    products = db.scalars(select(Product).where(Product.owner_id == oid, Product.id.in_(ids)))
    if body.discount_amount or body.payment_method == "DEBT":
        return {"max_points": 0, "reason": "Không cộng dồn giảm giá hoặc đổi điểm khi ghi nợ."}
    products = wh.with_stock(oid, products)
    return reward_limit(customer.points, {p.id: p for p in products}, body.items)


@router.get("/rewards/{customer_id}/history")
def reward_history(
    customer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("customers", "pos")),
):
    oid = get_store_owner_id(current_user)
    balance = db.scalar(select(Customer.points).where(Customer.id == customer_id, Customer.owner_id == oid))
    if balance is None:
        raise HTTPException(404, "Không tìm thấy khách hàng")
    # Only show documented awards. Legacy balances and cancelled sales have no reliable event dates.
    sales = {i.id: i for i in db.scalars(select(Invoice).where(
        Invoice.customer_id == customer_id, Invoice.owner_id == oid,
        Invoice.status == "COMPLETED", Invoice.earned_points.is_not(None)))}
    events = [dict(code=i.code, created_at=i.created_at, earned=i.earned_points,
                   used=i.redeemed_points, change=i.earned_points-i.redeemed_points,
                   amount=i.total_amount, kind="SALE") for i in sales.values()]
    prior = {}
    for r in db.scalars(select(ReturnOrder).join(Invoice, Invoice.id == ReturnOrder.invoice_id)
                        .where(ReturnOrder.owner_id == oid, Invoice.owner_id == oid,
                               Invoice.customer_id == customer_id, ReturnOrder.status == "COMPLETED")
                        .order_by(ReturnOrder.id)):
        inv = sales.get(r.invoice_id)
        if not inv:
            continue
        prev = prior.get(inv.id, 0)
        change = points_delta(inv, prev, round(r.refund_amount))
        prior[inv.id] = prev + round(r.refund_amount)
        events.append(dict(code=r.code, created_at=r.created_at, change=change,
                           amount=r.refund_amount, kind="RETURN", invoice_code=inv.code))
    events.sort(key=lambda e: e["created_at"], reverse=True)
    return {"points": balance, "events": events[:30]}


def _lock_balance(db, oid, customer_id):
    if not customer_id:
        return
    scope = (Customer.id == customer_id, Customer.owner_id == oid)
    if db.get_bind().dialect.name == "sqlite":
        db.execute(update(Customer).where(*scope).values(points=Customer.points))
    else:
        db.scalar(select(Customer.id).where(*scope).with_for_update())


@router.post("/invoices", response_model=InvoiceOut, status_code=201)
def create_invoice(
    body: InvoiceCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("pos")),
):
    oid = get_store_owner_id(current_user)
    if len({it.product_id for it in body.items}) != len(body.items):
        raise HTTPException(422, "Gộp số lượng của cùng một mã hàng vào một dòng.")
    if body.payment_method == "TRANSFER" and not body.transfer_verified:
        raise HTTPException(409, "Cần xác nhận đã nhận chuyển khoản.")
    if db.get_bind().dialect.name == "sqlite":
        db.execute(update(User).where(User.id == oid).values(username=User.username))
    else:
        db.scalar(select(User.id).where(User.id == oid).with_for_update())
    _lock_balance(db, oid, body.customer_id)
    owner_user = get_store_owner(db, current_user)
    mask_cost = not is_store_owner(current_user)
    # v0.74 FR-07 / 8.2: Idempotency by event_id — never double-issue stock or duplicate sale
    pair = wh.binding(oid)
    clean_event_id = (body.event_id or "").strip() or None
    if clean_event_id:
        dup_inv = db.scalar(
            select(Invoice)
            .options(joinedload(Invoice.customer), joinedload(Invoice.cashier), joinedload(Invoice.items))
            .where(Invoice.owner_id == oid, Invoice.event_id == clean_event_id)
        )
        if dup_inv:
            if dup_inv.cashier_id != current_user.id and "invoices" not in get_user_permissions(current_user):
                raise HTTPException(409, "Mã giao dịch đã được sử dụng.")
            if (dup_inv.cashier_id != current_user.id or dup_inv.customer_id != body.customer_id or dup_inv.payment_method != body.payment_method
                         or dup_inv.redeemed_points != body.redeem_points
                         or dup_inv.discount_amount != body.discount_amount + body.redeem_points * POINT_VALUE
                         or dup_inv.paid_amount != (min(body.paid_amount, dup_inv.total_amount) if body.payment_method == "DEBT" else body.paid_amount or dup_inv.total_amount)
                         or any(r.unit_price is not None and not any(
                             x.product_id == r.product_id and x.unit_price == r.unit_price for x in dup_inv.items)
                             for r in body.items)
                         or sorted((r.product_id,r.quantity,r.discount) for r in dup_inv.items)
                         != sorted((r.product_id,r.quantity,r.discount) for r in body.items)):
                raise HTTPException(409, "Mã thao tác đã dùng cho giỏ hàng khác.")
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
        if not pair and prod.stock_qty < item_in.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Sản phẩm '{prod.name}' không đủ tồn kho (còn {prod.stock_qty}, cần {item_in.quantity})",
            )
        price = item_in.unit_price if item_in.unit_price is not None else prod.sale_price
        line_total = max(0.0, round(price * item_in.quantity - item_in.discount, 0))
        subtotal += line_total
        cogs_total += round(prod.cost_price * item_in.quantity, 0)
        resolved_items.append((prod, item_in.quantity, price, item_in.discount))

    if pair and body.redeem_points:
        wh.with_stock(oid, [p for p, *_ in resolved_items])
    reward = validate_reward(body, customer, {p.id: p for p, *_ in resolved_items})
    discount = body.discount_amount + reward
    total_amount = max(0.0, round(subtotal - discount, 0))
    if body.payment_method == "DEBT":
        if not customer:
            raise HTTPException(status_code=400, detail="Bán ghi nợ yêu cầu phải chọn khách hàng cụ thể")
        paid_amount = min(body.paid_amount, total_amount)
    else:
        paid_amount = body.paid_amount if body.paid_amount > 0 else total_amount

    change_amount = max(0.0, round(paid_amount - total_amount, 0))
    debt_amount = max(0.0, round(total_amount - paid_amount, 0))
    if body.payment_method != "DEBT" and (debt_amount > 0 or (total_amount > 0 and body.paid_amount <= 0 and "paid_amount" in body.model_fields_set)):
        raise HTTPException(409, "Số tiền nhận chưa đủ để thanh toán.")
    if body.payment_method == "TRANSFER" and body.paid_amount != total_amount:
        raise HTTPException(409, "Số tiền chuyển khoản phải khớp hóa đơn.")
    if reward and debt_amount > 0:
        raise HTTPException(400, "Cần thanh toán đủ sau khi đổi điểm.")
    if debt_amount > 0 and not customer:
        raise HTTPException(status_code=400, detail="Khách lẻ cần thanh toán đủ tiền hóa đơn")

    if pair and (debt_amount or body.payment_method == "DEBT" or
                 (body.payment_method == "TRANSFER" and not body.transfer_verified)):
        raise HTTPException(409, "Phải xác nhận thanh toán đủ trước khi xuất Kho.")
    code = wh.reference(oid, "HD", clean_event_id) if pair else _gen_doc_code(db, Invoice, oid, "HD")
    inv = Invoice(
        owner_id=oid,
        code=code,
        customer_id=customer.id if customer else None,
        cashier_id=current_user.id,
        subtotal=subtotal,
        discount_amount=discount,
        redeemed_points=body.redeem_points,
        earned_points=int((total_amount - debt_amount) // EARN_STEP) if customer else 0,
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
        if pair:
            continue
        changed = db.execute(update(Product).where(
            Product.id == prod.id, Product.owner_id == oid, Product.is_active.is_(True),
            Product.stock_qty >= qty).values(stock_qty=Product.stock_qty - qty)
            .execution_options(synchronize_session=False))
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, "Tồn kho đã thay đổi. Vui lòng kiểm tra lại giỏ hàng.")
        db.refresh(prod, ["stock_qty"])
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
        customer.points += inv.earned_points - inv.redeemed_points
        if debt_amount > 0:
            customer.debt = round(customer.debt + debt_amount, 0)

    db.flush()
    till_post(db,current_user,"SALE","CASH" if body.payment_method=="DEBT" else body.payment_method,code,paid_amount-change_amount,invoice=inv)
    net = allocate_net(inv)
    net_sales = [net[it.id] for it in sorted(inv.items, key=lambda it: it.id)]
    try:
        sync_sale_to_warehouse(
            pair=pair,
            sale_ref=inv.code,
            lines=[
                {"line_ref": f"{inv.code}-L{idx + 1}", "sku": prod.sku, "quantity": str(qty)}
                for idx, (prod, qty, _price, _disc) in enumerate(resolved_items)
            ],
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
    stock_after = {}
    if pair:
        try:
            stock_after = wh.available(pair, [p.sku for p, *_ in resolved_items])
        except HTTPException:
            # The sale is final. A failed BI snapshot must not trigger another payment.
            pass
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
                **({"stock_qty": stock_after[prod.sku.casefold()]} if stock_after else ({} if pair else {"stock_qty": prod.stock_qty})),
                "qty_out_delta": qty,
                "quantity_sold": qty,
                "gross_revenue": round(price * qty, 0),
                "discount_amount": round(price * qty) - net_sales[idx],
                "net_revenue": net_sales[idx],
                "cogs": round(prod.cost_price * qty, 0),
                "orders_delta": 1 if idx == 0 else 0,
            }
            for idx, (prod, qty, price, disc) in enumerate(resolved_items)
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
    # This API stores finalized invoices only. Unpaid cart tabs live on the POS client.
    status = db.scalar(select(Invoice.status).where(Invoice.id == invoice_id, Invoice.owner_id == oid))
    if status is None:
        raise HTTPException(404, "Không tìm thấy hóa đơn")
    if status == "CANCELLED":
        raise HTTPException(409, "Hóa đơn đã hủy trước đó.")
    raise HTTPException(409, "Không thể hủy hóa đơn đã hoàn thành. Hãy lập phiếu trả từ hóa đơn gốc.")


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


def _lock_invoice(db, oid, invoice_id):
    # SQLite acquires the writer lock before reading previous requests.
    scope = (Invoice.id == invoice_id, Invoice.owner_id == oid)
    if db.get_bind().dialect.name == "sqlite":
        db.execute(update(Invoice).where(*scope).values(status=Invoice.status))
    else:
        db.scalar(select(Invoice.id).where(*scope).with_for_update())
    _lock_balance(db, oid, db.scalar(select(Invoice.customer_id).where(*scope)))


def _quote_return(db, oid, body):
    inv = db.scalar(
        select(Invoice)
        .options(joinedload(Invoice.items), joinedload(Invoice.customer))
        .where(Invoice.id == body.invoice_id, Invoice.owner_id == oid)
    )
    if not inv:
        raise HTTPException(status_code=404, detail="Không tìm thấy hóa đơn gốc")
    if inv.status != "COMPLETED":
        raise HTTPException(status_code=400, detail="Chỉ được trả hàng từ hóa đơn đã hoàn thành")

    existing_returns = db.scalars(
        select(ReturnOrder)
        .options(joinedload(ReturnOrder.items))
        .where(ReturnOrder.invoice_id == inv.id, ReturnOrder.owner_id == oid)
    ).unique().all()
    if any(r.status == "PENDING_RECEIPT" for r in existing_returns):
        raise HTTPException(409, "Còn phiếu chờ Kho kiểm nhận cho hóa đơn này.")
    # Two cashiers may both have seen the same remaining quantity. Only one may commit it.
    if body.expected_return_count != len(existing_returns):
        raise HTTPException(409, "Đã có phiếu trả khác. Hãy tải lại hóa đơn và kiểm tra số lượng trước khi lập phiếu mới.")
    amount, lines = calculate_return(inv, existing_returns, body.items)
    return inv, amount, lines, points_delta(inv, sum(round(r.refund_amount) for r in existing_returns), amount)


@router.post("/returns/preview")
def preview_return(
    body: ReturnOrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("invoices")),
):
    _, amount, _, delta = _quote_return(db, get_store_owner_id(current_user), body)
    return {"refund_amount": amount, "points_change": delta}


@router.post("/returns", response_model=ReturnOrderOut, status_code=201)
def create_return_order(
    body: ReturnOrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("invoices")),
    expected_refund: int | None = None,
):
    oid = get_store_owner_id(current_user)
    if not (body.event_id or "").strip():
        raise HTTPException(422, "Thiếu mã thao tác trả hàng. Vui lòng tải lại hóa đơn.")
    _lock_invoice(db, oid, body.invoice_id)
    owner_user = get_store_owner(db, current_user)
    pair = wh.binding(oid)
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
            previous = sorted((it.product_id or 0, it.quantity, None if pair else it.condition) for it in dup_ret.items)
            requested = sorted((it.product_id, it.quantity, None if pair else it.condition) for it in body.items)
            if (dup_ret.invoice_id != body.invoice_id or previous != requested
                    or (dup_ret.reason or "") != (body.reason or "")):
                raise HTTPException(409, "Mã thao tác đã dùng cho một phiếu khác. Kiểm tra danh sách phiếu trả.")
            return _serialize_return(dup_ret)

    inv, refund_amount, return_items_data, delta = _quote_return(db, oid, body)
    if expected_refund is not None and expected_refund != refund_amount:
        raise HTTPException(409, "Tiền hoàn đã thay đổi. Vui lòng mở lại phiếu để kiểm tra.")
    if body.refund_status != "PENDING" or body.refund_ref:
        raise HTTPException(409, "Tạo phiếu trước, sau đó xác nhận hoàn tiền riêng.")
    code = wh.reference(oid, "TH", clean_event_id) if pair else _gen_doc_code(db, ReturnOrder, oid, "TH")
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
        status="PENDING_RECEIPT" if pair else "COMPLETED",
    )
    db.add(ret)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Trùng mã phiếu hoặc mã thao tác. Kiểm tra lại danh sách phiếu trả.")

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
                condition="PENDING" if pair else cond,
            )
        )
        if pair:
            continue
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

    if inv.customer and not pair:
        inv.customer.points += delta
        inv.customer.total_spent = max(0.0, round(inv.customer.total_spent - refund_amount, 0))

    try:
        db.flush()
        sync_return_to_warehouse(pair=pair, return_ref=code, sale_ref=inv.code,
            lines=wh.original_lines(pair, inv, return_items_data) if pair else [])
        db.commit()
    except Exception:
        db.rollback()
        raise
    if not pair:
        sync_return_to_sialite(owner_user, sync_ret_items)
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


@router.post("/returns/{return_id}/reconcile", response_model=ReturnOrderOut)
def reconcile_return(return_id: int, db: Session = Depends(get_db),
                     current_user: User = Depends(require_permission("invoices"))):
    oid = get_store_owner_id(current_user)
    scope = (ReturnOrder.owner_id == oid, ReturnOrder.id == return_id)
    invoice_id = db.scalar(select(ReturnOrder.invoice_id).where(*scope))
    if not invoice_id:
        raise HTTPException(404, "Không tìm thấy phiếu trả.")
    _lock_invoice(db, oid, invoice_id)
    ret = db.scalar(select(ReturnOrder).where(*scope).execution_options(populate_existing=True))
    if ret.status == "COMPLETED":
        return _serialize_return(ret)
    pair = wh.binding(oid)
    if not pair or ret.status != "PENDING_RECEIPT":
        raise HTTPException(409, "Kiểm tra lại trạng thái và điểm tồn của phiếu.")
    actual = wh.receipt(pair, ret)
    stocks = wh.available(pair, actual.keys())
    rows = []
    for item in ret.items:
        good, bad = actual[item.sku]
        item.sellable_qty = int(good)
        item.condition = "MIXED" if good and bad else ("SELLABLE" if good else "QUARANTINED")
        p = db.scalar(select(Product).where(Product.owner_id == oid, Product.id == item.product_id))
        if p:
            rows.append(dict(sku=item.sku, name=p.name, unit=p.unit, sale_price=p.sale_price,
                category_name=p.category.name if p.category else "Hàng hóa POS", cost_price=p.cost_price,
                stock_qty=stocks[item.sku.casefold()], qty_in_delta=good,
                return_quantity=item.quantity, condition=item.condition))
    if ret.customer_id:
        _lock_balance(db, oid, ret.customer_id)
        previous = sum(round(x) for x in db.scalars(select(ReturnOrder.refund_amount).where(
            ReturnOrder.invoice_id == invoice_id, ReturnOrder.owner_id == oid, ReturnOrder.status == "COMPLETED")))
        customer = ret.customer
        db.refresh(customer)
        customer.points += points_delta(ret.invoice, previous, round(ret.refund_amount))
        customer.total_spent = max(0, round(customer.total_spent - ret.refund_amount))
    ret.completed_at = datetime.now()
    ret.status = "COMPLETED"
    db.commit()
    sync_return_to_sialite(get_store_owner(db, current_user), rows)
    return _serialize_return(ret)


@router.put("/returns/{return_id}/refund", response_model=ReturnOrderOut)
def update_return_refund(
    return_id: int,
    body: ReturnRefundUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_permission("refunds")),
):
    """Record a manual payout only. Serialize against other returns on the same sale."""
    oid = get_store_owner_id(current_user)
    invoice_id = db.scalar(select(ReturnOrder.invoice_id).where(
        ReturnOrder.id == return_id, ReturnOrder.owner_id == oid))
    if invoice_id is None:
        raise HTTPException(404, "Không tìm thấy phiếu trả hàng")
    _lock_invoice(db, oid, invoice_id)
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
    if ret.status != "COMPLETED":
        raise HTTPException(409, "Chưa có xác nhận thực nhận đủ từ Kho.")
    previous = ret.refund_status
    if body.expected_status is not None and previous != body.expected_status:
        raise HTTPException(409, "Trạng thái đã thay đổi. Hãy tải lại phiếu.")
    if previous == "REFUNDED":
        raise HTTPException(409, "Phiếu đã hoàn tiền và đã khóa.")
    if previous not in ("PENDING", "RECONCILE") or body.refund_status == previous:
        raise HTTPException(409, "Trạng thái hoàn tiền không thay đổi hoặc không hợp lệ.")
    if body.refund_status == "REFUNDED":
        invoice = ret.invoice
        paid = min(invoice.total_amount, invoice.paid_amount - invoice.change_amount)
        amounts = db.scalars(select(ReturnOrder.refund_amount).where(
            ReturnOrder.owner_id == oid, ReturnOrder.invoice_id == invoice_id,
            ReturnOrder.refund_status == "REFUNDED")).all()
        if (invoice.owner_id != oid or ret.refund_amount < 0 or any(x < 0 for x in amounts)
                or sum(amounts) + ret.refund_amount > paid):
            raise HTTPException(409, "Số tiền hoàn không hợp lệ hoặc vượt thực thu. Cần đối soát.")
    if body.refund_status=="REFUNDED":
        till_post(db,current_user,"REFUND",body.payout_method,ret.code,-ret.refund_amount)
    ret.refund_status = body.refund_status
    if body.refund_ref is not None:
        ret.refund_ref = body.refund_ref.strip() or None
    ret.refund_history.append(RefundEvent(
        actor_id=current_user.id, actor_name=current_user.full_name or current_user.username,
        previous_status=previous, refund_status=ret.refund_status,
        refund_ref=ret.refund_ref, note=(body.note or "").strip() or None,
        amount=ret.refund_amount,
    ))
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
        for idx, it in enumerate(sorted(inv.items, key=lambda x:x.id), start=1):
            pair_set.add((it.sku, store_code))
            rows.append(
                {
                    "kind": "sale",
                    "status": "COMPLETED",
                    "sale_ref": inv.code,
                    "line_ref": f"{inv.code}-L{idx}" if inv.code.startswith("HD-") else str(idx),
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
        .where(ReturnOrder.owner_id == oid, ReturnOrder.status == "COMPLETED")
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
