from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone as datetime_timezone
from decimal import Decimal
from threading import Barrier
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import close_old_connections
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone

from sales.models import Product, UnitOfMeasure
from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant

from .delivery_return_receiving import RECEIVE_ACTION, receive_expected_return
from .delivery_return_reconciliation import RECONCILE_ACTION, close_return_shortage, record_discrepancy, reconcile_discrepancy
from .delivery_returns import open_expected_return
from .ledger import apply_stock_change
from .models import (
    DeliveryReturn,
    InventoryCommandResult,
    StockLedgerEntry,
    StockLocation,
    StockLot,
    StockPosition,
    StockReservation,
    StockReservationAllocation,
    Store,
)
from .reservations import (
    AvailabilityLine,
    CartLine,
    check_availability,
    get_command_result,
    handover_reservation,
    release_reservation,
    reserve_cart,
)


class ReservationContractTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.handover_actor = get_user_model().objects.create_user(
            username="handover-staff", password="test-password"
        )
        cls.location = StockLocation.objects.create(code="POINT-A", name="Điểm A")
        cls.other_location = StockLocation.objects.create(code="POINT-B", name="Điểm B")
        cls.store = Store.objects.create(code="STORE-A", stock_location=cls.location)
        unit = UnitOfMeasure.objects.create(code="EA", name="Cái")
        cls.product = Product.objects.create(
            sku="SKU-A", name="Sản phẩm A", base_unit=unit, quantity_step=Decimal("1")
        )
        cls.early_lot = StockLot.objects.create(
            product=cls.product,
            receipt_line_ref="RECEIPT-1",
            expires_on=timezone.localdate() + timedelta(days=365),
        )
        cls.late_lot = StockLot.objects.create(
            product=cls.product,
            receipt_line_ref="RECEIPT-2",
            expires_on=timezone.localdate() + timedelta(days=730),
        )
        for lot in (cls.early_lot, cls.late_lot):
            apply_stock_change(
                location=cls.location,
                lot=lot,
                physical_delta=Decimal("2"),
                system_actor="inventory.test",
                reason="Tồn kiểm thử đủ điều kiện",
                reference=f"TEST-{lot.pk}",
            )

    def reserve(self, *, event_id="EVENT-1", order_ref="ORDER-1", lines=None, **kwargs):
        arguments = {
            "source": "sales",
            "event_id": event_id,
            "order_ref": order_ref,
            "store_code": "STORE-A",
            "stock_location_code": "POINT-A",
            "lines": lines or [CartLine("LINE-1", "SKU-A", Decimal("3"))],
        }
        arguments.update(kwargs)
        return reserve_cart(**arguments)

    def availability(self, lines=None, **kwargs):
        arguments = {
            "store_code": "STORE-A",
            "lines": lines if lines is not None else [AvailabilityLine("SKU-A", Decimal("3"))],
        }
        arguments.update(kwargs)
        return check_availability(**arguments)

    def test_availability_aggregates_cart_lines_without_holding_stock(self):
        before_entries = StockLedgerEntry.objects.count()
        result = self.availability(
            [AvailabilityLine("SKU-A", Decimal("1")), AvailabilityLine("sku-a", Decimal("2"))]
        )
        self.assertTrue(result["can_fulfill"])
        self.assertEqual(result["store_code"], "STORE-A")
        self.assertEqual(result["stock_location_code"], "POINT-A")
        self.assertEqual(
            result["lines"],
            [
                {
                    "sku": "SKU-A",
                    "requested_quantity_base": "3.000000",
                    "available_quantity_base": "4.000000",
                    "sufficient": True,
                }
            ],
        )
        self.assertEqual(StockLedgerEntry.objects.count(), before_entries)
        self.assertFalse(StockReservation.objects.exists())
        self.reserve(lines=[CartLine("LINE-1", "SKU-A", Decimal("4"))])
        self.assertFalse(self.availability()["can_fulfill"])
        self.assertEqual(self.availability()["lines"][0]["available_quantity_base"], "0.000000")

    def test_availability_excludes_expired_quarantined_and_reserved_stock(self):
        self.early_lot.expires_on = timezone.localdate() - timedelta(days=1)
        self.early_lot.save(update_fields=["expires_on"])
        apply_stock_change(
            location=self.location,
            lot=self.late_lot,
            quarantined_delta=Decimal("1"),
            system_actor="inventory.test",
            reason="Cách ly kiểm thử",
            reference="QUARANTINE-1",
        )
        result = self.availability([AvailabilityLine("SKU-A", Decimal("2"))])
        self.assertFalse(result["can_fulfill"])
        self.assertEqual(result["lines"][0]["available_quantity_base"], "1.000000")
        held = self.reserve(lines=[CartLine("LINE-1", "SKU-A", Decimal("1"))])
        self.assertEqual(held["status"], "HELD")
        self.assertEqual(self.availability()["lines"][0]["available_quantity_base"], "0.000000")

    def test_availability_requires_every_sku_in_cart(self):
        second = Product.objects.create(
            sku="SKU-B",
            name="Sản phẩm B",
            base_unit=self.product.base_unit,
            quantity_step=Decimal("1"),
        )
        second_lot = StockLot.objects.create(product=second, receipt_line_ref="RECEIPT-B")
        apply_stock_change(
            location=self.location,
            lot=second_lot,
            physical_delta=Decimal("1"),
            system_actor="inventory.test",
            reason="Tồn SKU thứ hai",
            reference="TEST-B",
        )
        result = self.availability(
            [AvailabilityLine("SKU-A", Decimal("1")), AvailabilityLine("SKU-B", Decimal("2"))]
        )
        self.assertFalse(result["can_fulfill"])
        self.assertEqual(
            [(line["sku"], line["sufficient"]) for line in result["lines"]],
            [("SKU-A", True), ("SKU-B", False)],
        )

    def test_availability_rejects_invalid_store_sku_and_quantity(self):
        with self.assertRaises(ValidationError):
            self.availability(store_code="UNKNOWN")
        with self.assertRaises(ValidationError):
            self.availability([AvailabilityLine("UNKNOWN", Decimal("1"))])
        with self.assertRaises(ValidationError):
            self.availability([AvailabilityLine("SKU-A", Decimal("0.5"))])
        with self.assertRaises(ValidationError):
            self.availability([])
        self.product.quantity_step = None
        self.product.save(update_fields=["quantity_step"])
        with self.assertRaises(ValidationError):
            self.availability()

    def test_holds_whole_cart_and_uses_earliest_valid_lot_first(self):
        result = self.reserve()

        self.assertEqual(result["status"], "HELD")
        self.assertEqual(result["lines"][0]["quantity_base"], "3.000000")
        self.assertEqual(StockReservation.objects.count(), 1)
        allocations = list(
            StockReservationAllocation.objects.order_by("lot__expires_on").values_list(
                "lot_id", "quantity"
            )
        )
        self.assertEqual(allocations, [(self.early_lot.pk, Decimal("2")), (self.late_lot.pk, Decimal("1"))])
        self.assertEqual(
            list(StockPosition.objects.order_by("lot_id").values_list("physical", "reserved")),
            [(Decimal("2"), Decimal("2")), (Decimal("2"), Decimal("1"))],
        )
        reservation = StockReservation.objects.get()
        self.assertEqual(reservation.expires_at - reservation.held_at, timedelta(minutes=10))

    def test_missing_one_line_keeps_no_part_of_cart(self):
        before_entries = StockLedgerEntry.objects.count()
        result = self.reserve(
            lines=[
                CartLine("LINE-1", "SKU-A", Decimal("1")),
                CartLine("LINE-2", "SKU-A", Decimal("4")),
            ]
        )

        self.assertEqual(result["status"], "INSUFFICIENT_STOCK")
        self.assertFalse(StockReservation.objects.exists())
        self.assertEqual(StockLedgerEntry.objects.count(), before_entries)
        self.assertTrue(all(position.reserved == 0 for position in StockPosition.objects.all()))
        apply_stock_change(
            location=self.location,
            lot=self.late_lot,
            physical_delta=Decimal("1"),
            system_actor="inventory.test",
            reason="Tăng tồn sau từ chối",
            reference="RESTOCK-1",
        )
        self.assertEqual(
            self.reserve(
                lines=[CartLine("LINE-1", "SKU-A", Decimal("1")), CartLine("LINE-2", "SKU-A", Decimal("4"))]
            ),
            result,
        )
        self.assertFalse(StockReservation.objects.exists())

    def test_replay_same_event_is_safe_and_changed_payload_conflicts(self):
        first = self.reserve()
        before_entries = StockLedgerEntry.objects.count()
        self.assertEqual(
            get_command_result(source="sales", event_id="EVENT-1"),
            {"operation": "reserve_cart", "result": first},
        )
        second = self.reserve(store_code="store-a", stock_location_code="point-a")
        self.assertEqual(first, second)
        self.assertEqual(StockLedgerEntry.objects.count(), before_entries)
        self.assertEqual(StockReservation.objects.count(), 1)
        with self.assertRaises(ValidationError):
            self.reserve(lines=[CartLine("LINE-1", "SKU-A", Decimal("2"))])

    def test_distinct_event_cannot_hold_same_order_twice(self):
        self.reserve()
        result = self.reserve(event_id="EVENT-2")
        self.assertEqual(result["status"], "ORDER_CONFLICT")
        self.assertEqual(StockReservation.objects.count(), 1)

    def test_store_mapping_and_sku_step_are_checked_before_holding(self):
        with self.assertRaises(ValidationError):
            self.reserve(stock_location_code="POINT-B")
        with self.assertRaises(ValidationError):
            self.reserve(lines=[CartLine("LINE-1", "SKU-A", Decimal("0.5"))])
        self.assertFalse(StockReservation.objects.exists())
        self.assertFalse(InventoryCommandResult.objects.exists())

    def test_missing_second_sku_does_not_reserve_first_sku(self):
        second = Product.objects.create(
            sku="SKU-B",
            name="Sản phẩm B",
            base_unit=self.product.base_unit,
            quantity_step=Decimal("1"),
        )
        second_lot = StockLot.objects.create(product=second, receipt_line_ref="RECEIPT-B")
        apply_stock_change(
            location=self.location,
            lot=second_lot,
            physical_delta=Decimal("1"),
            system_actor="inventory.test",
            reason="Tồn cho SKU thứ hai",
            reference="TEST-B",
        )
        result = self.reserve(
            lines=[
                CartLine("LINE-1", "SKU-A", Decimal("1")),
                CartLine("LINE-2", "SKU-B", Decimal("2")),
            ]
        )
        self.assertEqual(result["status"], "INSUFFICIENT_STOCK")
        self.assertEqual(result["skus"], ["SKU-B"])
        self.assertFalse(StockReservation.objects.exists())
        self.assertTrue(all(position.reserved == 0 for position in StockPosition.objects.all()))

    def test_expired_lot_is_not_used_even_if_position_has_available_quantity(self):
        self.early_lot.expires_on = timezone.localdate() - timedelta(days=1)
        self.early_lot.save(update_fields=["expires_on"])
        result = self.reserve(lines=[CartLine("LINE-1", "SKU-A", Decimal("3"))])
        self.assertEqual(result["status"], "INSUFFICIENT_STOCK")
        self.assertFalse(StockReservation.objects.exists())

    def test_vietnam_midnight_excludes_expired_lots_for_availability_and_reserve(self):
        for lot in (self.early_lot, self.late_lot):
            lot.expires_on = date(2026, 11, 23)
            lot.save(update_fields=['expires_on'])
        with patch('inventory.business_time.timezone.now', return_value=datetime(2026, 11, 23, 16, 59, tzinfo=datetime_timezone.utc)):
            self.assertTrue(self.availability()['can_fulfill'])
        with patch('inventory.business_time.timezone.now', return_value=datetime(2026, 11, 23, 17, 0, tzinfo=datetime_timezone.utc)):
            self.assertFalse(self.availability()['can_fulfill'])
            self.assertEqual(self.reserve()['status'], 'INSUFFICIENT_STOCK')
        self.assertFalse(StockReservation.objects.exists())

    def test_handover_rechecks_expiry_all_lots_before_writes_and_replay_is_stable(self):
        for lot in (self.early_lot, self.late_lot):
            lot.expires_on = date(2026, 11, 23)
            lot.save(update_fields=['expires_on'])
        with patch('inventory.business_time.timezone.now', return_value=datetime(2026, 11, 23, 16, 59, tzinfo=datetime_timezone.utc)):
            held = self.reserve()
        # Only the second lot is expired: the first allocation must not be shipped either.
        self.early_lot.expires_on = date(2026, 11, 25)
        self.early_lot.save(update_fields=['expires_on'])
        positions = list(StockPosition.objects.order_by('pk').values('pk', 'physical', 'reserved', 'quarantined'))
        entries = StockLedgerEntry.objects.count()
        allocations = list(StockReservationAllocation.objects.order_by('pk').values())
        with patch('inventory.business_time.timezone.now', return_value=datetime(2026, 11, 23, 17, 0, tzinfo=datetime_timezone.utc)):
            result = self.handover(held['reservation_ref'])
            self.assertEqual(result['status'], 'EXPIRED_LOT')
            self.assertEqual(result['lot_ids'], [self.late_lot.pk])
            self.assertEqual(result['business_date'], '2026-11-24')
            self.assertEqual(self.handover(held['reservation_ref']), result)
        self.assertEqual(StockReservation.objects.get().status, StockReservation.Status.ACTIVE)
        self.assertEqual(list(StockPosition.objects.order_by('pk').values('pk', 'physical', 'reserved', 'quarantined')), positions)
        self.assertEqual(list(StockReservationAllocation.objects.order_by('pk').values()), allocations)
        self.assertEqual(StockLedgerEntry.objects.count(), entries)

    def test_handover_allows_expiry_today_and_no_expiry_lots(self):
        self.early_lot.expires_on = date(2026, 11, 23)
        self.early_lot.save(update_fields=['expires_on'])
        self.late_lot.expires_on = None
        self.late_lot.save(update_fields=['expires_on'])
        with patch('inventory.business_time.timezone.now', return_value=datetime(2026, 11, 23, 16, 59, tzinfo=datetime_timezone.utc)):
            held = self.reserve()
            self.assertEqual(self.handover(held['reservation_ref'])['status'], 'HANDED_OVER')

    def test_failed_ledger_write_rolls_back_reservation_and_event(self):
        with patch("inventory.reservations.apply_stock_change", side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.reserve()
        self.assertFalse(StockReservation.objects.exists())
        self.assertFalse(InventoryCommandResult.objects.exists())
        self.assertIsNone(get_command_result(source="sales", event_id="EVENT-1"))

    def test_command_lookup_rejects_unknown_source_and_returns_none_for_unseen_event(self):
        self.assertIsNone(get_command_result(source="sales", event_id="UNSEEN"))
        with self.assertRaises(ValidationError):
            get_command_result(source="inventory", event_id="UNSEEN")
        with self.assertRaises(ValidationError):
            get_command_result(source="sales", event_id=" ")
        self.assertFalse(InventoryCommandResult.objects.exists())

    def release(self, reservation_ref, *, event_id="RELEASE-1", reason="PAYMENT_EXPIRED", **kwargs):
        arguments = {
            "source": "sales",
            "event_id": event_id,
            "order_ref": "ORDER-1",
            "reservation_ref": reservation_ref,
            "reason": reason,
        }
        arguments.update(kwargs)
        return release_reservation(**arguments)

    def expire_hold(self):
        reservation = StockReservation.objects.get()
        reservation.held_at = timezone.now() - timedelta(minutes=11)
        reservation.expires_at = reservation.held_at + timedelta(minutes=10)
        reservation.save(update_fields=["held_at", "expires_at"])
        return reservation

    def test_expired_hold_releases_once_without_reducing_physical_stock(self):
        held = self.reserve()
        reservation = self.expire_hold()
        before_entries = StockLedgerEntry.objects.count()

        released = self.release(held["reservation_ref"])
        self.assertEqual(released["status"], "RELEASED")
        self.assertEqual(
            get_command_result(source="sales", event_id="RELEASE-1"),
            {"operation": "release_reservation", "result": released},
        )
        self.assertEqual(self.release(held["reservation_ref"]), released)
        self.assertEqual(
            self.release(held["reservation_ref"], event_id="RELEASE-2")["status"],
            "ALREADY_RELEASED",
        )
        reservation.refresh_from_db()
        self.assertEqual(reservation.status, StockReservation.Status.RELEASED)
        self.assertEqual(StockLedgerEntry.objects.count(), before_entries + 2)
        self.assertEqual(
            list(StockPosition.objects.order_by("lot_id").values_list("physical", "reserved")),
            [(Decimal("2"), Decimal("0")), (Decimal("2"), Decimal("0"))],
        )

    def test_expiry_cannot_release_before_deadline_or_reuse_event_with_new_reason(self):
        held = self.reserve()
        with self.assertRaises(ValidationError):
            self.release(held["reservation_ref"])
        self.assertFalse(InventoryCommandResult.objects.filter(event_id="RELEASE-1").exists())
        self.expire_hold()
        self.release(held["reservation_ref"])
        approver = get_user_model().objects.create_user(username="manager", password="test-password")
        with self.assertRaises(ValidationError):
            self.release(
                held["reservation_ref"],
                reason="CANCEL_APPROVED",
                approval_ref="CANCEL-DECISION-1",
                approved_by=approver,
            )

    def test_approved_cancellation_requires_approver_and_reference(self):
        held = self.reserve()
        approver = get_user_model().objects.create_user(username="manager", password="test-password")
        with self.assertRaises(ValidationError):
            self.release(held["reservation_ref"], reason="CANCEL_APPROVED")
        result = self.release(
            held["reservation_ref"],
            reason="CANCEL_APPROVED",
            approval_ref="CANCEL-DECISION-1",
            approved_by=approver,
        )
        self.assertEqual(result["status"], "RELEASED")
        entries = StockLedgerEntry.objects.filter(reserved_delta__lt=0)
        self.assertEqual(entries.count(), 2)
        self.assertTrue(all(entry.actor_id == approver.pk for entry in entries))
        approver.is_active = False
        approver.save(update_fields=["is_active"])
        self.assertEqual(
            self.release(
                held["reservation_ref"],
                reason="CANCEL_APPROVED",
                approval_ref="CANCEL-DECISION-1",
                approved_by=approver,
            ),
            result,
        )

    def test_wrong_order_or_handed_over_hold_cannot_be_released(self):
        held = self.reserve()
        self.assertEqual(
            self.release(held["reservation_ref"], order_ref="OTHER-ORDER")["status"],
            "NOT_FOUND",
        )
        reservation = StockReservation.objects.get()
        reservation.status = StockReservation.Status.HANDED_OVER
        reservation.save(update_fields=["status"])
        self.assertEqual(
            self.release(held["reservation_ref"], event_id="RELEASE-2")["status"],
            "STATE_CONFLICT",
        )
        self.assertEqual(sum(StockPosition.objects.values_list("reserved", flat=True)), Decimal("3"))

    def test_release_rolls_back_all_lots_if_second_stock_write_fails(self):
        held = self.reserve()
        self.expire_hold()
        original = apply_stock_change
        calls = 0

        def fail_second(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("Simulated ledger failure")
            return original(*args, **kwargs)

        with patch("inventory.reservations.apply_stock_change", side_effect=fail_second):
            with self.assertRaises(RuntimeError):
                self.release(held["reservation_ref"])
        self.assertEqual(StockReservation.objects.get().status, StockReservation.Status.ACTIVE)
        self.assertFalse(InventoryCommandResult.objects.filter(event_id="RELEASE-1").exists())
        self.assertEqual(sum(StockPosition.objects.values_list("reserved", flat=True)), Decimal("3"))

    def handover(self, reservation_ref, *, event_id="HANDOVER-1", lines=None, **kwargs):
        arguments = {
            "source": "sales",
            "event_id": event_id,
            "order_ref": "ORDER-1",
            "reservation_ref": reservation_ref,
            "handover_ref": "DELIVERY-1",
            "actor": self.handover_actor,
            "lines": lines or [CartLine("LINE-1", "SKU-A", Decimal("3"))],
        }
        arguments.update(kwargs)
        return handover_reservation(**arguments)

    def open_return(self, **overrides):
        args = {
            'source': 'sales', 'event_id': 'RETURN-1', 'return_ref': 'RET-1',
            'order_ref': 'ORDER-1', 'handover_event_id': 'HANDOVER-1',
            'stock_location_code': 'POINT-A',
            'lines': [CartLine('LINE-1', 'SKU-A', Decimal('2'))],
        }
        return open_expected_return(**(args | overrides))

    def test_expected_return_replay_and_cumulative_limit_without_stock_change(self):
        self.handover(self.reserve()['reservation_ref'])
        balances = list(StockPosition.objects.order_by('pk').values())
        ledger_count = StockLedgerEntry.objects.count()
        result = self.open_return()
        self.assertEqual(result['status'], 'PENDING_RECEIPT')
        self.assertEqual(result, self.open_return(stock_location_code='point-a'))
        with self.assertRaisesMessage(ValidationError, 'Mã sự kiện đã dùng'):
            self.open_return(return_ref='OTHER')
        with self.assertRaisesMessage(ValidationError, 'vượt lượng đã xuất'):
            self.open_return(event_id='RETURN-2', return_ref='RET-2')
        self.assertFalse(InventoryCommandResult.objects.filter(event_id='RETURN-2').exists())
        self.open_return(event_id='RETURN-2', return_ref='RET-2', lines=[CartLine('LINE-1', 'SKU-A', Decimal('1'))])
        self.assertEqual(DeliveryReturn.objects.count(), 2)
        first = DeliveryReturn.objects.get(reference='RET-1')
        self.assertEqual(first.handover.result['handover_ref'], 'DELIVERY-1')
        self.assertEqual(first.lines.get().expected, Decimal('2'))
        self.assertEqual(first.lines.get().shipped_line.allocations.count(), 2)
        self.assertEqual(AuditEntry.objects.filter(action='inventory.delivery_return.opened').count(), 2)
        self.assertEqual(list(StockPosition.objects.order_by('pk').values()), balances)
        self.assertEqual(StockLedgerEntry.objects.count(), ledger_count)

    def test_expected_return_requires_successful_handover_same_location_and_sku(self):
        held = self.reserve()
        with self.assertRaisesMessage(ValidationError, 'Chưa có kết quả xuất giao'):
            self.open_return()
        self.handover(held['reservation_ref'])
        for overrides in [
            {'source': 'inventory'}, {'stock_location_code': 'POINT-B'},
            {'order_ref': 'OTHER'}, {'lines': [CartLine('LINE-1', 'OTHER', Decimal('1'))]},
        ]:
            with self.assertRaises(ValidationError):
                self.open_return(**overrides)
        self.assertFalse(DeliveryReturn.objects.exists())
        self.assertFalse(InventoryCommandResult.objects.filter(event_id='RETURN-1').exists())
        self.open_return(lines=[CartLine('LINE-1', 'SKU-A', Decimal('1'))])
        with self.assertRaisesMessage(ValidationError, 'Mã hồ sơ trả đã tồn tại'):
            self.open_return(event_id='DIFFERENT-EVENT', lines=[CartLine('LINE-1', 'SKU-A', Decimal('1'))])

    def grant_return_receiving(self, location):
        profile = StaffProfileGrant.objects.create(user=self.handover_actor, profile=StaffProfile.POINT_OPERATIONS)
        StaffActionGrant.objects.create(profile_grant=profile, action_code=RECEIVE_ACTION)
        return StaffLocationGrant.objects.create(user=self.handover_actor, location=location)

    def receive_return(self, allocation, *, event_id='RECEIVE-1', quantity='1', **checks):
        checklist = dict.fromkeys(('sku', 'quantity', 'lot', 'expiry', 'product_condition', 'packaging'), 'PASS')
        checklist.update(checks)
        return receive_expected_return(actor=self.handover_actor, event_id=event_id, return_ref='RET-1',
                                       portions=[{'allocation_id': allocation.pk, 'quantity': quantity, 'checks': checklist}],
                                       reason='Đã kiểm tra hàng thực tế')

    def test_return_receipts_split_available_and_quarantine_and_prevent_replay(self):
        self.handover(self.reserve()['reservation_ref'])
        self.open_return()
        self.grant_return_receiving(self.location)
        allocation = StockReservationAllocation.objects.get(lot=self.early_lot)
        result = self.receive_return(allocation)
        self.assertEqual(result['lines'][0]['available'], '1.000000')
        self.assertEqual(Decimal(result['pending']['LINE-1']), 1)
        self.assertEqual(self.receive_return(allocation, quantity='1.0'), result)
        with self.assertRaisesMessage(ValidationError, 'Mã sự kiện đã dùng'):
            self.receive_return(allocation, packaging='FAIL')
        second = self.receive_return(allocation, event_id='RECEIVE-2', product_condition='FAIL')
        self.assertEqual(second['lines'][0]['quarantined'], '1.000000')
        self.assertEqual(Decimal(second['pending']['LINE-1']), 0)
        with self.assertRaisesMessage(ValidationError, 'vượt hồ sơ'):
            self.receive_return(allocation, event_id='RECEIVE-3')
        position = StockPosition.objects.get(lot=self.early_lot)
        self.assertEqual((position.physical, position.quarantined, position.available), (2, 1, 1))
        self.assertEqual(StockLedgerEntry.objects.filter(reference__startswith='DELIVERY-RETURN:').count(), 2)

    def test_return_requires_point_access_and_quarantines_expired_lot(self):
        self.handover(self.reserve()['reservation_ref'])
        self.open_return()
        scope = self.grant_return_receiving(self.other_location)
        allocation = StockReservationAllocation.objects.get(lot=self.early_lot)
        with self.assertRaises(PermissionError):
            self.receive_return(allocation)
        scope.location = self.location
        scope.save(update_fields=['location'])
        with self.assertRaisesMessage(ValidationError, 'đối soát ngoài sổ'):
            self.receive_return(allocation, lot='FAIL')
        with patch('inventory.delivery_return_receiving.business_date', return_value=self.early_lot.expires_on + timedelta(days=1)):
            result = self.receive_return(allocation)
        self.assertEqual(result['lines'][0]['available'], '0')
        self.assertEqual(StockPosition.objects.get(lot=self.early_lot).quarantined, 1)

    def grant_return_manager(self, actor, location):
        profile = StaffProfileGrant.objects.create(user=actor, profile=StaffProfile.MANAGEMENT)
        StaffActionGrant.objects.create(profile_grant=profile, action_code=RECONCILE_ACTION)
        return StaffLocationGrant.objects.get_or_create(user=actor, location=location)[0]

    def test_return_discrepancy_stays_outside_stock_through_manager_review(self):
        self.handover(self.reserve()['reservation_ref'])
        self.open_return()
        self.grant_return_receiving(self.location)
        self.grant_return_manager(self.handover_actor, self.location)
        before = list(StockPosition.objects.order_by('pk').values())
        ledger_count = StockLedgerEntry.objects.count()
        args = dict(actor=self.handover_actor, event_id='DISCREPANCY', return_ref='RET-1',
                    kind='UNKNOWN_LOT', observed_sku='SKU-A', quantity='1', unit='EA',
                    holding_location='Khu chờ đối soát', reason='Nhãn lô không đọc được')
        observation = record_discrepancy(**args)
        self.assertEqual(record_discrepancy(**args), observation)
        decision = dict(event_id='REVIEW', return_ref='RET-1', discrepancy_id=observation['discrepancy_id'],
                        reason='Đã đối soát, tiếp tục giữ riêng')
        with self.assertRaises(PermissionError):
            reconcile_discrepancy(actor=self.handover_actor, **decision)
        manager = get_user_model().objects.create_user(username='return-manager')
        scope = self.grant_return_manager(manager, self.other_location)
        with self.assertRaises(PermissionError):
            reconcile_discrepancy(actor=manager, **decision)
        scope.location = self.location
        scope.save(update_fields=['location'])
        outcome = reconcile_discrepancy(actor=manager, **decision)
        self.assertEqual(outcome['status'], 'RECONCILED_OUTSIDE_STOCK')
        self.assertEqual(reconcile_discrepancy(actor=manager, **decision), outcome)
        self.assertEqual(list(StockPosition.objects.order_by('pk').values()), before)
        self.assertEqual(StockLedgerEntry.objects.count(), ledger_count)

    def test_return_close_shortage_checks_current_pending_and_prevents_later_receipt(self):
        self.handover(self.reserve()['reservation_ref'])
        self.open_return()
        self.grant_return_receiving(self.location)
        allocation = StockReservationAllocation.objects.get(lot=self.early_lot)
        self.receive_return(allocation)
        manager = get_user_model().objects.create_user(username='return-manager')
        self.grant_return_manager(manager, self.location)
        args = dict(actor=manager, event_id='CLOSE', return_ref='RET-1', order_line_ref='LINE-1',
                    reason='Đã xác nhận phần còn thiếu sẽ không quay về')
        before = StockLedgerEntry.objects.count()
        with self.assertRaisesMessage(ValidationError, 'Lượng còn chờ đã thay đổi'):
            close_return_shortage(**args, quantity='2')
        closed = close_return_shortage(**args, quantity='1')
        self.assertEqual(close_return_shortage(**args, quantity='1.0'), closed)
        self.assertEqual(DeliveryReturn.objects.get(reference='RET-1').lines.get().closed_shortage, 1)
        with self.assertRaisesMessage(ValidationError, 'vượt hồ sơ'):
            self.receive_return(allocation, event_id='LATER')
        self.assertEqual(StockLedgerEntry.objects.count(), before)

    def test_legacy_delivery_returns_are_read_only_and_scoped(self):
        self.handover(self.reserve()['reservation_ref'])
        self.open_return()
        url = '/api/inventory/delivery-returns/?workflow=legacy'
        client = Client(enforce_csrf_checks=True)
        self.assertEqual(client.get(url).status_code, 403)
        self.grant_return_receiving(self.location)
        client.force_login(self.handover_actor)
        session = client.get('/api/admin/session/').json()
        self.assertTrue(session['delivery_return_access'])
        detail = client.get(url + '&ref=RET-1').json()
        self.assertFalse(detail['can_receive'])
        self.assertFalse(detail['can_reconcile'])
        self.assertEqual(Decimal(detail['lines'][0]['pending']), 2)
        body = {'action': 'receive', 'event_id': 'API-RECEIVE', 'data': {}}
        self.assertEqual(client.post(url, body, content_type='application/json').status_code, 403)
        header = {'HTTP_X_CSRFTOKEN': session['csrf_token']}
        self.assertEqual(client.post(url, body, content_type='application/json', **header).status_code, 410)
        manager = get_user_model().objects.create_user(username='api-return-manager')
        self.grant_return_manager(manager, self.other_location)
        client.force_login(manager)
        self.assertEqual(client.get(url).json()['count'], 0)
        self.assertEqual(client.get(url + '&ref=RET-1').status_code, 404)

    def test_handover_removes_hold_and_physical_stock_once(self):
        held = self.reserve()
        before_entries = StockLedgerEntry.objects.count()

        handed_over = self.handover(held["reservation_ref"])
        self.assertEqual(handed_over["status"], "HANDED_OVER")
        self.assertEqual(
            get_command_result(source="sales", event_id="HANDOVER-1"),
            {"operation": "handover_reservation", "result": handed_over},
        )
        self.assertEqual(handed_over["handover_ref"], "DELIVERY-1")
        self.assertTrue(handed_over["handed_over_at"].endswith("Z"))
        self.assertEqual(
            self.handover(
                held["reservation_ref"],
                lines=[CartLine("LINE-1", "sku-a", Decimal("3.000000"))],
            ),
            handed_over,
        )
        self.assertEqual(
            self.handover(held["reservation_ref"], event_id="HANDOVER-2")["status"],
            "ALREADY_HANDED_OVER",
        )
        self.assertEqual(
            self.release(held["reservation_ref"], event_id="RELEASE-AFTER-HANDOVER")["status"],
            "STATE_CONFLICT",
        )
        self.assertEqual(StockReservation.objects.get().status, StockReservation.Status.HANDED_OVER)
        self.assertEqual(
            list(StockPosition.objects.order_by("lot_id").values_list("physical", "reserved")),
            [(Decimal("0"), Decimal("0")), (Decimal("1"), Decimal("0"))],
        )
        shipped = StockLedgerEntry.objects.order_by("lot_id").filter(physical_delta__lt=0)
        self.assertEqual(StockLedgerEntry.objects.count(), before_entries + 2)
        self.assertEqual(
            list(shipped.values_list("physical_delta", "reserved_delta", "actor_id")),
            [
                (Decimal("-2"), Decimal("-2"), self.handover_actor.pk),
                (Decimal("-1"), Decimal("-1"), self.handover_actor.pk),
            ],
        )
        self.handover_actor.is_active = False
        self.handover_actor.save(update_fields=["is_active"])
        self.assertEqual(self.handover(held["reservation_ref"]), handed_over)

    def test_handover_rejects_mismatched_lines_and_event_payload(self):
        held = self.reserve()
        before_entries = StockLedgerEntry.objects.count()
        mismatched = [CartLine("LINE-1", "SKU-A", Decimal("2"))]
        result = self.handover(held["reservation_ref"], lines=mismatched)
        self.assertEqual(result["status"], "LINES_MISMATCH")
        self.assertEqual(self.handover(held["reservation_ref"], lines=mismatched), result)
        with self.assertRaises(ValidationError):
            self.handover(held["reservation_ref"])
        self.assertEqual(StockLedgerEntry.objects.count(), before_entries)
        self.assertEqual(StockReservation.objects.get().status, StockReservation.Status.ACTIVE)
        self.assertEqual(
            self.handover(held["reservation_ref"], event_id="HANDOVER-2")["status"],
            "HANDED_OVER",
        )

    def test_handover_requires_actor_and_cannot_ship_released_or_wrong_order(self):
        held = self.reserve()
        with self.assertRaises(ValidationError):
            self.handover(held["reservation_ref"], actor=None)
        self.handover_actor.is_active = False
        self.handover_actor.save(update_fields=["is_active"])
        with self.assertRaises(ValidationError):
            self.handover(held["reservation_ref"])
        self.handover_actor.is_active = True
        self.handover_actor.save(update_fields=["is_active"])
        self.assertFalse(InventoryCommandResult.objects.filter(event_id="HANDOVER-1").exists())
        self.assertEqual(
            self.handover(held["reservation_ref"], order_ref="OTHER-ORDER")["status"],
            "NOT_FOUND",
        )
        self.expire_hold()
        self.release(held["reservation_ref"])
        self.assertEqual(
            self.handover(held["reservation_ref"], event_id="HANDOVER-2")["status"],
            "STATE_CONFLICT",
        )

    def test_handover_rolls_back_all_lots_if_second_stock_write_fails(self):
        held = self.reserve()
        original = apply_stock_change
        calls = 0

        def fail_second(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise RuntimeError("Simulated ledger failure")
            return original(*args, **kwargs)

        with patch("inventory.reservations.apply_stock_change", side_effect=fail_second):
            with self.assertRaises(RuntimeError):
                self.handover(held["reservation_ref"])
        self.assertEqual(StockReservation.objects.get().status, StockReservation.Status.ACTIVE)
        self.assertFalse(InventoryCommandResult.objects.filter(event_id="HANDOVER-1").exists())
        self.assertEqual(
            list(StockPosition.objects.order_by("lot_id").values_list("physical", "reserved")),
            [(Decimal("2"), Decimal("2")), (Decimal("2"), Decimal("1"))],
        )


class ConcurrentReservationTests(TransactionTestCase):
    def setUp(self):
        location = StockLocation.objects.create(code="POINT-A", name="Điểm A")
        Store.objects.create(code="STORE-A", stock_location=location)
        unit = UnitOfMeasure.objects.create(code="EA", name="Cái")
        product = Product.objects.create(
            sku="SKU-A", name="Sản phẩm A", base_unit=unit, quantity_step=Decimal("1")
        )
        lot = StockLot.objects.create(product=product, receipt_line_ref="RECEIPT-1")
        apply_stock_change(
            location=location,
            lot=lot,
            physical_delta=Decimal("1"),
            system_actor="inventory.test",
            reason="Tồn cho kiểm tra cạnh tranh",
            reference="TEST-INITIAL",
        )

    def test_two_carts_competing_for_one_unit_never_oversell(self):
        barrier = Barrier(2)

        def submit(index):
            close_old_connections()
            try:
                barrier.wait(timeout=5)
                return reserve_cart(
                    source="sales",
                    event_id=f"EVENT-{index}",
                    order_ref=f"ORDER-{index}",
                    store_code="STORE-A",
                    stock_location_code="POINT-A",
                    lines=[CartLine(f"LINE-{index}", "SKU-A", Decimal("1"))],
                )["status"]
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as executor:
            statuses = list(executor.map(submit, (1, 2)))
        self.assertEqual(sorted(statuses), ["HELD", "INSUFFICIENT_STOCK"])
        position = StockPosition.objects.get()
        self.assertEqual(position.physical, Decimal("1"))
        self.assertEqual(position.reserved, Decimal("1"))
        self.assertEqual(StockReservation.objects.count(), 1)
