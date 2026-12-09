"""One-time bootstrap: copy existing local retail_pos.db rows into an empty PostgreSQL DB."""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Boolean, DateTime, Engine, text

from app.database import Base

logger = logging.getLogger("retailpro.bootstrap")


def _coerce_value(col, val: Any) -> Any:
    if val is None:
        return None
    if isinstance(col.type, Boolean):
        if isinstance(val, bool):
            return val
        if isinstance(val, (int, float)):
            return bool(val)
        return str(val).strip().lower() in ("1", "true", "t", "yes")
    if isinstance(col.type, DateTime):
        if isinstance(val, datetime):
            return val
        if isinstance(val, str):
            raw = val.strip().replace("Z", "+00:00")
            try:
                return datetime.fromisoformat(raw)
            except ValueError:
                return datetime.now()
    return val


def bootstrap_postgres_from_sqlite(pg_engine: Engine, sqlite_path: Path | None = None) -> bool:
    """If running on PostgreSQL and users table is empty, migrate snapshot from retail_pos.db."""
    if pg_engine.dialect.name != "postgresql":
        return False

    src = sqlite_path or (Path(__file__).resolve().parents[1] / "retail_pos.db")
    if not src.exists():
        logger.info("No local retail_pos.db snapshot found at %s; skipping bootstrap.", src)
        return False

    with pg_engine.connect() as conn:
        user_count = conn.execute(text("SELECT COUNT(*) FROM users")).scalar() or 0
        if user_count > 0:
            return False

    logger.info("Empty PostgreSQL database detected — bootstrapping data from %s ...", src)
    sconn = sqlite3.connect(str(src))
    sconn.row_factory = sqlite3.Row
    try:
        src_tables = {
            r[0]
            for r in sconn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        with pg_engine.begin() as pg_conn:
            for table in Base.metadata.sorted_tables:
                if table.name not in src_tables:
                    continue
                src_cols = [
                    r[1] for r in sconn.execute(f'PRAGMA table_info("{table.name}")').fetchall()
                ]
                common_cols = [c for c in table.columns if c.name in src_cols]
                if not common_cols:
                    continue

                col_names_sql = ", ".join(f'"{c.name}"' for c in common_cols)
                rows = sconn.execute(f'SELECT {col_names_sql} FROM "{table.name}"').fetchall()
                if not rows:
                    continue

                # Insert parent owners before staff rows for self-referencing users.parent_owner_id
                if table.name == "users" and "parent_owner_id" in src_cols:
                    rows = sorted(rows, key=lambda r: (r["parent_owner_id"] is not None, r["id"]))

                payload = [
                    {c.name: _coerce_value(c, row[c.name]) for c in common_cols}
                    for row in rows
                ]
                pg_conn.execute(table.insert(), payload)

                # Advance PostgreSQL SERIAL/IDENTITY sequence past max(id)
                if "id" in [c.name for c in common_cols]:
                    pg_conn.execute(
                        text(
                            f"SELECT setval(pg_get_serial_sequence('{table.name}', 'id'), "
                            f"COALESCE((SELECT MAX(id) FROM {table.name}), 1), true)"
                        )
                    )
        logger.info("Successfully migrated retail_pos.db snapshot into PostgreSQL.")
        return True
    finally:
        sconn.close()
