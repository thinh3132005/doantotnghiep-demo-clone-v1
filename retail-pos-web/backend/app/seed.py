import random
from datetime import datetime, timedelta
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Category,
    Customer,
    Invoice,
    InvoiceItem,
    Product,
    PurchaseReceipt,
    PurchaseReceiptItem,
    ReturnItem,
    ReturnOrder,
    StockLedger,
    Stocktake,
    StocktakeItem,
    Supplier,
    User,
)
from app.security import hash_password


def seed_database(db: Session) -> None:
    if (db.scalar(select(func.count(Product.id))) or 0) > 0:
        return

    rng = random.Random(202612)

    # 1. Users (create default accounts if not yet present)
    existing_admin = db.scalar(select(User).where(User.username == "admin"))
    if not existing_admin:
        users = [
            User(
                username="admin",
                full_name="Nguyễn Minh Quân",
                email="alohapoker1992@gmail.com",
                phone="0901234567",
                password_hash=hash_password("admin123"),
                role="ADMIN",
            ),
            User(
                username="manager",
                full_name="Trần Thị Thu Hà",
                email="manager@retailpro.vn",
                phone="0912345678",
                password_hash=hash_password("manager123"),
                role="MANAGER",
            ),
            User(
                username="cashier",
                full_name="Lê Hoàng Nam",
                email="cashier@retailpro.vn",
                phone="0923456789",
                password_hash=hash_password("cashier123"),
                role="CASHIER",
            ),
            User(
                username="warehouse",
                full_name="Phạm Đức Anh",
                email="warehouse@retailpro.vn",
                phone="0934567890",
                password_hash=hash_password("warehouse123"),
                role="WAREHOUSE",
            ),
        ]
        db.add_all(users)
        db.flush()
        admin_user = users[0]
    else:
        admin_user = existing_admin

    # 2. Categories (100% synced with SIA-Lite dim_product)
    cat_specs = [
        ("Sữa & Chế phẩm", "Sữa tươi, sữa chua uống, sữa hạt", "#0f766e"),
        ("Đồ uống", "Nước khoáng, trà ô long, cà phê, nước ép, cacao", "#0284c7"),
        ("Thực phẩm khô", "Gạo thơm, mì khoai tây, yến mạch", "#dc2626"),
        ("Gia vị & Nước chấm", "Dầu ăn, nước mắm, tương ớt, sốt ướp", "#d97706"),
        ("Bánh kẹo", "Bánh quy bơ, hạt điều, kẹo dẻo", "#7c3aed"),
    ]
    categories = [Category(owner_id=admin_user.id, name=n, description=d, color=c) for n, d, c in cat_specs]
    db.add_all(categories)
    db.flush()
    cat_by_name = {c.name: c for c in categories}

    # 3. Products: 20 SKUs SP001 -> SP020 (100% synced with SIA-Lite dim_product)
    # (sku, barcode, name, category_name, unit, cost_price, sale_price, stock_qty, min_stock, lt, moq, pack)
    product_specs = [
        ("SP001", "8934673000011", "Sữa tươi tiệt trùng nguyên kem 1L", "Sữa & Chế phẩm", "Hộp", 25500, 36000, 86, 20, 5, 200, 24),
        ("SP002", "8934588000028", "Nước khoáng thiên nhiên đóng chai 500ml", "Đồ uống", "Chai", 28000, 42000, 140, 24, 4, 120, 24),
        ("SP003", "8934563000035", "Gạo thơm ST25 túi hút chân không 5kg", "Thực phẩm khô", "Túi", 142000, 185000, 28, 10, 6, 60, 10),
        ("SP004", "8934673000042", "Sữa chua uống lên men tự nhiên Lốc 4", "Sữa & Chế phẩm", "Lốc", 19800, 29000, 9, 15, 5, 120, 24),
        ("SP005", "8934588000059", "Trà ô long thanh nhiệt không đường 450ml", "Đồ uống", "Chai", 34000, 52000, 74, 20, 4, 96, 24),
        ("SP006", "8934588000066", "Cà phê rang xay nguyên chất 500g", "Đồ uống", "Gói", 96000, 145000, 32, 10, 4, 48, 12),
        ("SP007", "8934563000073", "Mì khoai tây cao cấp Thùng 30 gói", "Thực phẩm khô", "Thùng", 122000, 158000, 24, 8, 6, 60, 12),
        ("SP008", "8934563000080", "Dầu ăn thực vật tinh luyện chai 2L", "Gia vị & Nước chấm", "Chai", 76000, 98000, 38, 12, 6, 48, 12),
        ("SP009", "8934563000097", "Nước mắm nhĩ cá cơm 40 độ đạm 500ml", "Gia vị & Nước chấm", "Chai", 46500, 68000, 45, 12, 6, 60, 12),
        ("SP010", "8934673000103", "Sữa hạt hạnh nhân óc chó 180ml Lốc 4", "Sữa & Chế phẩm", "Lốc", 31500, 46000, 8, 12, 5, 96, 24),
        ("SP011", "8934588000110", "Nước ép cam tươi nguyên chất 1L", "Đồ uống", "Hộp", 39000, 58000, 40, 12, 4, 60, 12),
        ("SP012", "8934680000127", "Bánh quy bơ sữa dinh dưỡng hộp 300g", "Bánh kẹo", "Hộp", 51000, 75000, 34, 10, 5, 48, 12),
        ("SP013", "8934680000134", "Hạt điều rang muối Bình Phước 250g", "Bánh kẹo", "Hũ", 82000, 115000, 7, 10, 6, 36, 12),
        ("SP014", "8934680000141", "Kẹo dẻo trái cây tổng hợp gói 200g", "Bánh kẹo", "Gói", 22500, 35000, 52, 15, 5, 60, 20),
        ("SP015", "8934563000158", "Tương ớt truyền thống chai 500g", "Gia vị & Nước chấm", "Chai", 18500, 28000, 64, 15, 6, 60, 24),
        ("SP016", "8934563000165", "Yến mạch cán dẹt nguyên cám 800g", "Thực phẩm khô", "Gói", 65000, 92000, 29, 10, 6, 36, 12),
        ("SP017", "8934563000172", "Sốt ướp BBQ thảo mộc đặc biệt 280g", "Gia vị & Nước chấm", "Chai", 37000, 54000, 6, 10, 6, 36, 12),
        ("SP018", "8934588000189", "Bột cacao nguyên chất pha sẵn 400g", "Đồ uống", "Hộp", 62000, 89000, 22, 8, 4, 36, 12),
        ("SP019", "8934588000196", "Trà thảo mộc hộp quà cao cấp", "Đồ uống", "Hộp", 138000, 195000, 15, 5, 4, 24, 6),
        ("SP020", "8934680000202", "Bánh quy bơ hộp thiếc nhập khẩu", "Bánh kẹo", "Hộp", 152000, 215000, 5, 8, 5, 24, 6),
    ]
    products: list[Product] = []
    for sku, bc, name, cat_name, unit, cost, sale, qty, min_qty, lt, moq, pack in product_specs:
        p = Product(
            owner_id=admin_user.id,
            sku=sku,
            barcode=bc,
            name=name,
            category_id=cat_by_name[cat_name].id,
            unit=unit,
            cost_price=cost,
            sale_price=sale,
            stock_qty=qty,
            min_stock=min_qty,
            lead_time_days=lt,
            moq=moq,
            pack_size=pack,
            is_active=True,
        )
        products.append(p)
    db.add_all(products)
    db.flush()

    for p in products:
        db.add(
            StockLedger(
                owner_id=admin_user.id,
                product_id=p.id,
                ref_type="INIT",
                ref_code=f"INIT-{p.sku}",
                qty_change=p.stock_qty,
                qty_after=p.stock_qty,
                unit_cost=p.cost_price,
                note="Tồn kho khởi tạo đồng bộ SIA-Lite",
                staff_id=admin_user.id,
                created_at=datetime.now() - timedelta(days=15),
            )
        )

    # 4. Customers
    customer_specs = [
        ("KH0001", "Nguyễn Thị Lan Anh", "0981112233", "lananh@gmail.com", "24 Lê Văn Lương, Thanh Xuân, HN", "Khách VIP", 420, 4200000, 0),
        ("KH0002", "Trần Văn Hùng", "0972223344", "hungtv@gmail.com", "88 Nguyễn Xiển, Hoàng Mai, HN", "Khách thân thiết", 185, 1850000, 350000),
        ("KH0003", "Phạm Minh Tuấn", "0963334455", "tuanpm@gmail.com", "15 Khuất Duy Tiến, Thanh Xuân, HN", "Khách sỉ", 890, 8900000, 1250000),
        ("KH0004", "Lê Thị Mai Hương", "0914445566", "huonglm@gmail.com", "102 Vũ Trọng Phụng, Thanh Xuân, HN", "Khách thân thiết", 210, 2100000, 0),
        ("KH0005", "Đỗ Quang Hải", "0905556677", "haidq@gmail.com", "45 Nguyễn Tuân, Thanh Xuân, HN", "Khách lẻ", 65, 650000, 0),
        ("KH0006", "Vũ Thị Ngọc Bích", "0936667788", "bichvtn@gmail.com", "12 Nhân Hòa, Thanh Xuân, HN", "Khách VIP", 540, 5400000, 0),
        ("KH0007", "Hoàng Quốc Việt", "0947778899", "viethq@gmail.com", "67 Quan Nhân, Cầu Giấy, HN", "Khách sỉ", 610, 6100000, 820000),
        ("KH0008", "Bùi Thanh Thảo", "0988889900", "thaobt@gmail.com", "31 Hoàng Đạo Thúy, Cầu Giấy, HN", "Khách thân thiết", 145, 1450000, 0),
    ]
    customers = [
        Customer(
            owner_id=admin_user.id,
            code=code, name=name, phone=phone, email=email, address=addr,
            group_name=grp, points=pts, total_spent=spent, debt=debt
        )
        for code, name, phone, email, addr, grp, pts, spent, debt in customer_specs
    ]
    db.add_all(customers)
    db.flush()

    # 5. Suppliers (100% synced with SIA-Lite NCC01..NCC03)
    supplier_specs = [
        ("NCC01", "Công ty Sữa & Dinh dưỡng Việt", "02437771111", "sales@suadinhduongviet.vn", "KCN Quang Minh, Mê Linh, HN", "0102345678", 41200000, 4200000),
        ("NCC02", "Tổng Công ty Đồ uống Á Châu", "02437772222", "order@douongachau.vn", "KCN Từ Liêm, Nam Từ Liêm, HN", "0103456789", 33800000, 2100000),
        ("NCC03", "Thực phẩm & Gia vị Miền Nam", "02437773333", "contact@giavimiennam.vn", "89 Giải Phóng, Hai Bà Trưng, HN", "0104567890", 29500000, 0),
    ]
    suppliers = [
        Supplier(
            owner_id=admin_user.id,
            code=code, name=name, phone=phone, email=email, address=addr,
            tax_code=tax, total_purchased=purchased, debt=debt
        )
        for code, name, phone, email, addr, tax, purchased, debt in supplier_specs
    ]
    db.add_all(suppliers)
    db.flush()

    # 6. Historical Invoices over the last 14 days
    now = datetime.now()
    methods = ["CASH", "CASH", "TRANSFER", "TRANSFER", "CARD"]
    inv_seq_by_day: dict[str, int] = {}
    created_invoices: list[Invoice] = []

    for day_offset in range(13, -1, -1):
        day_dt = now - timedelta(days=day_offset)
        num_orders = 3 if day_offset in (0, 1, 2, 5, 6) else 2
        day_str = day_dt.strftime("%Y%m%d")
        for _ in range(num_orders):
            inv_seq_by_day[day_str] = inv_seq_by_day.get(day_str, 0) + 1
            code = f"HD{day_str}-{inv_seq_by_day[day_str]:03d}"
            order_time = day_dt.replace(
                hour=rng.randint(8, 20),
                minute=rng.randint(0, 59),
                second=rng.randint(0, 59),
                microsecond=0,
            )
            if order_time > now:
                order_time = now - timedelta(minutes=rng.randint(5, 90))

            chosen_prods = rng.sample(products, rng.randint(2, 4))
            cust = rng.choice(customers) if rng.random() < 0.72 else None
            method = rng.choice(methods)

            subtotal = 0.0
            cogs = 0.0
            line_items = []
            for p in chosen_prods:
                qty = rng.randint(1, 3)
                line_total = round(p.sale_price * qty, 0)
                subtotal += line_total
                cogs += round(p.cost_price * qty, 0)
                line_items.append((p, qty, line_total))

            discount = rng.choice([0, 0, 0, 5000, 10000, 15000])
            if discount > subtotal * 0.2:
                discount = 0
            total = max(0.0, subtotal - discount)

            inv = Invoice(
                owner_id=admin_user.id,
                code=code,
                customer_id=cust.id if cust else None,
                cashier_id=admin_user.id,
                subtotal=subtotal,
                discount_amount=discount,
                total_amount=total,
                paid_amount=total,
                change_amount=0.0,
                debt_amount=0.0,
                cogs_total=cogs,
                payment_method=method,
                status="COMPLETED",
                created_at=order_time,
            )
            db.add(inv)
            db.flush()
            for p, qty, line_total in line_items:
                db.add(
                    InvoiceItem(
                        invoice_id=inv.id,
                        product_id=p.id,
                        product_name=p.name,
                        sku=p.sku,
                        unit=p.unit,
                        quantity=qty,
                        unit_price=p.sale_price,
                        cost_price=p.cost_price,
                        discount=0.0,
                        line_total=line_total,
                    )
                )
            created_invoices.append(inv)

    # 7. Sample Purchase Receipts (2)
    pr_dt = now - timedelta(days=4)
    pr1 = PurchaseReceipt(
        owner_id=admin_user.id,
        code=f"PN{pr_dt.strftime('%Y%m%d')}-001",
        supplier_id=suppliers[0].id,
        staff_id=admin_user.id,
        subtotal=3540000,
        discount_amount=40000,
        total_amount=3500000,
        paid_amount=3500000,
        debt_amount=0,
        status="COMPLETED",
        note="Nhập bổ sung Sữa & Chế phẩm từ NCC01",
        created_at=pr_dt,
    )
    db.add(pr1)
    db.flush()
    db.add_all([
        PurchaseReceiptItem(receipt_id=pr1.id, product_id=products[0].id, product_name=products[0].name, sku=products[0].sku, quantity=100, unit_cost=25500, line_total=2550000),
        PurchaseReceiptItem(receipt_id=pr1.id, product_id=products[3].id, product_name=products[3].name, sku=products[3].sku, quantity=50, unit_cost=19800, line_total=990000),
    ])

    pr2_dt = now - timedelta(days=2)
    pr2 = PurchaseReceipt(
        owner_id=admin_user.id,
        code=f"PN{pr2_dt.strftime('%Y%m%d')}-001",
        supplier_id=suppliers[1].id,
        staff_id=admin_user.id,
        subtotal=4500000,
        discount_amount=0,
        total_amount=4500000,
        paid_amount=3000000,
        debt_amount=1500000,
        status="COMPLETED",
        note="Nhập Đồ uống định kỳ từ NCC02",
        created_at=pr2_dt,
    )
    db.add(pr2)
    db.flush()
    db.add_all([
        PurchaseReceiptItem(receipt_id=pr2.id, product_id=products[1].id, product_name=products[1].name, sku=products[1].sku, quantity=100, unit_cost=28000, line_total=2800000),
        PurchaseReceiptItem(receipt_id=pr2.id, product_id=products[4].id, product_name=products[4].name, sku=products[4].sku, quantity=50, unit_cost=34000, line_total=1700000),
    ])

    # 8. Sample Stocktake (1)
    st_dt = now - timedelta(days=3)
    st1 = Stocktake(
        owner_id=admin_user.id,
        code=f"KK{st_dt.strftime('%Y%m%d')}-001",
        staff_id=admin_user.id,
        total_diff_qty=-2,
        total_diff_value=-102000,
        status="COMPLETED",
        note="Kiểm kê định kỳ quầy bánh kẹo",
        created_at=st_dt,
    )
    db.add(st1)
    db.flush()
    db.add(
        StocktakeItem(
            stocktake_id=st1.id,
            product_id=products[11].id,
            product_name=products[11].name,
            sku=products[11].sku,
            system_qty=36,
            actual_qty=34,
            diff_qty=-2,
            unit_cost=51000,
            diff_value=-102000,
        )
    )

    # 9. Sample Return Order (1)
    if created_invoices:
        sample_inv = created_invoices[-3]
        ret_dt = now - timedelta(days=1)
        ret = ReturnOrder(
            owner_id=admin_user.id,
            code=f"TH{ret_dt.strftime('%Y%m%d')}-001",
            invoice_id=sample_inv.id,
            customer_id=sample_inv.customer_id,
            staff_id=admin_user.id,
            refund_amount=products[11].sale_price,
            reason="Khách đổi sang loại khác",
            status="COMPLETED",
            created_at=ret_dt,
        )
        db.add(ret)
        db.flush()
        db.add(
            ReturnItem(
                return_order_id=ret.id,
                product_id=products[11].id,
                product_name=products[11].name,
                sku=products[11].sku,
                quantity=1,
                unit_price=products[11].sale_price,
                line_total=products[11].sale_price,
            )
        )

    db.commit()
