# File: lib/stagekit.py (shared by every stage S01 to S16 of the OCGE Data Base build).
# What it does: gives each stage script one Stage object that (a) archives the stage's previous snapshot,
# (b) registers every input file with its SHA-256 and the year used, (c) collects checks, ledger rows and flags,
# (d) writes the outputs and their SHA256SUMS, and (e) writes a STAMP only when every hard check passes and the
# build code is committed. A later stage reads the STAMP and SHA256SUMS of the stages it depends on (upstream gate G0).
# Reads: data/MANIFEST.csv (SHA of every raw file), config/source_years.csv (year used per source and base year),
# config/source_files.csv (file per key and base year), config/icio_counts.csv, config/check_guards.csv.
# Writes: stages/<Snn_name>/ (or stages_<year>... for other base years, IO years or variants).
# Switches (environment variables): GTAP_BASE_YEAR (default 2022), GTAP_IO_YEAR (default = base year),
# GTAP_VARIANT (via lib/variant.py), GTAP_STAGES_DIR (smoke tests only), GTAP_RELEASE=1 and
# GTAP_OTHER_STAGES_DIR (two-run reproducibility check).
"""Stage snapshot kit (GTAP 12 ch.17B pp.1-3, 5-7: staged pipeline, staging dirs, STAMP).
Each stage writes dataset/stages/<Snn_name>/ with output/ + SHA256SUMS, checks.json/.md,
adjustments_ledger.csv, flags.csv, build.log (UTC+7), inputs.lock, and STAMP only if no hard FAIL."""
# Paths: ROOT is dataset/, DATA its raw-data folder, BUILD this build folder.
import os, re, csv, json, hashlib, shutil, subprocess, datetime
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # dataset/ (this file is dataset/build/lib/stagekit.py)
DATA = ROOT + '/data'
BUILD = ROOT + '/build'
# Base year is a parameter (decided 2026-10-20 19:29: a 2017 validation build runs through the same stages).
# Set GTAP_BASE_YEAR=2017 to build 2017; its snapshots go to stages_2017/ so the 2022 snapshots are never touched.
BASE_YEAR = int(os.environ.get('GTAP_BASE_YEAR', '2022'))
STAGES = ROOT + '/stages' if BASE_YEAR == 2022 else ROOT + f'/stages_{BASE_YEAR}'
# Input-output structure year (2024 plan, decided 2026-11-30): the year of the measured OECD ICIO table that S01/S03 read.
# It equals the base year unless GTAP_IO_YEAR is set. Provisional for base year 2024: 2022, the latest measured table
# (the OECD 2023-2024 tables are projections: OECD, Trends in Global Value Chains, 2026, Annex A), unless plan step 0
# finds a measured 2023 table in the regular 2026 edition. The fit (S13) moves that structure to the base year's totals,
# as GTAP 12 does for older contributed tables. Hard check IN4 ties IO_YEAR to the oecd_icio year in source_years.csv,
# and a build whose IO_YEAR differs from its base year writes to its own folder (review step 1, finding 3).
IO_YEAR = int(os.environ.get('GTAP_IO_YEAR', str(BASE_YEAR)))
if IO_YEAR != BASE_YEAR:
    STAGES = ROOT + f'/stages_{BASE_YEAR}_io{IO_YEAR}'
# v5.6 (decided 7 Dec 2026): GTAP_VARIANT=v56 at base year 2022 builds into stages_2022_v56/ (lib/variant.py)
try:
    from lib.variant import VARIANT, FIXES_ON, BUILD_KEY, vfile, pin, vname  # noqa: E402
except ImportError:   # stages that put build/lib itself on sys.path
    from variant import VARIANT, FIXES_ON, BUILD_KEY, vfile, pin, vname  # noqa: E402
if VARIANT:
    STAGES = ROOT + f'/stages_{BASE_YEAR}_{VARIANT}'
# Code smoke tests only: GTAP_STAGES_DIR points the snapshots at a scratch folder (never used for a real build).
STAGES = os.environ.get('GTAP_STAGES_DIR', STAGES)
# SOURCE_YEARS: one row per (source folder, base year) with year_used and latest_available; read by the IN2/IN5 checks.
SOURCE_YEARS = BUILD + '/config/source_years.csv'
# 2024 build (decided 30 Nov 2026 09:04 UTC: ICIO 2026 edition): the expected ICIO economy and region counts per base year,
# so each stage checks its counts against a stated number rather than one derived from the same data.
# Dict keyed by count name (economies, icio_regions, constructed_regions, rep_members); None when the base year has no row.
ICIO_COUNTS = {int(r['base_year']): {k: int(r[k]) for k in ('economies', 'icio_regions', 'constructed_regions', 'rep_members')}
               for r in csv.DictReader(open(BUILD + '/config/icio_counts.csv'))}.get(BASE_YEAR)
# QA review E-03: checks that recompute the stage's own expression or re-check a constraint the stage imposed are code
# guards, not data checks. A hard check listed in config/check_guards.csv is recorded as kind 'guard': it still stops
# the STAMP when it fails, and checks.md counts it apart from the hard data checks.
GUARDS_PATH = BUILD + '/config/check_guards.csv'
GUARDS = {r['check_id']: r for r in csv.DictReader(open(GUARDS_PATH))} if os.path.exists(GUARDS_PATH) else {}


# 2024 plan (decided 30 Nov 2026: new data must be easy to swap in): config/source_files.csv names the file each stage
# reads for a key and base year. To swap in a new release: add the file and its MANIFEST row, change the path in that
# one row (and the year in config/source_years.csv), then rerun from the first stage that reads the key.
_SOURCE_FILES = None
# data_file(key): look up the data file for a logical key (e.g. a source table) at the current BASE_YEAR.
# The config row may carry a "level": 'base' (the usual case), 'io' (a file of the input-output table year) or
# 'prev' (a planned fill from the year before the base year). The level is remembered here so that check IN5 can
# test the year in the file name against the right year. Raises InputError when no row exists.
def data_file(key):
    """Path of the data file for `key` at the current base year (config/source_files.csv)."""
    global _SOURCE_FILES
    # Read the config table once per process and cache it.
    if _SOURCE_FILES is None:
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'config', 'source_files.csv'), newline='') as f:
            _SOURCE_FILES = {(r['key'], int(r['base_year'])): (r['path'], (r.get('level') or 'base').strip() or 'base') for r in csv.DictReader(f)}
    p = _SOURCE_FILES.get((key, BASE_YEAR))
    if p is None:
        raise InputError(f'no row for key {key} and base year {BASE_YEAR} in config/source_files.csv')
    if p[1] == 'io':   # step 4: data of the input-output table year (fixes applied before the scaling to the base year)
        IO_LEVEL.add(os.path.normpath(DATA + '/' + p[0]))
    elif p[1] == 'prev':   # step 4: a deliberate previous-year fill (e.g. UNSD energy where the base year is thin)
        PREV_LEVEL.add(os.path.normpath(DATA + '/' + p[0]))
    return DATA + '/' + p[0]

PREV_LEVEL = set()   # data files read as a previous-year fill (level=prev); IN5 checks them against BASE_YEAR - 1
IO_LEVEL = set()   # data files read at IO_YEAR level (config/source_files.csv level=io); IN5 checks them against IO_YEAR
OLDER_BY_DESIGN = {}   # {path: reason}: a file whose year is set by the method (a weight window, a reference-year base, a
                       # rate for the schedule's own year); IN5 lists it with the reason instead of failing on it

# Raised when an input is missing, unknown or does not match its MANIFEST checksum; stops the stage before any output.
class InputError(RuntimeError):
    pass
# All log and STAMP times are written in UTC+7 (the project's working time zone).
TZ = datetime.timezone(datetime.timedelta(hours=7))

def now():
    return datetime.datetime.now(TZ).strftime('%Y-%m-%d %H:%M:%S UTC+7')

# SHA-256 of a file, read in 4 MiB blocks (1 << 22 bytes) so large data files do not need to fit in memory.
def sha256(path, buf=1 << 22):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        while True:
            b = f.read(buf)
            if not b: break
            h.update(b)
    return h.hexdigest()

# git_state(): the build commit (HEAD) and any uncommitted changes under build/. A dirty tree blocks the STAMP,
# so every stamped snapshot can be traced to committed code.
def git_state():
    head = subprocess.run(['git', '-C', BUILD, 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(['git', '-C', BUILD, 'status', '--porcelain', '--', '.'], capture_output=True, text=True).stdout.strip()   # build code only, also when build/ sits inside a larger repo
    return head, dirty

# Stage(sid, name): one stage run. sid is the stage id (e.g. 'S05'), name the folder suffix.
# Lists held during the run: checks (one dict per check), ledger (data adjustments with before/after values),
# flags (open questions), inputs (one record per input file, written to inputs.lock).
class Stage:
    def __init__(self, sid, name):
        self.sid, self.name = sid, name
        self.dir = f'{STAGES}/{sid}_{name}'
        self.out = self.dir + '/output'
        self.archived = None
        if os.path.isdir(self.dir):
            # Archive the previous snapshot instead of deleting it (review S01-M1): stages/<Snn>/archive/<timestamp>/
            # S10_REBUILD_HANDOFF.md is a tracked note. A stage run must not archive it away.
            keep = {'archive', 'S10_REBUILD_HANDOFF.md'}
            old = [f for f in os.listdir(self.dir) if f not in keep]
            if old:
                ts = datetime.datetime.now(TZ).strftime('%Y%m%d-%H%M%S')
                dest, n = f'{self.dir}/archive/{ts}', 1
                while os.path.exists(dest):   # review FR-L5(a): two runs in one clock second
                    n += 1; dest = f'{self.dir}/archive/{ts}-{n}'
                os.makedirs(dest)
                for f in old:
                    shutil.move(f'{self.dir}/{f}', f'{dest}/{f}')
                self.archived = dest
        # Fresh, empty output folder for this run.
        os.makedirs(self.out)
        self.logf = open(self.dir + '/build.log', 'w')
        self.checks, self.ledger, self.flags, self.inputs = [], [], [], {}
        head, dirty = git_state()
        self.head = head
        self.log(f'stage {sid}_{name} start; base year {BASE_YEAR}' + (f'; IO year {IO_YEAR}' if IO_YEAR != BASE_YEAR else '') + f'; build commit {head}')
        if self.archived:
            self.log(f'previous snapshot archived to {self.archived}')
        # Year used per source folder for this base year (config/source_years.csv); used by inp() and the IN2 check.
        self._years = {}
        if os.path.exists(SOURCE_YEARS):
            for r in csv.DictReader(open(SOURCE_YEARS)):
                if int(r['base_year']) == BASE_YEAR:
                    self._years[r['source_folder']] = r
        if dirty:
            self.log('WARNING: build repo has uncommitted changes:\n' + dirty)
        # MANIFEST path -> SHA-256 for every raw data file; inp() compares each input against it.
        self._manifest = {}
        mp = DATA + '/MANIFEST.csv'
        if os.path.exists(mp):
            for r in csv.DictReader(open(mp)):
                self._manifest[r['path']] = r['sha256']
        self.dirty = bool(dirty)
        self.upstreams = {}
        # Inputs whose SHA differs from MANIFEST but which the stage keeps on purpose (on_mismatch='exempt').
        self.in1_exempt = set()

    def upstream(self, path):
        """Declare an upstream stage snapshot this stage reads (review FR-M2). Reads its STAMP and output/SHA256SUMS.
        At finish(), hard check <sid>-G0 requires the STAMP and that every file this stage read from <path>/output
        has the SHA-256 listed in the upstream SHA256SUMS; the upstream STAMP commit and time go into this STAMP."""
        # Parse the upstream STAMP: the 'commit <sha>' line, the time line (ends in UTC+7) and the checksum of the upstream
        # output/SHA256SUMS file that was written into the STAMP.
        st = path + '/STAMP'
        lines = open(st).read().splitlines() if os.path.exists(st) else []
        commit = next((l.split(' ', 1)[1] for l in lines if l.startswith('commit ')), '')
        when = next((l for l in lines if l.endswith('UTC+7')), '')
        stamped_sums = next((l.rsplit(' ', 1)[1] for l in lines if l.startswith('output SHA256SUMS sha256 ')), '')
        # sums: file name -> SHA-256 from the upstream output/SHA256SUMS ("<sha>  <file>" per line, two spaces).
        sums = {}
        sp = path + '/output/SHA256SUMS'
        actual_sums = sha256(sp) if os.path.exists(sp) else ''
        if os.path.exists(sp):
            for l in open(sp):
                h, _, fn = l.strip().partition('  ')
                if fn: sums[fn] = h
        self.upstreams[path] = dict(name=os.path.basename(path), stamp=bool(lines), commit=commit, time=when, sums=sums,
                                    stamped_sums=stamped_sums, actual_sums=actual_sums)
        self.log(f'upstream {path}: STAMP {"present" if lines else "MISSING"}; commit {commit or "-"}; {when or "-"}; {len(sums)} output SHAs')
        return path

    def log(self, msg):
        line = f'[{now()}] {msg}'
        print(line, flush=True)
        self.logf.write(line + '\n'); self.logf.flush()

    def inp(self, path, role, on_mismatch='raise'):
        """Register an input; record SHA, MANIFEST match and the year used (config/source_years.csv).
        A missing file still refuses to run. on_mismatch='raise' refuses a SHA mismatch (P6; review S01-L2).
        on_mismatch='in1' records the mismatch and lets IN1 fail. on_mismatch='exempt' records it, keeps the
        file, and leaves it out of the IN1 failure list so the difference can be reported (S09 BaTIS)."""
        if on_mismatch not in ('raise', 'in1', 'exempt'):
            raise InputError(f'unknown on_mismatch {on_mismatch}')
        if not os.path.exists(path):
            raise InputError(f'input missing for base year {BASE_YEAR}: {path} (see config/source_years.csv)')
        # rel is the path relative to data/ (None for files outside data/, e.g. upstream stage outputs or config tables).
        s = sha256(path)
        rel = os.path.relpath(path, DATA) if path.startswith(DATA) else None
        man = self._manifest.get(rel) if rel else None
        match = 'yes' if man == s else ('NOT IN MANIFEST' if man is None else 'MISMATCH')
        # The source folder is the first path part under data/; the year rule (IN2) is recorded per folder.
        folder = rel.split('/')[0] if rel else ''
        yr = self._years.get(folder, {}).get('year_used', 'NOT RECORDED') if rel else 'n/a (not a data file)'
        la = self._years.get(folder, {}).get('latest_available', '') if rel else ''
        self.inputs[path] = dict(path=path, role=role, sha256=s, bytes=os.path.getsize(path),
                                 manifest_path=rel or '', manifest_sha256=man or '', manifest_match=match,
                                 source_folder=folder, year_used=yr, latest_available=la)
        self.log(f'input {path} sha256={s[:12]}.. manifest={match} year_used={yr}')
        if match == 'MISMATCH' and on_mismatch == 'exempt':
            self.in1_exempt.add(path)
            self.inputs[path]['manifest_match'] = 'SHA DIFFERS FROM MANIFEST (exempt; reported)'
            self.log(f'IN1 exempt {rel or path}: sha {s} manifest {man}')
        elif match == 'MISMATCH' and on_mismatch == 'raise':
            raise InputError(f'SHA mismatch against data/MANIFEST.csv: {path}')
        elif match == 'MISMATCH' and on_mismatch == 'in1':
            self.log(f'SHA mismatch left for IN1: {rel}')
        return path

    # check(): record one check. kind 'hard' stops the STAMP when it fails; 'report' only notes it; a hard check
    # listed in config/check_guards.csv is relabelled 'guard' (a re-check of the stage's own arithmetic) but still blocks.
    # value and threshold are stored as text for checks.md; concept names the rule or review item behind the check.
    def check(self, cid, desc, kind, value, threshold, passed, concept='', detail=''):
        assert kind in ('hard', 'report', 'guard')
        if kind == 'hard' and cid in GUARDS:
            kind = 'guard'
        st = 'PASS' if passed else ('FAIL' if kind in ('hard', 'guard') else 'NOTE')
        self.checks.append(dict(id=cid, description=desc, kind=kind, value=str(value), threshold=str(threshold),
                                status=st, concept=concept, detail=detail))
        self.log(f'check {cid} [{kind}] {st}: {desc} value={value} threshold={threshold}')

    # adjust(): one row of the adjustments ledger: a data value changed by a rule, with its before and after value and citation.
    def adjust(self, region, item, before, after, rule, citation, flag):
        self.ledger.append(dict(stage=self.sid, region=region, item=item, before=before, after=after,
                                rule=rule, citation=citation, flag=flag))

    # flag(): an open item for review (needs_decision = 'yes' when a decision is needed before release).
    def flag(self, fid, subject, text, needs_decision='no', rule='', citation=''):
        self.flags.append(dict(stage=self.sid, id=fid, subject=subject, text=text, needs_decision=needs_decision,
                               rule=rule, citation=citation))

    # write(): save a table (DataFrame or list of rows) as CSV in output/ without the index column.
    def write(self, fname, rows, cols=None):
        import pandas as pd
        df = rows if hasattr(rows, 'to_csv') else pd.DataFrame(rows, columns=cols)
        p = f'{self.out}/{fname}'
        df.to_csv(p, index=False)
        self.log(f'output {fname}: {len(df)} rows')
        return p

    def _repro(self):
        """QA review E-06: <sid>-Grepro compares this run's output/SHA256SUMS with the other run's, read from
        $GTAP_OTHER_STAGES_DIR/<stage>/output/SHA256SUMS (a second run of the same commit in another stages folder).
        With GTAP_RELEASE=1 the check is hard: a release STAMP needs the other run and identical sums. Otherwise it is
        report-only and a missing other run is a NOTE. Outside a git checkout (no commit) the run is marked dirty, so no
        STAMP is written with an empty commit line."""
        if not self.head:
            self.dirty = True
            self.log('no git commit (not a checkout): no STAMP')
        release = os.environ.get('GTAP_RELEASE', '') == '1'
        other_dir = os.environ.get('GTAP_OTHER_STAGES_DIR', '').strip()
        mine = open(self.out + '/SHA256SUMS').read()
        other_p = os.path.join(other_dir, os.path.basename(self.dir), 'output', 'SHA256SUMS') if other_dir else ''
        if other_p and os.path.abspath(other_p) == os.path.abspath(self.out + '/SHA256SUMS'):
            other_p = ''            # the other run must be another folder
        if other_p and os.path.exists(other_p):
            other = open(other_p).read()
            # pm: parse SHA256SUMS text into {file name: sha}.
            pm = lambda t: {fn: d for d, _, fn in (ln.partition('  ') for ln in t.splitlines()) if fn}
            a, b = pm(mine), pm(other)
            bad = sorted(fn for fn in set(a) | set(b) if a.get(fn) != b.get(fn))
            ok, value = not bad, f'{len(a)} files; {len(bad)} differ'
            detail = f'other run {other_p}. ' + ' '.join(bad)
        else:
            ok, value = False, 'other run not supplied'
            detail = 'Set GTAP_OTHER_STAGES_DIR to the stages folder of a second run of the same commit.'
        self.check(f'{self.sid}-Grepro', 'Two runs of the same commit write the same output SHA256SUMS (hard at release, GTAP_RELEASE=1)',
                   'hard' if release else 'report', value, 'every file identical', ok, 'stage kit; QA review E-06', detail)

    # finish(): run the automatic checks (G0, G0c, IN1 to IN5, Grepro), write SHA256SUMS, checks.json/.md, the ledger,
    # flags, inputs.lock and, if nothing hard failed and the code is committed, the STAMP. Exits non-zero on a hard FAIL.
    def finish(self):
        # upstream gate (review FR-M2): STAMP present and every upstream output read here matches the upstream SHA256SUMS
        for up, u in self.upstreams.items():
            # read: files this stage took from the upstream output folder, with the SHA recorded when they were read.
            read = {os.path.basename(k): v['sha256'] for k, v in self.inputs.items() if os.path.dirname(k) == up + '/output'}
            bad = sorted(fn for fn, h in read.items() if u['sums'].get(fn) != h)
            # fix round 3 (independent review FR2-L2): the SHA256SUMS file itself must equal the checksum written in the upstream STAMP
            sums_ok = bool(u['stamped_sums']) and u['stamped_sums'] == u['actual_sums']
            self.check(f'{self.sid}-G0', f'Upstream {u["name"]} has a STAMP, its output/SHA256SUMS matches the checksum in that STAMP, and every file read from its output/ matches SHA256SUMS', 'hard',
                       f'STAMP {"yes" if u["stamp"] else "NO"}; SHA256SUMS {"bound" if sums_ok else "NOT BOUND"}; {len(read)} files read; {len(bad)} mismatched', 'STAMP yes; bound; >= 1 read; 0',
                       u['stamp'] and sums_ok and bool(read) and not bad, 'P7; reviews FR-M2, FR2-L2',
                       f'upstream commit {u["commit"]}, {u["time"]}; SHA256SUMS stamped {u["stamped_sums"][:12] or "-"} actual {u["actual_sums"][:12] or "-"}. ' + ' '.join(bad))
            if u['commit'] and self.head:
                # List of build files changed between the upstream's stamped commit and this run's commit (report only).
                chg = subprocess.run(['git', '-C', BUILD, 'diff', '--name-only', u['commit'], self.head], capture_output=True, text=True).stdout.split()
                self.check(f'{self.sid}-G0c', f'Build code changed since upstream {u["name"]} was stamped (rerun upstream first if its own code changed)', 'report',
                           len(chg), 0, not chg, 'review FR-M2 (optional warning)', ' '.join(chg))
        if git_state()[1] and not self.dirty:   # review FR-L5(b): re-check for edits made during the run
            self.dirty = True
            self.log('WARNING: build repo changed during the run')
        # automatic checks on the stage's own data inputs (review S01-M1: each stage checks only its own inputs)
        # di: only inputs that sit under data/ (raw data files); upstream outputs and config tables are not year-checked.
        di = [v for v in self.inputs.values() if v['manifest_path']]
        exempt = self.in1_exempt
        # IN1: data inputs not in MANIFEST or with a SHA mismatch, apart from the exempt ones (those are listed in the detail).
        nm = [v['manifest_path'] for v in di if v['manifest_match'] != 'yes' and v['path'] not in exempt]
        reported = [f"{v['manifest_path']} sha {v['sha256']} manifest {v['manifest_sha256']}"
                    for v in di if v['path'] in exempt]
        detail = ' '.join(nm)
        if reported:
            detail = (detail + '. ' if detail else '') + 'Exempt and reported: ' + '; '.join(reported) + '.'
        self.check(f'{self.sid}-IN1', 'Every data input of this stage is in MANIFEST and its SHA-256 matches', 'hard', len(nm), 0, not nm, 'P6', detail)
        # IN2 rule: year_used must be a year, latest_available must be at or before the base year, and the two must be equal.
        # For non-dated inputs ('n/a ...') the latest-available field must also be blank or 'n/a'.
        def _ok(y, la):
            # review FR-L1 / QA L1: the year used must equal the recorded latest available year at or before the base year
            if y.startswith('n/a'): return la in ('', 'n/a')
            return y.isdigit() and la.isdigit() and int(la) <= BASE_YEAR and int(y) == int(la)
        by = [f"{v['manifest_path']} (used {v['year_used']}, latest {v['latest_available'] or '-'})" for v in di if not _ok(v['year_used'], v['latest_available'])]
        self.check(f'{self.sid}-IN2', f'Year rule: every data input has a recorded year used, equal to the latest available year at or before {BASE_YEAR} (config/source_years.csv, per source folder)', 'hard', len(by), 0, not by,
                   'standing year rule; config/source_years.csv', ' '.join(by))
        # 2024 plan v2 (reviewer point 2): report how far each input's year is from the base year, so a stale but
        # latest-available source (e.g. tariffs at 2021 for a 2024 build) is visible, not just passed by IN2.
        gaps = {}
        # For each source folder keep the largest gap (years before the base year) and the year that gives it.
        for v in di:
            y = v['year_used']
            if y.isdigit() and int(y) < BASE_YEAR:
                gaps[v['source_folder']] = max(gaps.get(v['source_folder'], (0, '')), (BASE_YEAR - int(y), y))
        self.check(f'{self.sid}-IN3', f'Year gap: data inputs whose year used is earlier than the base year {BASE_YEAR} (report)', 'report', len(gaps), 0, not gaps,
                   '2024 plan v2', ' '.join(f'{k} ({y}, {g} yr)' for k, (g, y) in sorted(gaps.items(), key=lambda kv: -kv[1][0])))
        # review step 1 finding 3: an ICIO input must be the IO_YEAR table, and IO_YEAR must equal the oecd_icio year
        # recorded in source_years.csv for this base year (a projected <base>_SML.csv can never be read by default).
        icio = [v for v in di if v['source_folder'] == 'oecd_icio']
        if icio:
            bad_icio = [f"{v['manifest_path']} (recorded year {v['year_used']})" for v in icio
                        if not (os.path.basename(v['path']).startswith(f'{IO_YEAR}_') and v['year_used'] == str(IO_YEAR) and IO_YEAR <= BASE_YEAR)]
            self.check(f'{self.sid}-IN4', f'ICIO table read is the IO_YEAR {IO_YEAR} table, recorded as such in source_years.csv, and IO_YEAR <= base year {BASE_YEAR}', 'hard',
                       len(bad_icio), 0, not bad_icio, '2024 plan; review step 1 finding 3', ' '.join(bad_icio))
        # review step 2 finding 2: IN2 checks the folder, not the file. IN5 checks each data file: (a) a year in the
        # file name must not be older than the year recorded for its folder; (b) an undated file must not be read when
        # a dated sibling at or after the folder's recorded year exists (e.g. singstat/M451521.json next to M451521_2024.json).
        # Hard when the base year is not 2022; report-only at 2022 (the 2022 build is unchanged).
        # IN5 per-file rule (see the comment above). ys holds the four-digit years 1960-2049 found in the file name.
        bad_file = []
        for v in di:
            yu, base = v['year_used'], os.path.basename(v['manifest_path'])
            # ICIO files are covered by IN4; inputs with no recorded year cannot be tested here.
            if v['source_folder'] == 'oecd_icio' or not yu.isdigit():
                continue
            ys = [int(t) for t in re.findall(r'(?<!\d)(19[6-9]\d|20[0-4]\d)(?!\d)', base)]
            if os.path.normpath(v['path']) in IO_LEVEL:   # step 4: an IO_YEAR-level input must carry the IO_YEAR in its name
                if not ys or max(ys) != IO_YEAR:
                    bad_file.append(f"{v['manifest_path']} (IO_YEAR-level input; file year {max(ys) if ys else 'none'} != IO_YEAR {IO_YEAR})")
                continue
            if os.path.normpath(v['path']) in PREV_LEVEL:
                if not ys or max(ys) != BASE_YEAR - 1:
                    bad_file.append(f"{v['manifest_path']} (previous-year fill; file year {max(ys) if ys else 'none'} != {BASE_YEAR - 1})")
                continue
            if os.path.normpath(v['path']) in OLDER_BY_DESIGN:
                continue
            if ys and max(ys) < int(yu):
                bad_file.append(f"{v['manifest_path']} (file year {max(ys)} < recorded {yu})")
            # Undated file at a new base year: fail if a dated file with the same stem and a year at or after the recorded year exists.
            elif not ys and BASE_YEAR != 2022:  # 2022 files are the legacy undated names; the rule applies to new base years
                stem, ext = os.path.splitext(base)
                d = os.path.dirname(v['path'])
                yrs = lambda f: [int(t) for t in re.findall(r'(?<!\d)(19[6-9]\d|20[0-4]\d)(?!\d)', f[len(stem):])]
                sib = [f for f in os.listdir(d) if f != base and f.startswith(stem) and yrs(f) and max(yrs(f)) >= int(yu)]
                if sib:
                    bad_file.append(f"{v['manifest_path']} (undated; dated sibling {sorted(sib)[0]})")
        self.check(f'{self.sid}-IN5', f'Per-file year: no data file older than its folder\'s recorded year, and no undated file read when a {BASE_YEAR} sibling exists',
                   'hard' if BASE_YEAR != 2022 else 'report', len(bad_file), 0, not bad_file, '2024 plan; review step 2 finding 2',
                   ' '.join(bad_file + [f"older by design: {os.path.relpath(k, DATA)} ({r})" for k, r in sorted(OLDER_BY_DESIGN.items())
                                        if any(os.path.normpath(v['path']) == k for v in di)]))
        # outputs SHA
        # Write output/SHA256SUMS in sha256sum format (two spaces between hash and name), sorted by file name.
        with open(self.out + '/SHA256SUMS', 'w') as f:
            for fn in sorted(os.listdir(self.out)):
                if fn == 'SHA256SUMS': continue
                f.write(f'{sha256(self.out + "/" + fn)}  {fn}\n')
        self._repro()
        json.dump(self.checks, open(self.dir + '/checks.json', 'w'), indent=1)
        # Any FAIL (hard or guard) blocks the STAMP.
        hard_fail = [c for c in self.checks if c['status'] == 'FAIL']
        md = [f'# {self.sid} {self.name}: checks', '', f'Run {now()}; build commit `{self.head}`' + (' (UNCOMMITTED CHANGES)' if self.dirty else ''), '',
              f'Hard checks: {sum(c["kind"]=="hard" for c in self.checks)}; guards (identities and re-checks of the stage\'s own output, '
              f'config/check_guards.csv): {sum(c["kind"]=="guard" for c in self.checks)}; FAIL: {len(hard_fail)}; report-only: {sum(c["kind"]=="report" for c in self.checks)}', '',
              '| ID | Kind | Status | Check | Value | Threshold | Concept |', '|---|---|---|---|---|---|---|']
        for c in self.checks:
            md.append(f'| {c["id"]} | {c["kind"]} | **{c["status"]}** | {c["description"]} | {c["value"]} | {c["threshold"]} | {c["concept"]} |')
        md.append('')
        for c in self.checks:
            if c['detail']:
                md += [f'### {c["id"]} detail', '', c['detail'], '']
        open(self.dir + '/checks.md', 'w').write('\n'.join(md) + '\n')
        for fn, rows, cols in [('adjustments_ledger.csv', self.ledger, ['stage', 'region', 'item', 'before', 'after', 'rule', 'citation', 'flag']),
                               ('flags.csv', self.flags, ['stage', 'id', 'subject', 'text', 'needs_decision', 'rule', 'citation'])]:
            with open(self.dir + '/' + fn, 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)
        with open(self.dir + '/inputs.lock', 'w', newline='') as f:
            cols = ['path', 'role', 'bytes', 'sha256', 'manifest_path', 'manifest_sha256', 'manifest_match', 'source_folder', 'year_used', 'latest_available']
            w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(self.inputs.values())
        # The STAMP records stage, base year, IO year (if different), commit, time, the upstream commits and the checksum of
        # output/SHA256SUMS; downstream stages verify that checksum in their G0 check.
        stamp = self.dir + '/STAMP'
        if hard_fail or self.dirty:
            why = ', '.join(c['id'] for c in hard_fail) + (' + uncommitted code' if self.dirty else '')
            self.log(f'NO STAMP: {why}')
        else:
            ups = ''.join(f'upstream {u["name"]} commit {u["commit"]} stamped {u["time"]} SHA256SUMS {u["actual_sums"]}\n' for u in self.upstreams.values())
            open(stamp, 'w').write(f'{self.sid}_{self.name}\nbase year {BASE_YEAR}\n' + (f'io year {IO_YEAR}\n' if IO_YEAR != BASE_YEAR else '') + f'commit {self.head}\n{now()}\nall hard checks PASS\n{ups}stages dir {STAGES}\n'
                                   f'output SHA256SUMS sha256 {sha256(self.out + "/SHA256SUMS")}\n')
            self.log('STAMP written')
        self.log('stage end')
        self.logf.close()
        if hard_fail: raise SystemExit('HARD FAIL (no STAMP): ' + ', '.join(c['id'] for c in hard_fail))   # non-zero exit (review FR3)
        return True
