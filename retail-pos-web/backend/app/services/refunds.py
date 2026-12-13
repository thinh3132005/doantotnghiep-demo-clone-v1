from collections import Counter
from fastapi import HTTPException


def allocate_net(invoice):
    """Allocate whole VND by largest remainder, with a stable invoice-line tie break."""
    gross = {item.id: round(item.line_total) for item in invoice.items}
    subtotal = sum(gross.values())
    total = round(invoice.total_amount)
    if not 0 <= total <= subtotal or any(v < 0 for v in gross.values()):
        raise HTTPException(409, "Giá trị hóa đơn không khớp. Cần đối soát trước khi trả.")
    if not subtotal:
        return gross
    parts = {k: divmod(v * total, subtotal) for k, v in gross.items()}
    net = {k: q for k, (q, _) in parts.items()}
    order = sorted(parts, key=lambda k: (-parts[k][1], k))
    for k in order[:total - sum(net.values())]:
        net[k] += 1
    return net


def calculate_return(invoice, existing, requested):
    net = allocate_net(invoice)
    by_product = {it.product_id: it for it in invoice.items if it.product_id is not None}
    counts = Counter(it.product_id for it in invoice.items)
    quantities, reserved = Counter(), Counter()
    for previous in existing:
        for item in previous.items:
            quantities[item.product_id] += item.quantity
            reserved[item.product_id] += round(item.line_total)
    seen = set()
    lines = []
    for request in requested:
        pid = request.product_id
        orig = by_product.get(pid)
        if not orig or pid in seen:
            raise HTTPException(400, "Sản phẩm trùng hoặc không thuộc hóa đơn gốc.")
        if counts[pid] > 1:
            raise HTTPException(409, "Hóa đơn có nhiều dòng cùng sản phẩm. Cần đối soát từng dòng.")
        seen.add(pid)
        qty = request.quantity
        cumulative = quantities[pid] + qty
        if cumulative > orig.quantity:
            raise HTTPException(400, f"{orig.product_name} chỉ còn được trả {orig.quantity - quantities[pid]}.")
        # Round once on cumulative quantity. Previously reserved amounts include pending refunds.
        target = (2 * net[orig.id] * cumulative + orig.quantity) // (2 * orig.quantity)
        amount = target - reserved[pid]
        if amount < 0:
            raise HTTPException(409, "Phiếu trả cũ vượt giá trị sau giảm. Cần đối soát.")
        lines.append((orig, qty, amount / qty, amount, request.condition))
    refund = sum(line[3] for line in lines)
    prior = sum(round(r.refund_amount) for r in existing)
    paid = min(invoice.total_amount, invoice.paid_amount - invoice.change_amount)
    if prior + refund > paid:
        raise HTTPException(409, "Tổng tiền hoàn vượt số tiền ghi nhận đã thu. Cần đối soát công nợ và phiếu trả cũ.")
    return refund, lines
