from django.test import Client, TestCase

from access_audit.models import AuditEntry, WarehouseAccess

from .location_catalog import ACTIONS, MAP, VIEW
from .models import StockLocation, Store, StoreProfile
from .test_location_catalog import BASE, put, user_at
from .warehouse_access import CATALOG_READ


class StoreProfileTests(TestCase):
    def setUp(self):
        self.a = StockLocation.objects.create(code="A", name="Điểm A", address="Địa chỉ điểm")
        self.b = StockLocation.objects.create(code="B", name="Điểm B")
        self.client.force_login(user_at("manager", [self.a, self.b], ACTIONS))
        self.url = BASE + "stores/"
        self.profile = dict(name="Cửa hàng Đống Đa", contact_phone="+84 123", contact_name="Liên hệ")

    def create(self, **kwargs):
        data = {"code": "S", "location_id": self.a.pk, **kwargs}
        return self.client.post(self.url, data, content_type="application/json")

    def test_atomic_invalid_and_no_automatic_data(self):
        self.assertEqual(self.create().status_code, 400)
        for profile in [None, {}, {"name": " "}, {"name": "a"*256}, {**self.profile, "contact_phone": "abc"}]:
            self.assertEqual(self.create(profile=profile).status_code, 400)
        self.assertFalse(Store.objects.exists())
        self.assertFalse(StoreProfile.objects.exists())
        self.assertEqual(StockLocation.objects.count(), 2)
        self.assertFalse(AuditEntry.objects.filter(target_kind="store").exists())

    def test_legacy_enrich_search_audit_stale_and_mapping_rollback(self):
        store = Store.objects.create(code="S", stock_location=self.a)
        path = self.url + f"{store.pk}/"
        legacy = self.client.get(path).json()
        self.assertIsNone(legacy["profile"])
        self.assertEqual(legacy["name"], "")
        edit = {"code": "S", "profile": self.profile}
        self.assertEqual(put(self.client, path, edit).status_code, 200)
        self.assertEqual(put(self.client, path, edit, legacy["revision"]).status_code, 412)
        self.assertEqual(put(self.client, path, dict(code="NEW", location_id=self.b.pk, profile={"name": ""})).status_code, 400)
        store.refresh_from_db()
        self.assertEqual((store.code, store.stock_location_id), ("S", self.a.pk))
        self.assertEqual(store.profile.address, "")
        self.assertEqual(self.client.get(path).json()["history"][0]["after"]["profile"]["name"], self.profile["name"])
        found = self.client.get(self.url, {"q": "ống Đ"}).json()
        self.assertEqual(found["count"], 1)
        self.assertNotIn("profile", found["results"][0])
        self.assertEqual(put(self.client, path, {"code": "S", "profile": {"address": "Mới"}}).status_code, 200)
        self.assertEqual(StoreProfile.objects.get().contact_name, "Liên hệ")
        self.assertEqual(StockLocation.objects.get(pk=self.a.pk).address, "Địa chỉ điểm")

    def test_permissions_and_scope(self):
        d = self.create(profile=self.profile).json()
        path = self.url + f"{d['id']}/"
        self.assertEqual(Client().get(path).status_code, 403)
        self.client.force_login(user_at("mapper", [self.a], [MAP, VIEW]))
        self.assertEqual(put(self.client, path, {"code": "S", "profile": {"name": "Denied"}}).status_code, 403)
        from django.contrib.auth import get_user_model
        reader = get_user_model().objects.create_user("reader")
        grant = WarehouseAccess.objects.create(user=reader, role="STAFF", actions=[CATALOG_READ])
        grant.points.add(self.b)
        self.client.force_login(reader)
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get(self.url).json()['results'], [])
        grant.points.add(self.a)
        self.assertEqual(self.client.get(path).status_code, 200)
        self.assertEqual(StoreProfile.objects.get().name, self.profile["name"])
