"""5202 catalog ownership and separation from shared grants."""
from django.contrib.auth import get_user_model
from django.db import connection, transaction
from django.test import TestCase, override_settings

from access_audit.models import WarehouseAccess
from sales.models import Product, UnitOfMeasure
from .models import StockPosition
from .registration_policy import REGISTER, allowed
from .registration_views import Duplicate, create_item
from .warehouse_access import ADMIN, CATALOG_READ, DEFAULT_ACTIONS, MANAGER, STAFF


class RegistrationTests(TestCase):
    def setUp(self):
        self.actor = get_user_model().objects.create_user(username="catalog-test")
        self.grant = WarehouseAccess.objects.create(user=self.actor, role=MANAGER, actions=[CATALOG_READ, REGISTER])

    @override_settings(WAREHOUSE_REGISTRAR="catalog-test", WAREHOUSE_REGISTRATION_TARGET=())
    def test_default_denial_and_explicit_identity(self):
        self.assertFalse(allowed(self.actor))
        self.assertNotIn(REGISTER, DEFAULT_ACTIONS[MANAGER])
        target = tuple(connection.settings_dict[k] for k in ("HOST", "PORT", "NAME", "USER"))
        with override_settings(WAREHOUSE_REGISTRATION_TARGET=target):
            self.assertTrue(allowed(self.actor))
            with override_settings(WAREHOUSE_REGISTRAR="someone-else"):
                self.assertFalse(allowed(self.actor))
            for role in (STAFF, ADMIN):
                self.grant.role = role
                self.assertFalse(allowed(self.actor))
            self.grant.role = MANAGER
            self.grant.actions = [CATALOG_READ]
            self.assertFalse(allowed(self.actor))

    @override_settings(WAREHOUSE_REGISTRAR="", WAREHOUSE_REGISTRATION_TARGET=())
    def test_disabled_catalog_preserves_existing_grant_on_other_edits(self):
        admin = get_user_model().objects.create_user(username="catalog-admin")
        WarehouseAccess.objects.create(user=admin, role=ADMIN, actions=sorted(DEFAULT_ACTIONS[ADMIN]))
        self.client.force_login(admin)
        response = self.client.put("/api/inventory/access/", {
            "username": self.actor.username, "role": MANAGER, "enabled": True,
            "all_points": False, "points": [], "actions": [CATALOG_READ], "reason": "Rà soát quyền",
        }, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        self.grant.refresh_from_db()
        self.assertEqual(set(self.grant.actions), {CATALOG_READ, REGISTER})

    def test_reuse_and_duplicate_without_stock(self):
        data = dict(code="TEST-1", name="Sản phẩm thử", base_unit_name="Hộp", quantity_step="0.1")
        create_item("products", data, self.actor)
        create_item("products", dict(data, code="TEST-2", base_unit_name=" hộP "), self.actor)
        with self.assertRaises(Duplicate), transaction.atomic():
            create_item("products", dict(data, code="test-1", base_unit_name="Khác"), self.actor)
        self.assertEqual(Product.objects.count(), 2)
        self.assertEqual(UnitOfMeasure.objects.count(), 1)
        self.assertFalse(StockPosition.objects.exists())

    def test_registrar_visibility_and_reject_other_actor(self):
        admin = get_user_model().objects.create_user(username="gate-admin")
        WarehouseAccess.objects.create(user=admin, role=ADMIN, actions=sorted(DEFAULT_ACTIONS[ADMIN]))
        self.client.force_login(admin)
        other = get_user_model().objects.create_user(username="other-manager")
        other_access = WarehouseAccess.objects.create(user=other, role=MANAGER, actions=[CATALOG_READ])
        target = tuple(connection.settings_dict[k] for k in ("HOST", "PORT", "NAME", "USER"))
        url = "/api/inventory/access/"
        with override_settings(WAREHOUSE_REGISTRATION_TARGET=target, WAREHOUSE_REGISTRAR=self.actor.username):
            for subject in (self.actor, other):
                body = self.client.get(url, {"username": subject.username}).json()
                self.assertEqual(body["subject"]["registration_eligible"], subject == self.actor)
            response = self.client.put(url, {
                "username": other.username, "role": MANAGER, "enabled": True, "all_points": False,
                "points": [], "actions": [CATALOG_READ, REGISTER], "reason": "Test gate",
            }, content_type="application/json")
            self.assertEqual(response.status_code, 400)
            other_access.refresh_from_db()
            self.assertNotIn(REGISTER, other_access.actions)
