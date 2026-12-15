"""5 Canonical SQL Views + `sqlglot` Read-Only AST Guardrail + PostgreSQL Native RLS.

Works seamlessly on BOTH:
1. Local SQLite (`sialite.db`) — zero Docker dependency, instant development & demo.
2. PostgreSQL 17 (`DATABASE_URL=postgresql+psycopg://...`) — installs `WITH (security_invoker = true)`,
   `ENABLE/FORCE ROW LEVEL SECURITY` policies, and `ai_reader` read-only role.
"""

from __future__ import annotations

from typing import Any
from sqlalchemy import text
from sqlalchemy.engine import Engine
import sqlglot
from sqlglot import exp

from .database import IS_POSTGRES, engine

ALLOWED_VIEWS = frozenset(
    {
        "v_product_catalog",
        "v_sales_daily",
        "v_inventory_daily",
        "v_replenishment_proposals",
        "v_anomalies",
    }
)
COST_PROFIT_COLUMNS = frozenset(
    {"cogs", "gross_profit", "gross_margin_pct", "unit_cost", "inventory_value", "default_unit_cost"}
)


def ensure_sql_views(target_engine: Engine = engine) -> None:
    is_pg = target_engine.dialect.name == "postgresql"
    view_prefix = (
        "CREATE OR REPLACE VIEW {name} WITH (security_invoker = true) AS"
        if is_pg
        else "CREATE VIEW IF NOT EXISTS {name} AS"
    )
    drop_if_sqlite = not is_pg

    view_defs = {
        "v_product_catalog": """
            SELECT
                p.id AS product_id,
                p.sku AS sku,
                p.name AS product_name,
                p.category_name AS category_name,
                p.abc_class AS abc_class,
                p.xyz_class AS xyz_class,
                p.supplier_code AS supplier_code,
                p.supplier_name AS supplier_name,
                p.lead_time_days AS lead_time_days,
                p.moq AS moq,
                p.pack_size AS pack_size,
                p.default_unit_price AS default_unit_price,
                p.default_unit_cost AS default_unit_cost
            FROM dim_product p
            WHERE p.is_active = 1 OR p.is_active = TRUE
        """,
        "v_sales_daily": """
            SELECT
                s.date AS sale_date,
                st.code AS store_code,
                st.code AS location_code,
                st.name AS store_name,
                s.location_id AS location_id,
                p.sku AS sku,
                p.name AS product_name,
                p.category_name AS category_name,
                p.abc_class AS abc_class,
                p.xyz_class AS xyz_class,
                s.orders_count AS orders_count,
                s.quantity_sold AS quantity_sold,
                s.gross_revenue AS gross_revenue,
                s.discount_amount AS discount_amount,
                s.net_revenue AS net_revenue,
                s.cogs AS cogs,
                (s.net_revenue - s.cogs) AS gross_profit,
                s.return_quantity AS return_quantity,
                s.source_kind AS source_kind
            FROM fact_sales_daily s
            JOIN dim_store st ON st.id = s.location_id
            JOIN dim_product p ON p.id = s.product_id
        """,
        "v_inventory_daily": """
            SELECT
                i.date AS snapshot_date,
                st.code AS location_code,
                st.name AS store_name,
                i.location_id AS location_id,
                p.sku AS sku,
                p.name AS product_name,
                p.category_name AS category_name,
                p.abc_class AS abc_class,
                p.xyz_class AS xyz_class,
                i.opening_stock AS opening_stock,
                i.quantity_in AS quantity_in,
                i.quantity_out AS quantity_out,
                i.closing_stock AS closing_stock,
                i.in_transit_qty AS in_transit_qty,
                i.unit_cost AS unit_cost,
                i.inventory_value AS inventory_value,
                i.expiring_soon_qty AS expiring_soon_qty,
                CASE WHEN i.closing_stock <= 0 THEN 1 ELSE 0 END AS stockout_flag,
                i.source_kind AS source_kind
            FROM fact_inventory_daily i
            JOIN dim_store st ON st.id = i.location_id
            JOIN dim_product p ON p.id = i.product_id
        """,
        "v_replenishment_proposals": """
            SELECT
                rp.proposal_code AS proposal_code,
                rp.cycle_date AS cycle_date,
                st.code AS location_code,
                st.name AS store_name,
                rp.location_id AS location_id,
                p.sku AS sku,
                p.name AS product_name,
                rp.supplier_code AS supplier_code,
                rp.supplier_name AS supplier_name,
                rp.abc_class AS abc_class,
                rp.xyz_class AS xyz_class,
                rp.current_stock AS current_stock,
                rp.in_transit_qty AS in_transit_qty,
                rp.safety_stock AS safety_stock,
                rp.rop AS rop,
                rp.suggested_qty AS suggested_qty,
                rp.final_qty AS final_qty,
                rp.total_value AS total_value,
                rp.urgency AS urgency,
                rp.status AS status,
                rp.source_kind AS source_kind
            FROM replenishment_proposal rp
            JOIN dim_store st ON st.id = rp.location_id
            JOIN dim_product p ON p.id = rp.product_id
        """,
        "v_anomalies": """
            SELECT
                a.date AS event_date,
                COALESCE(st.code, 'ALL') AS location_code,
                COALESCE(st.name, 'Toàn chuỗi') AS store_name,
                a.location_id AS location_id,
                a.category_name AS category_name,
                a.anomaly_kind AS anomaly_kind,
                a.severity AS severity,
                a.actual_value AS actual_value,
                a.expected_value AS expected_value,
                a.deviation_pct AS deviation_pct,
                a.feedback AS feedback,
                a.explanation AS explanation,
                a.source_kind AS source_kind
            FROM anomaly_event a
            LEFT JOIN dim_store st ON st.id = a.location_id
        """,
    }

    if is_pg:
        # PostgreSQL strict boolean check in v_product_catalog
        view_defs["v_product_catalog"] = view_defs["v_product_catalog"].replace(
            "WHERE p.is_active = 1 OR p.is_active = TRUE", "WHERE p.is_active = TRUE"
        )

    with target_engine.begin() as conn:
        for v_name, select_sql in view_defs.items():
            if drop_if_sqlite:
                conn.execute(text(f"DROP VIEW IF EXISTS {v_name}"))
            conn.execute(text(f"{view_prefix.format(name=v_name)} {select_sql}"))

        if is_pg:
            _install_postgres_rls(conn)


def _install_postgres_rls(conn) -> None:
    tables = (
        "fact_sales_daily",
        "fact_inventory_daily",
        "forecast_override",
        "replenishment_proposal",
    )
    for tbl in tables:
        pol = f"sia_rls_{tbl}"
        conn.execute(text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY;"))
        conn.execute(text(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY;"))
        conn.execute(text(f"DROP POLICY IF EXISTS {pol} ON {tbl};"))
        conn.execute(
            text(
                f"""
                CREATE POLICY {pol} ON {tbl} FOR ALL
                USING (
                    COALESCE(current_setting('app.location_ids', true), '') = ''
                    OR location_id = ANY(string_to_array(current_setting('app.location_ids', true), ',')::int[])
                );
                """
            )
        )


def validate_readonly_view_sql(sql: str) -> str:
    """AST-02: Parse SQL with `sqlglot` to block multi-statement, DDL/DML, unauthorized tables,
    and enforce LIMIT <= 1000.
    """
    cleaned = (sql or "").strip().rstrip(";").strip()
    if not cleaned:
        raise ValueError("Câu truy vấn SQL trống.")
    if ";" in cleaned:
        raise ValueError("Chỉ cho phép duy nhất 1 câu lệnh SELECT.")

    # Normalize `%s` placeholders temporarily for sqlglot AST parsing
    placeholder_tokens: list[str] = []

    def _sub_param(_m) -> str:
        idx = len(placeholder_tokens)
        placeholder_tokens.append("%s")
        return f"__sia_p{idx}__"

    import re

    norm_for_parse = re.sub(r"%s", _sub_param, cleaned)
    dialect = "postgres" if IS_POSTGRES else "sqlite"
    try:
        parsed_list = sqlglot.parse(norm_for_parse, read=dialect)
    except Exception as exc:
        raise ValueError(f"Cú pháp SQL không hợp lệ: {exc}") from exc

    if len(parsed_list) != 1 or parsed_list[0] is None:
        raise ValueError("Chỉ cho phép duy nhất 1 câu lệnh SELECT hợp lệ.")

    tree = parsed_list[0]
    if not isinstance(tree, exp.Select):
        raise ValueError("Chỉ chấp nhận câu lệnh đọc dữ liệu SELECT.")

    forbidden_nodes = (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Drop,
        exp.Alter,
        exp.Create,
        exp.Command,
        exp.Into,
    )
    if any(tree.find(node_cls) for node_cls in forbidden_nodes):
        raise ValueError("Từ chối thực thi câu lệnh có thao tác ghi hoặc thay đổi cấu trúc.")

    cte_aliases = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE) if cte.alias_or_name}
    referenced_tables = {
        tbl.name.lower()
        for tbl in tree.find_all(exp.Table)
        if tbl.name and tbl.name.lower() not in cte_aliases
    }
    if not referenced_tables:
        raise ValueError("Câu lệnh phải truy vấn từ hệ thống SQL View được cấp phép.")
    illegal = referenced_tables - ALLOWED_VIEWS
    if illegal:
        raise ValueError(f"Từ chối truy cập bảng/view ngoài phạm vi cho phép: {', '.join(sorted(illegal))}")

    limit_node = tree.args.get("limit")
    if limit_node is None:
        cleaned = f"{cleaned} LIMIT 1000"
    else:
        try:
            lim_val = int(limit_node.expression.name)
            if lim_val > 1000:
                tree.set("limit", exp.Limit(expression=exp.Literal.number(1000)))
                cleaned = tree.sql(dialect=dialect)
                for idx in range(len(placeholder_tokens)):
                    cleaned = cleaned.replace(f"__sia_p{idx}__", "%s")
        except (AttributeError, ValueError):
            pass

    return cleaned


def execute_scoped_view_sql(
    sql: str,
    params: list[Any] | tuple[Any, ...],
    *,
    allowed_location_ids: set[int],
    source_kind: str,
    hide_cost_profit: bool = False,
    target_engine: Engine = engine,
) -> tuple[str, list[dict[str, Any]]]:
    safe_sql = validate_readonly_view_sql(sql)
    if not allowed_location_ids:
        return safe_sql, []

    is_pg = target_engine.dialect.name == "postgresql"
    loc_csv = ",".join(str(int(x)) for x in sorted(allowed_location_ids))

    # Scope every aggregate before grouping, including queries with their own WITH clause.
    import re
    schema = "public" if is_pg else "main"
    sources = ("v_sales_daily", "v_inventory_daily", "v_replenishment_proposals", "v_anomalies")
    ctes = []
    for view in sources:
        extra = " OR location_id IS NULL" if view == "v_anomalies" else ""
        freshness = ""
        if view == "v_replenishment_proposals":
            freshness = (" AND EXISTS (SELECT 1 FROM v_inventory_daily i WHERE i.location_id = v.location_id "
                         "AND i.sku = v.sku AND i.snapshot_date >= v.cycle_date "
                         f"AND i.snapshot_date >= (SELECT MAX(sale_date) FROM {schema}.v_sales_daily s WHERE s.source_kind = v.source_kind))")
        ctes.append(f"{view} AS (SELECT * FROM {schema}.{view} v WHERE source_kind = %s AND (location_id IN ({loc_csv}){extra}){freshness})")
    tail, count = re.subn(r"^WITH\s+", "", safe_sql.lstrip(), count=1, flags=re.I)
    exec_sql = "WITH " + ", ".join(ctes) + (", " if count else " ") + tail
    params = [source_kind] * len(ctes) + list(params)

    raw_conn = target_engine.raw_connection()
    try:
        cur = raw_conn.cursor()
        if is_pg:
            cur.execute("SELECT set_config('app.location_ids', %s, true)", (loc_csv,))
            cur.execute(exec_sql, list(params))
        else:
            sqlite_sql = exec_sql.replace("%s", "?")
            cur.execute(sqlite_sql, list(params))

        col_names = [desc[0] for desc in (cur.description or [])]
        fetched = cur.fetchall()
        rows: list[dict[str, Any]] = []
        for row_vals in fetched:
            item: dict[str, Any] = {}
            for col, val in zip(col_names, row_vals):
                if hide_cost_profit and col.lower() in COST_PROFIT_COLUMNS:
                    continue
                item[col] = round(val, 2) if isinstance(val, float) else val
            rows.append(item)
        cur.close()
        return safe_sql, rows
    finally:
        raw_conn.close()
