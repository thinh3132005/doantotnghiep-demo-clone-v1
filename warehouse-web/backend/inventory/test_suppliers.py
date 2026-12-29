import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection
from django.test import Client, TestCase, TransactionTestCase

from access_audit.models import AuditEntry, StaffActionGrant, StaffProfile, StaffProfileGrant

from .models import Supplier
from .permissions import APPROVE_PO_ACTION, CREATE_PO_ACTION


class SupplierDirectoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user = get_user_model()
        cls.buyer = user.objects.create_user(username="supplier-buyer", password="pass")
        cls.outsider = user.objects.create_user(username="supplier-outsider", password="pass")
        cls.supplier = Supplier.objects.create(code="SUP-1", name="Nhà cung cấp cũ")
        profile_grant = StaffProfileGrant.objects.create(
            user=cls.buyer, profile=StaffProfile.PURCHASING
        )
        StaffActionGrant.objects.create(
            profile_grant=profile_grant, action_code=CREATE_PO_ACTION
        )

    def payload(self, **overrides):
        data = {
            "code": "SUP-2",
            "name": "Nhà cung cấp mới",
            "contact_name": "Nguyễn An",
            "email": "BUYER@EXAMPLE.COM",
            "phone": "+84 123 456 789",
            "address": "Hà Nội",
            "is_active": True,
            "reason": "Cập nhật hồ sơ nhà cung cấp",
        }
        data.update(overrides)
        return json.dumps(data, ensure_ascii=False)

    def call(self, method, url, user=None, payload=None):
        if user:
            self.client.force_login(user)
        return getattr(self.client, method)(
            url, payload, content_type="application/json"
        )

    def test_directory_endpoints_require_chain_purchasing_permission(self):
        self.assertEqual(self.client.get("/api/inventory/suppliers/").status_code, 403)
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get("/api/inventory/suppliers/").status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/inventory/suppliers/",
                self.payload(), content_type="application/json",
            ).status_code,
            403,
        )

    def test_create_supplier_normalizes_contact_details_and_audits(self):
        response = self.call(
            "post", "/api/inventory/suppliers/", self.buyer, self.payload()
        )
        self.assertEqual(response.status_code, 201, response.content)
        supplier = Supplier.objects.get(code="SUP-2")
        self.assertEqual(supplier.email, "buyer@example.com")
        self.assertEqual(supplier.phone, "+84 123 456 789")
        audit = AuditEntry.objects.get(action="inventory.supplier.created")
        self.assertEqual(audit.actor, self.buyer)
        self.assertEqual(audit.target_id, str(supplier.pk))
        self.assertEqual(audit.after_state["email"], "buyer@example.com")

    def test_duplicate_supplier_code_is_rejected_case_insensitively(self):
        response = self.call(
            "post",
            "/api/inventory/suppliers/",
            self.buyer,
            self.payload(code="  sup-1  "),
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(Supplier.objects.count(), 1)
        self.assertFalse(AuditEntry.objects.filter(action="inventory.supplier.created").exists())

    def test_invalid_email_and_missing_reason_are_rejected(self):
        invalid_email = self.call(
            "post",
            "/api/inventory/suppliers/",
            self.buyer,
            self.payload(email="not-an-email"),
        )
        self.assertEqual(invalid_email.status_code, 400)
        no_reason = self.call(
            "post",
            "/api/inventory/suppliers/",
            self.buyer,
            self.payload(reason=""),
        )
        self.assertEqual(no_reason.status_code, 400)
        self.assertEqual(Supplier.objects.count(), 1)

    def test_new_supplier_requires_contact_fields(self):
        self.client.force_login(self.buyer)
        for field, label in (("email", "Email"), ("phone", "Số điện thoại"), ("address", "Địa chỉ")):
            for value in (None, "   "):
                with self.subTest(field=field, value=value):
                    payload = json.loads(self.payload())
                    if value is None:
                        del payload[field]
                    else:
                        payload[field] = value
                    response = self.call("post", "/api/inventory/suppliers/", payload=json.dumps(payload))
                    self.assertEqual(response.status_code, 400, response.content)
                    self.assertEqual(response.json()["detail"], f"{label} không hợp lệ.")
        self.assertEqual(Supplier.objects.count(), 1)
        self.assertFalse(AuditEntry.objects.filter(action="inventory.supplier.created").exists())

    def test_legacy_supplier_with_empty_contact_fields_can_be_deactivated(self):
        payload = self.payload(code="SUP-1", email="", phone="", address="", is_active=False)
        response = self.call("put", "/api/inventory/suppliers/SUP-1/", self.buyer, payload)
        self.assertEqual(response.status_code, 200, response.content)
        self.supplier.refresh_from_db()
        self.assertFalse(self.supplier.is_active)
        self.assertEqual((self.supplier.email, self.supplier.phone, self.supplier.address), ("", "", ""))
        self.assertEqual(AuditEntry.objects.filter(action="inventory.supplier.updated").count(), 1)

    def test_update_audits_before_and_after_values(self):
        payload = self.payload(
            code="SUP-1", name="Nhà cung cấp đã cập nhật", email="contact@example.com"
        )
        response = self.call(
            "put", "/api/inventory/suppliers/SUP-1/", self.buyer, payload
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.supplier.refresh_from_db()
        self.assertEqual(self.supplier.name, "Nhà cung cấp đã cập nhật")
        audit = AuditEntry.objects.get(action="inventory.supplier.updated")
        self.assertEqual(audit.before_state["name"], "Nhà cung cấp cũ")
        self.assertEqual(audit.after_state["email"], "contact@example.com")

    def test_code_change_cannot_duplicate_another_supplier(self):
        Supplier.objects.create(code="SUP-2", name="Nhà cung cấp khác")
        response = self.call(
            "put",
            "/api/inventory/suppliers/SUP-1/",
            self.buyer,
            self.payload(code="sup-2"),
        )
        self.assertEqual(response.status_code, 409)
        self.supplier.refresh_from_db()
        self.assertEqual(self.supplier.code, "SUP-1")

    def test_list_and_detail_include_optional_contact_information(self):
        self.supplier.email = "contact@example.com"
        self.supplier.phone = "555-0100"
        self.supplier.save()
        listing = self.call("get", "/api/inventory/suppliers/", self.buyer)
        detail = self.client.get("/api/inventory/suppliers/SUP-1/")
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(listing.json()["results"][0]["email"], "contact@example.com")
        self.assertEqual(detail.json()["phone"], "555-0100")

    def test_search_filters_and_paginates_on_server(self):
        self.client.force_login(self.buyer)
        url = "/api/inventory/suppliers/"
        Supplier.objects.bulk_create([
            Supplier(code=f"PARTNER-{index:02}", name="Đối tác giao hàng")
            for index in range(21)
        ])
        Supplier.objects.create(code="PARTNER-OLD", name="Đối tác cũ", is_active=False)
        page = self.client.get(url, {"q": "giao hàng", "page": 2}).json()
        self.assertEqual((page["page"], page["pages"], page["count"]), (2, 2, 21))
        self.assertEqual([item["code"] for item in page["results"]], ["PARTNER-20"])
        inactive = self.client.get(url, {"q": "partner-", "status": "inactive"}).json()
        self.assertEqual([item["code"] for item in inactive["results"]], ["PARTNER-OLD"])
        active = self.client.get(url, {"q": "partner-", "status": "active"}).json()
        self.assertEqual(active["count"], 21)

    def test_po_lookup_exact_is_independent_of_partial_matches_and_hides_inactive(self):
        self.client.force_login(self.buyer)
        url = "/api/inventory/suppliers/"
        Supplier.objects.create(code="SUP-10", name="Nhà cung cấp đang hoạt động")
        Supplier.objects.create(code="SUP-11", name="Nhà cung cấp đã nghỉ", is_active=False)
        result = self.client.get(url, {"context": "po", "q": "  sup-1 "}).json()
        self.assertEqual(result["exact"]["code"], "SUP-1")
        self.assertEqual([item["code"] for item in result["results"]], ["SUP-1", "SUP-10"])
        for query in ("SUP", "SUP-11", "MISSING"):
            self.assertIsNone(self.client.get(url, {"context": "po", "q": query}).json()["exact"])
        self.assertEqual(self.client.get(url, {"context": "po", "q": "SUP-11"}).json()["results"], [])

    def test_approve_po_role_can_view_history_but_cannot_edit_or_use_po_lookup(self):
        grant = StaffProfileGrant.objects.create(user=self.outsider, profile=StaffProfile.MANAGEMENT)
        StaffActionGrant.objects.create(profile_grant=grant, action_code=APPROVE_PO_ACTION)
        self.client.force_login(self.outsider)
        self.assertFalse(self.client.get("/api/inventory/suppliers/?page=1").json()["can_manage"])
        self.assertEqual(self.client.get("/api/inventory/suppliers/SUP-1/?history_page=1").status_code, 200)
        self.assertEqual(self.client.get("/api/inventory/suppliers/?context=po").status_code, 403)
        self.assertEqual(self.call("put", "/api/inventory/suppliers/SUP-1/", payload=self.payload()).status_code, 403)

    def test_history_follows_rename_and_tracks_deactivation_and_reactivation(self):
        detail = "/api/inventory/suppliers/SUP-1/"
        response = self.call("put", detail, self.buyer, self.payload(code="  RENAMED  ", is_active=False))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], "RENAMED")
        response = self.call("put", "/api/inventory/suppliers/RENAMED/", payload=self.payload(code="RENAMED"))
        self.assertEqual(response.status_code, 200)
        history = self.client.get("/api/inventory/suppliers/renamed/?history_page=1").json()["history"]
        self.assertEqual(history["count"], 2)
        newest, oldest = history["results"]
        self.assertEqual(newest["actor"], self.buyer.username)
        self.assertFalse(newest["before"]["is_active"])
        self.assertTrue(newest["after"]["is_active"])
        self.assertEqual(oldest["before"]["code"], "SUP-1")
        self.assertTrue(oldest["reason"])

    def test_omitting_status_preserves_inactive_supplier(self):
        Supplier.objects.filter(pk=self.supplier.pk).update(is_active=False)
        data = json.loads(self.payload(code="SUP-1"))
        del data["is_active"]
        result = self.call("put", "/api/inventory/suppliers/SUP-1/", self.buyer, json.dumps(data))
        self.assertEqual(result.status_code, 200)
        self.assertFalse(result.json()["is_active"])
        self.assertFalse(AuditEntry.objects.get(action="inventory.supplier.updated").after_state["is_active"])

    def test_stale_supplier_edit_does_not_override_saved_change(self):
        url = "/api/inventory/suppliers/SUP-1/"
        self.client.force_login(self.buyer)
        revision = self.client.get(url).json()["revision"]
        first = self.client.put(url, self.payload(code="SUP-1", is_active=False),
                                content_type="application/json", headers={"If-Match": revision})
        second = self.client.put(url, self.payload(code="SUP-1", name="Tên ghi đè"),
                                 content_type="application/json", headers={"If-Match": revision})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 412)
        self.supplier.refresh_from_db()
        self.assertFalse(self.supplier.is_active)
        self.assertEqual(AuditEntry.objects.filter(action="inventory.supplier.updated").count(), 1)


class ConcurrentSupplierCreationTests(TransactionTestCase):
    def test_concurrent_case_variants_create_one_supplier_and_one_audit(self):
        clients = []
        for username in ("supplier-first", "supplier-second"):
            user = get_user_model().objects.create_user(username=username)
            grant = StaffProfileGrant.objects.create(user=user, profile=StaffProfile.PURCHASING)
            StaffActionGrant.objects.create(profile_grant=grant, action_code=CREATE_PO_ACTION)
            client = Client()
            client.force_login(user)
            clients.append(client)
        ready = Barrier(2, timeout=15)

        def create(client, code):
            close_old_connections()
            try:
                ready.wait()
                return client.post("/api/inventory/suppliers/", {
                    "code": code, "name": "Nhà cung cấp", "reason": "Thử tạo song song",
                    "email": "supplier@example.com", "phone": "024 555 0100", "address": "Hà Nội",
                }, content_type="application/json").status_code
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(create, client, code) for client, code in zip(clients, (" SUP-RACE ", "sup-race"))]
            self.assertCountEqual([result.result() for result in results], [201, 409])
        supplier = Supplier.objects.get(code__iexact="sup-race")
        self.assertEqual(supplier.code, supplier.code.strip())
        self.assertEqual(AuditEntry.objects.filter(action="inventory.supplier.created", target_id=str(supplier.pk)).count(), 1)
