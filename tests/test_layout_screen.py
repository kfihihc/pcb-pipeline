import json
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
script = ROOT/'skills/pcb-pipeline/scripts/layout_screen.py'
sys.path.insert(0, str(script.parent))
from layout_screen import parallel


class Screening(unittest.TestCase):
    def test_parallel(self):
        tracks = [('a', 'F', 150000, (0,0), (2000000,0)),
                  ('a', 'F', 150000, (5000000,0), (2000000,0)),
                  ('b', 'F', 150000, (500000,300000), (5000000,300000)),
                  ('c', 'F', 150000, (0,450000), (5000000,450000)),
                  ('d', 'B', 150000, (0,300000), (5000000,300000))]
        hits = parallel(tracks, 3, 3, set(), {'a'})
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]['overlap_mm'], 4.5)
        self.assertEqual(hits[0]['edge_gap_mm'], .15)
        self.assertEqual(hits[0]['mid_mm'], [2.75,.15])
        self.assertEqual(parallel(tracks, 3, 3, {frozenset('ab')}, set())[0]['nets'], ['b','c'])

    def test_diagonal(self):
        tracks = [('a','F',100000,(0,0),(3000000,3000000)),
                  ('b','F',200000,(3500000,3000000),(500000,0))]
        hit, = parallel(tracks, 3, 3, set(), set())
        self.assertAlmostEqual(hit['pitch_mm'], .353553)
        self.assertAlmostEqual(hit['overlap_mm'], 3.889087)

    def test_board(self):
        cmd = [sys.executable, '-I', str(script), str(ROOT/'examples/usb-ldo/hw/usb-ldo.kicad_pcb')]
        report = json.loads(subprocess.check_output(cmd+['--net','VBUS','--stub','20','2','6']))
        self.assertGreater(report['straight_count'], 0)
        self.assertFalse(report['supplied_branches'][0]['within_target'])
        for bad in (['--net','missing'], ['--factor','nan'], ['--stub','1','0','1']):
            self.assertNotEqual(subprocess.run(cmd+bad, capture_output=True).returncode, 0)


if __name__ == '__main__':
    unittest.main()
