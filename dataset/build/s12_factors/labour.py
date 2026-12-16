# S12 factor shares: labour groups (dataset/build/s12_factors/labour.py).
#
# What it does: turns ILOSTAT employment and earnings into the share of each
# ISIC section's labour bill paid to each of the five GTAP labour groups
# (GTAP 12 ch.14B, eqs.14.1-14.4). It also handles national cross tables
# (rule F16a) and the optional fill of suppressed ILOSTAT cells.
# Reads: nothing from disk; frames come from s12_factors/sources.py through
# the stage entry s12_factors.py.
# Returns: share frames (iso3, section, group, share) and meta frames that say
# which years, ISCO version and wage sources each country used.
# How it fits: s12_factors.py turns these country shares into region shares
# and applies them to the labour value of each region x sector. Switches:
# labour_matrix, labour_national_tables and labour_suppressed_cells
# (config/s12, see config.py).
"""Country labour-payment shares by ISIC section and GTAP labour group (GTAP 12 ch.14B).

The four ILOSTAT series are employment by occupation, employment by industry, earnings by occupation
and earnings by industry (Table 14.17). A country enters only when all four share a year window
(ch.14B p.6); otherwise it is excluded here and the stage fills it (F16c).
"""
import numpy as np
import pandas as pd

from .method import LABOUR5, SECTIONS, calibrate_wages, wage_beta, year_window

# Adequacy thresholds for a country to enter (counts of the 9 ISCO major
# groups or of ISIC sections; source not recorded in code).
MIN_OCC = 6          # major groups with workers
MIN_OCC_WAGE = 5     # major groups with an earnings observation
MIN_IND_WAGE = 5     # sections with an earnings observation


# Keeps one ILOSTAT survey per country, year and series.
def pick_source(df):
    """One source per country, year and series: the household labour force survey (code BA) when present,
    else the source with the most categories, then the larger total, then the code (not in the GTAP text)."""
    g = df.groupby(['iso3', 'year', 'source']).agg(n=('code', 'nunique'), tot=('value', 'sum')).reset_index()
    # ba = 1 for a labour force survey source (code starting "BA").
    g['ba'] = g['source'].str.startswith('BA').astype(int)
    g = g.sort_values(['iso3', 'year', 'ba', 'n', 'tot', 'source'], ascending=[True, True, False, False, False, True])
    keep = g.groupby(['iso3', 'year']).head(1)[['iso3', 'year', 'source']]
    return df.merge(keep, on=['iso3', 'year', 'source'])


# Keeps ISCO-08 rows, or ISCO-88 rows where the country-year has no ISCO-08.
def pick_isco(df):
    """ISCO-08 where a country-year has it, else ISCO-88 major groups taken one to one."""
    has08 = df[df['cls'] == 'ISCO08'][['iso3', 'year']].drop_duplicates().assign(h=1)
    df = df.merge(has08, on=['iso3', 'year'], how='left')
    df = df[(df['cls'] == 'ISCO08') | df['h'].isna()].drop(columns='h')
    return df


# Vector of values over codes (mean over the rows of each code; NaN if none).
def _vec(df, codes):
    s = df.groupby('code')['value'].mean()
    return np.array([s.get(c, np.nan) for c in codes], float)


# Labour-group shares of each country from the four ILOSTAT series.
def country_shares(occ, ind, wocc, wind, groups9, base_year, cross=None):
    """Returns (shares, meta). shares: frame iso3, section, group, share (sum over groups = 1 per section).
    meta: frame iso3, years, isco, n_occ, n_occ_wage, n_ind_wage, flags, status (used / excluded reason).
    cross: observed occupation x section employment; when given, a country with a cross table in the
    window uses it as N_ij instead of eq.14.1 (its own margins), and the meta row says so."""
    occ, wocc = pick_isco(pick_source(occ)), pick_isco(pick_source(wocc))
    if cross is not None:
        # The cross table code becomes occupation + section for the pick, then back
        # to the occupation digit.
        cross = pick_isco(pick_source(cross.assign(code=cross['code'] + cross['section'])).assign(code=lambda d: d['code'].str[0]))
    ind, wind = pick_source(ind), pick_source(wind)
    occ9 = [str(i) for i in range(1, 10)]
    out, meta = [], []
    yrs = {k: set(map(tuple, d[['iso3', 'year']].drop_duplicates().values)) for k, d in
           (('o', occ), ('i', ind), ('wo', wocc), ('wi', wind))}
    countries = sorted(set(occ['iso3']) | set(ind['iso3']))
    for c in countries:
        # Years in which all four series are observed.
        common = [y for (cc, y) in yrs['o'] if cc == c and (c, y) in yrs['i'] and (c, y) in yrs['wo'] and (c, y) in yrs['wi']]
        win = year_window(common, base_year)
        if not win:
            meta.append(dict(iso3=c, years='', isco='', status='excluded: no common window of the four series'))
            continue
        sel = lambda d: d[(d['iso3'] == c) & d['year'].isin(win)]
        o, i, wo, wi = sel(occ), sel(ind), sel(wocc), sel(wind)
        # average over the window (ch.14B p.6): mean of each cell over the years it is observed
        N_occ = np.nan_to_num(_vec(o, occ9))
        N_ind = np.nan_to_num(_vec(i, SECTIONS))
        w_occ = _vec(wo, occ9)
        w_ind = _vec(wi, SECTIONS)
        flags = []
        n_occ = int((N_occ > 0).sum())
        n_ow = int((np.isfinite(w_occ) & (N_occ > 0)).sum())
        n_iw = int((np.isfinite(w_ind) & (N_ind > 0)).sum())
        rec = dict(iso3=c, years=' '.join(map(str, win)), isco=','.join(sorted(set(o['cls']))), n_occ=n_occ,
                   n_occ_wage=n_ow, n_ind_wage=n_iw)
        # Too few observed cells: the country is excluded (filled by F16c later).
        if n_occ < MIN_OCC or n_ow < MIN_OCC_WAGE or n_iw < MIN_IND_WAGE or N_ind.sum() <= 0:
            meta.append(dict(rec, status=f'excluded: too few cells (occ {n_occ}, occ wages {n_ow}, industry wages {n_iw})'))
            continue
        # A missing occupation wage takes the employment-weighted mean of the
        # observed ones.
        miss = (N_occ > 0) & ~np.isfinite(w_occ)
        if miss.any():
            fill = float(np.average(w_occ[~miss & (N_occ > 0)], weights=N_occ[~miss & (N_occ > 0)]))
            flags.append('occ_wage_missing_' + '+'.join(np.array(occ9)[miss]) + '_country_mean')
            w_occ = np.where(miss, fill, w_occ)
        w_occ = np.where(N_occ > 0, w_occ, 0.0)
        # Sections with workers but no wage: their wage constraint is dropped.
        dropped = [s for s, n, w in zip(SECTIONS, N_ind, w_ind) if n > 0 and not np.isfinite(w)]
        if dropped:
            flags.append('industry_wage_missing_' + '+'.join(dropped) + '_constraint_dropped')
        N_obs, nmode = None, 'eq14.1'
        # Observed cross table (if given and wide enough) replaces eq.14.1; its own
        # row and column sums become the margins.
        if cross is not None:
            x = cross[(cross['iso3'] == c) & cross['year'].isin(win)]
            if len(x):
                t = x.groupby(['code', 'section', 'year'])['value'].sum().groupby(['code', 'section']).mean()
                M = np.array([[t.get((o9, s), 0.0) for s in SECTIONS] for o9 in occ9])
                if M.sum() > 0 and (M.sum(axis=1) > 0).sum() >= MIN_OCC:
                    N_obs, nmode = M, 'observed cross table'
                    gap = (M.sum(axis=1) > 0) & (w_occ <= 0)
                    if gap.any():
                        w_occ = np.where(gap, float(np.average(w_occ[w_occ > 0], weights=N_occ[w_occ > 0])), w_occ)
                        flags.append('occ_wage_missing_cross_' + '+'.join(np.array(occ9)[gap]) + '_country_mean')
                    N_occ, N_ind = M.sum(axis=1), M.sum(axis=0)
                    w_occ = np.where(N_occ > 0, w_occ, 0.0)
        rec['n_matrix'] = nmode
        out += _calibrated_shares(c, N_occ, N_ind, w_occ, w_ind, N_obs, groups9, flags)
        meta.append(dict(rec, flags=';'.join(sorted(set(flags))), status='used'))
    return pd.DataFrame(out), pd.DataFrame(meta)


# Runs the wage fit and sums the nine ISCO groups into the five GTAP groups.
def _calibrated_shares(c, N_occ, N_ind, w_occ, w_ind, N_obs, groups9, flags):
    """eqs.14.1-14.4 for one country and the five-group payment shares by section (a section without workers takes
    the national shares; flagged)."""
    # Wage-fit weights; 1e-12 avoids zero weights in the mean.
    beta = np.where(N_occ > 0, wage_beta(np.where(N_occ > 0, w_occ, 1.0), np.maximum(N_occ, 1e-12)), 1.0)
    N, W, S = calibrate_wages(N_occ, N_ind, w_occ, w_ind, beta, N_obs)
    tot_pay = (W * N).sum(axis=1)
    # nat = national payment shares by occupation, used for an empty section.
    nat = tot_pay / tot_pay.sum()
    out = []
    for j, sec in enumerate(SECTIONS):
        col = S[:, j] if N[:, j].sum() > 0 else nat
        if N[:, j].sum() <= 0:
            flags.append(f'section_{sec}_no_workers_national_shares')
        for g in LABOUR5:
            out.append(dict(iso3=c, section=sec, group=g,
                            share=float(sum(col[k] for k, gg in enumerate(groups9) if gg == g))))
    return out


# Latest year of one country's series at or before the base year.
def _latest(df, c, base_year, codes):
    """One country's ILOSTAT series in its latest year at or before the base year (one source, ISCO-08 first):
    (vector over codes, NaN where unobserved; year or None)."""
    d = df[(df['iso3'] == c) & (df['year'] <= base_year)]
    if d.empty:
        return np.full(len(codes), np.nan), None
    if 'cls' in d.columns and d['cls'].isin(('ISCO08', 'ISCO88')).any():
        d = pick_isco(pick_source(d))
    else:
        d = pick_source(d)
    y = int(d['year'].max())
    return _vec(d[d['year'] == y], codes), y


PROFILE_MAX_AGE = 5     # an ILOSTAT occupation profile used to share a combined source group is at most this old


# ISCO profile of each country, used to split a combined national code.
def occ_profiles(occ, countries, base_year):
    """ILOSTAT employment by ISCO major group, latest year at or before the base year: {iso3: (9,) shares}, kept only
    where the year is at most PROFILE_MAX_AGE before the base year and all nine groups have workers (a country that
    publishes two groups as one, as JPN does for ISCO 2 and 3, cannot share them out)."""
    occ9 = [str(i) for i in range(1, 10)]
    out = {}
    for c in countries:
        v, y = _latest(occ, c, base_year, occ9)
        v = np.nan_to_num(v)
        if y is not None and y >= base_year - PROFILE_MAX_AGE and (v > 0).all():
            out[c] = v / v.sum()
    return out


# Relative occupation wages (wage / country mean) of each country.
def wage_relatives(occ, wocc, countries, base_year):
    """Occupation wage relative to the employment-weighted country mean, latest ILOSTAT year at or before the base
    year: {iso3: (9,) with NaN where unobserved}. Used as the wage prior of a national table without ILOSTAT
    occupation earnings (the regional profile, as F16c takes regional averages)."""
    occ9 = [str(i) for i in range(1, 10)]
    out = {}
    for c in countries:
        w, y = _latest(wocc, c, base_year, occ9)
        n, _ = _latest(occ, c, base_year, occ9)
        ok = np.isfinite(w) & (np.nan_to_num(n) > 0) & (w > 0)
        if y is None or ok.sum() < MIN_OCC_WAGE:
            continue
        m = float(np.average(w[ok], weights=n[ok]))
        out[c] = np.where(ok, w / m, np.nan)
    return out


# Labour-group shares from national employment tables (F16a).
def national_shares(tabs, wocc, wind, groups9, base_year, wage_prior):
    """GTAP 12 ch.14B with a national employment table (rule F16a; QA review B-02).
    tabs: {iso3: dict(N (9 x sections) or None for margins, N_occ, N_ind, year, source)}. Employment is the national
    table (a cross table is N_ij, as labour_matrix observed; margins go through eq.14.1). Wages are ILOSTAT's, the
    latest year at or before the base year: occupation earnings where at least MIN_OCC_WAGE groups are observed (a
    missing group takes the regional relative wage at the country's level), else the regional relative wage profile
    wage_prior[iso3]; industry earnings where at least MIN_IND_WAGE sections are observed, scaled so their
    employment-weighted mean equals the occupation one (the two series can be from different years), else no
    industry constraint. Returns (shares, meta) as country_shares."""
    occ9 = [str(i) for i in range(1, 10)]
    out, meta = [], []
    for c, t in sorted(tabs.items()):
        flags = []
        N_occ, N_ind = np.asarray(t['N_occ'], float), np.asarray(t['N_ind'], float)
        w_occ, yo = _latest(wocc, c, base_year, occ9)
        # Regional relative wage prior; a missing value is set to the mean (1).
        prior = np.asarray(wage_prior[c], float)
        if not np.isfinite(prior).all():
            flags.append('wage_prior_missing_' + '+'.join(np.array(occ9)[~np.isfinite(prior)]) + '_at_mean')
            prior = np.where(np.isfinite(prior), prior, 1.0)
        obs = np.isfinite(w_occ) & (N_occ > 0) & (np.nan_to_num(w_occ) > 0)
        # Enough observed occupation wages: fill gaps with prior x lvl, where lvl is
        # the ratio of observed to prior mean wage.
        if obs.sum() >= MIN_OCC_WAGE:
            lvl = float(np.average(w_occ[obs], weights=N_occ[obs]) / np.average(prior[obs], weights=N_occ[obs]))
            miss = (N_occ > 0) & ~obs
            if miss.any():
                flags.append('occ_wage_missing_' + '+'.join(np.array(occ9)[miss]) + '_regional_relative')
            w_occ = np.where(obs, w_occ, prior * lvl)
            wsrc = f'ILOSTAT {yo}'
        else:
            w_occ, wsrc = prior.copy(), 'regional relative wage profile'
            flags.append('occ_wage_regional_profile')
        w_occ = np.where(N_occ > 0, w_occ, 0.0)
        w_ind, yi = _latest(wind, c, base_year, list(SECTIONS))
        ok = np.isfinite(w_ind) & (N_ind > 0) & (np.nan_to_num(w_ind) > 0)
        # Industry wages scaled by k so their employment-weighted mean equals the
        # occupation wage mean (the two can be from different years).
        if ok.sum() >= MIN_IND_WAGE:
            k = float(np.average(w_occ, weights=N_occ) / np.average(w_ind[ok], weights=N_ind[ok]))
            w_ind = np.where(ok, w_ind * k, np.nan)
            isrc = f'ILOSTAT {yi}'
            dropped = [s for s, n, o in zip(SECTIONS, N_ind, ok) if n > 0 and not o]
            if dropped:
                flags.append('industry_wage_missing_' + '+'.join(dropped) + '_constraint_dropped')
        else:
            w_ind, isrc = np.full(len(SECTIONS), np.nan), 'none'
            flags.append('no_industry_wages_occupation_wages_only')
        out += _calibrated_shares(c, N_occ, N_ind, w_occ, w_ind, t['N'], groups9, flags)
        meta.append(dict(iso3=c, years=str(t['year']), isco='national', n_occ=int((N_occ > 0).sum()), n_occ_wage=int(obs.sum()),
                         n_ind_wage=int(ok.sum()), n_matrix='national cross table' if t['N'] is not None else 'national margins, eq14.1',
                         flags=';'.join(sorted(set(flags))), status='used', source=t['source'], occ_wage_source=wsrc, ind_wage_source=isrc))
    return pd.DataFrame(out), pd.DataFrame(meta)


# RAS: alternately scale rows then columns of the seed to the targets until
# rows match within tol (relative to the total) or iters passes are done.
def ras(N, rows, cols, iters=200, tol=1e-10):
    """Biproportional scaling of a non-negative seed to row and column totals (rows rescaled to sum to the column
    total). Returns the scaled matrix; rows or columns with a zero seed stay zero."""
    N = np.asarray(N, float).copy()
    # Row targets are rescaled to the column total so the two sets agree.
    r = np.asarray(rows, float) * (np.sum(cols) / np.sum(rows))
    c = np.asarray(cols, float)
    for _ in range(iters):
        rs = N.sum(axis=1)
        N *= np.divide(r, rs, out=np.ones_like(r), where=rs > 0)[:, None]
        cs = N.sum(axis=0)
        N *= np.divide(c, cs, out=np.ones_like(c), where=cs > 0)[None, :]
        if np.abs(N.sum(axis=1) - r)[N.sum(axis=1) > 0].max(initial=0.0) <= tol * max(1.0, r.sum()):
            break
    return N


# Optional fill of suppressed ILOSTAT occupation x activity cells (switch
# labour_suppressed_cells). The fill only adds measured employment that
# ILOSTAT publishes in totals but hides at cell level.
# ------------------------------------------------------------------ beta v6.1: suppressed occupation x activity cells
# Occupation codes in the detail file: ISCO 0-9 and X (not classified).
OCC_ALL = tuple('0123456789') + ('X',)
# ILOSTAT skill levels of the ISCO-08 major groups (ILO 2012, ISCO-08 vol.1 Table 1; checked on the file: where every
# cell of a group is published, the group's OCU_SKILL row equals their sum in over 99% of division-years)
SKILL_OF = {'1': 'L3-4', '2': 'L3-4', '3': 'L3-4', '4': 'L2', '5': 'L2', '6': 'L2', '7': 'L2', '8': 'L2', '9': 'L1'}
FILL_TOL = 1e-6     # thousands of persons; a residual below this is ILOSTAT rounding


# Weights to share a residual over suppressed cells.
def occ_weights(cells, geo_of):
    """Spreading weights for suppressed cells (our assumption, not in the GTAP text): the occupation mix of the same
    ISIC section in the other countries of the geographic region, else in all other countries, else equal. Only
    country x section x year rows with every occupation cell published enter (a suppressed cell there is not a zero;
    reviewer §45). cells: iso3, section, code (OCC_ALL), year, value (NaN = suppressed).
    Returns w(iso3, section, geo) -> (Series over OCC_ALL, source)."""
    # A country x section x year with any suppressed cell is left out of the
    # weights, since its published cells are not the full mix.
    supp = cells[cells['value'].isna()][['iso3', 'section', 'year']].drop_duplicates().assign(_s=1)
    pub = cells.merge(supp, on=['iso3', 'section', 'year'], how='left')
    pub = pub[pub['_s'].isna() & pub['value'].notna()]
    t = pub.groupby(['iso3', 'section', 'year', 'code'])['value'].sum().unstack('code').reindex(columns=list(OCC_ALL)).fillna(0.0)
    t = t[t.sum(axis=1) > 0]
    t = t.div(t.sum(axis=1), axis=0).groupby(level=['iso3', 'section']).mean()
    t['geo'] = [geo_of.get(c, '') for c in t.index.get_level_values(0)]
    by_sec = {sec: d for sec, d in t.groupby(level='section')}

    # Weight lookup: same section in the geographic region, else the world,
    # else equal weights.
    def w(c, sec, geo):
        d = by_sec.get(sec)
        if d is not None:
            d = d[d.index.get_level_values(0) != c]
            g = d[d['geo'] == geo] if geo else d.iloc[0:0]
            for pool, src in ((g, 'region'), (d, 'world')):
                if len(pool):
                    return pool[list(OCC_ALL)].mean(), src
        return pd.Series(1.0, index=list(OCC_ALL)), 'equal'
    return w


# Spreads mass over codes by weights wv.
def _spread(mass, codes, wv):
    """mass over codes in proportion to wv (equal where the weights of all codes are 0)."""
    x = wv.reindex(codes).fillna(0.0)
    x = x / x.sum() if x.sum() > 0 else pd.Series(1.0 / len(codes), index=codes)
    return mass * x


# Fills suppressed cells in three steps (see the docstring).
def fill_suppressed(detail, ind, geo_of, base_year=None, tol=FILL_TOL):
    """Beta v6.1: put ILOSTAT's measured but unpublished employment back on the suppressed occupation cells, keeping
    every published cell. detail: SRC.ilostat_cross_detail; ind: SRC.ilostat ECO_ISIC4 section totals (published).

    For each country, year and source the stage uses (the v6 pick: pick_source then pick_isco on the published cells):
      1. a division whose skill-level row (OCU_SKILL L1, L2, L3-4) is published: that row less the group's published
         cells goes to the group's suppressed cells (ISCO-08 only);
      2. a division whose total is published: the total less all published cells and less step 1 goes to the other
         suppressed cells;
      3. a section with divisions whose total is suppressed: the section total of the same survey (EMP_TEMP_SEX_ECO,
         same source and year) less the published division totals and less the measured cells of those divisions goes
         to their remaining suppressed cells.
    Within a step the mass is spread over the suppressed cells by occ_weights. A residual with no suppressed cell to
    take it is left out (reported as unassigned). Returns (cross, rows, keys): cross in the SRC.ilostat_cross layout (codes
    1-9 by section), rows one per filled country x year x section (section_total_over_half: step 3 put more than half
    the published ISCO 1-9 employment, where ECO and EC2 may disagree), keys the picked iso3, year, source, cls. base_year: years after it are left out (the stage
    uses none of them)."""
    if base_year is not None:
        detail = detail[detail['year'] <= base_year]
    occ_det = detail[detail['cls'].isin(('ISCO08', 'ISCO88'))]
    pub = occ_det[occ_det['code'].isin([str(i) for i in range(1, 10)]) & occ_det['value'].notna()]
    pub_sec = pub.groupby(['iso3', 'source', 'cls', 'code', 'section', 'year'], as_index=False)['value'].sum()
    keys = pick_isco(pick_source(pub_sec.assign(code=pub_sec['code'] + pub_sec['section'])))[['iso3', 'year', 'source', 'cls']].drop_duplicates()
    det = occ_det.merge(keys, on=['iso3', 'year', 'source', 'cls'])
    w = occ_weights(det[det['code'].isin(OCC_ALL)], geo_of)
    sk = detail[detail['cls'] == 'SKILL'].merge(keys[keys['cls'] == 'ISCO08'][['iso3', 'year', 'source']], on=['iso3', 'year', 'source'])
    skv = sk.set_index(['iso3', 'source', 'year', 'division', 'code'])['value']
    eco = ind.groupby(['iso3', 'source', 'year', 'code'])['value'].sum()
    out, rows = [], []
    # One pass per country, source, year, ISCO version and section.
    for (c, src, yr, cls, sec), d in det.groupby(['iso3', 'source', 'year', 'cls', 'section']):
        wv, wsrc = w(c, sec, geo_of.get(c, ''))
        add = pd.Series(0.0, index=list(OCC_ALL))
        r1 = r2 = r3 = lost = 0.0
        pool, known, tot_pub = set(), 0.0, 0.0
        for div, dd in d.groupby('division'):
            cell = dd[dd['code'].isin(OCC_ALL)].set_index('code')['value']
            pubs = cell.dropna()
            supp = [o for o in OCC_ALL if o in cell.index and pd.isna(cell[o])]
            pinned, m1 = set(), 0.0
            # Step 1: skill-level rows (ISCO-08 only).
            if cls == 'ISCO08':
                for g in ('L1', 'L2', 'L3-4'):
                    a = skv.get((c, src, yr, div, g), np.nan)
                    if pd.isna(a):
                        continue
                    pinned.add(g)
                    rg = max(0.0, float(a) - float(pubs[[o for o in pubs.index if SKILL_OF.get(o) == g]].sum()))
                    sg = [o for o in supp if SKILL_OF.get(o) == g]
                    m1 += rg              # measured mass of the group, taken out of the totals below either way
                    if rg > tol and sg:
                        add = add.add(_spread(rg, sg, wv), fill_value=0.0)
                        r1 += rg
                    elif rg > tol:
                        lost += rg
            # Step 2: division total less published cells and less step 1.
            rest = [o for o in supp if SKILL_OF.get(o) not in pinned]
            tt = dd.loc[dd['code'] == 'TOTAL', 'value']
            if len(tt) and pd.notna(tt.iloc[0]):
                tot_pub += float(tt.iloc[0])
                r = max(0.0, float(tt.iloc[0]) - float(pubs.sum()) - m1)
                if r > tol and rest:
                    add = add.add(_spread(r, rest, wv), fill_value=0.0)
                    r2 += r
                elif r > tol:
                    lost += r
            # Division total suppressed: its cells wait for step 3.
            else:
                pool |= set(rest)
                known += float(pubs.sum()) + m1
        # Step 3: section total of the same survey less what is known.
        e = eco.get((c, src, yr, sec), np.nan)
        if (pool or known > 0) and pd.notna(e):
            r = max(0.0, float(e) - tot_pub - known)
            if r > tol and pool:
                add = add.add(_spread(r, sorted(pool), wv), fill_value=0.0)
                r3 += r
            elif r > tol:
                lost += r
        # New table: published ISCO 1-9 cells plus the added mass. Mass spread to
        # codes 0 and X does not enter the 1-9 table.
        p9 = d[d['code'].isin([str(i) for i in range(1, 10)])].groupby('code')['value'].sum(min_count=1).dropna()
        cells = p9.add(add[[str(i) for i in range(1, 10)]], fill_value=0.0)
        cells = cells[cells > 0]
        out += [dict(iso3=c, source=src, cls=cls, code=o, section=sec, year=int(yr), value=float(v)) for o, v in cells.items()]
        # One report row per filled section. The flag section_total_over_half is set
        # when step 3 adds more than half of published ISCO 1-9 employment.
        if r1 + r2 + r3 > 0:
            rows.append(dict(iso3=c, year=int(yr), source=src, section=sec, published_1_9=float(p9.sum()),
                             skill_rows=r1, division_totals=r2, section_total=r3, unassigned=lost, weights=wsrc,
                             skilled_added=float(add[['1', '2', '3']].sum()),
                             section_total_over_half=bool(r3 > 0.5 * float(p9.sum())),
                             **{f'add_{o}': float(add[o]) for o in OCC_ALL}))
    return (pd.DataFrame(out, columns=['iso3', 'source', 'cls', 'code', 'section', 'year', 'value']),
            pd.DataFrame(rows), keys)
