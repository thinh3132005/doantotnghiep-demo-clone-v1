"""Write a bounded M5 research slice in the normalized baseline CSV format."""

import argparse
import csv
import io
import shutil
import sys
from datetime import date
from itertools import product
from pathlib import Path, PurePosixPath
from tempfile import NamedTemporaryFile, SpooledTemporaryFile
from zipfile import BadZipFile, ZipFile


def _open_csv(archive, name):
    matches = [entry for entry in archive.namelist() if PurePosixPath(entry).name == name]
    if len(matches) != 1:
        raise ValueError(f'Expected one {name} in the archive.')
    return io.TextIOWrapper(archive.open(matches[0]), encoding='utf-8-sig', newline='')


def normalize_m5(archive, output, *, store, department, start, end):
    if end < start:
        raise ValueError('End date must be on or after start date.')
    stores = {store} if isinstance(store, str) else set(store)
    departments = {department} if isinstance(department, str) else set(department)
    requested_pairs = set(product(stores, departments))
    if not requested_pairs:
        raise ValueError('Select at least one store and department.')
    with _open_csv(archive, 'calendar.csv') as calendar:
        days = {}
        for row in csv.DictReader(calendar):
            day = date.fromisoformat(row['date'])
            if start <= day <= end:
                if day in days:
                    raise ValueError(f'Duplicate calendar date: {day}.')
                days[day] = row['d']
    if len(days) != (end - start).days + 1 or len(set(days.values())) != len(days):
        raise ValueError('Missing or ambiguous M5 calendar mapping.')
    with (
        _open_csv(archive, 'sales_train_evaluation.csv') as sales,
        SpooledTemporaryFile(max_size=1024 * 1024, mode='w+', encoding='utf-8', newline='') as staged,
    ):
        reader = csv.DictReader(sales)
        required = {'item_id', 'store_id', 'dept_id', *days.values()}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError('The requested dates or identifiers are not in the M5 labeled sales file.')
        writer = csv.writer(staged, lineterminator='\n')
        writer.writerow(('sku_ref', 'store_ref', 'date', 'quantity_sold'))
        day_columns = sorted(days.items())
        matched_pairs = set()
        for row in reader:
            pair = (row['store_id'], row['dept_id'])
            if pair not in requested_pairs:
                continue
            matched_pairs.add(pair)
            writer.writerows((row['item_id'], pair[0], day.isoformat(), row[column]) for day, column in day_columns)
        missing = requested_pairs - matched_pairs
        if missing:
            raise ValueError(f'No M5 series matched these store and department pairs: {sorted(missing)}.')
        staged.seek(0)
        shutil.copyfileobj(staged, output)


def _write_csv_file(archive, path, **selection):
    temporary = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', newline='', dir=path.parent,
                                prefix='.m5-', suffix='.tmp', delete=False) as output:
            temporary = Path(output.name)
            normalize_m5(archive, output, **selection)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--output', type=Path, help='Replace the CSV file only after successful normalization.')
    parser.add_argument('--store', action='append', required=True)
    parser.add_argument('--department', action='append', required=True)
    parser.add_argument('--start', type=date.fromisoformat, required=True)
    parser.add_argument('--end', type=date.fromisoformat, required=True)
    args = parser.parse_args()
    try:
        if args.output is not None and args.output.resolve() == args.archive.resolve():
            raise ValueError('Output CSV must differ from the source archive.')
        selection = dict(store=args.store, department=args.department, start=args.start, end=args.end)
        with ZipFile(args.archive) as archive:
            if args.output is None:
                normalize_m5(archive, sys.stdout, **selection)
            else:
                _write_csv_file(archive, args.output, **selection)
    except (BadZipFile, OSError, ValueError, KeyError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
