"""Unit tests for the v6.1 S16-Rmacrobn basis fix (s16_final/betav5.py macro_bn, own_carrier_share): goods at FOB, own
carriers' freight on own imports out of services exports, non-resident carriers' freight in services imports. The total
balance must be the same as before the fix; only the goods/services split moves. Hand-made case, no stage is run.

Run from dataset/build:  python3 -m unittest tests.test_s16_macrobn_basis -v
"""
import os
import sys
import unittest

import numpy as np
import pandas as pd

BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BUILD)

from s16_final import betav5 as B5  # noqa: E402

COMM = ['crp', 'ely', 'sea', 'fin']          # crp, ely goods; sea, fin services
REGS = ['chn', 'usa']
MARG = ['sea']


def _case():
    nc, nr = len(COMM), len(REGS)
    D = {'VFOB': np.zeros((nc, nr, nr)), 'VCIF': np.zeros((nc, nr, nr)), 'VST': np.zeros((len(MARG), nr))}
    D['VFOB'][0, 1, 0] = 100.0; D['VCIF'][0, 1, 0] = 110.0     # usa -> chn crp, 10 freight
    D['VFOB'][0, 0, 1] = 200.0; D['VCIF'][0, 0, 1] = 206.0     # chn -> usa crp, 6 freight
    D['VFOB'][3, 1, 0] = 30.0; D['VCIF'][3, 1, 0] = 30.0       # usa -> chn fin
    D['VST'][0, :] = [12.0, 4.0]                               # world VST 16 = world freight 16
    bop = pd.DataFrame({'countrycode': ['CHN', 'USA'], 'BX.GSR.MRCH.CD': [200e6, 100e6], 'BM.GSR.MRCH.CD': [100e6, 200e6],
                        'BX.GSR.NFSV.CD': [5e6, 40e6], 'BM.GSR.NFSV.CD': [35e6, 5e6]})
    regions = pd.DataFrame({'region': ['CHN', 'USA'], 'members': ['CHN', 'USA']})
    return D, bop, regions


def _old(D, k):
    """The pre-fix definitions: goods M at CIF, services X = services VFOB + all VST, services M = services VCIF."""
    g = B5.goods_mask(COMM)
    xg = D['VFOB'][g].sum(axis=(0, 2))[k]; xs = D['VFOB'][~g].sum(axis=(0, 2))[k] + D['VST'].sum(axis=0)[k]
    mg = D['VCIF'][g].sum(axis=(0, 1))[k]; ms = D['VCIF'][~g].sum(axis=(0, 1))[k]
    return xg, mg, xs, ms


class OwnCarrierShareTest(unittest.TestCase):
    def test_share_from_key_and_bop_freight(self):
        vst = pd.DataFrame({'margin': ['sea', 'sea'], 'region': ['CHN', 'USA'], 'key_musd': [10.0, 4.0]})
        fr = pd.DataFrame({'margin': ['sea', 'sea', 'sea'], 'exporter': ['CHN', 'CHN', 'USA'], 'importer': ['USA', 'XXX', 'CHN'],
                           'musd': [3.0, 1.0, 5.0]})
        o = B5.own_carrier_share(vst, fr, REGS, MARG)
        self.assertAlmostEqual(o[0, 0], 0.6)        # 1 - 4/10
        self.assertAlmostEqual(o[0, 1], 0.0)        # BoP freight 5 above key 4: clipped at 0

    def test_zero_or_missing_key_is_zero(self):
        vst = pd.DataFrame({'margin': ['sea'], 'region': ['CHN'], 'key_musd': [0.0]})
        fr = pd.DataFrame({'margin': ['sea'], 'exporter': ['CHN'], 'importer': ['USA'], 'musd': [1.0]})
        o = B5.own_carrier_share(vst, fr, REGS, MARG)
        self.assertTrue((o == 0).all())


class MacroBnBasisTest(unittest.TestCase):
    def test_split_moves_total_kept(self):
        D, bop, regions = _case()
        own = np.array([[0.5, 0.0]])                # half of CHN's VST is its carriers on its own imports
        t = B5.macro_bn(D, COMM, REGS, bop, regions, own_share=own)
        c = t.loc['chn']
        self.assertAlmostEqual(c.m_goods, 100.0)    # FOB
        self.assertAlmostEqual(c.own_carrier_vst, 6.0)
        self.assertAlmostEqual(c.x_serv, 0.0 + 12.0 - 6.0)
        self.assertAlmostEqual(c.m_serv, 30.0 + 10.0 - 6.0)
        for k, r in enumerate(REGS):
            xg, mg, xs, ms = _old(D, k)
            x = t.loc[r]
            self.assertAlmostEqual((x.x_goods - x.m_goods) + (x.x_serv - x.m_serv), (xg - mg) + (xs - ms))
        wdi_nx = {'chn': (200 - 100 + 5 - 35) / 1e3, 'usa': (100 - 200 + 40 - 5) / 1e3}
        for k, r in enumerate(REGS):
            xg, mg, xs, ms = _old(D, k)
            self.assertAlmostEqual(t.loc[r, 'nx_gap_bn'], ((xg - mg) + (xs - ms)) / 1e3 - wdi_nx[r])

    def test_own_capped_at_freight_on_own_imports(self):
        D, bop, regions = _case()
        D['VST'][0, :] = [30.0, 4.0]                # own part 30 above CHN's import freight 10
        t = B5.macro_bn(D, COMM, REGS, bop, regions, own_share=np.array([[1.0, 0.0]]))
        self.assertAlmostEqual(t.loc['chn', 'own_carrier_vst'], 10.0)
        self.assertAlmostEqual(t.loc['chn', 'm_serv'], 30.0)
        self.assertAlmostEqual(t.loc['chn', 'x_serv'], 20.0)

    def test_no_own_share(self):
        D, bop, regions = _case()
        t = B5.macro_bn(D, COMM, REGS, bop, regions)
        self.assertAlmostEqual(t.loc['chn', 'x_serv'], 12.0)
        self.assertAlmostEqual(t.loc['chn', 'm_serv'], 40.0)    # services 30 + all freight 10
        self.assertAlmostEqual(t.loc['chn', 'm_goods'], 100.0)


if __name__ == '__main__':
    unittest.main()
