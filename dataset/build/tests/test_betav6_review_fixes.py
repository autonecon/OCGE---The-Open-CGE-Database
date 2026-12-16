"""Beta v6 review §24 fixes: the S11 refinery Mining fold (option B) and its §30 conservation check and the S05 donor recipe for pet and ely,
and §28c the S05 Mining gross-up by the donor's ore-into-nfm sale."""
import os
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

BUILD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BUILD)

from s11_energy import method as M11  # noqa: E402
from s05_composite import national_tables as NT  # noqa: E402


def _io():
    rows = ['dom_B06', 'dom_ore', 'dom_msp', 'dom_chm', 'imp_B06', 'imp_stl', 'OUT']
    recs = []
    for r in ('GHA', 'USA'):
        for row in rows:
            recs.append(dict(region=r, row=row, pet=10.0, chm=1.0))
    return pd.DataFrame(recs)


class RefineryMiningFold(unittest.TestCase):
    def test_fold_only_listed_regions_and_rows(self):
        io = _io()
        out, rows = M11.fold_refinery_mining(io, ['GHA'])
        g = out[out['region'] == 'GHA'].set_index('row')
        self.assertEqual(g.loc['dom_B06', 'pet'], 30.0)          # B06 + ore + msp
        self.assertEqual(g.loc['dom_ore', 'pet'], 0.0)
        self.assertEqual(g.loc['imp_B06', 'pet'], 20.0)          # imported B06 + stl
        self.assertEqual(g.loc['dom_chm', 'pet'], 10.0)          # outside the Mining group: unchanged
        self.assertTrue((g['chm'] == 1.0).all())                 # other columns unchanged
        pd.testing.assert_frame_equal(out[out['region'] == 'USA'], io[io['region'] == 'USA'])
        self.assertEqual(sorted((x['kind'], x['moved_to_b06_musd']) for x in rows), [('dom', 20.0), ('imp', 10.0)])

    def test_conservation_check(self):
        from s11_energy import checks as K11
        io = _io()
        out, rows = M11.fold_refinery_mining(io, ['GHA'])
        self.assertEqual(K11.fold_conservation(io, out, rows, ['GHA'], M11.SAM_REFINERY_MINING), (0, ''))
        bad = out.copy()
        bad.loc[(bad['region'] == 'GHA') & (bad['row'] == 'dom_B06'), 'pet'] += 1.0         # B06 gains more than was moved
        n, det = K11.fold_conservation(io, bad, rows, ['GHA'], M11.SAM_REFINERY_MINING)
        self.assertEqual(n, 1)
        self.assertIn('column total', det)
        short = [dict(r, moved_to_b06_musd=r['moved_to_b06_musd'] - 1.0) for r in rows]     # report understates the move
        self.assertEqual(K11.fold_conservation(io, out, short, ['GHA'], M11.SAM_REFINERY_MINING)[0], 1)
        left = out.copy()
        left.loc[(left['region'] == 'GHA') & (left['row'] == 'dom_ore'), 'pet'] = 1.0       # a Mining cell not cleared
        left.loc[(left['region'] == 'GHA') & (left['row'] == 'dom_B06'), 'pet'] -= 1.0
        self.assertIn('not zero', K11.fold_conservation(io, left, rows, ['GHA'], M11.SAM_REFINERY_MINING)[1])

    def test_regions_from_the_s05_switch(self):
        members = {'GHA': ['GHA'], 'XNF': ['DZA', 'SDN'], 'USA': ['USA']}
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'g.csv')
            with open(p, 'w') as fh:
                fh.write('guard,value,parameter\nnational_tables,ifpri_sam_own,GHA;SDN\n')
            self.assertEqual(M11.sam_own_regions(p, members), ['GHA', 'XNF'])
            with open(p, 'w') as fh:
                fh.write('guard,value,parameter\nnational_tables,off,GHA;SDN\n')
            self.assertEqual(M11.sam_own_regions(p, members), [])


SEC = [s for g in NT.G for s in NT.GROUPS[g]]
N = len(SEC)
AGENTS = SEC + ['p', 'g', 'i']
X_C, ST_C, GR_C, OUT_C = N + 3, N + 4, N + 5, N + 6
TLS_R, VA_R, OUT_R = 2 * N, 2 * N + 1, 2 * N + 2
LAY = (SEC, N, N + 3, AGENTS, X_C, ST_C, GR_C, OUT_C, OUT_R, TLS_R, VA_R, 2 * N + 3, N + 7)


def _sam():
    """a balanced group-level SAM (sam_full's shape): every group makes 100, buys 1 of each group (20% imported),
    pays 2 of product tax, and sells 20 in exports, 40 to households, 5, 10 and 5 to G, I and stocks"""
    cols = list(NT.G) + list(NT.FINAL)
    use = pd.DataFrame(0.0, index=NT.G, columns=cols)
    use[list(NT.G)] = 1.0
    use['p'], use['g'], use['i'], use['st'] = 50.0, 6.25, 12.5, 6.25
    imp = use * 0.2
    dom = use - imp
    dom['X'] = 20.0
    imp['X'] = 0.0
    tls = pd.Series(0.0, index=cols)
    tls[list(NT.G)] = 2.0
    out = pd.Series(100.0, index=NT.G)
    va = out - use[list(NT.G)].sum(axis=0) - tls[list(NT.G)]
    return dict(dom=dom, imp=imp, tls=tls, va=va, out=out, m=pd.Series(0.2, index=NT.G), va_share=va / va.sum())


def _donor(ore_nfm=0.0, pet_b06=0.0):
    """a donor table of 10 output per sector, 0.05 of each sector's goods (plus 0.01 imported), 0.2 of product tax and VA
    as the remainder; pet_b06 is crude bought by refining on top, ore_nfm the domestic ore bought by nfm (0 by default),
    both out of VA"""
    T = np.zeros((2 * N + 3, N + 7))
    T[:N, :N], T[N:2 * N, :N], T[TLS_R, :N] = 0.05, 0.01, 0.2
    T[SEC.index('B06'), SEC.index('pet')] += pet_b06
    T[SEC.index('ore'), SEC.index('nfm')] = ore_nfm
    T[OUT_R, :N] = 10.0
    T[VA_R, :N] = 10.0 - T[:2 * N, :N].sum(axis=0) - T[TLS_R, :N]
    T[:N, N:N + 3] = 1.0
    T[:N, X_C] = 1.0
    return T


def _check_balance(tc, T):
    out = T[OUT_R, :N]
    tc.assertTrue(np.allclose(T[:2 * N, :N].sum(axis=0) + T[TLS_R, :N] + T[VA_R, :N], out, atol=1e-6))
    tc.assertTrue(np.allclose(T[:N, :N + 3].sum(axis=1) + T[:N, X_C] + T[:N, ST_C], out, atol=1e-6))


class DonorRecipe(unittest.TestCase):
    def test_refining_and_power_only(self):
        self.assertEqual(NT.DONOR_RECIPE, ('pet', 'ely'))
        self.assertTrue(set(NT.DONOR_RECIPE) <= set(NT.FIXED))

    def test_columns_take_the_donor_recipe(self):
        ref = _donor(pet_b06=3.0)
        T, info = NT.own_table(_sam(), ref, np.ones(N), *LAY)
        _check_balance(self, T)
        self.assertEqual(info['donor_recipe'], ['ely', 'pet'])
        for s in NT.DONOR_RECIPE:
            k = SEC.index(s)
            o = T[OUT_R, k]
            self.assertGreater(o, 0)
            # §33-34: product taxes at the SAM group's rate (2 of 100), the donor's VA per unit, inputs take the rest
            self.assertAlmostEqual(T[TLS_R, k] / o, 0.02, places=9)
            self.assertAlmostEqual(T[VA_R, k] / o, ref[VA_R, k] / 10.0, places=9)
            f = (10.0 - ref[VA_R, k] - 0.2) / ref[:2 * N, k].sum()                    # inputs scaled to the room
            for h in NT.G:                                                               # donor input mix by supplying group
                rows = [SEC.index(x) for x in NT.GROUPS[h]]
                rows = rows + [N + i for i in rows]
                self.assertAlmostEqual(T[rows, k].sum() / o, f * ref[rows, k].sum() / 10.0, places=9)
        # the CHEM group's SAM block less the pet column goes to chm, pha and rpl, which keep positive VA
        rest = [SEC.index(s) for s in ('chm', 'pha', 'rpl')]
        self.assertTrue((T[VA_R, rest] > 0).all())

    def test_clipped_block_leaves_the_rest_its_va(self):
        # refining buys more Mining than the whole CHEM block did in the SAM: the MIN cell of the rest clips at zero,
        # the rest of the block is scaled back to the rest's outputs and VA does not collapse
        T, _ = NT.own_table(_sam(), _donor(pet_b06=200.0), np.ones(N), *LAY)
        _check_balance(self, T)
        rest = [SEC.index(s) for s in ('chm', 'pha', 'rpl')]
        mins = [SEC.index(s) for s in NT.GROUPS['MIN']]
        self.assertLess(abs(T[mins][:, rest].sum() + T[[N + i for i in mins]][:, rest].sum()), 1e-6)
        self.assertTrue((T[VA_R, rest] > 0.2 * T[OUT_R, rest]).all())


class RowsClosedNotStocked(unittest.TestCase):
    """Beta v6 review §31: what the DONOR_RECIPE columns buy less (or more) of a group than the SAM block did is closed on
    the rows by va_sections.close_rows, so each group's stock change stays the SAM's (5 of domestic product here)."""
    def test_stock_change_stays_the_sams(self):
        for pet_b06 in (3.0, 200.0):
            T, info = NT.own_table(_sam(), _donor(pet_b06=pet_b06), np.ones(N), *LAY)
            _check_balance(self, T)
            self.assertTrue(info['rows_closed']['gap_musd'])                     # there was a gap to close
            for g in NT.G:
                rows = [SEC.index(x) for x in NT.GROUPS[g]]
                self.assertAlmostEqual(T[rows, ST_C].sum(), 5.0, places=6, msg=g)
            self.assertAlmostEqual(T[SEC.index('ely'), ST_C], 5.0, places=6)    # no electricity stock from the gap

    def test_donor_column_keeps_the_rule1_output(self):
        # §34: however heavy the donor's crude bill, the pet column is fitted to its rule-1 output (inputs scaled), so no
        # unsold pet appears; the cut in what the rest of CHEM buys is closed on the supplying rows
        k = SEC.index('pet')
        T3, _ = NT.own_table(_sam(), _donor(pet_b06=3.0), np.ones(N), *LAY)
        T2, i2 = NT.own_table(_sam(), _donor(pet_b06=200.0), np.ones(N), *LAY)
        self.assertAlmostEqual(T2[OUT_R, k], T3[OUT_R, k], places=6)
        self.assertNotIn('pet', i2['rows_closed']['gap_musd'])


class OwnRowGapOnDiagonal(unittest.TestCase):
    """Beta v6 review §33: the unsold output of a DONOR_RECIPE sector itself (the SAM diagonal its donor column does not buy)
    goes back on its diagonal, which the UNSD own-use step then nets out, instead of to households."""
    def test_power_gap_netted_as_own_use(self):
        ely = SEC.index('ely')
        Ta, ia = NT.own_table(_sam(), _donor(), np.ones(N), *LAY)
        Tb, ib = NT.own_table(_sam(), _donor(), np.ones(N), *LAY, own_use={'ely': 0.05})
        _check_balance(self, Tb)
        self.assertNotIn('ely', ia['rows_closed']['to_own_use'])
        gap = ib['rows_closed']['to_own_use']['ely']
        self.assertGreater(gap, 0)
        self.assertAlmostEqual(Tb[ely, ely] / Tb[OUT_R, ely], 0.05, places=9)            # the UNSD own-use share
        self.assertLess(Tb[ely, N], Ta[ely, N] - 0.5 * gap)                               # households do not take it


class OreToNfmGrossUp(unittest.TestCase):
    def test_min_grossed_up_by_the_donor_ore_sale(self):
        bx = pd.Series({'nfm': 15.0, 'ore': 5.0})              # measured Mining exports mostly cathode
        T0, i0 = NT.own_table(_sam(), _donor(), np.ones(N), *LAY, exports=bx)
        T1, i1 = NT.own_table(_sam(), _donor(ore_nfm=4.0), np.ones(N), *LAY, exports=bx)
        _check_balance(self, T1)
        self.assertEqual(i0['ore_to_nfm_gross_up'], 0.0)
        mins = [SEC.index(s) for s in NT.GROUPS['MIN']]
        k_ore, k_nfm = SEC.index('ore'), SEC.index('nfm')
        # the gross-up is the donor coefficient (4 of 10) times nfm's rule-1 output: 15 of the 20 Mining exports (BACI)
        # plus 1/8 of the 75 domestic sales (100 less 20 exports and 5 domestic stock change) by the donor's 8 equal sectors
        g = i1['ore_to_nfm_gross_up']
        self.assertAlmostEqual(g, 0.4 * (15.0 + 75.0 / 8), places=3)
        self.assertAlmostEqual(T1[OUT_R, mins].sum() - T0[OUT_R, mins].sum(), g, places=3)
        self.assertGreater(T1[k_ore, k_nfm], 10 * T0[k_ore, k_nfm])          # the sale sits on ore -> nfm
        self.assertGreater(T1[OUT_R, k_ore], T0[OUT_R, k_ore])
        # nothing outside the Mining group moves
        other = [k for k in range(N) if k not in mins]
        self.assertTrue(np.allclose(T1[VA_R, other], T0[VA_R, other], rtol=1e-6))


if __name__ == '__main__':
    unittest.main()


class DonorSplitInsideGroup(unittest.TestCase):
    """v6.1 item 1: a DONOR_RECIPE column buys a group's sectors in the donor's own split, so the row RAS cannot move
    the donor's coal and gas purchase of hydro power onto stl, msp, fmp and nfm."""
    MIN = NT.GROUPS['MIN']

    def _ely_min(self, zero_prod=()):
        ref = _donor()
        k = SEC.index('ely')
        ref[SEC.index('coa'), k] += 2.0          # the donor's thermal power buys coal
        ref[VA_R, k] -= 2.0
        T, info = NT.own_table(_sam(), ref, np.ones(N), *LAY, zero_prod=zero_prod)
        _check_balance(self, T)
        tot = {s: T[SEC.index(s), k] + T[N + SEC.index(s), k] for s in self.MIN}
        return T, info, {s: v / sum(tot.values()) for s, v in tot.items()}

    def test_power_keeps_the_donors_split(self):
        _, info, sh = self._ely_min()
        others = [sh[s] for s in self.MIN if s != 'coa']
        self.assertTrue(np.allclose(others, others[0], atol=1e-12))     # the donor buys the non-coal sectors alike
        self.assertGreater(sh['coa'], 0.7)                                # (the pre-fix RAS gave coal 0.35, metals 0.38)
        self.assertLess(sum(sh[s] for s in ('stl', 'msp', 'fmp', 'nfm')), 0.17)

    def test_coal_a_member_does_not_make_is_imported_not_metals(self):
        _, _, base = self._ely_min()
        T, info, sh = self._ely_min(zero_prod=('coa',))
        k = SEC.index('ely')
        self.assertEqual(T[SEC.index('coa'), k], 0.0)                       # no domestic coal
        self.assertGreater(T[N + SEC.index('coa'), k], 0.0)                 # imported instead
        for s in self.MIN:                                                  # the split does not move (pre-fix: metals 0.57)
            self.assertAlmostEqual(sh[s], base[s], places=9)
        self.assertIn('MIN', info['donor_split_imported'])

    def test_donor_split_unit(self):
        ref = np.zeros((2 * 3 + 3, 5))
        ref[0, 3], ref[1, 3], ref[2, 3] = 6.0, 2.0, 2.0          # domestic split of column 3 over a 3-sector group
        ref[3 + 0, 3], ref[3 + 2, 3] = 1.0, 3.0                  # imported split
        tgt = np.array([0.0, 0.0, 0.0, 10.0])
        imp_t = np.array([0.0, 0.0, 0.0, 4.0])
        cells, cells_m, dr_k = NT.donor_split(ref, [0, 1, 2], [0, 1, 2, 3], 3, [3], tgt, imp_t, np.array([2.0, 5.0, 5.0]))
        self.assertEqual(dr_k, [3])
        self.assertTrue(np.allclose(cells['cells'][:, 3], [2.0, 2.0, 2.0]))     # 6 wanted, 2 made: 4 imported
        self.assertAlmostEqual(cells['over'], 4.0)
        self.assertTrue(np.allclose(cells_m[:, 3], [1.0 + 4.0, 0.0, 3.0]))
        none, _, k0 = NT.donor_split(ref, [0, 1, 2], [0, 1, 2, 3], 3, [], tgt, imp_t, np.ones(3))
        self.assertEqual(k0, [])
