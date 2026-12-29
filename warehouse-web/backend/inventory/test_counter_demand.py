from datetime import date
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from .counter_demand import import_counter_demand
from .test_counter_integration import fixture


class CounterDemandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        fixture()

    def test_operational_forecast_snapshot(self):
        row = {'kind': 'sale', 'status': 'COMPLETED', 'sale_ref': 'S1', 'line_ref': 'L1', 'sku': 'COUNTER',
               'store_code': 'SHOP', 'quantity': '28', 'completed_at': '2026-11-03T17:15:00Z'}
        args = {'cutoff': date(2026, 12, 1), 'covered_from': date(2026, 11, 4),
                'covered_through': date(2026, 12, 1), 'snapshot_version': 'fixture-v1',
                'coverage': [{'sku':'COUNTER', 'store_code':'SHOP', 'location':'C-P1', 'source':'sales-counter',
                            'complete':True, 'from':'2026-11-04', 'through':'2026-12-01'}], 'pairs': [('COUNTER', 'SHOP')],
                'rows': [row, row, row | {'kind': 'return'}, row | {'status': 'CANCELLED'}]}
        with patch('inventory.counter_demand.business_date', return_value=date(2026, 12, 2)):
            for coverage in [None, [], [args['coverage'][0] | {'complete': False}],
                             [args['coverage'][0] | {'location': 'WRONG'}]]:
                with self.assertRaises(ValidationError):
                    import_counter_demand(**(args | {'coverage': coverage}))
            with self.assertRaises(ValidationError):
                import_counter_demand(**(args | {'rows': [row | {'completed_at': '2026-11-04T00:15:00'}]}))
            run, created = import_counter_demand(**args)
            from .counter_demand import verified_pos
            self.assertTrue(verified_pos(run.series.get()))
            self.assertTrue(created)
            self.assertEqual(import_counter_demand(**args), (run, False))
            with self.assertRaises(ValidationError):
                import_counter_demand(**(args | {'rows': [row | {'quantity': '29'}]}))
            with self.assertRaises(ValidationError):
                import_counter_demand(**(args | {'covered_from': date(2026, 11, 5)}))
            with self.assertRaises(ValidationError):
                import_counter_demand(**(args | {'snapshot_version': 'bad-sku', 'pairs': [('UNKNOWN', 'SHOP')], 'rows': []}))
            zero, _ = import_counter_demand(**(args | {'snapshot_version': 'complete-zero', 'rows': []}))
            self.assertEqual(zero.series.get().quantities, ['0.000000'] * 30)
        self.assertEqual(run.source_kind, 'operational')
        self.assertEqual(run.series.get().quantities, ['1.000000'] * 30)
        self.assertEqual(run.series.get().history_quantities, ['28.000000'] + ['0.000000'] * 27)
