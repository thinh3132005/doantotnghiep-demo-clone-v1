from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant, WarehouseAccess
from access_audit.policy import has_action_at_location as shared_action_at_location

from .models import StockLocation
from .permissions import APPROVE_PO_ACTION, CREATE_PO_ACTION, can_view_shared_stock, can_view_stock, has_chain_purchase_action
from .qc import RELEASE, has_qc_action
from .transfer_permissions import allowed as transfer_allowed
from .warehouse_access import ADMIN, DEFAULT_ACTIONS, MANAGER, STAFF


ACCESS = "/api/inventory/access/"
LOCATIONS = "/api/inventory/location-catalog/locations/"


class WarehouseAccessTests(TestCase):
    def setUp(self):
        self.central = StockLocation.objects.create(code="RA-CENTRAL", name="Kho trung tâm", is_central=True)
        self.point = StockLocation.objects.create(code="RA-STORE", name="Điểm cửa hàng")
        self.admin = self.account("role-admin", ADMIN, all_points=True)
        self.client.force_login(self.admin)

    def account(self, username, role, *, all_points=False):
        user = get_user_model().objects.create_user(username=username)
        WarehouseAccess.objects.create(user=user, role=role, all_points=all_points,
                                       actions=sorted(DEFAULT_ACTIONS[role]))
        return user

    def test_admin_immediately_reads_created_location_without_stock_or_approval(self):
        response = self.client.post(LOCATIONS, {"code": "RA-NEW", "name": "Điểm vừa tạo", "reason": "Kiểm tra"},
                                    content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        point = StockLocation.objects.get(code="RA-NEW")
        detail = self.client.get(f"{LOCATIONS}{point.pk}/")
        self.assertEqual(detail.status_code, 200, detail.content)
        self.assertEqual(self.client.get(LOCATIONS, {"q": point.code}).json()["exact"]["code"], point.code)
        self.assertEqual(self.client.post("/api/inventory/location-catalog/stores/", {
            "profile": {"name": "Cửa hàng thử"}, "code": "RA-SHOP", "location_id": point.pk, "reason": "Kiểm tra",
        }, content_type="application/json").status_code, 201)
        self.assertFalse(can_view_stock(self.admin, point))
        self.assertFalse(has_chain_purchase_action(self.admin, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION))
        self.assertFalse(self.admin.staff_location_grants.exists())

    def test_scopes_keep_catalog_separate_from_operations(self):
        manager = self.account("role-manager", MANAGER, all_points=True)
        limited = self.account("role-manager-limited", MANAGER)
        staff = self.account("role-staff", STAFF)
        limited.warehouse_access.points.add(self.point)
        staff.warehouse_access.points.add(self.point)
        newly_created = StockLocation.objects.create(code="RA-LATER", name="Điểm tạo sau")
        self.assertTrue(can_view_stock(manager, newly_created))
        self.assertTrue(has_chain_purchase_action(limited, StaffProfile.PURCHASING, CREATE_PO_ACTION))
        self.assertTrue(has_qc_action(manager, RELEASE, self.central))
        self.assertFalse(has_qc_action(limited, RELEASE, self.central))
        self.assertFalse(has_qc_action(staff, RELEASE, self.central))
        self.assertFalse(can_view_stock(limited, newly_created))
        self.assertFalse(transfer_allowed(staff, "create", newly_created))
        self.assertFalse(can_view_shared_stock(manager, newly_created))
        self.client.force_login(staff)
        self.assertIsNone(self.client.get(LOCATIONS, {"q": newly_created.code}).json()["exact"])
        self.assertEqual(self.client.get(LOCATIONS, {"q": self.point.code}).json()["exact"]["code"], self.point.code)
        self.assertEqual(self.client.get("/api/inventory/stock/", {"location": newly_created.code, "sku": "RA"}).status_code, 403)
        self.assertEqual(self.client.post(LOCATIONS, {"code": "RA-DENIED"}, content_type="application/json").status_code, 403)
        self.assertEqual(self.client.get(ACCESS).status_code, 403)

    def test_existing_profiles_keep_explicit_grants_without_conversion(self):
        buyer = get_user_model().objects.create_user(username="role-legacy-buyer")
        profile = StaffProfileGrant.objects.create(user=buyer, profile=StaffProfile.PURCHASING)
        StaffActionGrant.objects.create(profile_grant=profile, action_code=CREATE_PO_ACTION)
        StaffLocationGrant.objects.create(user=buyer, location=self.point)
        self.assertFalse(WarehouseAccess.objects.filter(user=buyer).exists())
        self.assertTrue(has_chain_purchase_action(buyer, StaffProfile.PURCHASING, CREATE_PO_ACTION))
        self.assertFalse(has_chain_purchase_action(buyer, StaffProfile.MANAGEMENT, APPROVE_PO_ACTION))
        self.assertFalse(has_qc_action(buyer, RELEASE, self.central))
        self.assertFalse(can_view_stock(buyer, self.point))
        self.assertTrue(StaffProfileGrant.objects.filter(pk=profile.pk).exists())
        self.assertFalse(shared_action_at_location(buyer, StaffProfile.POINT_OPERATIONS, "inventory.counter_sale.issue", self.point))

    def test_create_account_defaults_permission_audit_and_login_contract(self):
        response = self.client.post(ACCESS, {
            "username": "role-new-manager", "full_name": "Quản lý mới",
            "password": "warehouse-development-2026", "role": MANAGER,
        }, content_type="application/json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(response.json()["all_points"])
        self.assertIn(RELEASE, response.json()["actions"])
        audit = AuditEntry.objects.get(action="inventory.access.created")
        self.assertNotIn("password", audit.after_state)
        identity = Client().post("/api/admin/login/", {
            "username": "role-new-manager", "password": "warehouse-development-2026",
        }, content_type="application/json")
        self.assertEqual(identity.status_code, 200, identity.content)
        self.assertEqual(identity.json()["warehouse_roles"], [MANAGER])
        self.assertEqual(identity.json()["profiles"], [])
        self.assertIn("warehouse", identity.json()["areas"])

    def test_staff_cannot_be_granted_qc_or_global_scope(self):
        staff = self.account("role-edit-staff", STAFF)
        for attempt in ({"actions": [RELEASE]}, {"all_points": True}):
            response = self.client.put(ACCESS, {
                "username": staff.username, "role": STAFF, "reason": "Kiểm tra", "all_points": False,
                "points": [], "actions": sorted(DEFAULT_ACTIONS[STAFF]), "enabled": True, **attempt,
            }, content_type="application/json")
            self.assertEqual(response.status_code, 400, response.content)
        staff.refresh_from_db()
        self.assertFalse(staff.warehouse_access.all_points)
        self.assertNotIn(RELEASE, staff.warehouse_access.actions)


    def test_existing_account_cannot_inherit_defaults_from_incomplete_update(self):
        account = get_user_model().objects.create_user(username="role-legacy-limited")
        profile = StaffProfileGrant.objects.create(user=account, profile=StaffProfile.PURCHASING)
        StaffActionGrant.objects.create(profile_grant=profile, action_code=CREATE_PO_ACTION)
        WarehouseAccess.objects.create(user=account, role=MANAGER, legacy=True)
        response = self.client.put(ACCESS, {
            "username": account.username, "role": MANAGER, "replace_legacy": True,
            "reason": "Kiểm tra chuyển đổi",
        }, content_type="application/json")
        self.assertEqual(response.status_code, 400, response.content)
        account.refresh_from_db()
        self.assertTrue(account.warehouse_access.legacy)
        self.assertFalse(has_qc_action(account, RELEASE, self.central))

    def test_admin_interfaces_do_not_cross_grant_domains(self):
        old = get_user_model().objects.create_user(username='legacy-admin')
        StaffProfileGrant.objects.create(user=old, profile=StaffProfile.ADMINISTRATION)
        self.assertEqual(self.client.get(ACCESS, {'username': old.username}).status_code, 404)
        self.assertEqual(self.client.get('/api/admin/access/').status_code, 403)
        self.client.force_login(old)
        self.assertEqual(self.client.get(ACCESS).status_code, 403)
        self.assertEqual(self.client.get('/api/admin/access/', {'username': self.admin.username}).status_code, 404)
        self.assertFalse(WarehouseAccess.objects.filter(user=old).exists())
