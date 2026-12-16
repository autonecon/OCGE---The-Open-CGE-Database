"""v6.1 item 4: s13 choice ely_output_national_accounts (AGO, GNQ power held at the 2022 national-accounts level)."""
import os
import sys
import tempfile
import unittest

import pandas as pd

BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BUILD)

from s13_fit import config as C13  # noqa: E402
from s13_fit import method as M13  # noqa: E402


def _write(path, rows):
    with open(path, 'w') as fh:
        fh.write(','.join(C13.ELY_NA_COLUMNS) + '\n')
        for r in rows:
            fh.write(r + '\n')


class ElyNationalAccountsTest(unittest.TestCase):
    def test_default_off_and_values(self):
        self.assertEqual(C13.load_choices()['ely_output_national_accounts']['value'], C13.ELY_NA_VA)     # we 4 Nov: VA value for v6.1
        self.assertEqual(C13.CHOICES['ely_output_national_accounts'], ('off', C13.ELY_NA_VA, C13.ELY_NA_OUT))

    def test_shipped_rows(self):
        va = C13.read_ely_national_accounts(C13.ELY_NA_VA)
        out = C13.read_ely_national_accounts(C13.ELY_NA_OUT)
        self.assertEqual(sorted(va), ['AGO', 'GNQ'])
        self.assertEqual(va['AGO'], out['AGO'])              # AGO has no output target: VA either way
        self.assertLess(out['GNQ'], va['GNQ'])               # GNQ output target 216.5 against VA-sized 461.6
        self.assertFalse(set(va) & set(C13.read_ely_anchor()))   # never also on the measured-price anchor
        t = pd.read_csv(C13.ELY_NA_PATH).set_index('region')
        for r in t.index:                                    # the listed NA level is the share times the listed GDP
            self.assertGreater(t.loc[r, 'na_va_share'], 0)
            self.assertLess(t.loc[r, 'na_va_share'], 0.05)
        self.assertEqual(t['na_denominator'].to_dict(), {'AGO': 'GVA', 'GNQ': 'GDP'})
        self.assertEqual(C13.ELY_NA_TOL, 0.05)

    def test_reader_stops(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'na.csv')
            _write(p, ['AGO,100,,0.01,,GVA,1000,AOA,src,u,x,2026-11-04,b'])
            self.assertEqual(C13.read_ely_national_accounts(C13.ELY_NA_OUT, p), {'AGO': 100.0})
            _write(p, ['GNQ,100,50,0.01,0.02,GDP,1000,XAF,src,u,x,2026-11-04,b'])
            self.assertEqual(C13.read_ely_national_accounts(C13.ELY_NA_VA, p), {'GNQ': 100.0})
            self.assertEqual(C13.read_ely_national_accounts(C13.ELY_NA_OUT, p), {'GNQ': 50.0})
            for bad in (['AGO,100,,0.01,,GVA,1000,AOA,,u,x,2026-11-04,b'],                   # blank source
                        ['AGO,,,0.01,,GVA,1000,AOA,src,u,x,2026-11-04,b'],                   # no VA target
                        ['AGO,-5,,0.01,,GVA,1000,AOA,src,u,x,2026-11-04,b'],
                        ['AGO,100,,0.01,,GNI,1000,AOA,src,u,x,2026-11-04,b'],                # denominator named
                        ['AGO,100,,0.01,,GVA,1000,AOA,src,u,x,2026-11-04,b', 'AGO,90,,0.01,,GVA,1000,AOA,src,u,x,2026-11-04,b']):
                _write(p, bad)
                with self.assertRaises(C13.ConfigError):
                    C13.read_ely_national_accounts(C13.ELY_NA_VA, p)

    def test_hold_can_go_below_the_prior_not_the_floor(self):
        evs = pd.DataFrame(dict(region=['AGO', 'GNQ'], commodity='ely', target='yes', ely_target_rule='floor_ninety',
                                output_value=[1763.8, 252.2], ely_floor_value=[547.2, 170.8], export_value=0.0, export_tax=0.0,
                                domestic_sales_value=[1763.8, 252.2], pass_through_value=0.0))
        io = pd.DataFrame(dict(region=['AGO', 'GNQ'], row='OUT', ely=[6421.3, 635.3]))
        out, rows = M13.ely_floor(evs, io, anchor={'AGO': 4266.4, 'GNQ': 100.0})
        held = dict(zip(out['region'], out['output_value']))
        self.assertAlmostEqual(held['AGO'], 4266.4)          # below the 6,421 prior
        self.assertAlmostEqual(held['GNQ'], 170.8)           # never below the 90 percent floor


if __name__ == '__main__':
    unittest.main()
