"""Report-only: OECD ICIO 2026 edition 2024 table, GDP (VA+TLS), household consumption (HFCE+NPISH), exports and imports by regional block and residual ROW (WXD), before collapse_blocks.py sums them. Run from the repo root."""
# File overview: report-only script run by hand from the repository root. Reads the OECD ICIO 2026-edition 2024
# table (input path fixed below) and writes GDP, household consumption, exports and imports by regional block to
# docs/data_2024/s03_s05_2024/icio2026_block_aggregates_2024.csv (relative to the working folder).
# Labels are <economy>_<industry or final-demand code>; eco_of splits a label into (economy, final-demand code or None).
import pandas as pd, numpy as np
src='(internal QA file)'
t=pd.read_csv(src,index_col=0)
FD=['HFCE','NPISH','GGFC','GFCF','INVNT','DPABR']  # final-demand column codes
INDS=sorted({c.split('_',1)[1] for c in t.columns if c.startswith('AGO_')} - set(FD), key=len, reverse=True)  # industry codes, longest first so a longer code is matched before a shorter one it ends with
def eco_of(lbl):
    for f in FD:
        if lbl.endswith('_'+f): return lbl[:-len(f)-1], f
    for i in INDS:
        if lbl.endswith('_'+i): return lbl[:-len(i)-1], None
    return None, None
cols={c:eco_of(c) for c in t.columns}; rows={r:eco_of(r) for r in t.index}
ce={c:v[0] for c,v in cols.items()}; cf={c:v[1] for c,v in cols.items()}; re_={r:v[0] for r,v in rows.items()}
# ICIO regional blocks and the rest of the world (ROW) whose aggregates are reported.
blocks=['A2_X','A7_X','A9_X','E_O','F4_X','F6_X','O_O','S2_X','S3_X','S4_X','S7_X','S8_X','ROW']
out={}
ind_rows=[r for r in t.index if re_[r] is not None]
T=t.loc[ind_rows]
for b in blocks:
    # GDP = VA of the block's industries + TLS of all its columns; C = household and NPISH purchases (all rows
    # except OUT and VA); X = sales of the block's industries to other economies; M = purchases from other economies.
    bc=[c for c in t.columns if ce[c]==b]
    bci=[c for c in bc if cf[c] is None]
    bcf=[c for c in bc if cf[c] is not None]
    va=t.loc['VA',bci].sum(); tls=t.loc['TLS',bc].sum()
    C=t.loc[:, [c for c in bcf if cf[c] in('HFCE','NPISH')]].drop(index=['OUT','VA'],errors='ignore').sum().sum()
    br=[r for r in ind_rows if re_[r]==b]
    X=T.loc[br,[c for c in t.columns if ce[c] not in (b,None)]].sum().sum()
    M=T.loc[[r for r in ind_rows if re_[r]!=b], bc].sum().sum()
    out[b]=dict(GDP=va+tls,C=C,X=X,M=M)
df=pd.DataFrame(out).T
print(df.round(0)); print(df.sum().round(0))
df.to_csv('docs/data_2024/s03_s05_2024/icio2026_block_aggregates_2024.csv')
