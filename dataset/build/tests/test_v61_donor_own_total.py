"""v6.1 donor_own_total (labour-share dig): a donor region's D1 shares scaled to its own UN SNA total.

Run from dataset/build:  python3 -m unittest tests.test_v61_donor_own_total -v
"""
import os
import sys
import unittest

BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BUILD)

from s12_factors import config as C  # noqa: E402
from s12_factors import method as M  # noqa: E402


def row(**k):
    base = dict(iso3='AAA', year=2022, table='4.1', series=1000, d1=40.0, b2g=50.0, b3g=10.0, b2g_b3g=None)
    base.update(k)
    return base


class OwnTotalShareTest(unittest.TestCase):
    def test_share_with_mixed_income(self):
        self.assertAlmostEqual(M.own_total_share([row()])['AAA'][0], 0.4)

    def test_blank_b3g_means_inside_b2g(self):
        self.assertAlmostEqual(M.own_total_share([row(b3g=None)])['AAA'][0], 40 / 90)

    def test_no_surplus_row_is_skipped(self):
        # EGY 2022 Table 2.3 publishes D1 without B2g: the share cannot be formed, an earlier year is used
        got = M.own_total_share([row(year=2022, b2g=None, b3g=None), row(year=2021, d1=30.0, b2g=70.0, b3g=None)])
        self.assertEqual(got['AAA'][1], 2021)
        self.assertAlmostEqual(got['AAA'][0], 0.3)

    def test_latest_year_then_table_41_then_series(self):
        got = M.own_total_share([row(year=2022, table='2.3', series=300, d1=30.0, b2g=70.0, b3g=None),
                                 row(year=2022, table='4.1', series=1000), row(year=2022, table='4.1', series=1100, d1=50.0)])
        self.assertEqual(got['AAA'][1:], (2022, '4.1', 1100))


    def test_b3g_inside_b2g_by_identity(self):
        # CPV 2022: B1g = D1 + D2-D3 + B2g exactly, so the published B3g is an "of which" of B2g
        x = row(b1g=235.6, d1=85.5, d2_d3=36.0, b2g=114.1, b3g=53.9)
        self.assertAlmostEqual(M.own_surplus(x), 114.1)
        y = row(b1g=200.0, d1=80.0, d2_d3=20.0, b2g=70.0, b3g=30.0)        # identity closes with B3g added
        self.assertAlmostEqual(M.own_surplus(y), 100.0)
        self.assertAlmostEqual(M.own_surplus(row(b1g=None, d2_d3=None)), 60.0)   # no identity: B2g + B3g


class ScaleTest(unittest.TestCase):
    def test_hits_target_and_keeps_pattern(self):
        new, k, got = M.scale_shares_to_total({'a': 0.2, 'b': 0.4, 'c': None}, {'a': 1.0, 'b': 1.0, 'c': 1.0}, 0.45)
        self.assertAlmostEqual(got, 0.45)
        self.assertAlmostEqual(new['b'] / new['a'], 2.0)
        self.assertIsNone(new['c'])

    def test_cap_binds(self):
        new, k, got = M.scale_shares_to_total({'a': 0.9, 'b': 0.1}, {'a': 1.0, 'b': 1.0}, 0.9)
        self.assertLessEqual(new['a'], 0.995)
        self.assertAlmostEqual(got, 0.9, places=6)

    def test_sector_without_weight_untouched(self):
        new, _, _ = M.scale_shares_to_total({'a': 0.2, 'hhe': 1.0}, {'a': 1.0}, 0.4)
        self.assertEqual(new['hhe'], 1.0)


class SnaDataTest(unittest.TestCase):
    def test_selected_rows_have_net_taxes_in_range(self):
        # review §49: B1g - D1 - B2g - B3g within -1% to 25% of B1g in every row S12 uses (no missing surplus row)
        import pandas as pd
        f = os.path.join(BUILD, '..', 'data', 'unsd_sna_income', 'sna_d1_b2g_b3g_2019_2022.csv')
        d = pd.read_csv(f)
        rows = [{k: (None if pd.isna(v) else v) for k, v in r.items()} for r in d.to_dict('records')]
        sel = M.own_total_share(rows)
        self.assertGreater(len(sel), 30)
        for iso, (_, yr, tab, ser) in sel.items():
            x = next(r for r in rows if r['iso3'] == iso and int(r['year']) == yr and str(r['table']) == tab
                     and int(r['series']) == ser)
            sur = M.own_surplus(x)
            nt = (x['b1g'] - x['d1'] - sur) / x['b1g']
            self.assertTrue(-0.01 <= nt <= 0.25, f'{iso} {yr} net taxes {nt:.3f} of B1g')


class ChoiceTest(unittest.TestCase):
    def test_choice_on(self):
        self.assertEqual(C.CHOICES['donor_own_total'], ('off', C.DONOR_OWN_TOTAL))
        self.assertEqual(C.load_choices()['donor_own_total']['value'], C.DONOR_OWN_TOTAL)   # we 6 Nov: into v6.1


if __name__ == '__main__':
    unittest.main()
