from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO, StringIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from retail_analytics.forecast_baseline import DAILY_MEAN, WEEKDAY_MEAN, evaluate, forecast_series, read_series
from retail_analytics.m5_input import normalize_m5


CUTOFF = date(2026, 6, 7)


class ForecastBaselineTests(unittest.TestCase):
    def test_forecast_repeats_only_last_seven_observed_days(self):
        history = {CUTOFF - timedelta(days=6 - i): Decimal(i) for i in range(7)}
        history[CUTOFF + timedelta(days=1)] = Decimal('999')
        result = forecast_series(history, CUTOFF)
        self.assertEqual(len(result['days']), 30)
        self.assertEqual(result['days'][0], {'date': '2026-06-08', 'quantity': Decimal(0)})
        self.assertEqual(result['days'][-1], {'date': '2026-07-07', 'quantity': Decimal(1)})
        self.assertEqual(result['totals'], {7: 21, 14: 42, 30: 85})

    def test_complete_windows_metrics_and_missing_days(self):
        base = {CUTOFF + timedelta(days=i): Decimal('2' if i <= 0 else '3') for i in range(-6, 31)}
        missing_history = dict(base)
        del missing_history[CUTOFF]
        missing_actual = dict(base)
        del missing_actual[CUTOFF + timedelta(days=30)]
        result = evaluate({('SKU', 'A'): base, ('SKU', 'B'): missing_history,
                           ('SKU', 'C'): missing_actual}, [CUTOFF])
        self.assertEqual(result['daily_mae'], 1)
        self.assertEqual(result['daily_rmse'], 1)
        self.assertEqual(result['folds'][0], {'cutoff': '2026-06-07', 'evaluated': 1,
                                             'missing_history': 1, 'missing_actual': 1})
        self.assertEqual(result['horizons'][30], {'mae': 30, 'rmse': 30, 'wape': Decimal(1) / 3})

    def test_candidate_forecasts_use_only_four_complete_weeks_at_cutoff(self):
        observations = {
            CUTOFF + timedelta(days=i - 27): Decimal(i) for i in range(29)
        }
        observations[CUTOFF + timedelta(days=1)] = Decimal(999)
        weekday = forecast_series(observations, CUTOFF, model=WEEKDAY_MEAN)
        daily = forecast_series(observations, CUTOFF, model=DAILY_MEAN)
        self.assertEqual(weekday['totals'], {7: Decimal('94.5'), 14: 189, 30: 400})
        self.assertEqual([day['quantity'] for day in weekday['days'][:2]], [Decimal('10.5'), Decimal('11.5')])
        self.assertEqual(daily['totals'], {7: Decimal('94.5'), 14: 189, 30: 405})
        self.assertEqual({day['quantity'] for day in daily['days']}, {Decimal('13.5')})

    def test_comparison_excludes_short_history_for_all_models(self):
        complete = {CUTOFF + timedelta(days=i): Decimal(1) for i in range(-27, 31)}
        short = {day: value for day, value in complete.items() if day >= CUTOFF - timedelta(days=6)}
        series = {('SKU', 'A'): complete, ('SKU', 'B'): short}
        self.assertEqual(evaluate(series, [CUTOFF])['evaluated_series_windows'], 2)
        baseline = evaluate(series, [CUTOFF], minimum_history_days=28)
        self.assertEqual(baseline['evaluated_series_windows'], 1)
        self.assertEqual(baseline['folds'][0]['missing_history'], 1)
        for model in (DAILY_MEAN, WEEKDAY_MEAN):
            self.assertEqual(evaluate(series, [CUTOFF], model=model), baseline)

    def test_zero_actual_is_measured_without_wape_denominator(self):
        observations = {CUTOFF + timedelta(days=i): Decimal(i <= 0) for i in range(-6, 31)}
        result = evaluate({('SKU', 'A'): observations}, [CUTOFF])
        self.assertEqual(result['zero_actual_windows'], 1)
        self.assertEqual(result['horizons'][30], {'mae': 30, 'rmse': 30, 'wape': None})

    def test_csv_rejects_duplicate_and_invalid_quantity_not_observed_zero(self):
        header = 'sku_ref,store_ref,date,quantity_sold\n'
        observed = 'SKU,A,2026-06-07,0\n'
        self.assertEqual(read_series(StringIO(header + observed)), {('SKU', 'A'): {CUTOFF: 0}})
        for invalid in [observed + observed, 'SKU,A,2026-06-07,-1\n', 'SKU,A,2026-06-07,NaN\n']:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                read_series(StringIO(header + invalid))

    def test_m5_slice_joins_calendar_filters_series_and_preserves_zero(self):
        output = StringIO()
        with ZipFile(BytesIO(), 'w') as archive:
            archive.writestr('calendar.csv', 'date,d\n2026-06-07,d_1\n2026-06-08,d_2\n')
            archive.writestr('sales_train_evaluation.csv', 'item_id,store_id,dept_id,d_2,d_1\n'
                             'SKU,A,FOODS,2,0\nSKU,B,FOODS,8,7\nOTHER,A,HOBBIES,4,3\n')
            normalize_m5(archive, output, store='A', department='FOODS', start=CUTOFF,
                         end=CUTOFF + timedelta(days=1))
            with self.assertRaisesRegex(ValueError, 'calendar mapping'):
                normalize_m5(archive, StringIO(), store='A', department='FOODS', start=CUTOFF,
                             end=CUTOFF + timedelta(days=2))
        output.seek(0)
        self.assertEqual(read_series(output), {('SKU', 'A'): {CUTOFF: 0, CUTOFF + timedelta(days=1): 2}})

    def test_m5_multiple_stores_and_missing_pair(self):
        output = StringIO()
        failed_output = StringIO()
        with ZipFile(BytesIO(), 'w') as archive:
            archive.writestr('calendar.csv', 'date,d\n2026-06-07,d_1\n')
            archive.writestr('sales_train_evaluation.csv', 'item_id,store_id,dept_id,d_1\n'
                             'SKU,A,FOODS,2\nSKU,B,FOODS,5\nOTHER,A,HOBBIES,8\n')
            normalize_m5(archive, output, store=['A', 'B'], department=['FOODS'], start=CUTOFF, end=CUTOFF)
            with self.assertRaisesRegex(ValueError, r"No M5 series.*HOBBIES"):
                normalize_m5(archive, failed_output, store=['A', 'B'], department=['FOODS', 'HOBBIES'],
                             start=CUTOFF, end=CUTOFF)
        self.assertEqual(failed_output.getvalue(), '')
        output.seek(0)
        self.assertEqual(read_series(output), {('SKU', 'A'): {CUTOFF: 2}, ('SKU', 'B'): {CUTOFF: 5}})

    def test_m5_cli_keeps_existing_csv_on_failure_and_replaces_on_success(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            archive_path = folder / 'source.zip'
            output_path = folder / 'normalized.csv'
            with ZipFile(archive_path, 'w') as archive:
                archive.writestr('calendar.csv', 'date,d\n2026-06-07,d_1\n')
                archive.writestr('sales_train_evaluation.csv', 'item_id,store_id,dept_id,d_1\nSKU,A,FOODS,2\n')
            output_path.write_bytes(b'existing valid export\n')
            args = [sys.executable, '-m', 'retail_analytics.m5_input', str(archive_path), '--store', 'A',
                    '--department', 'FOODS', '--start', str(CUTOFF), '--end', str(CUTOFF),
                    '--output', str(output_path)]
            failed = subprocess.run([*args, '--store', 'B'], capture_output=True)
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn(b'No M5 series matched', failed.stderr)
            self.assertEqual(output_path.read_bytes(), b'existing valid export\n')
            self.assertEqual(set(folder.iterdir()), {archive_path, output_path})
            subprocess.run(args, check=True, capture_output=True)
            self.assertEqual(output_path.read_text(encoding='utf-8'), 'sku_ref,store_ref,date,quantity_sold\nSKU,A,2026-06-07,2\n')
