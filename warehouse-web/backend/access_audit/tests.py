from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from inventory.models import StockLocation

from .models import (
    AuditEntry,
    StaffActionGrant,
    StaffLocationGrant,
    StaffProfile,
    StaffProfileGrant,
)
from .policy import has_action_at_location, has_profile_at_location
from .services import (
    grant_action,
    grant_location,
    grant_profile,
    revoke_action,
    revoke_location,
    revoke_profile,
)


class StaffAccessSchemaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.first_user = user_model.objects.create_user(username="staff-one")
        cls.second_user = user_model.objects.create_user(username="staff-two")
        cls.central = StockLocation.objects.create(code="CENTRAL", name="Kho trung tâm")
        cls.store = StockLocation.objects.create(code="STORE-01", name="Cửa hàng")

    def test_profiles_and_locations_are_assigned_per_account(self):
        StaffProfileGrant.objects.create(
            user=self.first_user, profile=StaffProfile.MANAGEMENT
        )
        StaffProfileGrant.objects.create(
            user=self.first_user, profile=StaffProfile.QUALITY_CONTROL
        )
        StaffProfileGrant.objects.create(
            user=self.second_user, profile=StaffProfile.MANAGEMENT
        )
        StaffLocationGrant.objects.create(user=self.first_user, location=self.central)
        StaffLocationGrant.objects.create(user=self.first_user, location=self.store)
        StaffLocationGrant.objects.create(user=self.second_user, location=self.store)

        self.assertEqual(
            set(
                StaffProfileGrant.objects.filter(user=self.first_user).values_list(
                    "profile", flat=True
                )
            ),
            {StaffProfile.MANAGEMENT, StaffProfile.QUALITY_CONTROL},
        )
        self.assertEqual(
            set(
                StaffLocationGrant.objects.filter(user=self.second_user).values_list(
                    "location__code", flat=True
                )
            ),
            {"STORE-01"},
        )

    def test_no_profile_or_location_is_granted_by_default(self):
        self.assertFalse(StaffProfileGrant.objects.filter(user=self.first_user).exists())
        self.assertFalse(StaffLocationGrant.objects.filter(user=self.first_user).exists())

    def test_database_rejects_duplicate_or_unknown_profiles(self):
        StaffProfileGrant.objects.create(
            user=self.first_user, profile=StaffProfile.MANAGEMENT
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffProfileGrant.objects.create(
                user=self.first_user, profile=StaffProfile.MANAGEMENT
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffProfileGrant.objects.create(user=self.first_user, profile="UNKNOWN")

    def test_location_grant_is_unique_and_protects_location(self):
        StaffLocationGrant.objects.create(user=self.first_user, location=self.store)
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffLocationGrant.objects.create(user=self.first_user, location=self.store)
        with self.assertRaises(ProtectedError):
            self.store.delete()

    def test_action_grant_is_profile_specific_and_not_implicit(self):
        manager = StaffProfileGrant.objects.create(
            user=self.first_user, profile=StaffProfile.MANAGEMENT
        )
        operator = StaffProfileGrant.objects.create(
            user=self.first_user, profile=StaffProfile.POINT_OPERATIONS
        )
        self.assertFalse(StaffActionGrant.objects.exists())
        StaffActionGrant.objects.create(
            profile_grant=manager, action_code="  inventory.count  "
        )
        self.assertFalse(StaffActionGrant.objects.filter(profile_grant=operator).exists())
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffActionGrant.objects.create(
                profile_grant=manager, action_code="inventory.count"
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffActionGrant.objects.create(profile_grant=manager, action_code="  ")
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffActionGrant.objects.bulk_create(
                [StaffActionGrant(profile_grant=manager, action_code=" inventory.receive")]
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            StaffActionGrant.objects.create(
                profile_grant=manager, action_code="inventory receive"
            )


class AuditedAccessChangeTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.administrator = user_model.objects.create_user(username="administrator")
        cls.staff = user_model.objects.create_user(username="staff")
        cls.other = user_model.objects.create_user(username="other")
        cls.store = StockLocation.objects.create(code="STORE-02", name="Cửa hàng 2")
        # Initial administrator assignment is deployment configuration, not an app flow.
        StaffProfileGrant.objects.create(
            user=cls.administrator, profile=StaffProfile.ADMINISTRATION
        )

    def test_profile_and_location_changes_are_audited(self):
        profile_grant = grant_profile(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.MANAGEMENT,
            reason="  Phân công quản lý  ",
        )
        location_grant = grant_location(
            actor=self.administrator,
            subject=self.staff,
            location=self.store,
            reason="Phụ trách cửa hàng",
        )
        revoke_profile(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.MANAGEMENT,
            reason="Đổi nhiệm vụ",
        )
        revoke_location(
            actor=self.administrator,
            subject=self.staff,
            location=self.store,
            reason="Đổi điểm phụ trách",
        )

        entries = list(AuditEntry.objects.order_by("id"))
        self.assertEqual(len(entries), 4)
        self.assertEqual(
            [entry.action for entry in entries],
            [
                "staff_profile.granted",
                "staff_location.granted",
                "staff_profile.revoked",
                "staff_location.revoked",
            ],
        )
        self.assertEqual(entries[0].target_id, str(profile_grant.pk))
        self.assertEqual(entries[0].before_state, {"profile": None})
        self.assertEqual(entries[0].after_state, {"profile": StaffProfile.MANAGEMENT})
        self.assertEqual(entries[0].reason, "Phân công quản lý")
        self.assertEqual(entries[1].target_id, str(location_grant.pk))
        self.assertEqual(entries[1].location, self.store)
        self.assertEqual(entries[1].after_state, {"location_code": "STORE-02"})
        self.assertEqual(entries[3].after_state, {"location_code": None})
        self.assertTrue(all(entry.actor == self.administrator for entry in entries))
        self.assertTrue(all(entry.subject_user == self.staff for entry in entries))
        self.assertTrue(all(entry.occurred_at is not None for entry in entries))

    def test_non_administrator_and_inactive_administrator_cannot_change_grants(self):
        self.other.is_superuser = True
        self.other.is_staff = True
        self.other.save(update_fields=["is_superuser", "is_staff"])
        with self.assertRaises(PermissionDenied):
            grant_profile(
                actor=self.other,
                subject=self.staff,
                profile=StaffProfile.MANAGEMENT,
                reason="Phân công",
            )
        self.administrator.is_active = False
        self.administrator.save(update_fields=["is_active"])
        with self.assertRaises(PermissionDenied):
            grant_location(
                actor=self.administrator,
                subject=self.staff,
                location=self.store,
                reason="Phân công",
            )
        self.assertFalse(StaffProfileGrant.objects.filter(user=self.staff).exists())
        self.assertFalse(StaffLocationGrant.objects.filter(user=self.staff).exists())
        self.assertFalse(AuditEntry.objects.exists())

    def test_duplicate_grant_and_missing_revocation_do_not_create_audit(self):
        grant_profile(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.MANAGEMENT,
            reason="Phân công",
        )
        with self.assertRaises(ValueError):
            grant_profile(
                actor=self.administrator,
                subject=self.staff,
                profile=StaffProfile.MANAGEMENT,
                reason="Phân công lại",
            )
        with self.assertRaises(ValueError):
            revoke_location(
                actor=self.administrator,
                subject=self.staff,
                location=self.store,
                reason="Thu hồi",
            )
        self.assertEqual(AuditEntry.objects.count(), 1)

    def test_rejected_or_failed_change_does_not_leave_a_grant_without_audit(self):
        with self.assertRaises(ValueError):
            grant_profile(
                actor=self.administrator,
                subject=self.staff,
                profile=StaffProfile.MANAGEMENT,
                reason="  ",
            )
        with patch("access_audit.services._record_change", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                grant_location(
                    actor=self.administrator,
                    subject=self.staff,
                    location=self.store,
                    reason="Phân công",
                )
        self.assertFalse(StaffLocationGrant.objects.filter(user=self.staff).exists())
        self.assertFalse(AuditEntry.objects.exists())

    def test_failed_audit_does_not_revoke_an_existing_grant(self):
        StaffLocationGrant.objects.create(user=self.staff, location=self.store)
        with patch("access_audit.services._record_change", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                revoke_location(
                    actor=self.administrator,
                    subject=self.staff,
                    location=self.store,
                    reason="Đổi điểm phụ trách",
                )
        self.assertTrue(
            StaffLocationGrant.objects.filter(user=self.staff, location=self.store).exists()
        )
        self.assertFalse(AuditEntry.objects.exists())

    def test_audit_entries_cannot_be_edited_or_deleted_through_models(self):
        grant_profile(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.MANAGEMENT,
            reason="Phân công",
        )
        entry = AuditEntry.objects.get()
        entry.reason = "Sửa lý do"
        with self.assertRaises(TypeError):
            entry.save()
        with self.assertRaises(TypeError):
            entry.delete()
        with self.assertRaises(TypeError):
            AuditEntry.objects.filter(pk=entry.pk).update(reason="Sửa lý do")
        with self.assertRaises(TypeError):
            AuditEntry.objects.filter(pk=entry.pk).delete()
        entry.refresh_from_db()
        self.assertEqual(entry.reason, "Phân công")

    def test_database_requires_actor_and_reason(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            AuditEntry.objects.create(
                action="staff_profile.granted",
                target_kind="staff_profile_grant",
                target_id="1",
                before_state={},
                after_state={},
                reason="Lý do",
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            AuditEntry.objects.create(
                actor=self.administrator,
                action="staff_profile.granted",
                target_kind="staff_profile_grant",
                target_id="1",
                before_state={},
                after_state={},
                reason=" ",
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            AuditEntry.objects.create(
                actor=self.administrator,
                system_actor="background-job",
                action="staff_profile.granted",
                target_kind="staff_profile_grant",
                target_id="1",
                before_state={},
                after_state={},
                reason="Lý do",
            )

    def test_action_change_requires_profile_and_is_audited(self):
        with self.assertRaises(ValueError):
            grant_action(
                actor=self.administrator,
                subject=self.staff,
                profile=StaffProfile.POINT_OPERATIONS,
                action_code="inventory.count",
                reason="Phân công",
            )
        self.assertFalse(AuditEntry.objects.exists())

        grant_profile(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.POINT_OPERATIONS,
            reason="Phân công vận hành",
        )
        action_grant = grant_action(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.POINT_OPERATIONS,
            action_code="  inventory.count  ",
            reason="  Kiểm kê tại điểm  ",
        )
        self.assertEqual(action_grant.action_code, "inventory.count")
        with self.assertRaises(ValueError):
            grant_action(
                actor=self.administrator,
                subject=self.staff,
                profile=StaffProfile.POINT_OPERATIONS,
                action_code="inventory.count",
                reason="Lặp",
            )
        revoke_action(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.POINT_OPERATIONS,
            action_code="inventory.count",
            reason="Đổi nhiệm vụ",
        )
        self.assertFalse(StaffActionGrant.objects.exists())
        entries = list(AuditEntry.objects.order_by("pk"))
        self.assertEqual(
            [entry.action for entry in entries],
            ["staff_profile.granted", "staff_action.granted", "staff_action.revoked"],
        )
        self.assertEqual(entries[1].target_id, str(action_grant.pk))
        self.assertEqual(entries[1].reason, "Kiểm kê tại điểm")
        self.assertEqual(
            entries[1].after_state,
            {"profile": StaffProfile.POINT_OPERATIONS, "action_code": "inventory.count"},
        )

    def test_profile_revocation_removes_and_audits_its_actions(self):
        grant_profile(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.QUALITY_CONTROL,
            reason="Phân công QC",
        )
        grant_action(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.QUALITY_CONTROL,
            action_code="qc.release",
            reason="Phân công QC",
        )
        revoke_profile(
            actor=self.administrator,
            subject=self.staff,
            profile=StaffProfile.QUALITY_CONTROL,
            reason="Chuyển nhiệm vụ",
        )
        self.assertFalse(StaffActionGrant.objects.exists())
        self.assertEqual(
            list(AuditEntry.objects.order_by("pk").values_list("action", flat=True)),
            [
                "staff_profile.granted",
                "staff_action.granted",
                "staff_action.revoked",
                "staff_profile.revoked",
            ],
        )

    def test_failed_action_audit_rolls_back_grant(self):
        StaffProfileGrant.objects.create(
            user=self.staff, profile=StaffProfile.POINT_OPERATIONS
        )
        with patch("access_audit.services._record_change", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                grant_action(
                    actor=self.administrator,
                    subject=self.staff,
                    profile=StaffProfile.POINT_OPERATIONS,
                    action_code="inventory.count",
                    reason="Phân công",
                )
        self.assertFalse(StaffActionGrant.objects.exists())

    def test_non_administrator_cannot_grant_an_action(self):
        StaffProfileGrant.objects.create(
            user=self.staff, profile=StaffProfile.POINT_OPERATIONS
        )
        self.other.is_superuser = True
        self.other.save(update_fields=["is_superuser"])
        with self.assertRaises(PermissionDenied):
            grant_action(
                actor=self.other,
                subject=self.staff,
                profile=StaffProfile.POINT_OPERATIONS,
                action_code="inventory.count",
                reason="Phân công",
            )
        self.assertFalse(StaffActionGrant.objects.exists())

    def test_failed_audit_keeps_profile_and_its_actions(self):
        profile_grant = StaffProfileGrant.objects.create(
            user=self.staff, profile=StaffProfile.QUALITY_CONTROL
        )
        StaffActionGrant.objects.create(
            profile_grant=profile_grant, action_code="qc.release"
        )
        with patch("access_audit.services._record_change", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                revoke_profile(
                    actor=self.administrator,
                    subject=self.staff,
                    profile=StaffProfile.QUALITY_CONTROL,
                    reason="Chuyển nhiệm vụ",
                )
        self.assertTrue(StaffProfileGrant.objects.filter(pk=profile_grant.pk).exists())
        self.assertTrue(StaffActionGrant.objects.filter(profile_grant=profile_grant).exists())


class ScopedProfileChecksTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.staff = user_model.objects.create_user(username="scoped-staff")
        cls.other = user_model.objects.create_user(
            username="scoped-other", is_staff=True, is_superuser=True
        )
        cls.central = StockLocation.objects.create(code="CENTRAL-02", name="Kho trung tâm")
        cls.store = StockLocation.objects.create(code="STORE-03", name="Cửa hàng 3")

    def test_requires_both_explicit_profile_and_location_grants(self):
        self.assertFalse(
            has_profile_at_location(self.staff, StaffProfile.MANAGEMENT, self.store)
        )
        StaffProfileGrant.objects.create(user=self.staff, profile=StaffProfile.MANAGEMENT)
        self.assertFalse(
            has_profile_at_location(self.staff, StaffProfile.MANAGEMENT, self.store)
        )
        StaffLocationGrant.objects.create(user=self.staff, location=self.store)
        self.assertTrue(
            has_profile_at_location(self.staff, StaffProfile.MANAGEMENT, self.store)
        )
        self.assertFalse(
            has_profile_at_location(self.staff, StaffProfile.MANAGEMENT, self.central)
        )
        self.assertFalse(
            has_profile_at_location(self.staff, StaffProfile.QUALITY_CONTROL, self.store)
        )

    def test_superuser_flag_and_other_accounts_grants_do_not_expand_scope(self):
        StaffProfileGrant.objects.create(user=self.staff, profile=StaffProfile.MANAGEMENT)
        StaffLocationGrant.objects.create(user=self.staff, location=self.store)
        self.assertFalse(
            has_profile_at_location(self.other, StaffProfile.MANAGEMENT, self.store)
        )

    def test_inactive_or_invalid_inputs_are_denied(self):
        StaffProfileGrant.objects.create(user=self.staff, profile=StaffProfile.MANAGEMENT)
        StaffLocationGrant.objects.create(user=self.staff, location=self.store)
        self.staff.is_active = False
        self.staff.save(update_fields=["is_active"])
        self.assertFalse(
            has_profile_at_location(self.staff, StaffProfile.MANAGEMENT, self.store)
        )
        self.assertFalse(has_profile_at_location(None, StaffProfile.MANAGEMENT, self.store))
        self.assertFalse(has_profile_at_location(self.other, "UNKNOWN", self.store))
        self.assertFalse(has_profile_at_location(self.other, StaffProfile.MANAGEMENT, None))

    def test_action_check_requires_matching_profile_action_and_location(self):
        manager = StaffProfileGrant.objects.create(
            user=self.staff, profile=StaffProfile.MANAGEMENT
        )
        StaffProfileGrant.objects.create(
            user=self.staff, profile=StaffProfile.POINT_OPERATIONS
        )
        StaffLocationGrant.objects.create(user=self.staff, location=self.store)
        self.assertFalse(
            has_action_at_location(
                self.staff, StaffProfile.MANAGEMENT, "inventory.count", self.store
            )
        )
        StaffActionGrant.objects.create(
            profile_grant=manager, action_code="inventory.count"
        )
        self.assertTrue(
            has_action_at_location(
                self.staff, StaffProfile.MANAGEMENT, "inventory.count", self.store
            )
        )
        self.assertFalse(
            has_action_at_location(
                self.staff, StaffProfile.POINT_OPERATIONS, "inventory.count", self.store
            )
        )
        self.assertFalse(
            has_action_at_location(
                self.staff, StaffProfile.MANAGEMENT, "inventory.count", self.central
            )
        )
        self.assertFalse(
            has_action_at_location(
                self.staff, StaffProfile.MANAGEMENT, " inventory.count", self.store
            )
        )
        self.assertFalse(
            has_action_at_location(
                self.other, StaffProfile.MANAGEMENT, "inventory.count", self.store
            )
        )


class AdminAccessApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.administrator = user_model.objects.create_user(
            username="access-admin", password="test-password-123"
        )
        cls.staff = user_model.objects.create_user(
            username="access-staff", password="test-password-123"
        )
        cls.location = StockLocation.objects.create(code="POINT-A", name="Điểm A")
        StaffProfileGrant.objects.create(
            user=cls.administrator, profile=StaffProfile.ADMINISTRATION
        )

    def test_only_assigned_administrator_can_read_or_change_grants(self):
        url = "/api/admin/access/?username=access-staff"
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(
            self.client.post(
                "/api/admin/access/",
                data={
                    "username": "access-staff", "operation": "grant",
                    "kind": "profile", "profile": StaffProfile.POINT_OPERATIONS,
                    "reason": "Phân công tại điểm",
                },
            ).status_code,
            403,
        )
        self.assertFalse(
            StaffProfileGrant.objects.filter(user=self.staff).exists()
        )
        self.assertFalse(AuditEntry.objects.exists())
        superuser = get_user_model().objects.create_superuser(
            username="django-superuser", password="test-password-123",
            email="admin@example.test",
        )
        self.client.force_login(superuser)
        self.assertEqual(self.client.get(url).status_code, 403)

    def test_admin_grants_and_revokes_stock_access_with_audit(self):
        from inventory.permissions import VIEW_STOCK_ACTION

        self.client.force_login(self.administrator)
        url = "/api/admin/access/"
        lookup = self.client.get(f"{url}?username=access-staff")
        self.assertEqual(lookup.status_code, 200)
        self.assertEqual(lookup.json()["subject"]["profiles"], [])
        self.assertEqual(lookup.json()["options"]["locations"][0]["code"], "POINT-A")

        changes = [
            {"kind": "profile", "profile": StaffProfile.POINT_OPERATIONS},
            {"kind": "location", "location_code": "POINT-A"},
            {
                "kind": "action", "profile": StaffProfile.POINT_OPERATIONS,
                "action_code": VIEW_STOCK_ACTION,
            },
        ]
        for change in changes:
            response = self.client.post(
                url,
                data={
                    "username": "access-staff", "operation": "grant",
                    "reason": "Phân công xem tồn", **change,
                },
            )
            self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(AuditEntry.objects.count(), 3)
        self.assertEqual(
            self.client.get("/api/inventory/stock/?location=POINT-A&sku=SKU-A").status_code,
            403,
        )
        self.client.force_login(self.staff)
        self.assertEqual(
            self.client.get("/api/inventory/stock/?location=POINT-A&sku=SKU-A").status_code,
            404,
        )
        self.client.force_login(self.administrator)
        revoked = self.client.post(
            url,
            data={
                "username": "access-staff", "operation": "revoke", "kind": "action",
                "profile": StaffProfile.POINT_OPERATIONS,
                "action_code": VIEW_STOCK_ACTION, "reason": "Kết thúc phân công",
            },
        )
        self.assertEqual(revoked.status_code, 200, revoked.content)
        self.assertEqual(revoked.json()["subject"]["profiles"][0]["actions"], [])
        self.assertEqual(AuditEntry.objects.count(), 4)
        self.client.force_login(self.staff)
        self.assertEqual(
            self.client.get("/api/inventory/stock/?location=POINT-A&sku=SKU-A").status_code,
            403,
        )

    def test_invalid_action_and_missing_reason_do_not_change_grants(self):
        self.client.force_login(self.administrator)
        for change in (
            {"kind": "action", "action_code": "qc.release", "reason": "Thử quyền"},
            {"kind": "profile", "reason": ""},
        ):
            response = self.client.post(
                "/api/admin/access/",
                data={
                    "username": "access-staff", "operation": "grant",
                    "profile": StaffProfile.POINT_OPERATIONS, **change,
                },
            )
            self.assertEqual(response.status_code, 400)
        self.assertFalse(StaffProfileGrant.objects.filter(user=self.staff).exists())
        self.assertFalse(AuditEntry.objects.exists())

    def test_session_post_requires_csrf_token(self):
        from django.test import Client

        client = Client(enforce_csrf_checks=True)
        client.force_login(self.administrator)
        session = client.get("/api/admin/session/")
        self.assertIn(StaffProfile.ADMINISTRATION, session.json()["profiles"])
        payload = {
            "username": "access-staff", "operation": "grant", "kind": "profile",
            "profile": StaffProfile.POINT_OPERATIONS, "reason": "Phân công",
        }
        self.assertEqual(client.post("/api/admin/access/", data=payload).status_code, 403)
        self.assertEqual(
            client.post(
                "/api/admin/access/", data=payload,
                HTTP_X_CSRFTOKEN=session.json()["csrf_token"],
            ).status_code,
            200,
        )
