"""With/without China fix comparison of a twin build against its parent (China trade-gap scope section 7, 12 Dec 2026).

Usage (from dataset/build):
    python3 tools/china_twin_compare.py --parent ../stages_2024 --twin ../stages_2024_c --year 2024 --out <folder>
Writes <out>/china_twin_checks_<year>.md and .csv. Reads only finished stage outputs (S07, S09, S14), no raw data
apart from the WDI BoP extract (data/wdi_bop, already in MANIFEST).

Checks (scope section 7, with the independent review watchpoints of 11 Dec 16:37Z):
  1. CHN goods imports outside energy within 3% of China customs (the S07 importer-floor target: customs less
     re-imports, gold and HS 99, the stage's own figure).
  2. CHN services exports and imports equal its BoP (WDI BX/BM.GSR.NFSV.CD).
  3. TWN KOR MYS VNM THA JPN: total goods exports no higher than their own records (S07 floor partner list; report
     where a partner is not listed) and net exports % GDP no further from WDI than in the parent build.
  4. HKG retained imports unchanged (S07 retained_imports HKG after_musd, and HKG total imports in S14).
  5. World trade unchanged to 0.5% NET of the restored flows (watchpoint 1): world total change less the HK->CHN
     reroute added in S07, less CHN's services change, less the hub-routed flows put back (hub_routed_exporter_record)
     and plus the own-export-ceiling cut (15 Dec 2026: both are deliberate, so the check nets them like the reroute).
Check 6 (S16 hard checks and test shocks) is read from the S16 stage, not here.
"""
# File overview: report-only tool. Every number is USD million unless stated.
import argparse
import csv
import gzip
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # dataset/
ENERGY = {'coa', 'oil', 'gas', 'pet', 'ely'}   # energy sectors (S11 owns their trade; check 1 is outside energy)
PARTNERS = ('TWN', 'KOR', 'MYS', 'VNM', 'THA', 'JPN')


def sectors(stages):
    """Sector codes in S01 order; goods = up to 'omf' (ICIO C31T33), services = from 'wat' on (ely is energy)."""
    rows = [r['sector'] for r in csv.DictReader(open(f'{stages}/S01_sets_registry/output/sectors.csv'))]
    i = rows.index('omf')
    return set(rows[:i + 1]), set(rows[rows.index('wat'):])


def bilateral(stages):
    """S14 bilateral trade: list of (comm, src, dst, VXSB, VMSB)."""
    with gzip.open(f'{stages}/S14_final_assembly/output/bilateral_s14.csv.gz', 'rt') as f:
        return [(r['comm'], r['src'], r['dst'], float(r['VXSB']), float(r['VMSB'])) for r in csv.DictReader(f)]


def s07_vxsb(stages):
    """S07 goods trade (FOB, before S08-S14): list of (sector, exporter, importer, vxsb)."""
    with gzip.open(f'{stages}/S07_trade/output/vxsb_goods_s07r.csv.gz', 'rt') as f:
        return [(r['sector'], r['exporter'], r['importer'], float(r['vxsb_musd'])) for r in csv.DictReader(f)]


def margins(stages, region='CHN'):
    """S14 international transport margins of one region (USD million): (VTWR on its imports, its VST supply).
    BoP services include freight and insurance; S08/S14 move them out of the bilateral services rows into the
    GTAP margin arrays (GTAP 12 ch.10C), so the BoP comparison adds them back: imports + VTWR into the region,
    exports + the region's VST."""
    out = f'{stages}/S14_final_assembly/output'
    # VTWR: margin usage on each (comm, src, dst) flow; sum over flows arriving in the region
    with gzip.open(f'{out}/vtwr_s14.csv.gz', 'rt') as f:
        vtwr = sum(float(r['VTWR']) for r in csv.DictReader(f) if r['dst'] == region)
    # VST: margin services the region sells to the international transport pool
    vst = sum(float(r['VST']) for r in csv.DictReader(open(f'{out}/vst_s14.csv')) if r['region'] == region)
    return vtwr, vst


def s07_cap_basis(stages):
    """CHN imports on the S07 cap basis (all lines less the floor's excluded HS lines: energy and precious metals),
    before and after the reroute, from the twin's S07-Rhkchn report check: (before, after) in USD million, or None."""
    import json, re
    for c in json.load(open(f'{stages}/S07_trade/checks.json')):
        if c['id'] == 'S07-Rhkchn':
            m = re.search(r'CHN imports ([\d.]+) -> ([\d.]+)', c['value'])
            return (1000 * float(m.group(1)), 1000 * float(m.group(2))) if m else None
    return None


def s09_realised(stages, region='CHN'):
    """CHN services totals as S09 built them (S09-Rwdicap detail: 'CHN M x vs WDI y bn'), USD million: {'X': x, 'M': m}.
    This is where choice own_bop_both_sides acts, before S08/S14 move freight into the margin arrays."""
    import json, re
    out = {}
    for c in json.load(open(f'{stages}/S09_services/checks.json')):
        if c['id'] == 'S09-Rwdicap':
            for side, v in re.findall(region + r' ([XM]) ([\d.]+) vs WDI', c.get('detail', '')):
                out[side] = 1000 * float(v)
    return out


def floor_row(stages, region='CHN'):
    for r in csv.DictReader(open(f'{stages}/S07_trade/output/importer_floor_s07r.csv')):
        if r['region'] == region:
            return r
    return None


def own_customs(floor):
    """{partner: own customs exports, USD million} parsed from the floor's capped_partners text."""
    out = {}
    for m in re.finditer(r'([A-Z]{3}) exports ([\d.]+) own customs ([\d.]+)', floor.get('capped_partners', '') if floor else ''):
        out[m.group(1)] = float(m.group(3))
    return out


def macro(stages):
    return {r['region']: r for r in csv.DictReader(open(f'{stages}/S14_final_assembly/output/macro_wdi_s14.csv'))}


def hkg_retained(stages):
    return sum(float(r['after_musd']) for r in csv.DictReader(open(f'{stages}/S07_trade/output/retained_imports_s07r.csv'))
               if r['hub'] == 'HKG')


def reroute_added(stages):
    """China twin B: HK->CHN reroute added in S07 (hkg_rx_china_s07r.csv), USD million; 0 when the file is absent."""
    p = f'{stages}/S07_trade/output/hkg_rx_china_s07r.csv'
    if not os.path.exists(p):
        return 0.0, []
    rows = list(csv.DictReader(open(p)))
    return sum(float(r['added']) for r in rows) / 1000.0, rows   # file is thousand USD


def hub_routed_added(stages):
    """Choice hub_routed_exporter_record: hub-routed goods put back on origin -> destination in S07
    (hub_routed_s07r.csv, column added, thousand USD), USD million; 0 when the file is absent (switch off).
    Like the HK->CHN reroute these are flows restored on purpose, so check 5 nets them out (15 Dec 2026)."""
    p = f'{stages}/S07_trade/output/hub_routed_s07r.csv'
    if not os.path.exists(p):
        return 0.0
    return sum(float(r['added']) for r in csv.DictReader(open(p))) / 1000.0


def ceiling_cut(stages):
    """Choice own_export_ceiling: exports cut so a listed exporter (Taiwan) stays at its own customs record by product
    group (own_export_ceiling_s07r.csv, ours_before - ours_after, thousand USD), USD million; 0 when absent.
    A deliberate cut, so check 5 adds it back (15 Dec 2026)."""
    p = f'{stages}/S07_trade/output/own_export_ceiling_s07r.csv'
    if not os.path.exists(p):
        return 0.0
    return sum(float(r['ours_before']) - float(r['ours_after']) for r in csv.DictReader(open(p))) / 1000.0


def summarise(stages):
    goods, serv = sectors(stages)
    b = bilateral(stages)
    s7 = s07_vxsb(stages)
    d = {}
    d['chn_goods_m_nonenergy_s07'] = sum(v for s, e, i, v in s7 if i == 'CHN' and s not in ENERGY)
    d['chn_goods_m_s14'] = sum(m for c, s, t, x, m in b if t == 'CHN' and c in goods)
    d['chn_goods_x_s14'] = sum(x for c, s, t, x, m in b if s == 'CHN' and c in goods)
    d['chn_serv_m_s14'] = sum(m for c, s, t, x, m in b if t == 'CHN' and c in serv)
    d['chn_serv_x_s14'] = sum(x for c, s, t, x, m in b if s == 'CHN' and c in serv)
    # BoP basis: bilateral services plus the transport margins (see margins())
    d['chn_vtwr_s14'], d['chn_vst_s14'] = margins(stages)
    d['chn_serv_m_bop_basis'] = d['chn_serv_m_s14'] + d['chn_vtwr_s14']
    d['chn_serv_x_bop_basis'] = d['chn_serv_x_s14'] + d['chn_vst_s14']
    d['world_x_s14'] = sum(x for c, s, t, x, m in b)
    d['hkg_goods_m_s14'] = sum(m for c, s, t, x, m in b if t == 'HKG' and c in goods)
    d['hkg_retained_s07'] = hkg_retained(stages)
    for p in PARTNERS:
        d[f'{p}_goods_x_s14'] = sum(x for c, s, t, x, m in b if s == p and c in goods)
        d[f'{p}_goods_x_s07'] = sum(v for s, e, i, v in s7 if e == p)
        d[f'{p}_to_chn_s07'] = sum(v for s, e, i, v in s7 if e == p and i == 'CHN')
        d[f'{p}_to_hkg_s07'] = sum(v for s, e, i, v in s7 if e == p and i == 'HKG')
    d['macro'] = macro(stages)
    d['floor'] = floor_row(stages)
    d['reroute'], d['reroute_rows'] = reroute_added(stages)
    d['hub_routed'] = hub_routed_added(stages)     # 0 in a build with the switch off
    d['ceiling_cut'] = ceiling_cut(stages)         # 0 in a build with the switch off
    return d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--parent', required=True)
    ap.add_argument('--twin', required=True)
    ap.add_argument('--year', required=True, type=int)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    P, T = summarise(a.parent), summarise(a.twin)
    # WDI BoP services of China (USD -> USD million)
    bop = next(r for r in csv.DictReader(open(f'{ROOT}/data/wdi_bop/wdi_bop_goods_services_{a.year}.csv')) if r['countrycode'] == 'CHN')
    bop_x, bop_m = float(bop['BX.GSR.NFSV.CD']) / 1e6, float(bop['BM.GSR.NFSV.CD']) / 1e6
    lines, rows = [], []

    def row(check, item, parent, twin, target, ok):
        rows.append(dict(check=check, item=item, parent=parent, twin=twin, target=target, passed=ok))
        f = lambda v: f'{v:,.1f}' if isinstance(v, float) else str(v)   # noqa: E731
        lines.append(f'| {check} | {item} | {f(parent)} | {f(twin)} | {f(target)} | {"PASS" if ok is True else ("FAIL" if ok is False else ok)} |')

    # 1. CHN goods imports outside energy vs China customs target (S07 floor target)
    tgt = float(T['floor']['customs_target_musd']) if T['floor'] else float('nan')
    gap = T['chn_goods_m_nonenergy_s07'] / tgt - 1
    row('1', 'CHN goods imports outside energy sectors (precious metals in), S07 FOB, vs China customs target', P['chn_goods_m_nonenergy_s07'],
        T['chn_goods_m_nonenergy_s07'], tgt, 'report')
    # 1b. same check on the S07 cap's own HS basis (the sector basis above keeps precious metals in, the target does not)
    cb = s07_cap_basis(a.twin)
    if cb:
        row('1', 'CHN imports on the S07 cap basis (HS lines less energy and precious metals), USD m', cb[0], cb[1], tgt,
            abs(cb[1] / tgt - 1) <= 0.03)
    row('1', 'gap to China customs, sector basis, % (parent | twin)', 100 * (P['chn_goods_m_nonenergy_s07'] / tgt - 1), 100 * gap, 3.0, 'report')
    # 2. CHN services vs BoP
    # 2a. where the choice acts: S09 totals (a row from another BoP-scaled exporter keeps that exporter's factor, S09
    # wdi_cap_realised, so imports can land short of the target)
    s9p, s9t = s09_realised(a.parent), s09_realised(a.twin)
    for side, tg in (('M', bop_m), ('X', bop_x)):
        if side in s9t:
            row('2', f'CHN services {"imports" if side == "M" else "exports"} as built in S09 vs BoP (USD m)',
                s9p.get(side, 'not listed'), s9t[side], tg, abs(s9t[side] / tg - 1) <= 0.01)
    # services on the BoP basis = bilateral services + transport margins (VTWR into CHN on imports, CHN VST on exports);
    # report only: margins are rebuilt from goods flows in S08 (and VTWR includes freight by CHN's own carriers, which
    # BoP leaves out), so they need not add back to the S09 total
    row('2', 'CHN services imports + VTWR into CHN vs BoP (USD m)', P['chn_serv_m_bop_basis'], T['chn_serv_m_bop_basis'], bop_m,
        'report')
    row('2', 'CHN services exports + CHN VST vs BoP (USD m)', P['chn_serv_x_bop_basis'], T['chn_serv_x_bop_basis'], bop_x,
        'report')
    row('2', 'of which bilateral services imports / exports, S14 (USD m)', f"{P['chn_serv_m_s14']:,.0f} / {P['chn_serv_x_s14']:,.0f}",
        f"{T['chn_serv_m_s14']:,.0f} / {T['chn_serv_x_s14']:,.0f}", 'report', 'report')
    row('2', 'of which VTWR into CHN / CHN VST, S14 (USD m)', f"{P['chn_vtwr_s14']:,.0f} / {P['chn_vst_s14']:,.0f}",
        f"{T['chn_vtwr_s14']:,.0f} / {T['chn_vst_s14']:,.0f}", 'report', 'report')
    # 3. partners: own records and net exports vs WDI
    oc = own_customs(T['floor'])
    for p in PARTNERS:
        own = oc.get(p)
        ok = (T[f'{p}_goods_x_s07'] <= P[f'{p}_goods_x_s07'] + 1e-6) or (own is not None and T[f'{p}_goods_x_s07'] <= own)
        row('3', f'{p} goods exports S07 (own customs {own:,.0f})' if own else f'{p} goods exports S07 (own customs not in floor list)',
            P[f'{p}_goods_x_s07'], T[f'{p}_goods_x_s07'], own if own else 'n/a',
            True if ok else 'REPORT: above own records; did the twin raise it?')
        row('3', f'{p} -> CHN | {p} -> HKG, S07', f'{P[f"{p}_to_chn_s07"]:,.0f} | {P[f"{p}_to_hkg_s07"]:,.0f}',
            f'{T[f"{p}_to_chn_s07"]:,.0f} | {T[f"{p}_to_hkg_s07"]:,.0f}', '', 'report')
        mp, mt = P['macro'].get(p, {}), T['macro'].get(p, {})
        if mp.get('wdi_trade'):
            gp, gt = abs(float(mp['gap_trade'])), abs(float(mt['gap_trade']))
            row('3', f'{p} net exports % GDP gap to WDI (abs, points)', 100 * gp, 100 * gt, 'twin <= parent', gt <= gp + 1e-9)
        else:
            row('3', f'{p} net exports % GDP (no WDI row)', 100 * float(mp.get('trade', 'nan')), 100 * float(mt.get('trade', 'nan')), 'n/a', 'report')
    mp, mt = P['macro']['CHN'], T['macro']['CHN']
    row('-', 'CHN net exports % GDP (WDI {:.2f})'.format(100 * float(mp['wdi_trade'])), 100 * float(mp['trade']), 100 * float(mt['trade']),
        100 * float(mp['wdi_trade']), 'report')
    # 4. HKG retained imports unchanged
    row('4', 'HKG retained imports, S07 (USD m)', P['hkg_retained_s07'], T['hkg_retained_s07'], P['hkg_retained_s07'],
        abs(T['hkg_retained_s07'] - P['hkg_retained_s07']) <= 1.0)
    row('4', 'HKG goods imports, S14 (USD m)', P['hkg_goods_m_s14'], T['hkg_goods_m_s14'], P['hkg_goods_m_s14'],
        abs(T['hkg_goods_m_s14'] / P['hkg_goods_m_s14'] - 1) <= 0.005)
    # 5. World trade net of the restored flows (watchpoint 1)
    # restored on purpose (twin minus parent): HK->CHN reroute (Part B), CHN services change (Part A), hub-routed flows
    # put back on origin -> destination (hub_routed_exporter_record), less the Taiwan own-customs ceiling cut
    serv = (T['chn_serv_m_s14'] - P['chn_serv_m_s14']) + (T['chn_serv_x_s14'] - P['chn_serv_x_s14'])
    hub = T['hub_routed'] - P['hub_routed']
    cut = T['ceiling_cut'] - P['ceiling_cut']
    restored = (T['reroute'] - P['reroute']) + serv + hub - cut
    net = (T['world_x_s14'] - P['world_x_s14'] - restored) / P['world_x_s14']
    row('5', f'World exports S14; restored = HK->CHN reroute {T["reroute"] - P["reroute"]:,.0f} + CHN services change {serv:,.0f} '
             f'+ hub routing {hub:,.0f} - export ceiling cut {cut:,.0f}',
        P['world_x_s14'], T['world_x_s14'], f'net change {100 * net:+.3f}% (limit 0.5%); un-netted {100 * (T["world_x_s14"] / P["world_x_s14"] - 1):+.2f}%', abs(net) <= 0.005)
    os.makedirs(a.out, exist_ok=True)
    head = (f'# China twin checks, {a.year}: {os.path.basename(a.twin)} against {os.path.basename(a.parent)}\n\n'
            'USD million. Scope section 7 checks; check 5 is net of the restored flows (we\'s agent, 11 Dec).\n\n'
            '| Check | Item | Without | With | Target | Result |\n|---|---|---|---|---|---|\n')
    rr = '\n\n## HK -> CHN reroute by origin (S07, thousand USD)\n\n| Origin | C&SD re-exports to CN | Moved by hub step | Wanted | Deleted from O->HKG | Added |\n|---|---|---|---|---|---|\n'
    rr += '\n'.join(f'| {r["origin"]} | {float(r["rx_cn"]):,.0f} | {float(r["moved_by_hub"]):,.0f} | {float(r["wanted"]):,.0f} | '
                    f'{float(r["deleted"]):,.0f} | {float(r["added"]):,.0f} |'
                    for r in sorted(T['reroute_rows'], key=lambda r: -float(r['added']))[:20])
    open(f'{a.out}/china_twin_checks_{a.year}.md', 'w').write(head + '\n'.join(lines) + rr + '\n')
    with open(f'{a.out}/china_twin_checks_{a.year}.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(head + '\n'.join(lines))


if __name__ == '__main__':
    main()
