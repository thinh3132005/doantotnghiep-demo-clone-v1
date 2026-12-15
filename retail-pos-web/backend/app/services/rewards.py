from math import ceil
from fastapi import HTTPException

EARN_STEP = 10_000
POINT_VALUE = 100
BLOCK = 10


def reward_limit(points, products, items):
    """Bound the proportional discount by every SKU's margin, not only the cart's."""
    def blocked(message):
        return dict(max_points=0, reason=message)

    if points < BLOCK:
        return blocked("Cần ít nhất 10 điểm để đổi.")
    subtotal, limits = 0, []
    seen = set()
    for it in items:
        p = products.get(it.product_id)
        if not p or not p.is_active or p.id in seen or it.quantity > p.stock_qty:
            return blocked("Kiểm tra lại sản phẩm và tồn kho.")
        seen.add(p.id)
        if it.discount or (it.unit_price is not None and it.unit_price != p.sale_price):
            return blocked("Chỉ đổi điểm với giá niêm yết, không cộng dồn ưu đãi.")
        price, cost = int(p.sale_price), ceil(p.cost_price)
        if price != p.sale_price or cost <= 0 or price <= cost:
            return blocked("Giỏ có sản phẩm chưa đủ điều kiện đổi điểm.")
        subtotal += price * it.quantity
        # A conservative whole-VND per-unit cap also protects individual returns.
        limits.append(((price - cost) // 5, price))
    budget = min([subtotal // 20, points * POINT_VALUE] +
                 [subtotal * margin // price for margin, price in limits])
    available = budget // (BLOCK * POINT_VALUE) * BLOCK
    if subtotal < BLOCK * POINT_VALUE * 20:
        return blocked("Giỏ cần từ 20.000đ để giảm 1.000đ theo giới hạn 5%.")
    if not available:
        return blocked("Biên lãi của giỏ chưa đủ để giảm 1.000đ.")
    return dict(max_points=available, reason="")


def validate_reward(body, customer, products):
    n = body.redeem_points
    if not n:
        return 0
    if not customer or not body.event_id or not body.event_id.strip() or n % BLOCK:
        raise HTTPException(400, "Chọn khách hàng, mã giao dịch và số điểm theo bội số 10.")
    if body.discount_amount or body.payment_method == "DEBT":
        raise HTTPException(400, "Không cộng dồn ưu đãi hoặc đổi điểm khi ghi nợ.")
    limit = reward_limit(customer.points, products, body.items)
    if n > limit["max_points"]:
        raise HTTPException(409, limit["reason"] or "Số điểm vượt hạn mức hiện tại.")
    return n * POINT_VALUE


def points_delta(inv, previous, amount):
    """Delta on cumulative returns: restore spent points and reverse earned points."""
    total = round(inv.total_amount)
    earned = inv.earned_points if inv.earned_points is not None else total // EARN_STEP

    def adjustment(value):
        restored = inv.redeemed_points * value // total if total else 0
        retained = max(0, round(inv.total_amount - inv.debt_amount) - value) // EARN_STEP
        return restored - max(0, earned - retained)
    return adjustment(previous + amount) - adjustment(previous)
