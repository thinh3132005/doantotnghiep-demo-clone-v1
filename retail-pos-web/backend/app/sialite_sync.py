import json
import threading
from urllib import request as urllib_request

from app.config import settings
from app.models import User


def _event_url() -> str:
    base = (settings.sialite_sync_url or "").strip()
    if not base:
        return ""
    if "sync-store-account" in base:
        return base.replace("sync-store-account", "sync-store-event")
    return base.rstrip("/") + "/sync-store-event/"


def _post_async(url: str, payload: dict) -> None:
    if not url:
        return

    def _run():
        try:
            req = urllib_request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "X-Sync-Secret": settings.sialite_sync_secret,
                },
                method="POST",
            )
            urllib_request.urlopen(req, timeout=4)
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()


def sync_inventory_snapshot_to_sialite(user: User, items: list[dict]) -> None:
    url = _event_url()
    if not url or not items:
        return
    _post_async(
        url,
        {
            "owner_username": user.username,
            "owner_email": user.email or "",
            "event_type": "inventory_snapshot",
            "items": items,
        },
    )


def sync_sale_to_sialite(user: User, items: list[dict]) -> None:
    url = _event_url()
    if not url or not items:
        return
    _post_async(
        url,
        {
            "owner_username": user.username,
            "owner_email": user.email or "",
            "event_type": "sale",
            "items": items,
        },
    )


def sync_return_to_sialite(user: User, items: list[dict]) -> None:
    """Sync counter returns separately from completed sales per v0.74 FR-08 & FR-22."""
    url = _event_url()
    if not url or not items:
        return
    _post_async(
        url,
        {
            "owner_username": user.username,
            "owner_email": user.email or "",
            "event_type": "return",
            "items": items,
        },
    )
