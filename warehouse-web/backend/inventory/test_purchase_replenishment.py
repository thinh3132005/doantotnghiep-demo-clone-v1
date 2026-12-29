from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from decimal import Decimal
from threading import Barrier

from django.contrib.auth import get_user_model
from django.db import close_old_connections, connection
from django.test import TestCase, TransactionTestCase
from django.core.exceptions import ValidationError
from django.utils import timezone

from access_audit.models import AuditEntry, StaffActionGrant, StaffLocationGrant, StaffProfile, StaffProfileGrant
from sales.models import Product, UnitOfMeasure

from .business_time import business_date
from .forecast_test_data import confirmed
from .demand_forecasts import MODEL_VERSION
from .ledger import apply_stock_change
from .models import (
    PurchaseOrder, PurchaseOrderLine, PurchaseOrderSendAttempt, PurchaseOrderSupplierResponse,
    DemandForecastRun, PurchaseReceipt, PurchaseReceiptLine, QCDecision, QCPart, QCPolicyVersion, ReplenishmentProposal,
    StockLedgerEntry, StockLocation, StockLot, StockPosition, StockTransfer, Store, StoreReplenishmentPolicy, Supplier,
    SupplierPriceVersion, TransferAllocation, TransferLine, TransferSourcePlan,
)
from .permissions import APPROVE_PO_ACTION, CREATE_PO_ACTION, VIEW_STOCK_ACTION
from .purchase_replenishment import configure_purchase_policy
from .purchasing import create_purchase_order
from .replenishment_preview import configure_store_replenishment
from .replenishment_proposals import CREATE, REVIEW, execute


class PurchaseScenario:
    def __init__(self):
        self.today = business_date()
        self.central = StockLocation.objects.create(code='BUY-C', name='Kho trung tâm thử', is_central=True)
        self.stores = [Store.objects.create(code=f'S-{code}', stock_location=StockLocation.objects.create(code=code, name=code))
                       for code in ('BUY-A', 'BUY-B')]
        self.unit = UnitOfMeasure.objects.create(code='EA', name='Đơn vị')
        self.clerk = self.user('purchase-planner', StaffProfile.POINT_OPERATIONS, CREATE)
        self.manager = self.user('purchase-reviewer', StaffProfile.MANAGEMENT, REVIEW)
        self.reader = self.user('purchase-reader', StaffProfile.POINT_OPERATIONS)
        self.supplier = Supplier.objects.create(code='BUY-SUP', name='Nhà cung cấp thử')

    def user(self, name, profile, *actions):
        user = get_user_model().objects.create_user(username=name)
        grant = StaffProfileGrant.objects.create(user=user, profile=profile)
        for action in (VIEW_STOCK_ACTION, *actions):
            StaffActionGrant.objects.create(profile_grant=grant, action_code=action)
        for location in [self.central, *(store.stock_location for store in self.stores)]:
            StaffLocationGrant.objects.create(user=user, location=location)
        return user

    def product(self, sku='BUY-SKU', *, forecast=True, purchase=True, central=8, planned=0):
        product = Product.objects.create(sku=sku, name=sku, base_unit=self.unit, quantity_step=Decimal('1'))
        QCPolicyVersion.objects.create(product=product, version=1, effective_from=self.today,
                                       expiry_mode='REQUIRED', min_remaining_days=1, created_by=self.manager)
        TransferSourcePlan.objects.create(source=self.central, product=product, effective_from=self.today,
                                          planned_demand=Decimal(planned), safety_stock=Decimal(2), reason='Kế hoạch thử',
                                          created_by=self.manager)
        if purchase:
            configure_purchase_policy(source=self.central, product=product, effective_from=self.today, lead_time_days=3,
                                      minimum_order='4', pack_multiple='2', reason='Cấu hình thử')
        for store in self.stores:
            configure_store_replenishment(store=store, product=product, effective_from=self.today,
                                          lead_time_days=2, safety_stock=Decimal('1'), reason='Cấu hình thử')
        if forecast:
            confirmed({
                'source': 'QA synthetic', 'source_version': sku, 'kind': 'synthetic', 'model': MODEL_VERSION,
                'forecast_as_of': self.today.isoformat(),
                'forecasts': [{'sku_ref': sku, 'store_ref': store.code, 'quality': 'READY', 'days': [
                    {'date': (self.today + timedelta(days=offset)).isoformat(), 'quantity': '2'}
                    for offset in range(1, 31)]} for store in self.stores],
            })
        self.lot(product, sku + '-OK', physical=central)
        return product

    def lot(self, product, code, *, physical=0, held=0, quarantine=0, expires=60, release=True, location=None):
        lot = StockLot.objects.create(product=product, supplier_lot_code=code, receipt_line_ref=code,
                                      expires_on=self.today + timedelta(days=expires) if expires is not None else None)
        if release:
            part = QCPart.objects.create(lot=lot, quantity=Decimal(max(1, physical - quarantine)), status='RELEASED',
                                         created_by=self.clerk)
            QCDecision.objects.create(part=part, outcome='RELEASE', policy=QCPolicyVersion.objects.get(product=product),
                                      policy_snapshot={}, decided_by=self.manager, reason='Fixture')
        if physical:
            apply_stock_change(location=location or self.central, lot=lot, physical_delta=Decimal(physical),
                               reserved_delta=Decimal(held), quarantined_delta=Decimal(quarantine),
                               system_actor='fixture', reason='Fixture', reference=code)
        return lot

    def po(self, product, code, qty, eta, *, received=0, approved=True):
        price, _ = SupplierPriceVersion.objects.get_or_create(supplier=self.supplier, product=product, version='FIXTURE',
                                                              defaults={'unit_price': 20, 'valid_from': self.today,
                                                                        'created_by': self.clerk})
        order = PurchaseOrder.objects.create(code=code, supplier=self.supplier, destination=self.central,
                                             created_by=self.clerk, requested_delivery_date=self.today)
        line = PurchaseOrderLine.objects.create(order=order, product=product, quantity=Decimal(qty), price_version=price, unit_price=20)
        if approved:
            order.status = 'APPROVED'; order.approved_by = self.manager; order.approved_at = timezone.now()
            order.save(update_fields=['status', 'approved_by', 'approved_at'])
        PurchaseOrderSupplierResponse.objects.create(order=order, recorded_by=self.clerk,
                                                     response_text='Lịch giao đã đối chiếu', expected_delivery_date=eta)
        if received:
            receipt = PurchaseReceipt.objects.create(code=code + '-PN', order=order, supplier_document_number=code,
                                                      supplier_document_date=self.today, received_by=self.clerk)
            lot = self.lot(product, code + '-LOT', physical=received, quarantine=received, release=False)
            PurchaseReceiptLine.objects.create(receipt=receipt, order_line=line, document_quantity=Decimal(received),
                                               received_quantity=Decimal(received), lot=lot)
        return order

    def price(self, product, buyer, supplier=None):
        return SupplierPriceVersion.objects.create(
            supplier=supplier or self.supplier, product=product, version='APPROVED',
            unit_price=20, valid_from=self.today - timedelta(days=1), status=SupplierPriceVersion.Status.APPROVED,
            created_by=buyer, approved_by=self.manager, approved_at=timezone.now(),
        )

    def accepted_proposal(self, product, quantity, **overrides):
        values = dict(
            source=self.central, product=product, kind=ReplenishmentProposal.Kind.PURCHASE,
            status=ReplenishmentProposal.Status.ACCEPTED, created_by=self.clerk, reviewed_by=self.manager,
            reviewed_at=timezone.now(), accepted={'quantity': str(quantity)},
            snapshot={'sku': product.sku, 'unit': product.base_unit.code, 'as_of': self.today.isoformat()},
        )
        from .purchase_replenishment import preview_purchase
        values['snapshot'] = preview_purchase(source=self.central, product=product, stores=self.stores)
        proposal = ReplenishmentProposal.objects.create(**(values | overrides))
        proposal.destinations.set(store.stock_location_id for store in self.stores)
        return proposal

    def transfer(self, product, code, quantity, received=0, offset=0, status='IN_TRANSIT', expires=60):
        store = self.stores[0]
        lot = self.lot(product, code + '-LOT', physical=received, location=store.stock_location, expires=expires)
        transfer = StockTransfer.objects.create(code=code, source=self.central, destination=store.stock_location,
                                                status=status, created_by=self.clerk, reason='Fixture',
                                                dispatched_at=timezone.now() + timedelta(days=offset)
                                                if status != 'APPROVED' else None)
        line = TransferLine.objects.create(transfer=transfer, product=product, quantity=Decimal(quantity))
        return TransferAllocation.objects.create(line=line, lot=lot, quantity=Decimal(quantity), received=Decimal(received))


class PurchaseReplenishmentTests(TestCase):
    url = '/api/inventory/replenishment/proposals/?kind=PURCHASE'

    def setUp(self):
        self.case = PurchaseScenario()
        self.product = self.case.product()
        self.client.force_login(self.case.clerk)

    def preview(self, product=None):
        response = self.client.get(self.url + '&preview=1&sku=' + (product or self.product).sku)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()

    def command(self, action, key, **data):
        return self.client.post(self.url, {'action': action, 'event_id': key, 'data': data},
                                content_type='application/json')

    def create(self, key='CREATE'):
        response = self.command('create', key, sku=self.product.sku)
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()['id']

    def test_enough_multiple_stores_and_shortage_rounding(self):
        enough = self.case.product('ENOUGH', central=30)
        self.assertEqual(self.preview(enough)['status'], 'NO_SHORTAGE')
        self.assertEqual(self.command('create', 'NO', sku=enough.sku).status_code, 400)
        result = self.preview()
        self.assertEqual([row['store'] for row in result['basis']], ['S-BUY-A', 'S-BUY-B'])
        self.assertEqual({k: Decimal(v) for k, v in result['calculation'].items()},
                         {'store_shortfall': 22, 'allocated': 6, 'after_allocation': 16,
                          'central_safety_gap': 0, 'confirmed_po': 0, 'shortage': 16, 'proposed': 16})
        self.case.po(self.product, 'PO-IN', 13, self.case.today, received=0)
        self.assertEqual(Decimal(self.preview()['calculation']['proposed']), 4)

    def test_in_window_po_and_transfer_are_counted_once(self):
        po = self.case.po(self.product, 'TIMELY', 6, self.case.today + timedelta(days=2), received=2)
        PurchaseOrderSupplierResponse.objects.create(order=po, recorded_by=self.case.clerk,
                                                     response_text='Lịch mới', expected_delivery_date=self.case.today + timedelta(days=3))
        self.case.po(self.product, 'LATE', 30, self.case.today + timedelta(days=4))
        self.case.po(self.product, 'UNCONFIRMED', 25, None)
        self.case.po(self.product, 'DRAFT', 20, self.case.today, approved=False)
        self.case.po(self.product, 'OVERDUE-PO', 15, self.case.today - timedelta(days=1))
        self.case.po(self.product, 'FILLED', 2, self.case.today, received=2)
        self.case.supplier.is_active = False
        self.case.supplier.save(update_fields=['is_active'])
        self.case.transfer(self.product, 'ARRIVING', 4, received=1, status='PARTIAL')
        self.case.transfer(self.product, 'OVERDUE', 5, offset=-3)
        self.case.transfer(self.product, 'SHORT-LIFE', 5, expires=1)
        result = self.preview()
        self.assertEqual([(r['code'], r['counted']) for r in result['orders']],
                         [('TIMELY', True), ('LATE', False), ('UNCONFIRMED', False), ('OVERDUE-PO', False)])
        store = result['basis'][0]
        self.assertEqual(Decimal(store['calculation']['available']), 1)
        self.assertEqual(Decimal(store['calculation']['confirmed_incoming']), 3)
        self.assertEqual([row['counted'] for row in store['transfer_commitments']], [True, False, False])
        self.assertEqual(store['transfer_commitments'][0]['estimated_arrival'], str(self.case.today + timedelta(days=2)))
        self.assertEqual(Decimal(result['calculation']['confirmed_po']), 4)
        self.assertEqual(Decimal(result['calculation']['proposed']), 8)

    def test_approved_proposal_allocates_to_po_lines_and_counts_only_confirmed_po(self):
        proposal_id = self.create()
        self.client.force_login(self.case.manager)
        self.assertEqual(self.command('accept', 'REVIEW-PO', id=proposal_id, quantity='8', reason='Chấp nhận').status_code, 200)
        buyer = self.case.user('po-buyer', StaffProfile.PURCHASING, CREATE_PO_ACTION)
        approver = self.case.user('po-approver', StaffProfile.MANAGEMENT, APPROVE_PO_ACTION)
        price = self.case.price(self.product, buyer)
        self.client.force_login(buyer)
        line = {'sku': self.product.sku, 'price_version_id': price.pk, 'purchase_proposal_id': proposal_id}
        po_url = '/api/inventory/purchase-orders/'
        def post(code, quantity):
            return self.client.post(po_url, {
                'code': code, 'supplier_code': self.case.supplier.code, 'reason': 'Mua bổ sung',
                'lines': [line | {'quantity': quantity}],
            }, content_type='application/json')

        stock_count = StockLedgerEntry.objects.count()
        first = post('LINK-1', '3')
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(first.json()['lines'][0]['purchase_proposal_id'], proposal_id)
        self.assertEqual(post('LINK-2', '6').status_code, 400)
        self.assertEqual(post('LINK-2', '5').status_code, 201)
        self.assertEqual(post('LINK-3', '1').status_code, 400)
        self.assertEqual(Decimal(self.preview()['calculation']['confirmed_po']), 0)
        allocation = self.client.get(self.url + f'&id={proposal_id}').json()['purchase_allocation']
        self.assertEqual([Decimal(allocation[key]) for key in ('approved', 'allocated', 'remaining', 'draft')], [8, 8, 0, 8])
        self.assertEqual([row['code'] for row in allocation['lines']], ['LINK-1', 'LINK-2'])
        self.assertEqual(AuditEntry.objects.filter(action='inventory.replenishment.allocated_to_po').count(), 2)

        self.case.supplier.is_active = False
        self.case.supplier.save(update_fields=['is_active'])
        self.assertIsNone(self.client.get('/api/inventory/suppliers/', {'context': 'po', 'q': self.case.supplier.code}).json()['exact'])
        self.client.force_login(approver)
        self.assertEqual(self.client.post(po_url + 'LINK-1/approve/', {'reason': 'Duyệt PO'},
                                          content_type='application/json').status_code, 200)
        order = PurchaseOrder.objects.get(code='LINK-1')
        PurchaseOrderSupplierResponse.objects.create(order=order, recorded_by=buyer, response_text='Xác nhận thử',
                                                     expected_delivery_date=self.case.today)
        self.assertEqual(Decimal(self.preview()['calculation']['confirmed_po']), 3)
        self.assertEqual(StockLedgerEntry.objects.count(), stock_count)
        self.assertFalse(PurchaseOrderSendAttempt.objects.exists())

    def test_planning_remainder_is_flagged_without_treating_it_as_supplier_terms(self):
        item = self.create()
        self.client.force_login(self.case.manager)
        self.assertEqual(self.command('accept', 'ACCEPT-8', id=item, quantity='8', reason='Duyệt thử').status_code, 200)
        buyer = self.case.user('split-planning-po', StaffProfile.PURCHASING, CREATE_PO_ACTION)
        price = self.case.price(self.product, buyer)
        def create(code, quantity):
            return create_purchase_order(
                actor=buyer, code=code, supplier_code=self.case.supplier.code, reason='Mua thử',
                lines=[{'sku': self.product.sku, 'quantity': quantity, 'price_version_id': price.pk,
                        'purchase_proposal_id': item}],
            )
        create('PLAN-SPLIT', '1')
        self.client.force_login(buyer)
        allocation = self.client.get(self.url + f'&id={item}').json()['purchase_allocation']
        self.assertIn('bội đóng gói lập kế hoạch', allocation['planning_note'])
        create('PLAN-SPLIT-2', '4')
        allocation = self.client.get(self.url + f'&id={item}').json()['purchase_allocation']
        self.assertEqual(Decimal(allocation['remaining']), 3)
        self.assertIn('MOQ lập kế hoạch', allocation['planning_note'])
        create('PLAN-REMAINDER', '3')
        allocation = self.client.get(self.url + f'&id={item}').json()['purchase_allocation']
        self.assertEqual(Decimal(allocation['remaining']), 0)
        self.assertIsNone(allocation['planning_note'])

    def test_expired_approved_basis_blocks_reuse_without_releasing_old_po(self):
        snapshot = self.preview()
        for row in snapshot['basis']:
            row['forecast']['window_start'] = (self.case.today - timedelta(days=5)).isoformat()
            row['forecast']['window_end'] = (self.case.today - timedelta(days=1)).isoformat()
        proposal = self.case.accepted_proposal(self.product, 8, snapshot=snapshot)
        buyer = self.case.user('expired-basis-buyer', StaffProfile.PURCHASING, CREATE_PO_ACTION)
        price = self.case.price(self.product, buyer)
        self.client.force_login(buyer)
        self.assertTrue(self.client.get(self.url + f'&id={proposal.pk}').json()['purchase_allocation']['needs_verification'])
        with self.assertRaisesMessage(ValidationError, 'Cần xác minh lại căn cứ'):
            create_purchase_order(
                actor=buyer, code='EXPIRED-PO', supplier_code=self.case.supplier.code, reason='Mua thử',
                lines=[{'sku': self.product.sku, 'quantity': '4', 'price_version_id': price.pk,
                        'purchase_proposal_id': proposal.pk}],
            )
        self.client.force_login(self.case.clerk)
        self.assertEqual(self.preview()['status'], 'READY')
        self.create('INDEPENDENT-WINDOW')

    def test_overlapping_approval_blocks_then_allows_after_conflicting_pending_rejected(self):
        original = self.create()
        snapshot = deepcopy(ReplenishmentProposal.objects.get(pk=original).snapshot)
        # Existing overlapping records can predate this guard.
        duplicate = self.case.accepted_proposal(self.product, 8, snapshot=snapshot,
                                               status=ReplenishmentProposal.Status.PENDING, accepted={})
        self.client.force_login(self.case.manager)
        response = self.command('accept', 'CONFLICTING-REVIEW', id=duplicate.pk, quantity='8', reason='Duyệt thử')
        self.assertEqual(response.status_code, 409)
        self.assertIn(f'#{original}:', response.json()['changes'][0])
        self.assertEqual(self.command('reject', 'DECLINE-OLD', id=original, reason='Đóng đề xuất trùng').status_code, 200)
        self.assertEqual(self.command('accept', 'REVIEW-AFTER-DECLINE', id=duplicate.pk, quantity='8',
                                      reason='Duyệt đề xuất còn lại').status_code, 200)

    def test_same_sku_with_independent_store_scope_can_create(self):
        second_clerk = self.case.user('independent-store', StaffProfile.POINT_OPERATIONS, CREATE)
        StaffLocationGrant.objects.filter(user=self.case.clerk, location=self.case.stores[1].stock_location).delete()
        StaffLocationGrant.objects.filter(user=second_clerk, location=self.case.stores[0].stock_location).delete()
        first = self.create('FIRST-STORE')
        self.client.force_login(second_clerk)
        self.assertEqual(self.preview()['status'], 'READY')
        second = self.create('SECOND-STORE')
        self.assertNotEqual(first, second)

    def test_draft_and_partial_receipt_keep_conflict_until_order_fully_received(self):
        original = self.create()
        self.client.force_login(self.case.manager)
        self.assertEqual(self.command('accept', 'RECEIPT-ACCEPT', id=original, quantity='4', reason='Duyệt thử').status_code, 200)
        order = self.case.po(self.product, 'LINK-FULFILL', 4, None, approved=False)
        line = order.lines.get()
        PurchaseOrderLine.objects.filter(pk=line.pk).update(purchase_proposal_id=original)
        self.assertEqual(self.preview()['status'], 'BLOCKED')
        order.status = PurchaseOrder.Status.APPROVED
        order.approved_at = timezone.now()
        order.approved_by = self.case.manager
        order.save(update_fields=['status', 'approved_at', 'approved_by'])
        for index in range(2):
            receipt = PurchaseReceipt.objects.create(code=f'LINK-PN-{index}', order=order, supplier_document_number=f'DOC-{index}',
                                                      supplier_document_date=self.case.today, received_by=self.case.clerk)
            PurchaseReceiptLine.objects.create(receipt=receipt, order_line=line, document_quantity=Decimal('2'),
                                               received_quantity=Decimal('2'), lot=self.case.lot(self.product, f'LINK-LOT-{index}'))
            self.assertEqual(self.preview()['status'], 'BLOCKED' if index == 0 else 'READY')
            allocation = self.client.get(self.url + f'&id={original}').json()['purchase_allocation']
            self.assertEqual(Decimal(allocation['received']), 2 * (index + 1))
            self.assertEqual(Decimal(allocation['remaining']), 0)

    def test_link_rejects_wrong_scope_status_sku_and_unit(self):
        buyer = self.case.user('scoped-buyer', StaffProfile.PURCHASING, CREATE_PO_ACTION)
        price = self.case.price(self.product, buyer)
        def create(proposal, code):
            return create_purchase_order(
                actor=buyer, code=code, supplier_code=self.case.supplier.code, reason='Mua thử',
                lines=[{'sku': self.product.sku, 'quantity': '1', 'price_version_id': price.pk,
                        'purchase_proposal_id': proposal.pk}],
            )
        pending = self.case.accepted_proposal(self.product, 2, status=ReplenishmentProposal.Status.PENDING)
        with self.assertRaises(ValidationError):
            create(pending, 'PO-PENDING')
        other = self.case.product('OTHER-LINK-SKU', forecast=False)
        with self.assertRaises(ValidationError):
            create(self.case.accepted_proposal(other, 2), 'PO-OTHER')
        changed_unit = self.case.accepted_proposal(self.product, 2, snapshot={'unit': 'BOX'})
        with self.assertRaises(ValidationError):
            create(changed_unit, 'PO-UNIT')
        wrong_location = self.case.accepted_proposal(self.product, 2, source=self.case.stores[0].stock_location)
        with self.assertRaises(PermissionError):
            create(wrong_location, 'PO-LOCATION')
        StaffLocationGrant.objects.filter(user=buyer, location=self.case.stores[0].stock_location).delete()
        with self.assertRaises(PermissionError):
            create(self.case.accepted_proposal(self.product, 2), 'PO-SCOPE')
        self.assertFalse(PurchaseOrder.objects.exists())

    def test_held_quarantined_short_life_and_safety(self):
        self.case.lot(self.product, 'HELD-QC', physical=9, held=2, quarantine=3)
        self.case.lot(self.product, 'SHORT', physical=7, expires=4)
        self.case.lot(self.product, 'UNCHECKED', physical=40, release=False)
        self.case.lot(self.product, 'UNKNOWN-EXPIRY', physical=5, expires=None,
                      location=self.case.stores[0].stock_location)
        result = self.preview()
        self.assertEqual(Decimal(result['source']['calculation']['eligible_available']), 12)
        self.assertEqual(Decimal(result['source']['stock']['reserved']), 2)
        self.assertEqual(Decimal(result['calculation']['allocated']), 10)
        self.assertEqual(Decimal(result['basis'][0]['calculation']['available']), 0)
        no_stock = self.case.product('EMPTY-CENTRAL', central=0)
        self.assertEqual(Decimal(self.preview(no_stock)['calculation']['central_safety_gap']), 2)

    def test_unresolved_central_plan_blocks_only_affected_sku_and_keeps_preview(self):
        blocked = self.case.product('UNKNOWN-PLAN', planned=3)
        result = self.preview(blocked)
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertFalse(result['can_create'])
        self.assertEqual(Decimal(result['calculation']['allocated']), 3)
        self.assertTrue(result['blockers'])
        response = self.command('create', 'BLOCKED', sku=blocked.sku)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.command('create', 'BLOCKED', sku=blocked.sku).json(), response.json())
        audit = AuditEntry.objects.get(action='inventory.purchase_replenishment.blocked')
        self.assertEqual(audit.after_state['calculation'], result['calculation'])
        self.assertEqual(audit.after_state['blockers'], response.json()['blockers'])
        self.assertEqual(self.preview()['status'], 'READY')
        allocation = self.client.get('/api/inventory/replenishment/allocation-preview/', {'sku': blocked.sku}).json()
        self.assertEqual(Decimal(allocation['source']['calculation']['protected']), 5)

    def test_missing_inputs_and_unshipped_commitment(self):
        for product in (self.case.product('NO-POLICY', purchase=False), self.case.product('NO-FORECAST', forecast=False)):
            self.assertEqual(self.preview(product)['status'], 'BLOCKED')
            self.assertEqual(self.command('create', product.sku, sku=product.sku).status_code, 409)
        self.case.transfer(self.product, 'NOT-SHIPPED', 4, status='APPROVED')
        self.assertEqual(self.preview()['status'], 'BLOCKED')
        self.assertFalse(ReplenishmentProposal.objects.exists())

    def test_synthetic_source_and_short_horizon_are_not_used(self):
        DemandForecastRun.objects.filter(source_version=self.product.sku).update(source_kind='synthetic')
        preview = self.preview()
        self.assertEqual(preview['status'], 'BLOCKED')
        self.assertEqual(preview['basis'][0]['status'], 'MISSING_FORECAST')
        self.assertIsNone(preview['basis'][0]['forecast'])
        self.assertEqual(self.command('create', 'wrong-source', sku=self.product.sku).status_code, 409)
        self.assertFalse(ReplenishmentProposal.objects.exists())
        DemandForecastRun.objects.filter(source_version=self.product.sku).update(source_kind='operational')
        configure_store_replenishment(
            store=self.case.stores[0], product=self.product, effective_from=self.case.today - timedelta(days=1),
            lead_time_days=30, safety_stock=Decimal('1'), reason='Fixture',
        )
        StoreReplenishmentPolicy.objects.filter(store=self.case.stores[0], effective_from=self.case.today).delete()
        preview = self.preview()
        self.assertEqual(preview['status'], 'BLOCKED')
        self.assertEqual(preview['basis'][0]['status'], 'INSUFFICIENT_FORECAST_COVERAGE')

    def test_actions_scope_idempotency_and_no_stock_or_po_side_effect(self):
        other = self.case.product('INDEPENDENT-SKU')
        original_stock = list(StockPosition.objects.order_by('pk').values())
        original_ledger = StockLedgerEntry.objects.count()
        item = self.create()
        self.assertEqual(self.create(), item)
        self.assertEqual(self.command('create', 'DUPLICATE', sku=self.product.sku).status_code, 409)
        self.assertEqual(self.command('accept', 'SELF', id=item, reason='Không được tự duyệt').status_code, 403)
        self.client.force_login(self.case.reader)
        self.assertFalse(self.client.get(self.url + f'&id={item}').json()['can_review'])
        self.assertEqual(self.command('accept', 'NO-RIGHT', id=item, reason='Chưa có quyền').status_code, 403)
        StaffLocationGrant.objects.filter(user=self.case.reader, location=self.case.stores[0].stock_location).delete()
        self.assertEqual(self.client.get(self.url + f'&id={item}').status_code, 404)
        self.assertEqual(self.client.get(self.url).json()['results'], [])
        self.assertEqual(self.client.get('/api/inventory/replenishment/proposals/').json()['results'], [])
        self.client.force_login(self.case.manager)
        for invalid in ('2', '5', '18'):
            self.assertEqual(self.command('accept', 'BAD', id=item, quantity=invalid, reason='Sai điều kiện').status_code, 400)
        decision = {'id': item, 'quantity': '12', 'reason': 'Duyệt mua một phần'}
        accepted = self.command('accept', 'ACCEPT', **decision)
        self.assertEqual(accepted.status_code, 200, accepted.content)
        self.assertEqual(self.command('accept', 'ACCEPT', **decision).json(), accepted.json())
        detail = self.client.get(self.url + f'&id={item}').json()
        self.assertEqual((detail['status'], detail['accepted'], detail['reviewed_by']), ('ACCEPTED', {'quantity': '12'}, self.case.manager.username))
        self.assertIn('policy', detail['snapshot'])
        self.assertIn('basis', detail['snapshot'])
        self.assertEqual(self.command('draft', 'NO-PO', id=item).status_code, 400)
        self.client.force_login(self.case.clerk)
        preview = self.preview()
        self.assertIn(f'#{item}:', preview['blockers'][0])
        self.assertEqual(self.command('create', 'ACTIVE-DUPLICATE', sku=self.product.sku).status_code, 409)
        second = self.command('create', 'CREATE-2', sku=other.sku).json()['id']
        self.client.force_login(self.case.manager)
        self.assertEqual(self.command('reject', 'DECLINE', id=second, reason='Tạm hoãn').status_code, 200)
        self.assertEqual(ReplenishmentProposal.objects.get(pk=second).status, 'REJECTED')
        self.assertEqual(AuditEntry.objects.filter(action='inventory.replenishment.decided').count(), 2)
        self.assertEqual(list(StockPosition.objects.order_by('pk').values()), original_stock)
        self.assertEqual(StockLedgerEntry.objects.count(), original_ledger)
        self.assertFalse(PurchaseOrder.objects.exists())
        self.assertFalse(PurchaseOrderSendAttempt.objects.exists())

    def test_changes_detected_before_approval_and_revision_keeps_history(self):
        item = self.create()
        self.case.po(self.product, 'PO-CHANGED', 3, self.case.today)
        self.client.force_login(self.case.manager)
        stale = self.command('accept', 'STALE', id=item, reason='Căn cứ đã đổi')
        self.assertEqual(stale.status_code, 409)
        self.assertIn('PO đang về hoặc phản hồi nhà cung cấp', stale.json()['changes'])
        self.client.force_login(self.case.clerk)
        refreshed = self.command('refresh', 'REFRESH', id=item)
        self.assertEqual(refreshed.status_code, 200, refreshed.content)
        revision = ReplenishmentProposal.objects.get(pk=refreshed.json()['id'])
        self.assertEqual(revision.previous_id, item)
        self.assertEqual(revision.previous.status, 'SUPERSEDED')
        self.client.force_login(self.case.manager)
        self.assertEqual(self.command('accept', 'NEW', id=revision.pk, reason='Đã kiểm tra căn cứ mới').status_code, 200)


class ConcurrentPurchaseAllocationTests(TransactionTestCase):
    def test_concurrent_proposal_creation_serializes_overlap_check(self):
        scenario = PurchaseScenario()
        product = scenario.product()
        alternate = scenario.user('concurrent-planner', StaffProfile.POINT_OPERATIONS, CREATE)
        ready = Barrier(2, timeout=15)

        def create(actor):
            close_old_connections()
            try:
                ready.wait()
                return execute(actor=actor, action='create', event_id='CREATE-OVERLAP', data={'sku': product.sku},
                               kind=ReplenishmentProposal.Kind.PURCHASE)
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = [workers.submit(create, user) for user in (scenario.clerk, alternate)]
            first, second = sorted((result.result() for result in results), key=lambda result: result.get('blocked', False))
        self.assertIn('id', first)
        self.assertTrue(second['blocked'])
        self.assertIn(f"#{first['id']}:", second['blockers'][0])
        self.assertEqual(ReplenishmentProposal.objects.count(), 1)

    def test_two_suppliers_cannot_consume_same_remaining_quantity(self):
        scenario = PurchaseScenario()
        product = scenario.product()
        proposal = scenario.accepted_proposal(product, 4)
        buyer = scenario.user('concurrent-po-buyer', StaffProfile.PURCHASING, CREATE_PO_ACTION)
        alternate = Supplier.objects.create(code='BUY-ALT', name='Nhà cung cấp thứ hai')
        prices = [scenario.price(product, buyer), scenario.price(product, buyer, alternate)]
        ready = Barrier(2, timeout=15)

        def allocate(code, price):
            close_old_connections()
            try:
                ready.wait()
                try:
                    create_purchase_order(
                        actor=buyer, code=code, supplier_code=price.supplier.code, reason='Cấp PO đồng thời',
                        lines=[{'sku': product.sku, 'quantity': '4', 'price_version_id': price.pk,
                                'purchase_proposal_id': proposal.pk}],
                    )
                except ValidationError as error:
                    return error.messages[0]
                return 'created'
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=2) as workers:
            results = [workers.submit(allocate, f'CONCURRENT-{index}', price) for index, price in enumerate(prices)]
            self.assertCountEqual([result.result() for result in results],
                                  ['created', 'Lượng dòng PO vượt lượng còn lại của đề xuất mua.'])
        self.assertEqual(proposal.purchase_order_lines.count(), 1)
        self.assertEqual(AuditEntry.objects.filter(action='inventory.replenishment.allocated_to_po').count(), 1)
