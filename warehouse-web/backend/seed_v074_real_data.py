"""Standardize localhost:8000 Warehouse DB with complete, authentic Spec v0.74 retail data
synchronized 1-to-1 with RetailPro POS (5174) and SIA-Lite BI (5173).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
import os
import sqlite3
import sys
from zoneinfo import ZoneInfo

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
import django

django.setup()

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction

from access_audit.models import (
    StaffActionGrant,
    StaffLocationGrant,
    StaffProfile,
    StaffProfileGrant,
)
from inventory.business_time import BUSINESS_TIMEZONE, business_date
from inventory.counter_demand import import_counter_demand
from inventory.counter_sales import issue_counter_sale
from inventory.delivery_return_permissions import (
    RECEIVE_ACTION as DR_RECEIVE,
    RECONCILE_ACTION as DR_RECONCILE,
)
from inventory.delivery_returns import open_expected_return
from inventory.expiry_alerts import configure_alerts
from inventory.models import (
    PurchaseOrder,
    PurchaseReceipt,
    QCEvidence,
    QCPart,
    QCPolicyVersion,
    StockLocation,
    StockPosition,
    StockTransfer,
    Stocktake,
    Store,
    StoreReplenishmentPolicy,
    Supplier,
    SupplierPriceVersion,
    TransferSourcePlan,
)
from inventory.transfers import execute as transfer_execute, pending as transfer_pending
from inventory.permissions import (
    APPROVE_PO_ACTION,
    APPROVE_SUPPLIER_PRICE_ACTION,
    CREATE_PO_ACTION,
    CREATE_SUPPLIER_PRICE_ACTION,
    SEND_PO_ACTION,
    VIEW_STOCK_ACTION,
)
from inventory.purchasing import approve_purchase_order, create_purchase_order
from inventory.qc import (
    APPROVE_EXCEPTION,
    CHECK,
    CONFIGURE,
    CRITERIA,
    RECORD_DISCREPANCY,
    RELEASE,
    RESOLVE_DISCREPANCY,
    VERIFY,
    configure_evidence,
    create_part,
    create_policy,
    decide_part,
    record_discrepancy,
    save_check,
    upload_evidence,
)
from inventory.receiving import RECEIVE_ACTION, post_purchase_receipt
from inventory.replenishment_proposals import execute as rep_execute
from inventory.reservations import CartLine, handover_reservation, reserve_cart
from inventory.stocktake_permissions import ACTIONS as STOCKTAKE_ACTIONS
from inventory.stocktaking import execute as stocktake_execute
from inventory.supplier_prices import (
    approve_supplier_price,
    create_supplier_price_draft,
    submit_supplier_price,
)
from inventory.transfer_permissions import ACTIONS as TRANSFER_ACTIONS
from sales.models import Product, UnitOfMeasure

TZ = ZoneInfo(BUSINESS_TIMEZONE)
TODAY = business_date()

UOM_MAP = {
    "Cái": ("CAI", "Cái"),
    "Hộp": ("HOP", "Hộp"),
    "Chai": ("CHAI", "Chai"),
    "Túi": ("TUI", "Túi"),
    "Lốc": ("LOC", "Lốc"),
    "Gói": ("GOI", "Gói"),
    "Thùng": ("THUNG", "Thùng"),
    "Hũ": ("HU", "Hũ"),
}

SUPPLIERS = [
    (
        "NCC01",
        "Công ty CP Sữa & Dinh dưỡng Việt (Vinamilk)",
        "Nguyễn Minh Tuấn",
        "donhang@vinamilk-dist.vn",
        "02437771111",
        "Lô A2 KCN Quang Minh, Mê Linh, Hà Nội",
    ),
    (
        "NCC02",
        "Tổng Công ty Đồ uống Á Châu",
        "Trần Thu Hà",
        "kinhdoanh@achau-beverage.vn",
        "02437772222",
        "Số 15 KCN Từ Liêm, Nam Từ Liêm, Hà Nội",
    ),
    (
        "NCC03",
        "Công ty TNHH Thực phẩm & Gia vị Miền Nam",
        "Lê Quốc Bảo",
        "orders@thucpham-miennam.vn",
        "02437773333",
        "89 Giải Phóng, Hai Bà Trưng, Hà Nội",
    ),
    (
        "NCC04",
        "Công ty TNHH Bánh kẹo & Nông sản Bình Phước",
        "Phạm Thị Lan Anh",
        "sales@nongsanbinhphuoc.vn",
        "02838884444",
        "Đường CN11 KCN Tân Bình, TP.HCM",
    ),
]

# Supplier assignment by SKU
SKU_SUPPLIER = {
    "SP001": "NCC01",
    "SP004": "NCC01",
    "SP010": "NCC01",
    "SP016": "NCC01",
    "SP018": "NCC01",
    "DU001": "NCC01",
    "SP002": "NCC02",
    "SP005": "NCC02",
    "SP006": "NCC02",
    "SP011": "NCC02",
    "SP019": "NCC02",
    "NC001": "NCC02",
    "SP003": "NCC03",
    "SP007": "NCC03",
    "SP008": "NCC03",
    "SP009": "NCC03",
    "SP015": "NCC03",
    "SP017": "NCC03",
    "SP012": "NCC04",
    "SP013": "NCC04",
    "SP014": "NCC04",
    "SP020": "NCC04",
}

REAL_STORES = [
    ("CH01", "CH01-LOC", "Cửa hàng Quận 1 – TP.HCM", "45 Lê Lợi, Phường Bến Nghé, Quận 1, TP.HCM"),
    ("CH02", "CH02-LOC", "Cửa hàng Quận 7 – TP.HCM", "102 Nguyễn Thị Thập, Quận 7, TP.HCM"),
    ("CH03", "CH03-LOC", "Cửa hàng Thủ Đức – TP.HCM", "215 Võ Văn Ngân, TP. Thủ Đức, TP.HCM"),
    ("POS_NGUYENTRUO", "POS-NGUYENTRUO-LOC", "Cửa hàng Nguyen Truong Thinh", "128 Nguyễn Trãi, Thanh Xuân, Hà Nội"),
    ("POS_MANAGER01", "POS-MANAGER01-LOC", "Cửa hàng Nguyễn Hoàng Thịnh", "68 Cầu Giấy, Quận Cầu Giấy, Hà Nội"),
]


def load_real_pos_products() -> list[tuple[str, str, str, Decimal]]:
    pos_db = r"c:\datn\datn-retail-management-system\retail-web-app\backend\retail_pos.db"
    rows = []
    if os.path.exists(pos_db):
        conn = sqlite3.connect(pos_db)
        for sku, name, unit, cost_price in conn.execute(
            "SELECT sku, name, unit, cost_price FROM products ORDER BY id"
        ).fetchall():
            rows.append((sku.strip().upper(), name.strip(), (unit or "Cái").strip(), Decimal(str(int(round(cost_price or 15000))))))
        conn.close()
    if not rows:
        rows = [
            ("SP001", "Sữa tươi tiệt trùng nguyên kem 1L", "Hộp", Decimal("25500")),
            ("SP002", "Nước khoáng thiên nhiên đóng chai 500ml", "Chai", Decimal("28000")),
            ("SP003", "Gạo thơm ST25 túi hút chân không 5kg", "Túi", Decimal("142000")),
            ("SP004", "Sữa chua uống lên men tự nhiên Lốc 4", "Lốc", Decimal("19800")),
            ("SP005", "Trà ô long thanh nhiệt không đường 450ml", "Chai", Decimal("34000")),
            ("SP006", "Cà phê rang xay nguyên chất 500g", "Gói", Decimal("96000")),
        ]
    return rows


def ensure_users_and_grants(locations: list[StockLocation]):
    U = get_user_model()
    profile_actions = {
        StaffProfile.ADMINISTRATION: [],
        StaffProfile.POINT_OPERATIONS: [
            VIEW_STOCK_ACTION,
            RECEIVE_ACTION,
            RECORD_DISCREPANCY,
            DR_RECEIVE,
            "inventory.replenishment.create",
            "inventory.counter_sale.issue",
            "inventory.counter_return.open",
            "inventory.counter_return.verify",
            "inventory.counter_return.close_shortage",
            *[code for code, profs in TRANSFER_ACTIONS.values() if StaffProfile.POINT_OPERATIONS in profs],
            *[code for code, profs in STOCKTAKE_ACTIONS.values() if StaffProfile.POINT_OPERATIONS in profs],
        ],
        StaffProfile.PURCHASING: [
            CREATE_PO_ACTION,
            SEND_PO_ACTION,
            CREATE_SUPPLIER_PRICE_ACTION,
            "inventory.replenishment.create",
        ],
        StaffProfile.MANAGEMENT: [
            APPROVE_PO_ACTION,
            APPROVE_SUPPLIER_PRICE_ACTION,
            CONFIGURE,
            RESOLVE_DISCREPANCY,
            APPROVE_EXCEPTION,
            DR_RECONCILE,
            "inventory.replenishment.configure",
            "inventory.replenishment.review",
            *[code for code, profs in TRANSFER_ACTIONS.values() if StaffProfile.MANAGEMENT in profs],
            *[code for code, profs in STOCKTAKE_ACTIONS.values() if StaffProfile.MANAGEMENT in profs],
        ],
        StaffProfile.QUALITY_CONTROL: [CHECK, RELEASE, VERIFY],
    }

    specs = {
        "admin": ("admin123", "alohapoker1992@gmail.com", True, list(profile_actions.keys())),
        "demo_admin": ("Demo@2026", "admin@retailpro.vn", True, list(profile_actions.keys())),
        "demo_manager": ("Demo@2026", "manager@retailpro.vn", False, [StaffProfile.MANAGEMENT, StaffProfile.POINT_OPERATIONS]),
        "demo_purchasing": ("Demo@2026", "purchasing@retailpro.vn", False, [StaffProfile.PURCHASING, StaffProfile.POINT_OPERATIONS]),
        "demo_warehouse": ("Demo@2026", "warehouse@retailpro.vn", False, [StaffProfile.POINT_OPERATIONS]),
        "demo_qc": ("Demo@2026", "qc@retailpro.vn", False, [StaffProfile.QUALITY_CONTROL, StaffProfile.POINT_OPERATIONS]),
    }

    users = {}
    for uname, (pwd, email, is_su, profs) in specs.items():
        u, created = U.objects.get_or_create(username=uname, defaults={"email": email})
        u.email = email
        u.is_active = True
        u.is_staff = is_su
        u.is_superuser = is_su
        if created:
            u.set_password(pwd)
        u.save()
        for loc in locations:
            StaffLocationGrant.objects.get_or_create(user=u, location=loc)
        for p in profs:
            pg, _ = StaffProfileGrant.objects.get_or_create(user=u, profile=p)
            for act in profile_actions[p]:
                StaffActionGrant.objects.get_or_create(profile_grant=pg, action_code=act)
        users[uname] = u
    return users


def main():
    print("1/10 Standardizing Central Warehouse, Stores, UOMs, Products, Suppliers...")
    central, _ = StockLocation.objects.update_or_create(
        code="KHO-TT",
        defaults={
            "name": "Kho Trung Tâm Phân Phối TP.HCM",
            "address": "Số 18 Đường Tân Thuận, KCX Tân Thuận, Quận 7, TP.HCM",
            "is_central": True,
        },
    )

    store_locs: dict[str, StockLocation] = {}
    stores: dict[str, Store] = {}
    for store_code, loc_code, loc_name, loc_addr in REAL_STORES:
        loc, _ = StockLocation.objects.update_or_create(
            code=loc_code,
            defaults={"name": loc_name, "address": loc_addr, "is_central": False},
        )
        st, _ = Store.objects.update_or_create(
            code=store_code,
            defaults={"stock_location": loc},
        )
        store_locs[store_code] = loc
        stores[store_code] = st

    all_locations = [central, *store_locs.values()]
    users = ensure_users_and_grants(all_locations)
    buyer = users["demo_purchasing"]
    manager = users["demo_manager"]
    wh = users["demo_warehouse"]
    qc_user = users["demo_qc"]

    uoms: dict[str, UnitOfMeasure] = {}
    for label, (code, name) in UOM_MAP.items():
        u, _ = UnitOfMeasure.objects.update_or_create(code=code, defaults={"name": name})
        uoms[label] = u
        uoms[code] = u

    pos_products = load_real_pos_products()
    products: dict[str, Product] = {}
    cost_by_sku: dict[str, Decimal] = {}
    for sku, name, unit_lbl, cost in pos_products:
        uom = uoms.get(unit_lbl, uoms["CAI"])
        p, _ = Product.objects.update_or_create(
            sku=sku,
            defaults={"name": name, "base_unit": uom, "quantity_step": Decimal("1")},
        )
        products[sku] = p
        cost_by_sku[sku] = cost

    suppliers: dict[str, Supplier] = {}
    for code, name, contact, email, phone, addr in SUPPLIERS:
        s, _ = Supplier.objects.update_or_create(
            code=code,
            defaults={
                "name": name,
                "contact_name": contact,
                "email": email,
                "phone": phone,
                "address": addr,
                "is_active": True,
            },
        )
        suppliers[code] = s

    print(f"   -> {len(all_locations)} locations, {len(stores)} stores, {len(products)} real SKUs, {len(suppliers)} real suppliers.")

    print("2/10 Creating & approving real Supplier Price Versions...")
    for sku, prod in products.items():
        sup_code = SKU_SUPPLIER.get(sku, "NCC01")
        sup = suppliers[sup_code]
        ver = "BG-2026-Q4"
        existing = SupplierPriceVersion.objects.filter(supplier=sup, product=prod, version=ver).first()
        if not existing:
            draft = create_supplier_price_draft(
                actor=buyer,
                data={
                    "supplier_code": sup_code,
                    "sku": sku,
                    "version": ver,
                    "unit_price": str(cost_by_sku[sku]),
                    "valid_from": (TODAY - timedelta(days=15)).isoformat(),
                    "valid_to": (TODAY + timedelta(days=180)).isoformat(),
                },
                reason=f"Lập bảng giá nhập chuẩn Q4/2026 cho {sku}",
            )
            draft_id = draft["id"] if isinstance(draft, dict) else draft.pk
            submit_supplier_price(actor=buyer, price_id=draft_id, reason="Trình quản lý duyệt bảng giá Q4/2026")
            approve_supplier_price(actor=manager, price_id=draft_id, reason="Phê duyệt bảng giá nhà cung cấp chuẩn v0.74")
        else:
            if existing.status == SupplierPriceVersion.Status.DRAFT:
                submit_supplier_price(actor=buyer, price_id=existing.pk, reason="Trình quản lý duyệt bảng giá Q4/2026")
                existing.refresh_from_db()
            if existing.status == SupplierPriceVersion.Status.SUBMITTED:
                approve_supplier_price(actor=manager, price_id=existing.pk, reason="Phê duyệt bảng giá nhà cung cấp chuẩn v0.74")

    # Add 2 pending-review & 1 draft price versions for realistic workflow visibility (non-overlapping next period)
    for sku, ver, adj, do_submit in [
        ("SP001", "BG-2027-Q3", Decimal("26200"), True),
        ("SP003", "BG-2027-Q3", Decimal("146000"), True),
        ("SP007", "BG-2027-Q3", Decimal("125000"), False),
    ]:
        if sku in products:
            sup_code = SKU_SUPPLIER[sku]
            if not SupplierPriceVersion.objects.filter(supplier=suppliers[sup_code], product=products[sku], version=ver).exists():
                p_obj = create_supplier_price_draft(
                    actor=buyer,
                    data={
                        "supplier_code": sup_code,
                        "sku": sku,
                        "version": ver,
                        "unit_price": str(adj),
                        "valid_from": (TODAY + timedelta(days=181)).isoformat(),
                        "valid_to": (TODAY + timedelta(days=365)).isoformat(),
                    },
                    reason=f"Đề xuất điều chỉnh giá kỳ kế tiếp cho {sku}",
                )
                if do_submit:
                    pid = p_obj["id"] if isinstance(p_obj, dict) else p_obj.pk
                    submit_supplier_price(actor=buyer, price_id=pid, reason="Gửi duyệt điều chỉnh giá kỳ kế tiếp")

    print("3/10 Configuring QC Policies, Evidence Settings & Expiry Alert Policies...")
    configure_evidence(
        actor=manager,
        max_file_bytes=5 * 1024 * 1024,
        retention_days=365,
        business_timezone=BUSINESS_TIMEZONE,
    )
    dairy_skus = [s for s in ("SP001", "SP004", "SP010", "SP011", "DU001", "NC001") if s in products]
    dry_skus = [s for s in products if s not in dairy_skus]
    for sku in dairy_skus:
        if not QCPolicyVersion.objects.filter(product=products[sku]).exists():
            create_policy(
                actor=manager,
                sku=sku,
                effective_from=(TODAY - timedelta(days=30)).isoformat(),
                expiry_mode="REQUIRED",
                min_remaining_days=3,
                na_allowed=["EXTERIOR"],
                required_document_types=["COA", "DELIVERY_NOTE"],
                reason=f"Chính sách QC hàng tươi/sữa chuẩn v0.74 cho {sku}",
            )
        configure_alerts(actor=manager, sku=sku, warning_days=25, urgent_days=7)
    for sku in dry_skus:
        if not QCPolicyVersion.objects.filter(product=products[sku]).exists():
            create_policy(
                actor=manager,
                sku=sku,
                effective_from=(TODAY - timedelta(days=30)).isoformat(),
                expiry_mode="REQUIRED",
                min_remaining_days=30,
                na_allowed=["SEAL", "EXTERIOR"],
                required_document_types=["DELIVERY_NOTE"],
                reason=f"Chính sách QC hàng tiêu dùng đóng gói chuẩn v0.74 cho {sku}",
            )
        configure_alerts(actor=manager, sku=sku, warning_days=45, urgent_days=14)

    print("4/10 Creating & approving Purchase Orders + Posting Purchase Receipts into KHO-TT...")
    po_defs = [
        (
            "PO-2026-001",
            "NCC01",
            "PNK-2026-001",
            "HD-VNM-261201",
            [
                ("SP001", "320", "LOT-VNM-2612A", 120),
                ("SP004", "240", "LOT-VNM-2612B", 5),    # Urgent expiry alert (5 days!)
                ("SP010", "180", "LOT-VNM-2612C", 18),   # Warning expiry alert (18 days!)
                ("SP016", "150", "LOT-VNM-2612D", 180),
                ("SP018", "140", "LOT-VNM-2612E", 210),
                ("DU001", "220", "LOT-VNM-2612F", 22),   # Warning expiry alert
            ],
            True,
        ),
        (
            "PO-2026-002",
            "NCC02",
            "PNK-2026-002",
            "HD-AC-261202",
            [
                ("SP002", "450", "LOT-AC-2612A", 240),
                ("SP005", "300", "LOT-AC-2612B", 180),
                ("SP006", "160", "LOT-AC-2612C", 270),
                ("SP011", "200", "LOT-AC-2612D", 14),    # Warning expiry alert
                ("SP019", "120", "LOT-AC-2612E", 300),
                ("NC001", "190", "LOT-AC-2612F", 6),     # Urgent expiry alert (6 days!)
            ],
            True,
        ),
        (
            "PO-2026-003",
            "NCC03",
            "PNK-2026-003",
            "HD-MN-261203",
            [
                ("SP003", "200", "LOT-MN-2612A", 240),
                ("SP007", "180", "LOT-MN-2612B", 150),
                ("SP008", "220", "LOT-MN-2612C", 300),
                ("SP009", "240", "LOT-MN-2612D", 320),
                ("SP015", "260", "LOT-MN-2612E", 210),
                ("SP017", "140", "LOT-MN-2612F", 95),
            ],
            True,
        ),
        (
            "PO-2026-004",
            "NCC04",
            "PNK-2026-004",
            "HD-BP-261204",
            [
                ("SP012", "220", "LOT-BP-2612A", 160),
                ("SP013", "150", "LOT-BP-2612B", 180),
                ("SP014", "280", "LOT-BP-2612C", 140),
                ("SP020", "110", "LOT-BP-2612D", 200),
            ],
            True,
        ),
        (
            "PO-2026-005",
            "NCC01",
            None,
            None,
            [
                ("SP001", "180", "", 0),
                ("SP004", "150", "", 0),
                ("DU001", "120", "", 0),
            ],
            False,  # Keep as DRAFT for demo approval!
        ),
    ]

    for po_code, sup_code, rcpt_code, doc_no, line_specs, approve_and_receive in po_defs:
        valid_lines = [ls for ls in line_specs if ls[0] in products]
        if not valid_lines:
            continue
        po = PurchaseOrder.objects.filter(code=po_code).first()
        if not po:
            po_lines_payload = []
            for sku, qty, _, _ in valid_lines:
                pv = SupplierPriceVersion.objects.filter(
                    supplier=suppliers[sup_code],
                    product=products[sku],
                    status=SupplierPriceVersion.Status.APPROVED,
                ).order_by("-approved_at").first()
                po_lines_payload.append({"sku": sku, "quantity": qty, "price_version_id": pv.pk})
            create_purchase_order(
                actor=buyer,
                code=po_code,
                supplier_code=sup_code,
                lines=po_lines_payload,
                reason=f"Đặt hàng bổ sung định kỳ từ {suppliers[sup_code].name}",
                requested_delivery_date=(TODAY + timedelta(days=3)).isoformat(),
                notes="Giao tại cổng nhập số 2 – Kho Trung Tâm TP.HCM",
            )
            po = PurchaseOrder.objects.get(code=po_code)
        if approve_and_receive and po.status == PurchaseOrder.Status.DRAFT:
            approve_purchase_order(actor=manager, code=po.code, reason="Phê duyệt đơn đặt hàng theo kế hoạch cung ứng")
            po.refresh_from_db()

        if approve_and_receive and rcpt_code and not PurchaseReceipt.objects.filter(code=rcpt_code).exists():
            receipt_lines = []
            for sku, qty, lot_code, exp_days in valid_lines:
                receipt_lines.append(
                    {
                        "sku": sku,
                        "document_quantity": qty,
                        "received_quantity": qty,
                        "supplier_lot_code": lot_code,
                        "expires_on": (TODAY + timedelta(days=exp_days)).isoformat(),
                    }
                )
            post_purchase_receipt(
                actor=wh,
                code=rcpt_code,
                po_code=po.code,
                supplier_code=sup_code,
                supplier_document_number=doc_no,
                supplier_document_date=(TODAY - timedelta(days=2)).isoformat(),
                lines=receipt_lines,
            )

    print("5/10 Running QC Inspection & Releasing stock into Available pool at KHO-TT...")
    # Upload required QC documents (DELIVERY_NOTE & COA) per PurchaseReceipt per Spec v0.74
    for rcpt in PurchaseReceipt.objects.all():
        existing_purposes = set(QCEvidence.objects.filter(receipt=rcpt).values_list("purpose", flat=True))
        for doc_type, fname in [("DOCUMENT:DELIVERY_NOTE", f"{rcpt.code}_phieu_giao_hang.pdf"), ("DOCUMENT:COA", f"{rcpt.code}_chung_nhan_coa.pdf")]:
            if doc_type not in existing_purposes:
                pdf_bytes = f"%PDF-1.4\n% RetailPro v0.74 QC Evidence {rcpt.code} {doc_type}\n%%EOF\n".encode("ascii")
                upload_evidence(
                    actor=qc_user,
                    receipt_id=rcpt.pk,
                    file=SimpleUploadedFile(fname, pdf_bytes, content_type="application/pdf"),
                    purpose=doc_type,
                )

    # First open QCParts for any quarantined lots at KHO-TT that don't have one yet
    for pos in StockPosition.objects.select_related("lot__product").filter(location=central, quarantined__gt=0):
        if not QCPart.objects.filter(lot=pos.lot).exists():
            create_part(actor=qc_user, lot_id=pos.lot_id, quantity=str(pos.quarantined))

    # Keep SP010 & SP017 pending in QC queue so /warehouse/qc has live pending work!
    hold_in_qc = {"SP010", "SP017"}
    released_count = 0
    for part in QCPart.objects.select_related("lot__product").filter(status=QCPart.Status.PENDING):
        sku = part.lot.product.sku
        if sku in hold_in_qc:
            if not part.checks.exists():
                save_check(actor=qc_user, part_id=part.pk, criterion="SKU", result="PASS", note="Đúng mã hàng theo chứng từ")
                save_check(actor=qc_user, part_id=part.pk, criterion="QUANTITY", result="PASS", note="Đủ số lượng thực nhận")
            continue
        for crit in CRITERIA:
            save_check(actor=qc_user, part_id=part.pk, criterion=crit, result="PASS", note="Đạt tiêu chuẩn nhập kho v0.74")
        decide_part(actor=qc_user, part_id=part.pk, outcome="RELEASE", reason="Lô hàng đạt đủ tiêu chí QC, phát hành sang khả dụng")
        released_count += 1

    # Record 1 realistic open QC discrepancy on SP017 for /warehouse/qc discrepancy tab
    sp017_part = QCPart.objects.select_related("lot__product", "lot__purchase_receipt_line__receipt__order").filter(
        lot__product__sku="SP017", status=QCPart.Status.PENDING
    ).first()
    if sp017_part and not sp017_part.discrepancies.exists():
        rcpt = sp017_part.lot.purchase_receipt_line.receipt
        record_discrepancy(
            actor=wh,
            kind="QUALITY",
            observed_sku="SP017",
            quantity="4",
            holding_location="KHU-CACH-LY-B2",
            description="4 chai sốt BBQ móp nắp ngoài trong quá trình vận chuyển, tạm cách ly chờ xử lý NCC",
            quantity_unit="CHAI",
            po_code=rcpt.order.code,
            receipt_id=rcpt.pk,
            lot_id=sp017_part.lot_id,
            part_id=sp017_part.pk,
        )
    print(f"   -> Released {released_count} QC lots; kept {len(hold_in_qc)} active lots in QC queue.")

    print("6/10 Executing Real Warehouse-to-Store Transfers (COMPLETED, IN_TRANSIT, APPROVED)...")
    # Configure source protection plans for ALL SKUs at KHO-TT per Spec v0.74
    for sku in products:
        if not TransferSourcePlan.objects.filter(source=central, product=products[sku]).exists():
            transfer_execute(
                actor=manager,
                action="configure",
                event_id=f"tr-cfg-{sku}-v074-std",
                data={
                    "sku": sku,
                    "planned_demand": "20",
                    "safety_stock": "15",
                    "effective_from": TODAY.isoformat(),
                    "reason": f"Thiết lập định mức bảo vệ tồn kho trung tâm cho {sku}",
                },
            )

    transfer_plans = [
        (
            "DC-2026-001",
            "CH01-LOC",
            "Cấp hàng định kỳ đầu tuần cho Cửa hàng Quận 1",
            [("SP001", "60"), ("SP002", "80"), ("SP003", "35"), ("SP005", "50"), ("SP006", "30"), ("SP012", "40"), ("DU001", "45")],
            "COMPLETED",
        ),
        (
            "DC-2026-002",
            "CH02-LOC",
            "Cấp hàng định kỳ cho Cửa hàng Quận 7",
            [("SP001", "50"), ("SP002", "70"), ("SP007", "35"), ("SP008", "40"), ("SP009", "45"), ("SP014", "50")],
            "COMPLETED",
        ),
        (
            "DC-2026-003",
            "POS-NGUYENTRUO-LOC",
            "Bổ sung hàng hóa quầy POS Cửa hàng Nguyen Truong Thinh",
            [("SP001", "40"), ("SP002", "60"), ("DU001", "55"), ("NC001", "45"), ("SP015", "40")],
            "COMPLETED",
        ),
        (
            "DC-2026-004",
            "CH03-LOC",
            "Xuất điều chuyển tuyến Thủ Đức (đang vận chuyển)",
            [("SP001", "30"), ("SP002", "50"), ("SP005", "35"), ("SP013", "25")],
            "IN_TRANSIT",
        ),
        (
            "DC-2026-005",
            "POS-MANAGER01-LOC",
            "Phiếu cấp hàng đã duyệt cho Cửa hàng Nguyễn Hoàng Thịnh",
            [("SP003", "25"), ("SP006", "20"), ("SP012", "30")],
            "APPROVED",
        ),
    ]

    for code, dest_code, reason, lines, target_status in transfer_plans:
        valid_lines = [{"sku": s, "quantity": q} for s, q in lines if s in products]
        if not valid_lines:
            continue
        tr_res = transfer_execute(
            actor=wh,
            action="create",
            event_id=f"tr-create-{code}",
            data={"code": code, "destination": dest_code, "reason": reason, "lines": valid_lines},
        )
        tr_obj = StockTransfer.objects.get(pk=tr_res["id"])
        if tr_obj.status == "DRAFT":
            transfer_execute(
                actor=manager,
                action="approve",
                event_id=f"tr-approve-{code}",
                data={"transfer_id": tr_obj.pk, "reason": f"Duyệt phiếu điều chuyển {code}"},
            )
            tr_obj.refresh_from_db()
        if target_status in ("IN_TRANSIT", "COMPLETED") and tr_obj.status == "APPROVED":
            transfer_execute(
                actor=wh,
                action="dispatch",
                event_id=f"tr-dispatch-{code}",
                data={"transfer_id": tr_obj.pk, "reason": f"Xuất kho trung tâm bàn giao xe tuyến {code}"},
            )
            tr_obj.refresh_from_db()
        if target_status == "COMPLETED" and tr_obj.status in ("IN_TRANSIT", "PARTIAL"):
            alloc_lines = []
            for ln in tr_obj.lines.prefetch_related("allocations"):
                for alloc in ln.allocations.all():
                    rem = transfer_pending(alloc)
                    if rem > 0:
                        alloc_lines.append(
                            {"allocation_id": alloc.pk, "good": str(rem), "damaged": "0"}
                        )
            if alloc_lines:
                transfer_execute(
                    actor=wh,
                    action="receive",
                    event_id=f"tr-receive-{code}",
                    data={
                        "transfer_id": tr_obj.pk,
                        "code": f"PN-{code}",
                        "reason": f"Cửa hàng xác nhận nhận đủ hàng phiếu {code}",
                        "lines": alloc_lines,
                    },
                )

    print("7/10 Recording Real Counter Sales & Opening Real v0.74 Delivery Return...")
    # Issue real counter sales at CH01 and POS_NGUYENTRUO
    for sale_ref, store_code, loc_code, items in [
        ("POS-HD-2026-001", "CH01", "CH01-LOC", [("L1", "SP001", "8"), ("L2", "SP002", "12"), ("L3", "SP005", "6")]),
        ("POS-HD-2026-002", "POS_NGUYENTRUO", "POS-NGUYENTRUO-LOC", [("L1", "DU001", "6"), ("L2", "NC001", "5")]),
    ]:
        valid = [CartLine(order_line_ref=lr, sku=sku, quantity_base=Decimal(q)) for lr, sku, q in items if sku in products]
        if valid:
            issue_counter_sale(
                actor=wh,
                event_id=f"cs-{sale_ref}",
                sale_ref=sale_ref,
                store_code=store_code,
                stock_location_code=loc_code,
                lines=valid,
            )

    # Create a real reservation -> handover -> expected Delivery Return at CH01 for /warehouse/delivery-returns
    if "SP001" in products and "SP002" in products:
        res_out = reserve_cart(
            source="sales",
            event_id="res-ord-2026-901",
            order_ref="ORD-2026-901",
            store_code="CH01",
            stock_location_code="CH01-LOC",
            lines=[
                CartLine(order_line_ref="OL-1", sku="SP001", quantity_base=Decimal("4")),
                CartLine(order_line_ref="OL-2", sku="SP002", quantity_base=Decimal("6")),
            ],
        )
        handover_reservation(
            source="sales",
            event_id="ho-ord-2026-901",
            order_ref="ORD-2026-901",
            reservation_ref=res_out["reservation_ref"],
            handover_ref="HO-2026-901",
            actor=wh,
            lines=[
                CartLine(order_line_ref="OL-1", sku="SP001", quantity_base=Decimal("4")),
                CartLine(order_line_ref="OL-2", sku="SP002", quantity_base=Decimal("6")),
            ],
        )
        open_expected_return(
            source="sales",
            event_id="ret-2026-001",
            return_ref="TR-2026-001",
            order_ref="ORD-2026-901",
            handover_event_id="ho-ord-2026-901",
            stock_location_code="CH01-LOC",
            lines=[
                CartLine(order_line_ref="OL-1", sku="SP001", quantity_base=Decimal("2")),
                CartLine(order_line_ref="OL-2", sku="SP002", quantity_base=Decimal("2")),
            ],
        )

    print("8/10 Creating Real Stocktakes (1 APPROVED at CH01-LOC, 1 SUBMITTED at KHO-TT)...")
    # Stocktake 1: CH01-LOC (count + submit + approve)
    ch01_lots = list(StockPosition.objects.filter(location=store_locs["CH01"], physical__gt=0).order_by("pk").values_list("lot_id", flat=True)[:5])
    if ch01_lots:
        st1_res = stocktake_execute(
            actor=wh,
            action="create",
            event_id="st-create-KK-2026-001",
            data={"code": "KK-2026-001", "location": "CH01-LOC", "lot_ids": ch01_lots, "reason": "Kiểm kê định kỳ giữa tuần tại Cửa hàng Quận 1"},
        )
        st1 = Stocktake.objects.get(pk=st1_res["id"])
        if st1.status == "DRAFT":
            counts = []
            for idx, ln in enumerate(st1.lines.all()):
                phys = ln.snapshot_physical
                counted = phys - Decimal("1") if idx == 0 and phys >= 5 else phys
                counts.append(
                    {
                        "line_id": ln.pk,
                        "counted": str(counted),
                        "reason": "Hao hụt trưng bày 1 đơn vị" if counted != phys else "Khớp tồn hệ thống",
                    }
                )
            stocktake_execute(
                actor=wh,
                action="count",
                event_id="st-count-KK-2026-001",
                data={"stocktake_id": st1.pk, "lines": counts},
            )
            stocktake_execute(
                actor=wh,
                action="submit",
                event_id="st-submit-KK-2026-001",
                data={"stocktake_id": st1.pk, "reason": "Hoàn tất kiểm đếm gửi quản lý duyệt"},
            )
            st1.refresh_from_db()
        if st1.status == "SUBMITTED":
            stocktake_execute(
                actor=manager,
                action="approve",
                event_id="st-approve-KK-2026-001",
                data={"stocktake_id": st1.pk, "reason": "Duyệt kết quả kiểm kê và cân bằng sổ kho CH01"},
            )

    # Stocktake 2: KHO-TT (count + submit, awaiting manager approval on UI!)
    khott_lots = list(StockPosition.objects.filter(location=central, physical__gt=0, quarantined=0).order_by("pk").values_list("lot_id", flat=True)[:6])
    if khott_lots:
        st2_res = stocktake_execute(
            actor=wh,
            action="create",
            event_id="st-create-KK-2026-002",
            data={"code": "KK-2026-002", "location": "KHO-TT", "lot_ids": khott_lots, "reason": "Kiểm kê nhóm hàng nhanh tại Kho Trung Tâm"},
        )
        st2 = Stocktake.objects.get(pk=st2_res["id"])
        if st2.status == "DRAFT":
            counts2 = [
                {"line_id": ln.pk, "counted": str(ln.snapshot_physical), "reason": "Đã kiểm đếm thực tế tại kệ"}
                for ln in st2.lines.all()
            ]
            stocktake_execute(
                actor=wh,
                action="count",
                event_id="st-count-KK-2026-002",
                data={"stocktake_id": st2.pk, "lines": counts2},
            )
            stocktake_execute(
                actor=wh,
                action="submit",
                event_id="st-submit-KK-2026-002",
                data={"stocktake_id": st2.pk, "reason": "Trình quản lý duyệt biên bản kiểm kê Kho Trung Tâm"},
            )

    print("9/10 Importing Real 28-Day Counter Demand Forecast (source_kind=counter)...")
    cutoff = TODAY - timedelta(days=1)
    covered_from = cutoff - timedelta(days=27)
    forecast_skus = [s for s in ("SP001", "SP002", "SP003", "SP005", "SP006", "SP012", "DU001", "NC001") if s in products]
    forecast_stores = ["CH01", "CH02", "CH03", "POS_NGUYENTRUO", "POS_MANAGER01"]
    pairs = [(sku, sc) for sku in forecast_skus for sc in forecast_stores]

    # Build deterministic, realistic 28-day completed counter sales matching retail velocity
    daily_velocity = {
        "SP001": 6, "SP002": 10, "SP003": 3, "SP005": 7,
        "SP006": 4, "SP012": 5, "DU001": 8, "NC001": 6,
    }
    store_mult = {
        "CH01": 1.3, "CH02": 1.1, "CH03": 0.9, "POS_NGUYENTRUO": 1.0, "POS_MANAGER01": 0.8,
    }
    demand_rows = []
    for day_offset in range(28):
        d = covered_from + timedelta(days=day_offset)
        wk_boost = 1.25 if d.weekday() >= 5 else 1.0
        ts = datetime(d.year, d.month, d.day, 15, 30, tzinfo=TZ).isoformat()
        for sku in forecast_skus:
            for sc in forecast_stores:
                qty = max(1, int(round(daily_velocity.get(sku, 4) * store_mult[sc] * wk_boost)))
                demand_rows.append(
                    {
                        "kind": "sale",
                        "status": "COMPLETED",
                        "sale_ref": f"CS-{sc}-{d.strftime('%Y%m%d')}",
                        "line_ref": f"{sku}-{sc}-{d.strftime('%Y%m%d')}",
                        "sku": sku,
                        "store_code": sc,
                        "completed_at": ts,
                        "quantity": str(qty),
                    }
                )
    import_counter_demand(
        cutoff=cutoff,
        covered_from=covered_from,
        covered_through=cutoff,
        snapshot_version=f"POS-COUNTER-{cutoff.strftime('%Y%m%d')}",
        pairs=pairs,
        rows=demand_rows,
    )

    print("10/10 Configuring Store Replenishment Policies & Generating Replenishment Proposals...")
    for sc in forecast_stores:
        st_obj = stores[sc]
        for sku in forecast_skus:
            StoreReplenishmentPolicy.objects.update_or_create(
                store=st_obj,
                product=products[sku],
                effective_from=TODAY - timedelta(days=14),
                defaults={
                    "lead_time_days": 3 if sc.startswith("CH") else 4,
                    "safety_stock": Decimal(str(daily_velocity.get(sku, 4) * 3)),
                    "reason": f"Chính sách tồn kho an toàn & lead time chuẩn v0.74 cho {sc}/{sku}",
                },
            )

    for sku in ("SP001", "SP002", "SP005", "DU001"):
        if sku in products:
            try:
                rep_execute(
                    actor=buyer,
                    action="create",
                    event_id=f"rep-create-{sku}-{TODAY.isoformat()}",
                    data={"sku": sku, "reason": f"Lập đề xuất bổ sung tồn kho từ dự báo nhu cầu thực cho {sku}"},
                )
            except Exception as exc:
                print(f"   (note replenishment {sku}: {exc})")

    print("\n=== STANDARDIZATION COMPLETE ===")
    print("StockPositions count:", StockPosition.objects.count())
    print("PurchaseOrders count:", PurchaseOrder.objects.count())
    print("PurchaseReceipts count:", PurchaseReceipt.objects.count())


if __name__ == "__main__":
    main()
