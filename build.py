"""Build the border-truck scorecard from a locked public BTS snapshot."""

import argparse
import csv
from datetime import datetime
from hashlib import sha256
from html import escape
import io
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
INPUT = ROOT / 'data/crossings.csv'
LOCK = ROOT / 'data/source-lock.json'
BORDERS = ('Canada', 'Mexico')
YEARS = range(2019, 2026)
SOURCE_FIELDS = ('border', 'port_code', 'port_name', 'state', 'date', 'measure', 'value')
FIELDS = ('border', 'code', 'name', 'state', 'month', 'trucks')
LIMIT = 20_000
MAX_BYTES = 3_000_000
URL = 'https://data.bts.gov/resource/keg4-3bc2.csv?' + urlencode({
    '$select': ','.join(SOURCE_FIELDS),
    '$where': "measure = 'Trucks' AND date >= '2019-01-01T00:00:00' AND date < '2026-01-01T00:00:00'",
    '$order': 'border,port_code,date',
    '$limit': LIMIT,
})
MONTHS = {f'{year}-{month:02}' for year in YEARS for month in range(1, 13)}


def validate(records):
    seen, coverage, labels = set(), set(), {}
    for border, code, name, state, month, trucks in records:
        if border not in BORDERS or month not in MONTHS:
            raise ValueError('out of scope border or month')
        if not re.fullmatch(r'[0-9]{4}', code) or not name or not state or trucks < 0:
            raise ValueError(f'invalid reporting code, label or count for {border}/{code}/{month}')
        key = border, code, month
        if key in seen:
            raise ValueError(f'duplicate port-month: {key}')
        seen.add(key)
        coverage.add((border, month))
        if labels.setdefault((border, code), (name, state)) != (name, state):
            raise ValueError(f'reporting code has conflicting labels: {border}/{code}')
    if coverage != {(border, month) for border in BORDERS for month in MONTHS}:
        raise ValueError('incomplete border-month coverage')


def csv_bytes(fields, records):
    stream = io.StringIO(newline='')
    writer = csv.writer(stream, lineterminator='\n')
    writer.writerow(fields)
    writer.writerows(records)
    return stream.getvalue().encode('utf-8')


def canonicalize(raw):
    """Return sorted, validated CSV from the official SoQL response."""
    reader = csv.reader(io.StringIO(raw.decode('utf-8-sig'), newline=''))
    if tuple(next(reader, [])) != SOURCE_FIELDS:
        raise ValueError('unexpected BTS schema')
    mapping = {f'US-{name} Border': name for name in BORDERS}
    records = []
    for border, code, name, state, date, measure, value in reader:
        if measure != 'Trucks' or border not in mapping or not re.fullmatch(r'\d{4}-\d{2}-01T00:00:00\.000', date):
            raise ValueError('out of scope source measure, border or date')
        datetime.fromisoformat(date)
        records.append((mapping[border], code, name, state, date[:7], int(value)))
    if len(records) >= LIMIT:
        raise ValueError('response reached the row cap; completeness not established')
    validate(records)
    return csv_bytes(FIELDS, sorted(records, key=lambda row: (row[0], row[1], row[4])))


def fetch():
    request = Request(URL, headers={'User-Agent': 'us-border-truck-gateways/1.0', 'Accept': 'text/csv'})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=20) as response:
                raw = response.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError('BTS response exceeds byte limit')
            return raw
        except (HTTPError, URLError, TimeoutError) as exc:
            if attempt == 2 or (isinstance(exc, HTTPError) and exc.code not in (429, 500, 502, 503, 504)):
                raise
            time.sleep(2 ** attempt)
    raise AssertionError('unreachable retry state')


def read_snapshot(payload, lock):
    if sha256(payload).hexdigest() != lock['sha256']:
        raise ValueError('snapshot SHA-256 mismatch; pinned inputs were not changed')
    reader = csv.reader(io.StringIO(payload.decode('utf-8'), newline=''))
    if tuple(next(reader, [])) != FIELDS:
        raise ValueError('unexpected snapshot schema')
    records = [(border, code, name, state, month, int(trucks))
               for border, code, name, state, month, trucks in reader]
    validate(records)
    if len(records) != lock['rows']:
        raise ValueError('unexpected snapshot row count')
    return records


def scorecard_svg(summary):
    series = {border: [row for row in summary if row['geography'] == 'gateway' and row['border'] == border]
              for border in BORDERS}
    colors = {'Canada': '#205c9e', 'Mexico': '#a34126'}
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="960" height="409" viewBox="0 0 960 409" role="img" aria-labelledby="title desc">',
             '<title id="title">U.S. inbound truck crossings and gateway concentration</title>',
             '<desc id="desc">Separate line charts show total crossings and the share handled by each border’s three busiest gateways, 2019 to 2025.</desc>',
             '<rect width="960" height="409" rx="16" fill="#f5f8fb"/>',
             '<g font-family="system-ui, sans-serif" fill="#172b40">']

    def text(x, y, label, size=14, color='#172b40', anchor='start', weight=400):
        parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" text-anchor="{anchor}" font-weight="{weight}">{escape(label)}</text>')

    text(36, 44, 'U.S. inbound truck gateways', 29, weight=700)
    text(36, 73, 'Reported land-border crossings · calendar years 2019–2025', 16, '#42566d')
    for shift, col, title, unit, maximum, ticks in (
        (0, 'total', 'Truck crossings', 'millions', 8_000_000, range(0, 8_000_001, 2_000_000)),
        (467, 'top3_share_pct', 'Share at the three busiest gateways', '% of border total', 100, range(0, 101, 25)),
    ):
        x0, y0, plot_w, plot_h = 76 + shift, 310, 330, 165
        text(36 + shift, 122, title, 17, weight=650)
        text(36 + shift, 139, unit, 12, '#42566d')
        for tick in ticks:
            y = y0 - round(plot_h * tick / maximum)
            parts.append(f'<line x1="{x0}" y1="{y}" x2="{x0 + plot_w}" y2="{y}" stroke="#ccd8e5"/>')
            label = str(tick // 1_000_000) if col == 'total' else str(tick)
            text(x0 - 8, y + 4, label, 12, '#42566d', 'end')
        for i, year in enumerate(YEARS):
            text(x0 + i * 55, 334, str(year), 12, '#42566d', 'middle')
        for border, rows in series.items():
            points = [(x0 + i * 55, y0 - round(plot_h * row[col] / maximum)) for i, row in enumerate(rows)]
            color = colors[border]
            coords = ' '.join(f'{x},{y}' for x, y in points)
            parts.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="3.5"/>')
            for x, y in points:
                parts.append(f'<circle cx="{x}" cy="{y}" r="3.5" fill="{color}"/>')
            x, y = points[-1]
            value = rows[-1][col]
            label = f'{value / 1_000_000:.2f}M' if col == 'total' else f'{value:.1f}%'
            label_y = y + 5
            if col == 'top3_share_pct':
                # Separate close labels and connect them to their final markers.
                label_y += -6 if border == 'Mexico' else 6
                parts.append(f'<line x1="{x + 4}" y1="{y}" x2="{x + 9}" y2="{label_y - 5}" stroke="{color}"/>')
            text(x + 12, label_y, label, 13, color, weight=700)
    text(36, 365, '● Canada', 14, colors['Canada'], weight=650)
    text(133, 365, '● Mexico', 14, colors['Mexico'], weight=650)
    text(36, 390, 'Source: BTS Border Crossing/Entry Data. El Paso and Ysleta are combined in all years.', 13, '#42566d')
    return ('\n'.join(parts + ['</g>', '</svg>']) + '\n').encode('utf-8')


def build(payload, lock, output):
    records = read_snapshot(payload, lock)
    with sqlite3.connect(':memory:') as db:
        db.row_factory = sqlite3.Row
        db.execute('''CREATE TABLE crossings (border TEXT, code TEXT, name TEXT, month TEXT, trucks INTEGER,
                    PRIMARY KEY(border, code, month))''')
        db.executemany('INSERT INTO crossings VALUES (?, ?, ?, ?, ?)',
                       ((b, code, name, month, n) for b, code, name, _, month, n in records))
        db.executescript((ROOT / 'sql/gateways.sql').read_text(encoding='utf-8'))
        summary = db.execute('SELECT * FROM concentration ORDER BY geography, border, year').fetchall()
        changes = db.execute('SELECT * FROM year_change ORDER BY border, abs(delta) DESC, code').fetchall()

    totals, codes = {}, {}
    for border, code, _, _, month, n in records:
        year = month[:4]
        totals[border, year] = totals.get((border, year), 0) + n
        codes[border, code, year] = codes.get((border, code, year), 0) + n
    expected = {(geography, border, year) for geography in ('gateway', 'port_code') for border, year in totals}
    if {(row['geography'], row['border'], row['year']) for row in summary} != expected or any(
        row['total'] != totals[row['border'], row['year']] for row in summary
    ):
        raise ValueError('annual totals failed to reconcile')
    net = {border: totals[border, '2025'] - totals[border, '2024'] for border in BORDERS}
    for border, delta in net.items():
        if sum(row['delta'] for row in changes if row['border'] == border) != delta:
            raise ValueError('gateway changes failed to reconcile')

    with (ROOT / 'data/annual-release-benchmarks.csv').open(encoding='utf-8', newline='') as stream:
        benchmark = []
        for row in csv.DictReader(stream):
            border, code, year = row['border'], row['code'], row['year']
            if code:
                observed = codes[border, code, year]
            elif border == 'Both':
                observed = sum(totals[key, year] for key in BORDERS)
            else:
                observed = totals[border, year]
            published = int(row['published'])
            benchmark.append((border, code, row['label'], year, published, observed, observed - published))
    summary_csv = csv_bytes(summary[0].keys(), (
        [f'{val:.4f}' if isinstance(val, float) else val for val in row] for row in summary
    ))
    audit = {'rows': len(records), 'border_months': len({(row[0], row[4]) for row in records}),
             'observed_ports': len({(row[0], row[1]) for row in records}),
             'reported_zero_rows': sum(row[-1] == 0 for row in records), 'delta_by_border': net,
             'official_benchmarks_checked': len(benchmark),
             'official_benchmarks_matched': sum(row[-1] == 0 for row in benchmark), 'source_sha256': lock['sha256']}
    files = {
        'annual-kpis.csv': summary_csv,
        'gateway-change.csv': csv_bytes(changes[0].keys(), changes),
        'release-reconciliation.csv': csv_bytes(('border', 'code', 'label', 'year', 'published', 'snapshot', 'difference'), benchmark),
        'audit.json': (json.dumps(audit, indent=2, sort_keys=True) + '\n').encode('utf-8'),
        'concentration.svg': scorecard_svg(summary),
    }
    output.mkdir(parents=True, exist_ok=True)
    for name, contents in files.items():
        (output / name).write_bytes(contents)
    return audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=INPUT)
    parser.add_argument('--output', type=Path, default=ROOT / 'reports')
    parser.add_argument('--verify-live', action='store_true', help='compare a live BTS pull without writing files')
    args = parser.parse_args()
    try:
        lock = json.loads(LOCK.read_bytes())
        if lock['query_url'] != URL:
            raise ValueError('source query differs from the published lock')
        if args.verify_live:
            data = canonicalize(fetch())
            read_snapshot(data, lock)
            print(f"Live BTS scope matches the pinned SHA-256 ({lock['rows']:,} records).")
        else:
            audit = build(args.input.read_bytes(), lock, args.output)
            print(f"Reconciled {audit['rows']:,} records across {audit['border_months']} border-months.")
    except (OSError, ValueError, KeyError, sqlite3.Error) as exc:
        print(f'Build stopped: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
