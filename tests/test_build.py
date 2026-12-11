import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / 'data/crossings.csv'


class BuildTests(unittest.TestCase):
    def test_snapshot_replays_offline_and_reconciles(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'new'
            proc = subprocess.run([sys.executable, str(ROOT / 'build.py'), '--output', str(out)],
                                  cwd=tmp, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            audit = json.loads((out / 'audit.json').read_bytes())
            self.assertEqual(audit['rows'], 8112)
            self.assertEqual(audit['border_months'], 168)
            self.assertEqual(audit['official_benchmarks_checked'], 19)
            self.assertEqual(audit['official_benchmarks_matched'], 11)
            self.assertEqual(audit['delta_by_border'], {'Canada': -283171, 'Mexico': -27892})
            root = ElementTree.parse(out / 'concentration.svg').getroot()
            self.assertTrue(root.tag.endswith('svg'))
            labels = {n.text: int(n.get('y')) for n in root.iter()
                      if n.tag.endswith('}text') and n.text in {'62.5%', '58.1%'}}
            self.assertGreaterEqual(abs(labels['62.5%'] - labels['58.1%']), 18)

    def test_changed_input_never_writes_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            altered = Path(tmp) / 'altered.csv'
            altered.write_bytes(SNAPSHOT.read_bytes() + b'\n')
            out = Path(tmp) / 'new'
            proc = subprocess.run([sys.executable, str(ROOT / 'build.py'), '--input', str(altered), '--output', str(out)],
                                  capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn('snapshot SHA-256 mismatch', proc.stderr)
            self.assertFalse(out.exists())

    def test_validation_rejects_duplicate_and_wrong_grain(self):
        from build import canonicalize
        header = b'border,port_code,port_name,state,date,measure,value\n'
        row = b'US-Mexico Border,2402,El Paso,Texas,2019-01-01T00:00:00.000,Trucks,10\n'
        for patch, message in [(row + row, 'duplicate'), (row.replace(b'-01T', b'-02T'), 'out of scope'),
                               (row.replace(b',Trucks,', b',Trains,'), 'out of scope'), (row, 'coverage')]:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                canonicalize(header + patch)

    @unittest.skipUnless(os.environ.get('CHECK_COMMITTED_REPORTS') == '1', 'after generating committed reports')
    def test_committed_reports_match_fresh_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(ROOT / 'build.py'), '--output', tmp], check=True)
            files = sorted(path.name for path in (ROOT / 'reports').iterdir())
            self.assertEqual(files, sorted(path.name for path in Path(tmp).iterdir()))
            for name in files:
                self.assertEqual((Path(tmp) / name).read_bytes(), (ROOT / 'reports' / name).read_bytes(), name)
