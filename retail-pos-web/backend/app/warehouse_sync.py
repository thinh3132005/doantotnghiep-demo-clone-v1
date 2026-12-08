"""Spec v0.74 HTTP bridge from RetailPro Counter POS (5174/8010) to Warehouse (8000/8020)."""

from __future__ import annotations

import http.cookiejar
import json
import re
import threading
from urllib import parse as urllib_parse
from urllib import request as urllib_request

from app.config import settings

_LOCK = threading.Lock()
_CJ = http.cookiejar.CookieJar()
_OPENER = urllib_request.build_opener(urllib_request.HTTPCookieProcessor(_CJ))
_CSRF = ""
_LOGGED_IN = False


def store_location_code_for_store(store_code: str) -> str:
    clean = re.sub(r"[^A-Za-z0-9]", "-", store_code.strip().upper()).strip("-")
    return f"{clean}-LOC"


def _ensure_session() -> tuple[urllib_request.OpenerDirector, str] | None:
    global _CSRF, _LOGGED_IN
    base = (settings.warehouse_api_url or "").strip().rstrip("/")
    if not base:
        return None
    with _LOCK:
        if _LOGGED_IN and _CSRF:
            return _OPENER, _CSRF
        try:
            sess0 = json.loads(_OPENER.open(f"{base}/api/admin/session/", timeout=5).read().decode("utf-8"))
            csrf = sess0.get("csrf_token") or ""
            req = urllib_request.Request(
                f"{base}/api/admin/login/",
                data=json.dumps(
                    {"username": settings.warehouse_sync_user, "password": settings.warehouse_sync_password}
                ).encode("utf-8"),
                headers={"Content-Type": "application/json", "X-CSRFToken": csrf, "Referer": base + "/"},
                method="POST",
            )
            res = json.loads(_OPENER.open(req, timeout=6).read().decode("utf-8"))
            if res.get("authenticated"):
                _CSRF = res.get("csrf_token") or csrf
                _LOGGED_IN = True
                return _OPENER, _CSRF
        except Exception:
            _LOGGED_IN = False
            _CSRF = ""
    return None


def sync_sale_to_warehouse(
    *,
    store_code: str,
    event_id: str,
    sale_ref: str,
    lines: list[dict[str, str]],
) -> None:
    """Push completed counter sale to Warehouse v0.74 /api/inventory/counter/issues/ asynchronously."""
    base = (settings.warehouse_api_url or "").strip().rstrip("/")
    if not base or not lines:
        return

    payload = {
        "event_id": event_id,
        "sale_ref": sale_ref,
        "store_code": store_code,
        "stock_location_code": store_location_code_for_store(store_code),
        "lines": lines,
    }

    def _run():
        global _LOGGED_IN
        sess = _ensure_session()
        if not sess:
            return
        opener, csrf = sess
        try:
            req = urllib_request.Request(
                f"{base}/api/inventory/counter/issues/",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrf,
                    "Referer": base + "/",
                },
                method="POST",
            )
            opener.open(req, timeout=6).read()
        except Exception:
            _LOGGED_IN = False

    threading.Thread(target=_run, daemon=True).start()


def sync_return_to_warehouse(
    *,
    store_code: str,
    event_id: str,
    return_ref: str,
    sale_ref: str,
    lines: list[dict[str, str]],
) -> None:
    """Push counter return to Warehouse v0.74 /api/inventory/counter/returns/ asynchronously."""
    base = (settings.warehouse_api_url or "").strip().rstrip("/")
    if not base or not lines:
        return

    payload = {
        "event_id": event_id,
        "return_ref": return_ref,
        "sale_ref": sale_ref,
        "store_code": store_code,
        "stock_location_code": store_location_code_for_store(store_code),
        "lines": lines,
    }

    def _run():
        global _LOGGED_IN
        sess = _ensure_session()
        if not sess:
            return
        opener, csrf = sess
        try:
            req = urllib_request.Request(
                f"{base}/api/inventory/counter/returns/",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrf,
                    "Referer": base + "/",
                },
                method="POST",
            )
            opener.open(req, timeout=6).read()
        except Exception:
            _LOGGED_IN = False

    threading.Thread(target=_run, daemon=True).start()


def fetch_warehouse_stock_for_store(store_code: str, skus: list[str]) -> dict[str, dict]:
    """Read live store stock from Warehouse v0.74 /api/inventory/analytics/stock/."""
    base = (settings.warehouse_api_url or "").strip().rstrip("/")
    if not base or not skus:
        return {}
    sess = _ensure_session()
    if not sess:
        return {}
    opener, _ = sess
    loc_code = store_location_code_for_store(store_code)
    out: dict[str, dict] = {}
    for sku in skus:
        qs = urllib_parse.urlencode({"location": loc_code, "sku": sku})
        try:
            data = json.loads(opener.open(f"{base}/api/inventory/analytics/stock/?{qs}", timeout=5).read().decode("utf-8"))
            out[sku] = data
        except Exception:
            continue
    return out
