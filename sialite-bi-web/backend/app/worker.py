"""Standalone Scheduled Background Worker for SIA-Lite (`python -m app.worker`)."""

from __future__ import annotations

import argparse
import time

from sqlalchemy import select

from .database import Base, SessionLocal, engine
from .integrations.teammate_connector import sync_from_teammates
from .models import FactSalesDaily
from .services.seed_service import (
    active_source_kind,
    rebuild_proposals_anomalies_and_alerts,
    seed_sialite_dataset,
)
from .sql_views import ensure_sql_views


def run_cycle() -> dict:
    Base.metadata.create_all(bind=engine)
    ensure_sql_views(engine)
    with SessionLocal() as db:
        if db.scalar(select(FactSalesDaily.id).limit(1)) is None:
            info = seed_sialite_dataset(db, days=400, actor_username="worker")
            print(f"[SIA-Worker] Seeded fresh 400-day dataset: {info}")
            return info
        sync_info = sync_from_teammates(db, actor_username="worker")
        src = active_source_kind(db)
        recalc = rebuild_proposals_anomalies_and_alerts(db, source_kind=src, actor_username="worker")
        print(f"[SIA-Worker] Cycle complete: sync={sync_info}, recalc={recalc}")
        return recalc


def main() -> None:
    parser = argparse.ArgumentParser(description="SIA-Lite background scheduler worker")
    parser.add_argument("--once", action="store_true", help="Run one cycle and exit")
    parser.add_argument("--interval", type=int, default=3600, help="Interval in seconds")
    args = parser.parse_args()

    run_cycle()
    if args.once:
        return
    while True:
        time.sleep(max(30, args.interval))
        try:
            run_cycle()
        except Exception as exc:
            print(f"[SIA-Worker] Error: {exc}")


if __name__ == "__main__":
    main()
