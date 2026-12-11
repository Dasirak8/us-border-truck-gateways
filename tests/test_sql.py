import sqlite3
import unittest
from pathlib import Path

SQL = Path(__file__).resolve().parents[1] / 'sql' / 'gateways.sql'


class GatewayQueryTests(unittest.TestCase):
    def test_reporting_split_is_merged_before_ranking_and_hhi(self):
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE crossings (border, code, name, month, trucks)')
            db.executemany('INSERT INTO crossings VALUES (?, ?, ?, ?, ?)', [
                ('Mexico', '2402', 'El Paso', '2019-01', 60),
                ('Mexico', '2401', 'Ysleta', '2025-01', 35),
                ('Mexico', '2402', 'El Paso', '2025-02', 25),
                ('Mexico', '9999', 'Other', '2025-02', 40),
                ('Canada', '9998', 'Unrelated', '2025-01', 500),
            ])
            db.executescript(SQL.read_text(encoding='utf-8'))
            self.assertEqual(db.execute('''SELECT name, trucks, border_total, rank
                FROM ranked WHERE geography='gateway' AND border='Mexico' AND year='2025'
                ORDER BY rank''').fetchall(), [('El Paso / Ysleta', 60, 100, 1), ('Other', 40, 100, 2)])
            self.assertEqual(db.execute('''SELECT total, lead_share_pct, top3_share_pct, hhi
                FROM concentration WHERE geography='gateway' AND border='Mexico' AND year='2025' ''').fetchone(),
                (100, 60.0, 100.0, 5200.0))
            self.assertEqual(db.execute('''SELECT name, trucks, rank FROM ranked
                WHERE geography='port_code' AND border='Mexico' AND year='2025' AND rank=1''').fetchone(),
                ('Other', 40, 1))

    def test_delta_preserves_only_one_year_records(self):
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE crossings (border, code, name, month, trucks)')
            db.executemany('INSERT INTO crossings VALUES (?, ?, ?, ?, ?)', [
                ('Mexico', '0001', 'Discontinued', '2024-01', 30),
                ('Mexico', '0002', 'New', '2025-01', 50),
                ('Mexico', '0003', 'Both', '2024-02', 100),
                ('Mexico', '0003', 'Both', '2025-03', 110),
            ])
            db.executescript(SQL.read_text(encoding='utf-8'))
            rows = db.execute('SELECT name, trucks_2024, trucks_2025, delta FROM year_change ORDER BY name').fetchall()
            self.assertEqual(rows, [('Both', 100, 110, 10), ('Discontinued', 30, 0, -30), ('New', 0, 50, 50)])
