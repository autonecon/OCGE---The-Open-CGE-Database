"""Beta v6 (s11 choice ngl_at_source): NGPL valued at the EIA NGL composite price; the part its UNSD 2022 users take at
home (refining, chemicals, households) is gas output sold to them; exports and other uses stay pet as in v5.5."""
import csv
import os
import sys
import tempfile
import unittest

import numpy as np

BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BUILD)

from s11_energy import config as C11  # noqa: E402
from s11_energy import method as M11  # noqa: E402
from s11_energy import sources as S11  # noqa: E402
from s13_fit import method as M13  # noqa: E402


def unsd_file(rows):
    fh = tempfile.NamedTemporaryFile('w', suffix='.csv', delete=False, newline='')
    w = csv.writer(fh)
    w.writerow(['REF_AREA', 'COMMODITY', 'TRANSACTION', 'OBS_VALUE', 'UNIT_MEASURE'])
    for r in rows:
        w.writerow(list(r) + ['TN'])
    fh.close()
    return fh.name


class UnsdUsers(unittest.TestCase):
    def test_direct_and_fractionated_users(self):
        # NGL: 100 produced; 10 to refineries, 5 transferred, 60 fractionated, 25 exported.
        # Plant LPG 40 (uses: 20 exports, 10 non-energy, 10 households) and ethane 20 (all non-energy).
        p = unsd_file([('001', '4200', '01', 100), ('001', '4200', '04', 25), ('001', '4200', '07', 5),
                       ('001', '4200', '08', 70), ('001', '4200', '086', 10), ('001', '4200', '089', 60),
                       ('001', '4630', '014', 40), ('001', '4630', '04', 20), ('001', '4630', '11', 10),
                       ('001', '4630', '12', 10), ('001', '4630', '1231', 10),
                       ('001', '4620', '014', 20), ('001', '4620', '11', 20)])
        u = S11.unsd_ngl_users_2022(p, {'001': 'AAA'})['AAA']
        os.unlink(p)
        self.assertAlmostEqual(u['total'], 100.0)
        self.assertAlmostEqual(u['ref'], 15.0)
        self.assertAlmostEqual(u['chm'], 60 * (40 / 60 * 10 / 40 + 20 / 60 * 1.0))     # 10 + 20
        self.assertAlmostEqual(u['hh'], 60 * 40 / 60 * 10 / 40)                          # 10

    def test_no_plant_output_no_measured_user(self):
        p = unsd_file([('001', '4200', '01', 50), ('001', '4200', '08', 50), ('001', '4200', '089', 50)])
        u = S11.unsd_ngl_users_2022(p, {'001': 'AAA'})['AAA']
        os.unlink(p)
        self.assertEqual((u['ref'], u['chm'], u['hh']), (0.0, 0.0, 0.0))


class UserValues(unittest.TestCase):
    def test_value_shares_and_fallback(self):
        users = {'AAA': dict(total=100.0, ref=20.0, chm=30.0, hh=10.0), 'BBB': dict(total=100.0, ref=0.0, chm=50.0, hh=0.0)}
        R = ['A', 'B', 'C', 'D']
        members = {'A': ['AAA'], 'B': ['BBB'], 'C': ['CCC'], 'D': ['DDD']}
        geo = {'A': 'G1', 'B': 'G2', 'C': 'G1', 'D': 'G9'}
        heat = {'AAA': 4.0, 'WORL': 3.9}
        out, rows = M11.ngl_user_values(R, np.array([10.0, 0.0, 2.0, 1.0]), members, geo, heat, 10.0, users)
        a = out['A']
        self.assertAlmostEqual(a['value'], 10 * 4.0 * 10.0)
        self.assertAlmostEqual(a['ref'], 400 * 0.2)
        self.assertAlmostEqual(a['moved'], 400 * 0.6)
        self.assertEqual(out['C']['basis'], 'pooled G1 reporters')       # A's shares
        self.assertAlmostEqual(out['C']['chm'], 2 * 3.9 * 10 * 0.3)
        self.assertEqual(out['D']['basis'], 'pooled world reporters')
        self.assertAlmostEqual(out['D']['chm'], 39.0 * 80 / 200)
        self.assertEqual(out['B']['value'], 0.0)


class PoolValues(unittest.TestCase):
    def test_refinery_ngl_not_repriced(self):
        import pandas as pd
        Vi = pd.DataFrame([dict(region='A', commodity='pet', domestic_price=1.0, production=0.0)]).set_index(['region', 'commodity'])
        on = M11._pool_values(Vi, 'A', {'A': {'dom': 60.0, 'imp': 5.0, 'ngl': 40.0, 'ngl_chm': 7.0, 'ngl_hh': 3.0}},
                              {('A', 'gas'): 0.5}, None, None)
        self.assertAlmostEqual(on['refinery_gas_value_dom_musd'], 20.0 * 0.5 + 40.0)
        self.assertEqual((on['ngl_gas_chm_value_musd'], on['ngl_gas_hh_value_musd']), (7.0, 3.0))
        off = M11._pool_values(Vi, 'A', {'A': {'dom': 60.0, 'imp': 5.0}}, {('A', 'gas'): 0.5}, None, None)
        self.assertAlmostEqual(off['refinery_gas_value_dom_musd'], 30.0)
        self.assertNotIn('ngl_gas_chm_value_musd', off)


class HoldAdds(unittest.TestCase):
    def setUp(self):
        self.cols = ['gas', 'pet', 'ely', 'chm', 'p']
        self.idx = {'gas': 0, 'pet': 1, 'ely': 2, 'chm': 3}
        J = len(self.cols)
        self.pv = {'dom': np.zeros((4, J)), 'imp': np.zeros((4, J))}
        self.pv['dom'][0, :] = [0.0, 10.0, 30.0, 20.0, 40.0]      # gas: refining, power, chemicals, households
        self.tau = np.ones((4, J))
        self.status = {c: 'prior' for c in self.idx}
        self.tgt = np.array([150.0, np.nan, np.nan, np.nan])
        self.X = np.zeros(4)
        self.M = np.zeros(4)

    def held(self, adds):
        held = {}
        pv = {k: v.copy() for k, v in self.pv.items()}          # the call writes the held cells into the prior
        M13.hold_energy_users(pv, self.tau, self.idx, self.status, self.tgt, self.X, self.M, held, self.cols,
                              goods=('gas',), adds=adds)
        return held

    def test_adds_on_top_of_prior_split(self):
        off = self.held(None)
        self.assertAlmostEqual(off[('dom', 0, 3)], 150 * 20 / 100)
        on = self.held({('gas', 'chm'): 40.0, ('gas', 'p'): 10.0})
        self.assertAlmostEqual(on[('dom', 0, 3)], 100 * 20 / 100 + 40.0)    # the dry 100 at prior shares, plus the NGL
        self.assertAlmostEqual(on[('dom', 0, 4)], 100 * 40 / 100 + 10.0)

    def test_share_cap_leaves_the_ngl_out(self):
        held = {}
        pv = {k: v.copy() for k, v in self.pv.items()}
        M13.hold_energy_users(pv, self.tau, self.idx, self.status, self.tgt, self.X, self.M, held, self.cols, goods=('gas',),
                              adds={('gas', 'chm'): 40.0}, share_caps={('gas', 'chm'): 10.0})
        self.assertAlmostEqual(held[('dom', 0, 3)], 10.0 + 40.0)        # dry part capped at 10, the NGL kept
        self.assertAlmostEqual(held[('dom', 0, 3)] + held[('dom', 0, 4)], 110 * 60 / 100 + 40.0)

    def test_no_adds_from_caps_without_ngl(self):
        self.assertIsNone(M13.ngl_adds({'refinery_gas_value_dom_musd': 5.0}))
        self.assertEqual(M13.ngl_adds({'ngl_gas_chm_value_musd': 4.0, 'ngl_gas_hh_value_musd': 0.0}), {('gas', 'chm'): 4.0})


class HoldSubs(unittest.TestCase):
    """Beta v6 review §24: the NGL that chemicals and households now buy as gas leaves their own pet cells, not every pet buyer's."""
    def setUp(self):
        self.cols = ['gas', 'pet', 'ely', 'chm', 'p']
        self.idx = {'gas': 0, 'pet': 1, 'ely': 2, 'chm': 3}
        J = len(self.cols)
        self.pv = {'dom': np.zeros((4, J)), 'imp': np.zeros((4, J))}
        self.pv['dom'][1, :] = [20.0, 0.0, 0.0, 30.0, 50.0]      # pet bought by gas extraction, chemicals and households
        self.tau = np.ones((4, J))
        self.status = {c: 'prior' for c in self.idx}
        self.tgt = np.array([np.nan, 70.0, np.nan, np.nan])      # the prior 100 less the 30 of NGL now sold as gas
        self.X = np.zeros(4)
        self.M = np.zeros(4)

    def held(self, subs):
        held = {}
        pv = {k: v.copy() for k, v in self.pv.items()}
        M13.hold_energy_users(pv, self.tau, self.idx, self.status, self.tgt, self.X, self.M, held, self.cols,
                              goods=('pet',), subs=subs)
        return held

    def test_pro_rata_without_subs(self):
        h = self.held(None)
        self.assertAlmostEqual(h[('dom', 1, 0)], 14.0)                      # every buyer x 0.7
        self.assertAlmostEqual(h[('dom', 1, 3)], 21.0)

    def test_subs_cut_only_the_ngl_users(self):
        h = self.held(M13.ngl_subs({'ngl_gas_chm_value_musd': 20.0, 'ngl_gas_hh_value_musd': 10.0}))
        # §34: the S11 values (target scale) go to the prior scale by s0 = 70 / 100 before the cut: 28.57 and 14.29
        c_, p_ = 20.0 / 0.7, 10.0 / 0.7
        f = 70.0 / (100.0 - c_ - p_)
        self.assertAlmostEqual(h[('dom', 1, 0)], 20.0 * f)                 # the other buyer keeps its prior share
        self.assertAlmostEqual(h[('dom', 1, 3)], (30.0 - c_) * f)
        self.assertAlmostEqual(h[('dom', 1, 4)], (50.0 - p_) * f)
        self.assertAlmostEqual(h[('dom', 1, 0)] / (h[('dom', 1, 0)] + h[('dom', 1, 4)]), 20.0 / (20.0 + 50.0 - p_))

    def test_cut_on_the_prior_scale(self):
        # §34: a prior twice the target scale: the same S11 value cuts twice as much of the prior cell
        self.pv['dom'][1, :] *= 2.0
        h = self.held(M13.ngl_subs({'ngl_gas_chm_value_musd': 20.0}))
        f = 70.0 / (200.0 - 20.0 / 0.35)
        self.assertAlmostEqual(h[('dom', 1, 3)], (60.0 - 20.0 / 0.35) * f)

    def test_subs_follow_the_adds(self):
        self.assertIsNone(M13.ngl_subs({'refinery_gas_value_dom_musd': 5.0}))
        self.assertEqual(M13.ngl_subs({'ngl_gas_chm_value_musd': 4.0, 'ngl_gas_hh_value_musd': 0.0}), {('pet', 'chm'): (4.0, None)})
        self.assertEqual(M13.ngl_subs({'ngl_gas_chm_value_musd': 4.0, 'ngl_share_chm_pet': 0.25}), {('pet', 'chm'): (4.0, 0.25)})

    def test_cut_capped_at_the_ngl_part_of_the_cell(self):
        # §33: chemicals' NGL is 20 but only 40% of its 30 of prior pet was NGL: the cut is 12, the rest leaves pro rata
        caps = {'ngl_gas_chm_value_musd': 20.0, 'ngl_share_chm_pet': 0.4}
        self.tgt[1] = 80.0
        h = self.held(M13.ngl_subs(caps))
        # requested 20 / 0.8 = 25 at the prior scale, capped at 0.4 x 30 = 12
        f = 80.0 / (100.0 - 12.0)
        self.assertAlmostEqual(h[('dom', 1, 3)], (30.0 - 12.0) * f)
        self.assertAlmostEqual(h[('dom', 1, 0)], 20.0 * f)
        self.assertGreaterEqual(h[('dom', 1, 3)], 30.0 * (1 - 0.4) * f - 1e-9)       # the S13-Hnglkeep floor


class UnsdShares(unittest.TestCase):
    def test_ngl_share_of_users_oil_products(self):
        # §33: chemicals take 10 of NGL directly and 30 of naphtha: NGL share 0.25; households 5 of LPG plant output only
        p = unsd_file([('001', '4200', '01', 50), ('001', '4200', '11', 10), ('001', '4200', '04', 40),
                       ('001', '4640', '11', 30), ('001', '4630', '1231', 5)])
        u = S11.unsd_ngl_users_2022(p, {'001': 'AAA'})['AAA']
        os.unlink(p)
        self.assertAlmostEqual(u['chm_all'], 40.0)
        self.assertAlmostEqual(u['hh_all'], 5.0)
        out, rows = M11.ngl_user_values(['A'], np.array([1.0]), {'A': ['AAA']}, {'A': 'G1'}, {'WORL': 4.0}, 10.0, {'AAA': u})
        self.assertAlmostEqual(out['A']['share_chm'], 0.25)
        self.assertEqual(out['A']['share_hh'], 0.0)


class ChoiceDefault(unittest.TestCase):
    def test_on_for_beta_v6(self):
        # beta v6 build (decided 2026-10-28): on, at its implemented value; 'off' stays the alternative
        self.assertEqual(C11.load_choices()['ngl_at_source']['value'], C11.NGL_AT_SOURCE)
        self.assertEqual(C11.ALTERNATIVES['ngl_at_source'], ('off',))


if __name__ == '__main__':
    unittest.main()
