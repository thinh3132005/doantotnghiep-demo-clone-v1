"""Daily demand forecasts and time-ordered evaluation."""

import argparse
import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation


HORIZONS = (7, 14, 30)
MODEL_VERSION = 'weekly-naive-v1'
DAILY_MEAN = 'daily-mean-28d-v1'
WEEKDAY_MEAN = 'weekday-mean-4w-v1'
MODEL_HISTORY_DAYS = {MODEL_VERSION: 7, DAILY_MEAN: 28, WEEKDAY_MEAN: 28}


def read_series(file):
    """Read normalized daily observations; missing dates remain missing."""
    reader = csv.DictReader(file)
    required = {'sku_ref', 'store_ref', 'date', 'quantity_sold'}
    if not required.issubset(reader.fieldnames or ()):
        raise ValueError('CSV cần các cột sku_ref, store_ref, date, quantity_sold.')
    series = defaultdict(dict)
    for row in reader:
        try:
            key = tuple(row[name].strip() for name in ('sku_ref', 'store_ref'))
            day = date.fromisoformat(row['date'])
            quantity = Decimal(row['quantity_sold'])
            if not all(key) or not quantity.is_finite() or quantity < 0:
                raise ValueError
        except (AttributeError, InvalidOperation, TypeError, ValueError) as error:
            raise ValueError(f'Dòng {reader.line_num}: mã, ngày hoặc lượng bán không hợp lệ.') from error
        if day in series[key]:
            raise ValueError(f'Dòng {reader.line_num}: trùng SKU–cửa hàng–ngày.')
        series[key][day] = quantity
    if not series:
        raise ValueError('CSV không có quan sát.')
    return dict(series)


def _history_dates(cutoff, days):
    return [cutoff - timedelta(days=offset) for offset in range(days - 1, -1, -1)]


def forecast_series(observations, cutoff, *, model=MODEL_VERSION):
    history_days = _history_dates(cutoff, MODEL_HISTORY_DAYS[model])
    if any(day not in observations for day in history_days):
        return {'quality': 'INSUFFICIENT_RECENT_HISTORY', 'days': [], 'totals': None}
    history = [observations[day] for day in history_days]
    if model == MODEL_VERSION:
        pattern = history
    elif model == DAILY_MEAN:
        pattern = [sum(history, Decimal(0)) / len(history)]
    else:
        weeks = len(history) // 7
        pattern = [sum(history[weekday::7], Decimal(0)) / weeks for weekday in range(7)]
    forecast = [pattern[offset % len(pattern)] for offset in range(30)]
    return {'quality': 'READY', 'days': [
        {'date': (cutoff + timedelta(days=offset)).isoformat(), 'quantity': quantity}
        for offset, quantity in enumerate(forecast, start=1)
    ], 'totals': {days: sum(forecast[:days], Decimal(0)) for days in HORIZONS}}


def evaluate(series, cutoffs, *, model=MODEL_VERSION, minimum_history_days=0):
    """Use common complete 30-day windows for all reported horizons."""
    history_length = max(minimum_history_days, MODEL_HISTORY_DAYS[model])
    totals = {days: {'absolute_error': Decimal(0), 'squared_error': Decimal(0), 'actual': Decimal(0)}
              for days in HORIZONS}
    folds = []
    evaluated = 0
    daily_error = Decimal(0)
    daily_squared_error = Decimal(0)
    zero_actual = 0
    for cutoff in sorted(set(cutoffs)):
        results = {'cutoff': cutoff.isoformat(), 'evaluated': 0, 'missing_history': 0, 'missing_actual': 0}
        history_dates = _history_dates(cutoff, history_length)
        future_dates = [cutoff + timedelta(days=day) for day in range(1, 31)]
        for observations in series.values():
            if any(day not in observations for day in history_dates):
                results['missing_history'] += 1
                continue
            if any(day not in observations for day in future_dates):
                results['missing_actual'] += 1
                continue
            prediction = forecast_series(observations, cutoff, model=model)
            actual = [observations[day] for day in future_dates]
            evaluated += 1
            results['evaluated'] += 1
            for observed, day in zip(actual, prediction['days'], strict=True):
                error = observed - day['quantity']
                daily_error += abs(error)
                daily_squared_error += error * error
            zero_actual += not any(actual)
            for days, metric in totals.items():
                demand = sum(actual[:days], Decimal(0))
                error = demand - prediction['totals'][days]
                metric['actual'] += demand
                metric['absolute_error'] += abs(error)
                metric['squared_error'] += error * error
        folds.append(results)
    return {'folds': folds, 'evaluated_series_windows': evaluated, 'zero_actual_windows': zero_actual,
            'daily_mae': daily_error / (30 * evaluated) if evaluated else None,
            'daily_rmse': (daily_squared_error / (30 * evaluated)).sqrt() if evaluated else None,
            'horizons': {days: {
                'mae': metric['absolute_error'] / evaluated if evaluated else None,
                'rmse': (metric['squared_error'] / evaluated).sqrt() if evaluated else None,
                'wape': metric['absolute_error'] / metric['actual'] if metric['actual'] else None,
            } for days, metric in totals.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv')
    parser.add_argument('--source', required=True)
    parser.add_argument('--source-version', required=True)
    parser.add_argument('--kind', choices=('synthetic', 'public_research'), required=True)
    parser.add_argument('--cutoff', type=date.fromisoformat, action='append', default=[])
    models = parser.add_mutually_exclusive_group()
    models.add_argument('--model', choices=MODEL_HISTORY_DAYS, default=MODEL_VERSION)
    models.add_argument('--compare', action='store_true',
                        help='Compare all models on the same eligible series and cutoffs.')
    parser.add_argument('--forecast-as-of', type=date.fromisoformat,
                        help='Include 30 daily predictions per SKU and store from this cutoff.')
    args = parser.parse_args()
    if not args.cutoff and (args.forecast_as_of is None or args.compare):
        parser.error('Provide --cutoff for evaluation, or --forecast-as-of for forecast-only output.')
    try:
        with open(args.csv, encoding='utf-8-sig', newline='') as file:
            series = read_series(file)
        if args.compare:
            common_history = max(MODEL_HISTORY_DAYS.values())
            results = {
                'common_history_days': common_history,
                'models': {model: evaluate(series, args.cutoff, model=model, minimum_history_days=common_history)
                           for model in MODEL_HISTORY_DAYS},
            }
        else:
            results = {'model': args.model}
            if args.cutoff:
                results.update(evaluate(series, args.cutoff, model=args.model))
        if args.forecast_as_of:
            results['forecast_as_of'] = args.forecast_as_of.isoformat()
            selected_models = MODEL_HISTORY_DAYS if args.compare else (args.model,)
            for model in selected_models:
                output = results['models'][model] if args.compare else results
                output['forecasts'] = [
                    {'sku_ref': sku, 'store_ref': store,
                     **forecast_series(observations, args.forecast_as_of, model=model)}
                    for (sku, store), observations in sorted(series.items())
                ]
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps({'source': args.source, 'source_version': args.source_version,
                      'kind': args.kind, **results}, default=str, indent=2))


if __name__ == '__main__':
    main()
