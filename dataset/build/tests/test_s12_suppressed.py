"""Beta v6.1: S12 labour_suppressed_cells (ILOSTAT measured residual on suppressed occupation x activity cells).

Run from dataset/build:  python3 -m unittest tests.test_s12_suppressed -v
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BUILD)

from s12_factors import config as C  # noqa: E402
from s12_factors import labour as LAB  # noqa: E402

NAN = np.nan


def det(rows, c='AAA', src='BA:1', yr=2022):
    """rows: (cls, code, division, value)."""
    return pd.DataFrame([dict(iso3=c, source=src, cls=k, code=o, division=d, section=d[0], year=yr, value=v)
                         for k, o, d, v in rows])


def eco(rows, src='BA:1', yr=2022):
    return pd.DataFrame([dict(iso3=c, source=src, cls='ISIC4', code=s, year=yr, value=v) for c, s, v in rows],
                        columns=['iso3', 'source', 'cls', 'code', 'year', 'value'])


EMPTY_ECO = eco([])
GEO = {'AAA': 'G1', 'BBB': 'G1', 'CCC': 'G2'}


def cells(cross, c='AAA', sec='B'):
    x = cross[(cross['iso3'] == c) & (cross['section'] == sec)]
    return x.set_index('code')['value'].to_dict()


class FillSuppressedTest(unittest.TestCase):
    def test_skill_row_pins_skilled_cells(self):
        """ISCO 1 suppressed, L3-4 published: ISCO 1 gets L3-4 less ISCO 2 and 3; the rest of the total goes to ISCO 8."""
        d = det([('ISCO08', 'TOTAL', 'B07', 30.0), ('ISCO08', '1', 'B07', NAN), ('ISCO08', '2', 'B07', 1.0),
                 ('ISCO08', '3', 'B07', 1.0), ('ISCO08', '8', 'B07', NAN), ('ISCO08', '9', 'B07', 20.0),
                 ('SKILL', 'L3-4', 'B07', 5.0)])
        x, rows, _ = LAB.fill_suppressed(d, EMPTY_ECO, GEO)
        got = cells(x)
        self.assertAlmostEqual(got['1'], 3.0)
        self.assertAlmostEqual(got['8'], 30.0 - 22.0 - 3.0)
        self.assertEqual((got['2'], got['3'], got['9']), (1.0, 1.0, 20.0))
        self.assertAlmostEqual(rows['skill_rows'].iloc[0], 3.0)
        self.assertAlmostEqual(rows['skilled_added'].iloc[0], 3.0)

    def test_division_total_spread_by_region_mix(self):
        """No skill row: the residual is spread over the suppressed cells by the region's section mix (BBB), not CCC's."""
        d = pd.concat([
            det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '2', 'B07', NAN), ('ISCO08', '7', 'B07', NAN), ('ISCO08', '9', 'B07', 6.0)]),
            det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '2', 'B07', 1.0), ('ISCO08', '7', 'B07', 3.0), ('ISCO08', '9', 'B07', 6.0)], c='BBB'),
            det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '2', 'B07', 3.0), ('ISCO08', '7', 'B07', 1.0), ('ISCO08', '9', 'B07', 6.0)], c='CCC')])
        x, rows, _ = LAB.fill_suppressed(d, EMPTY_ECO, GEO)
        got = cells(x)
        self.assertAlmostEqual(got['2'], 1.0)
        self.assertAlmostEqual(got['7'], 3.0)
        self.assertEqual(rows.set_index('iso3').loc['AAA', 'weights'], 'region')
        self.assertNotIn('BBB', set(rows['iso3']))        # nothing suppressed there: no change

    def test_section_total_for_suppressed_division_totals(self):
        """A division whose total is suppressed: the survey's section total less the rest goes to its suppressed cells."""
        d = det([('ISCO08', 'TOTAL', 'B05', 8.0), ('ISCO08', '9', 'B05', 8.0),
                 ('ISCO08', 'TOTAL', 'B08', NAN), ('ISCO08', '1', 'B08', NAN), ('ISCO08', '9', 'B08', 2.0)])
        x, rows, _ = LAB.fill_suppressed(d, eco([('AAA', 'B', 12.0)]), GEO)
        got = cells(x)
        self.assertAlmostEqual(got['1'], 12.0 - 8.0 - 2.0)
        self.assertAlmostEqual(got['9'], 10.0)
        self.assertAlmostEqual(rows['section_total'].iloc[0], 2.0)
        # another source's section total is not used
        x2, rows2, _ = LAB.fill_suppressed(d, eco([('AAA', 'B', 12.0)], src='BB:9'), GEO)
        self.assertNotIn('1', cells(x2))
        self.assertEqual(len(rows2), 0)

    def test_published_cells_kept_and_unassigned(self):
        """A residual with no suppressed cell (absent cells are zeros) is left out and reported; nothing published moves."""
        d = det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '9', 'B07', 6.0), ('ISCO08', '7', 'B07', NAN),
                 ('SKILL', 'L2', 'B07', 1.0), ('SKILL', 'L3-4', 'B07', 2.0)])
        x, rows, _ = LAB.fill_suppressed(d, EMPTY_ECO, GEO)
        got = cells(x)
        self.assertEqual(got['9'], 6.0)
        self.assertAlmostEqual(got['7'], 1.0)                 # the L2 row
        self.assertAlmostEqual(rows['unassigned'].iloc[0], 2.0 + 1.0)   # L3-4 with no suppressed ISCO 1-3 cell; the rest of the total
        self.assertNotIn('1', got)

    def test_weights_skip_sections_with_suppressed_cells(self):
        """Reviewer §45: a country section with a suppressed cell gives no weights (its blank is not a zero)."""
        d = pd.concat([
            det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '2', 'B07', NAN), ('ISCO08', '7', 'B07', NAN), ('ISCO08', '9', 'B07', 6.0)]),
            det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '2', 'B07', NAN), ('ISCO08', '7', 'B07', 3.0), ('ISCO08', '9', 'B07', 6.0)], c='BBB'),
            det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '2', 'B07', 3.0), ('ISCO08', '7', 'B07', 1.0), ('ISCO08', '9', 'B07', 6.0)], c='CCC')])
        x, rows, _ = LAB.fill_suppressed(d, EMPTY_ECO, GEO)
        self.assertEqual(rows.set_index('iso3').loc['AAA', 'weights'], 'world')   # BBB has a suppressed cell: CCC's mix
        self.assertAlmostEqual(cells(x)['2'], 3.0)
        self.assertAlmostEqual(cells(x)['7'], 1.0)

    def test_section_total_over_half_flag(self):
        d = det([('ISCO08', 'TOTAL', 'B05', 2.0), ('ISCO08', '9', 'B05', 2.0),
                 ('ISCO08', 'TOTAL', 'B08', NAN), ('ISCO08', '1', 'B08', NAN), ('ISCO08', '9', 'B08', 1.0)])
        _, rows, keys = LAB.fill_suppressed(d, eco([('AAA', 'B', 10.0)]), GEO)
        self.assertTrue(bool(rows['section_total_over_half'].iloc[0]))
        self.assertEqual(len(keys), 1)

    def test_v6_source_pick_kept(self):
        """The source the v6 pick takes (labour force survey BA first) is the one filled; the other source is dropped."""
        d = pd.concat([det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '1', 'B07', NAN), ('ISCO08', '9', 'B07', 6.0)]),
                       det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '1', 'B07', 4.0), ('ISCO08', '9', 'B07', 6.0),
                            ('ISCO08', '8', 'B07', 0.5)], src='HS:2')])
        x, _, _ = LAB.fill_suppressed(d, EMPTY_ECO, GEO)
        self.assertEqual(set(x['source']), {'BA:1'})

    def test_isco88_no_skill_pin(self):
        """ISCO-88 rows do not use the ISCO-08 skill-level map."""
        d = det([('ISCO88', 'TOTAL', 'B07', 10.0), ('ISCO88', '1', 'B07', NAN), ('ISCO88', '8', 'B07', NAN),
                 ('ISCO88', '9', 'B07', 6.0), ('SKILL', 'L3-4', 'B07', 4.0)])
        x, rows, _ = LAB.fill_suppressed(d, EMPTY_ECO, GEO)
        self.assertAlmostEqual(rows['skill_rows'].iloc[0], 0.0)
        self.assertAlmostEqual(sum(v for k, v in cells(x).items() if k != '9'), 4.0)

    def test_base_year_filter(self):
        d = det([('ISCO08', 'TOTAL', 'B07', 10.0), ('ISCO08', '1', 'B07', NAN), ('ISCO08', '9', 'B07', 6.0)], yr=2023)
        x, rows, _ = LAB.fill_suppressed(d, EMPTY_ECO, GEO, base_year=2022)
        self.assertEqual(len(x), 0)


class ChoiceTest(unittest.TestCase):
    def test_default_off(self):
        self.assertEqual(C.CHOICES['labour_suppressed_cells'][0], 'off')
        self.assertEqual(C.load_choices()['labour_suppressed_cells']['value'], C.LABOUR_SUPP_RESIDUAL)   # we 6 Nov: on for v6.1


if __name__ == '__main__':
    unittest.main()
