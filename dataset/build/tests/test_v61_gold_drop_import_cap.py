"""Unit tests for the v6.1 gold-drop import cap (S07 transit_import_cap = TRANSIT_CAP_V61, not switched on).

The metal re-export regions whose excess gold exports are dropped have their goods imports capped at their own BoP goods
imports (WDI BM.GSR.MRCH.CD, FOB). Each helper is called on a good input (hand-computed value) and on a mutated input (it
must move or stop). No stage is run.

Run from dataset/build:  python3 -m unittest tests.test_v61_gold_drop_import_cap -v
"""
import csv
import os
import sys
import tempfile
import unittest

BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BUILD)
sys.path.insert(0, os.path.join(BUILD, 'prep_trade'))
sys.path.insert(0, os.path.join(BUILD, 'tests'))

import s07_trade as S7  # noqa: E402
from test_betav5_trade_fixes import flows_con, flow  # noqa: E402

CFG = os.path.join(BUILD, 'config', 's07')
DATA = os.path.join(os.path.dirname(BUILD), 'data')


def bop_file(rows):
    fh = tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False, newline='')
    w = csv.writer(fh)
    w.writerow(['countrycode', 'year', 'BX.GSR.MRCH.CD', 'BM.GSR.MRCH.CD', 'BX.GSR.NFSV.CD', 'BM.GSR.NFSV.CD'])
    for iso, m in rows:
        w.writerow([iso, 2022, 1, m, 1, 1])
    fh.close()
    return fh.name


class GoldDropBopCapsTest(unittest.TestCase):
    metal = [('UGA', '7108', 3200.0, 'gold', 'none', 'COD'), ('GHA', '7108', 88000.0, 'gold', 'comtrade', 'drop'),
             ('TGO', '7108', 0.0, 'gold', 'comtrade', 'drop'), ('MLI', '7108', 1.0, 'gold', 'comtrade', 'drop')]

    def test_rows(self):
        p = bop_file([('GHA', 14621226762.9), ('MLI', 5592396711.3), ('TGO', 3e9), ('UGA', 1e10)])
        out = S7.gold_drop_bop_caps(self.metal, p, {'TGO', 'KEN'})
        # drop rows only (UGA reroutes to COD), TGO already has a v5 row and keeps it; USD million; all lines; FOB
        self.assertEqual([r[0] for r in out], ['GHA', 'MLI'])
        self.assertAlmostEqual(out[0][1], 14621.2267629)
        self.assertEqual(out[0][2:], (S7.TRANSIT_CAP_V61_PREFIXES, 'all_lines', 1.0))
        self.assertIsNot(out[0][2], S7.TRANSIT_CAP_V61_PREFIXES)

    def test_missing_bop_stops(self):
        p = bop_file([('GHA', 1e9), ('MLI', '')])
        with self.assertRaises(SystemExit):
            S7.gold_drop_bop_caps(self.metal, p, {'TGO'})
        p = bop_file([('GHA', 1e9), ('MLI', 0)])
        with self.assertRaises(SystemExit):
            S7.gold_drop_bop_caps(self.metal, p, {'TGO'})

    def test_cap_applies_to_all_lines(self):
        # GHA BACI imports 1500 thousand USD (gold 100 and fuel 400 inside); BoP 1.0 USD million = 1000 thousand
        con = flows_con([('CHN', 'GHA', '620342', 1000.0, 1.0), ('ARE', 'GHA', '271000', 400.0, 1.0),
                         ('CHE', 'GHA', '710812', 100.0, 1.0), ('GHA', 'CHN', '620342', 50.0, 1.0)],
                        [('620342', 'wap', 'yes'), ('271000', 'p_c', 'yes'), ('710812', 'nfm', 'yes')])
        p = bop_file([('GHA', 1e6)])
        caps = S7.gold_drop_bop_caps([self.metal[1]], p, set())
        out = S7.transit_cap(con, caps)
        self.assertEqual(out[0][0], 'GHA')
        self.assertAlmostEqual(out[0][2], 500.0)                       # 1000 less the 500 of excluded lines inside the total
        self.assertAlmostEqual(flow(con, 'CHN', 'GHA', '620342'), 500.0)
        self.assertAlmostEqual(flow(con, 'ARE', 'GHA', '271000'), 400.0)    # energy and gold keep their BACI value
        self.assertAlmostEqual(flow(con, 'CHE', 'GHA', '710812'), 100.0)
        self.assertAlmostEqual(flow(con, 'GHA', 'CHN', '620342'), 50.0)     # GHA exports untouched
        # cap only: a region below its BoP total is left alone
        con2 = flows_con([('CHN', 'GHA', '620342', 300.0, 1.0)], [('620342', 'wap', 'yes')])
        self.assertEqual(S7.transit_cap(con2, caps)[0][3], 1.0)
        self.assertAlmostEqual(flow(con2, 'CHN', 'GHA', '620342'), 300.0)

    def test_repo_files(self):
        """The shipped metal rows and WDI BoP file give the 10 gold-drop regions besides TGO (11 with it), each with a BoP total."""
        regions = {r[0] for r in S7.read_transit_v5(os.path.join(CFG, 'transit_import_caps_v5.csv'),
                                                    {r['region'] for r in csv.DictReader(open(os.path.join(CFG, 'transit_import_caps_v5.csv')))})}
        metal_regions = {r['region'] for r in csv.DictReader(open(os.path.join(CFG, 'metal_reexport_2022.csv')))}
        metal = S7.read_metal_rows(os.path.join(CFG, 'metal_reexport_2022.csv'), metal_regions | {'COD'})
        bop = os.path.join(DATA, S7.WDI_BOP_FILE)
        if not os.path.exists(bop):
            self.skipTest('data/wdi_bop not on disk')
        out = {r[0]: r[1] for r in S7.gold_drop_bop_caps(metal, bop, regions)}
        self.assertEqual(set(out), {'GHA', 'MLI', 'BFA', 'GIN', 'NER', 'ZWE', 'ZMB', 'MNG', 'MRT', 'NAM'})
        self.assertAlmostEqual(out['GHA'], 14621.2268, places=3)

    def test_choice_allowed_default_unchanged(self):
        t = S7.load_choices(os.path.join(CFG, 'trade_choices.csv'))
        self.assertIn(S7.TRANSIT_CAP_V61, S7.ALLOWED['transit_import_cap'])
        self.assertEqual(t['transit_import_cap']['value'], S7.TRANSIT_CAP_V61)   # we 6 Nov: on for v6.1


if __name__ == '__main__':
    unittest.main()
