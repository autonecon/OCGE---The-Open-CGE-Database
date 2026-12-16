"""Tests for the v6.1 S09 WDI_CAP rule (BMU_NET_WDI): BaTIS services totals above 1.5 times the own BoP are scaled to it.

Run from dataset/build:  python3 -m unittest tests.test_s09_wdi_cap -v
"""
import csv
import os
import sys
import tempfile
import unittest

BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BUILD)

import s09_services as S9  # noqa: E402

HDR = ['DATAFLOW', 'REF_AREA', 'COUNTERPART_AREA', 'TRADE_FLOW', 'PRODUCT_TYPE', 'SERVICE', 'FREQ', 'UNIT_MEASURE',
       'ADJUSTMENT', 'TIME_PERIOD', 'OBS_VALUE', 'OBS_STATUS', 'METHODOLOGY_TYPE', 'UNIT_MULT', 'CURRENCY', 'DECIMALS']


def batis(rows):
    fd, p = tempfile.mkstemp(suffix='.csv')
    with os.fdopen(fd, 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(HDR)
        for rep, part, svc, v in rows:
            w.writerow(['x', rep, part, 'X', 'S', svc, 'A', 'USD_EXC', 'B', '2022', v, 'I', '', '6', 'USD', '2'])
    return p


def extract(rows):
    fd, p = tempfile.mkstemp(suffix='.csv')
    with os.fdopen(fd, 'w', newline='') as fh:
        w = csv.writer(fh)
        w.writerow(['series', 'iso3', 'year', 'value'])
        for series, iso, year, v in rows:
            w.writerow([series, iso, year, '' if v is None else v * 1e6])
    return p


# AAA: exports 1000 in BaTIS vs 200 reported (scaled); imports 300 vs 250 (kept). BBB: within the ratio. CCC: no 2022, 2020 used.
# DDD: no WDI figure at all (stays). EEE: in skip (Bermuda-style list). AGG: an aggregate reporter.
B = [('AAA', 'W', 'S', 1000), ('BBB', 'W', 'S', 400), ('CCC', 'W', 'S', 900), ('DDD', 'W', 'S', 800), ('EEE', 'W', 'S', 500),
     ('AGG', 'W', 'S', 99999),
     ('BBB', 'AAA', 'S', 300), ('AAA', 'BBB', 'S', 350), ('AAA', 'CCC', 'S', 100), ('AGG', 'AAA', 'S', 5000),
     ('AAA', 'W', 'SL', 600),
     ('FFF', 'W', 'S', 100), ('AAA', 'FFF', 'S', 100), ('GGG', 'W', 'S', 100), ('AAA', 'GGG', 'S', 100)]
X = [('BX.GSR.NFSV.CD', 'AAA', '2022', 200), ('BM.GSR.NFSV.CD', 'AAA', '2022', 250),
     ('BX.GSR.NFSV.CD', 'BBB', '2022', 300), ('BM.GSR.NFSV.CD', 'BBB', '2022', 300),
     ('BX.GSR.NFSV.CD', 'CCC', '2022', None), ('BX.GSR.NFSV.CD', 'CCC', '2020', 100), ('BM.GSR.NFSV.CD', 'CCC', '2022', 100),
     ('BX.GSR.NFSV.CD', 'EEE', '2022', 10), ('BM.GSR.NFSV.CD', 'EEE', '2022', 10),
     ('GDP', 'DDD', '2022', 5),
     ('BX.GSR.NFSV.CD', 'FFF', '2022', 100), ('BM.GSR.NFSV.CD', 'FFF', '2022', 300),
     ('BX.GSR.NFSV.CD', 'GGG', '2022', 400), ('BM.GSR.NFSV.CD', 'GGG', '2022', 100)]
# FFF: BaTIS imports 100 vs BoP 300, below 1/1.5, so raised (the imports floor). GGG: BaTIS exports 100 vs BoP 400, never raised.


class WdiCapTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = batis(B)
        cls.out = S9.wdi_cap_scales(cls.path, extract(X), {'AGG'}, {'EEE'})

    def test_selection(self):
        # BBB within 1.5, DDD has no figure, EEE is skipped, AGG is an aggregate
        self.assertEqual(sorted(self.out), ['AAA', 'CCC', 'FFF'])

    def test_export_side_scaled_import_side_kept(self):
        sc = self.out['AAA']
        self.assertAlmostEqual(sc['sx'], 0.2)
        self.assertEqual(sc['sm'], 1.0)          # imports 300 (BBB only; the aggregate is not counted) vs 250: within the ratio
        self.assertAlmostEqual(sc['bm'], 300.0)
        self.assertEqual(sc['yx'], '2022')

    def test_fallback_year(self):
        sc = self.out['CCC']
        self.assertAlmostEqual(sc['sx'], 100 / 900)
        self.assertEqual(sc['yx'], '2020')
        self.assertEqual(sc['sm'], 1.0)          # imports 100 vs 100

    def test_scaled_value_applies_factor_to_every_service(self):
        sc = self.out['AAA']
        self.assertAlmostEqual(S9.scaled_value(sc, 'W', 'SL', 600.0), 120.0)
        self.assertAlmostEqual(S9.scaled_value(sc, 'BBB', 'S', 350.0), 70.0)

    def test_imports_floor_raises_and_passes_h13(self):
        sc = self.out['FFF']
        self.assertAlmostEqual(sc['sm'], 3.0)
        self.assertEqual(sc['sx'], 1.0)
        self.assertEqual(S9.h13_identity({'FFF': sc})[0], [])
        own = dict(sc, cap=False)                # outside WDI_CAP a factor above 1 still fails
        self.assertEqual(S9.h13_identity({'FFF': own})[0], ['FFF'])

    def test_realised_totals_follow_the_reader(self):
        # AAA exports scaled 0.2 on every row; FFF's import from AAA (100) carries AAA's factor only, not FFF's 3.0
        real = S9.wdi_cap_realised(self.path, {'AGG'}, self.out)
        self.assertAlmostEqual(real['AAA'][0], 200.0)
        self.assertAlmostEqual(real['FFF'][1], 20.0)

    def test_h13_passes_and_checks_only_scaled_sides(self):
        bad, parts = S9.h13_identity(self.out)
        self.assertEqual(bad, [])
        mutated = {k: dict(v) for k, v in self.out.items()}
        mutated['AAA']['sx'] *= 1.01
        self.assertEqual(S9.h13_identity(mutated)[0], ['AAA'])

    def test_choice_registered(self):
        self.assertIn(S9.BMU_NET_WDI, S9.ALLOWED['batis_scaling'])
        self.assertEqual(S9.OWN_BOP_SCALING[S9.BMU_NET_WDI], ('BMU', 'LBR'))
        self.assertIn(S9.BMU_NET_WDI, S9.OWN_BOP_NET)


if __name__ == '__main__':
    unittest.main()
