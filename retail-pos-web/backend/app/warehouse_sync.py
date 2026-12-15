"""Authenticated POS -> Warehouse counter API. No direct writes to warehouse tables."""
from __future__ import annotations

import hashlib
import http.cookiejar
import json
import threading
from decimal import Decimal, InvalidOperation
from http.client import HTTPException as TransportError
from urllib import parse, request
from urllib.error import HTTPError

from fastapi import HTTPException

from app.config import settings

_local = threading.local()
ROOT = "/api/inventory/counter/"


def binding(owner_id):
    pair = settings.warehouse_bindings.get(owner_id)
    if pair is None:
        return None
    store, location = pair
    if not store.strip() or not location.strip() or any(
        other != owner_id and (s.casefold() == store.casefold() or loc.casefold() == location.casefold())
        for other, (s, loc) in settings.warehouse_bindings.items()
    ):
        raise HTTPException(409, "Ánh xạ cửa hàng và điểm tồn bị trùng hoặc thiếu.")
    return {"store_code": store, "stock_location_code": location}


def reference(owner_id, kind, event_id):
    if not (event_id or "").strip():
        raise HTTPException(422, "Thiếu mã thao tác. Hãy mở lại giao dịch.")
    key = f"{owner_id}:{kind}:{event_id.strip()}"
    return kind + "-" + hashlib.sha256(key.encode()).hexdigest()[:24].upper()


def _login(base):
    opener = request.build_opener(request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    with opener.open(base + "/api/admin/session/", timeout=4) as response:
        csrf = json.load(response)["csrf_token"]
    auth = request.Request(base + "/api/admin/login/",
        data=json.dumps({"username": settings.warehouse_sync_user,
                         "password": settings.warehouse_sync_password}).encode(),
        headers={"Content-Type": "application/json", "X-CSRFToken": csrf, "Referer": base + "/"})
    with opener.open(auth, timeout=5) as response:
        result = json.load(response)
    if not result.get("authenticated"):
        raise HTTPException(503, "Kho chưa xác thực tài khoản tích hợp.")
    return opener, result["csrf_token"]


def call(endpoint, payload, *, read=False):
    base = settings.warehouse_api_url.rstrip("/")
    if not base:
        raise HTTPException(503, "Thiếu địa chỉ dịch vụ Kho.")
    url = base + ROOT + endpoint + "/"
    if read:
        url += "?" + parse.urlencode(payload)
    for attempt in range(2):
        try:
            if getattr(_local, "base", None) != base:
                _local.opener, _local.csrf = _login(base)
                _local.base = base
            req = request.Request(url, data=None if read else json.dumps(payload).encode(),
                headers={"Content-Type": "application/json", "X-CSRFToken": _local.csrf,
                         "Referer": base + "/"})
            with _local.opener.open(req, timeout=6) as response:
                result = json.load(response)
            if not isinstance(result, dict):
                raise ValueError()
            return result
        except HTTPError as exc:
            _local.base = None
            if exc.code in (401, 403) and not attempt:
                continue
            if exc.code in (400, 403, 404, 409):
                try:
                    detail = json.load(exc).get("detail", "")
                except (ValueError, AttributeError):
                    detail = ""
                raise HTTPException(exc.code, "Kho: " + str(detail or "Kiểm tra quyền và ánh xạ điểm tồn.")[:300]) from exc
        except (OSError, TransportError, ValueError, KeyError, TypeError):
            _local.base = None
    raise HTTPException(503, "Chưa xác nhận được kết quả từ Kho. Giữ nguyên giao dịch, thử lại cùng mã, không thu tiền lần nữa.")


def quantity(value):
    try:
        n = Decimal(str(value))
        if n.is_finite() and n >= 0:
            return n
    except InvalidOperation:
        pass
    raise HTTPException(502, "Kho trả số lượng không hợp lệ.")


def available(pair, skus):
    keys = sorted(set(skus))
    result = {}
    for offset in range(0, len(keys), 500):
        chunk = keys[offset:offset+500]
        lines = [dict(line_ref=str(i), sku=sku, quantity="1") for i, sku in enumerate(chunk)]
        data = call("availability", {**pair, "lines": lines})
        if any(data.get(k) != v for k, v in pair.items()):
            raise HTTPException(502, "Sai điểm tồn trong phản hồi Kho.")
        if not isinstance(data.get("lines"), list):
            raise HTTPException(502, "Thiếu kết quả tồn từ Kho.")
        for row in data["lines"]:
            if not isinstance(row,dict) or not row.get("sku") or "available_quantity_base" not in row:
                raise HTTPException(502, "Dữ liệu tồn không hợp lệ.")
            result[row["sku"].casefold()] = int(quantity(row["available_quantity_base"]))
        if any(s.casefold() not in result for s in chunk):
            raise HTTPException(502, "Kho trả thiếu mã hàng.")
    return result


def _verify(result, expected, status):
    if result.get("status") != status or any(result.get(k) != v for k,v in expected.items() if k != "lines"):
        raise HTTPException(502, "Kho chưa xác nhận đúng giao dịch. Cần đối soát.")
    def canonical(rows):
        return sorted((r["line_ref"], r["sku"].casefold(), quantity(r["quantity"])) for r in rows)
    if canonical(result.get("lines", [])) != canonical(expected["lines"]):
        raise HTTPException(502, "Dòng hàng xác nhận từ Kho không khớp.")
    return result


def sync_sale_to_warehouse(*, pair, sale_ref, lines):
    if not pair:
        return
    command = dict(**pair, sale_ref=sale_ref, lines=lines)
    return _verify(call("issues", dict(command, event_id="issue-"+sale_ref)), command, "ISSUED")


def sync_return_to_warehouse(*, pair, return_ref, sale_ref, lines):
    if not pair:
        return
    command = dict(stock_location_code=pair["stock_location_code"], sale_ref=sale_ref,
                   return_ref=return_ref, lines=lines)
    return _verify(call("returns", dict(command, event_id="open-"+return_ref)), command, "PENDING_RECEIPT")


def original_lines(pair, inv, items):
    sale = call("issues", dict(pair, sale_ref=inv.code), read=True)
    if sale.get("status") != "ISSUED" or sale.get("sale_ref") != inv.code or any(
        sale.get(k) != v for k, v in pair.items()
    ):
        raise HTTPException(409, "Chưa đối chiếu được lần xuất gốc tại Kho.")
    result = []
    for orig, qty, *_ in items:
        matches = [row for row in sale["lines"] if row["sku"].casefold() == orig.sku.casefold()
                   and quantity(row["quantity"]) == orig.quantity]
        if len(matches) != 1:
            raise HTTPException(409, "Không xác định được dòng đã xuất tại Kho.")
        result.append(dict(line_ref=matches[0]["line_ref"], sku=orig.sku, quantity=str(qty)))
    return result


def receipt(pair, ret):
    query = dict(stock_location_code=pair["stock_location_code"], return_ref=ret.code)
    result = call("returns", query, read=True)
    if result.get("sale_ref") != ret.invoice.code or any(result.get(k) != v for k,v in query.items()):
        raise HTTPException(409, "Sai tham chiếu phiếu trả.")
    originals = {it.product_id:it for it in ret.invoice.items}
    refs = original_lines(pair, ret.invoice, [(originals[r.product_id], r.quantity) for r in ret.items])
    rows = {line["line_ref"]:line for line in result["lines"]}
    if set(rows) != {r["line_ref"] for r in refs}:
        raise HTTPException(409, "Sai dòng hàng trả từ Kho.")
    actual = {}
    for ref in refs:
        row = rows[ref["line_ref"]]
        good, bad, pending, shortage = [quantity(row[k]) for k in
                                      ("available_received","quarantined_received","pending","closed_shortage")]
        if shortage:
            raise HTTPException(409, "Kho đóng thiếu. Cần đối soát trước khi hoàn tiền.")
        if pending:
            raise HTTPException(409, "Kho chưa kiểm nhận đủ hàng trả.")
        if good + bad != quantity(ref["quantity"]) or int(good) != good or int(bad) != bad:
            raise HTTPException(409, "Số lượng thực nhận không khớp phiếu.")
        actual[ref["sku"]] = (int(good), int(bad))
    return actual



def with_stock(owner_id, products):
    from sqlalchemy.orm.attributes import set_committed_value
    rows = list(products)
    if pair := binding(owner_id):
        stock = available(pair, [p.sku for p in rows])
        for p in rows:
            # Read-only projection for this request. Never flush balances into POS.
            set_committed_value(p, "stock_qty", stock[p.sku.casefold()])
    return rows
