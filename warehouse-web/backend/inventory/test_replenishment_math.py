from decimal import Decimal
from unittest import TestCase

from .replenishment_math import calculate_store_shortfall


class ReplenishmentMathTests(TestCase):
    def setUp(self):
        self.args = {'daily_forecast': [Decimal('2.5'), Decimal('3'), Decimal('20')], 'lead_time_days': 2,
                     'safety_stock': Decimal('2'), 'available': Decimal('3'), 'confirmed_incoming': Decimal('1')}

    def test_shortfall_uses_only_lead_time_and_adds_incoming_once(self):
        result = calculate_store_shortfall(**self.args)
        self.assertEqual(result.lead_time_demand, Decimal('5.5'))
        self.assertEqual(result.reorder_point, Decimal('7.5'))
        self.assertEqual(result.inventory_position, Decimal('4'))
        self.assertEqual(result.shortfall, Decimal('3.5'))

    def test_equal_and_surplus_are_not_shortages(self):
        for incoming in ('4.5', '8'):
            with self.subTest(incoming=incoming):
                self.assertEqual(calculate_store_shortfall(**(self.args | {'confirmed_incoming': Decimal(incoming)})).shortfall, 0)

    def test_refuses_missing_config_or_unusable_forecast(self):
        for change in ({'lead_time_days': None}, {'lead_time_days': True}, {'lead_time_days': 4},
                       {'daily_forecast': None}, {'safety_stock': None}, {'available': Decimal('NaN')},
                       {'confirmed_incoming': Decimal('-1')}, {'daily_forecast': [Decimal(0), None]}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                calculate_store_shortfall(**(self.args | change))
