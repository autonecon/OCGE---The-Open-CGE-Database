"""Rebind the upstream pins of a twin build (China trade-gap twins 2024c and v5.6c, 12 Dec 2026).

tools/update_pins.py moves the plain base-year pins against dataset/stages. The 2024 and variant builds keep their pins
in per-build dicts, _pin({2022: (...), 2024: (...), '2022_v56': (...)}), keyed by BUILD_KEY (lib/variant.py). This tool
writes (or replaces) the entry of one build key in those dicts, with the values computed from that build's own stages
folder, so the next stage of the twin passes its G0bind checks against the twin's own upstream snapshot.

Usage (from dataset/build, after the stage is built AND its outputs are committed, because the pins hold the commit
that last touched the STAMP):
    python3 tools/rebind_twin.py --after S07 --key 2024_c --stages ../stages_2024_c
    python3 tools/rebind_twin.py --after S08 --key 2022_v56c --stages ../stages_2022_v56c
    python3 tools/rebind_twin.py --after S05 --key 2024_c --stages ../stages_2024_c   (15 Dec 2026: a twin whose own-table
      targets differ reruns S05; this pins S06's IO_S05_SHA to the twin's own io_s05)
Then commit the code before the next stage runs (the STAMP needs a clean, committed build folder).
"""
# File overview: build maintenance tool, run by hand (or by the twin runner) between twin stages.
# Reads: the twin's stage STAMP / SHA256SUMS / output files (through update_pins.pins) and the downstream scripts.
# Writes: the downstream scripts' pin dict entries for one key (s08, s09, s10 tuples; s09 S08_STAMP_HEAD; s11 travel).
import argparse
import ast
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import update_pins as UP  # noqa: E402  (pins(), stamp(): the same value definitions as the base-year tool)

BUILD = UP.BUILD


def _key_src(key):
    """Source text of a dict key: an int base year (2024) or a quoted build key ('2024_c')."""
    return key if key.isdigit() else repr(key)


def _key_val(key):
    return int(key) if key.isdigit() else key


def _fallback_key(key):
    """The entry whose values fill tuple positions this --after does not compute: the twin's own entry if present,
    else its parent build (v56c -> 2022_v56, c at 2024 -> 2024), as lib/variant.py pin() falls back."""
    return {'2022_v56c': '2022_v56', '2022_v62c': '2022_v62', '2024_c': 2024}.get(key)


def _line_offsets(text):
    """Start offset of each line (1-based line numbers as ast uses them)."""
    offs, pos = [0], 0
    for ln in text.splitlines(keepends=True):
        pos += len(ln)
        offs.append(pos)
    return offs


def _abs(offs, lineno, col):
    return offs[lineno - 1] + col


def rebind_tuple_pins(text, values, key):
    """For each `A, B, ... = _pin({...})` whose names include any of values, set the entry `key` to a tuple in name
    order: computed values where given, else the old entry of key, else the parent's entry. Returns (text, moved)."""
    moved = []
    tree = ast.parse(text)
    edits = []
    for node in ast.walk(tree):
        # only assignments of the form NAMES = _pin({...})
        if not (isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
                and getattr(node.value.func, 'id', '') == '_pin' and node.value.args and isinstance(node.value.args[0], ast.Dict)):
            continue
        tgt = node.targets[0]
        names = [e.id for e in tgt.elts] if isinstance(tgt, ast.Tuple) else [tgt.id]
        if not set(names) & set(values):
            continue
        d = node.value.args[0]
        entries = {}
        for k, v in zip(d.keys, d.values):
            try:
                entries[ast.literal_eval(k)] = (k, v, ast.literal_eval(v))
            except ValueError:   # entries that reference a variable (e.g. 2022: IO_S05_SHA) are not ours to touch
                entries[ast.literal_eval(k)] = (k, v, None)
        old = entries.get(_key_val(key))
        base = old[2] if old else entries.get(_fallback_key(key), (None, None, None))[2]
        if base is None:
            raise SystemExit(f'{names}: no entry for {key} or its parent to fill the other positions')
        base = list(base) if isinstance(base, tuple) else [base]
        new = [values.get(n, base[i]) for i, n in enumerate(names)]
        new_src = ('(' + ', '.join(repr(x) for x in new) + ')') if len(names) > 1 else repr(new[0])
        offs = _line_offsets(text)
        if old:   # replace the old value in place
            k, v, _ = old
            edits.append((_abs(offs, v.lineno, v.col_offset), _abs(offs, v.end_lineno, v.end_col_offset), new_src))
            moved += [(n, None, x) for n, x in zip(names, new)]
        else:     # insert a new entry just before the closing brace of the dict
            end = _abs(offs, d.end_lineno, d.end_col_offset) - 1   # position of '}'
            prefix = text[:end].rstrip()
            sep = '' if prefix.endswith(',') else ','
            edits.append((len(prefix), end, f"{sep}\n    {_key_src(key)}: {new_src},  # China twin (tools/rebind_twin.py)\n"))
            moved += [(n, None, x) for n, x in zip(names, new)]
    for a, b, s in sorted(edits, reverse=True):   # apply from the end so earlier offsets stay valid
        text = text[:a] + s + text[b:]
    return text, moved


def rebind_dict_get(text, name, value, key):
    """s11: NAME = {'2022_v62': '...', ...}.get(_BK, NAME): set the entry key of the last such line."""
    tree = ast.parse(text)
    hit = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and getattr(node.targets[0], 'id', '') == name and isinstance(node.value, ast.Call)
                and isinstance(node.value.func, ast.Attribute) and node.value.func.attr == 'get'
                and isinstance(node.value.func.value, ast.Dict)
                and getattr(node.value.args[0], 'id', '') == '_BK'):
            hit = node
    if hit is None:
        raise SystemExit(f'{name}: no build-key dict found')
    d = hit.value.func.value
    offs = _line_offsets(text)
    for k, v in zip(d.keys, d.values):
        if ast.literal_eval(k) == key:
            a, b = _abs(offs, v.lineno, v.col_offset), _abs(offs, v.end_lineno, v.end_col_offset)
            return text[:a] + repr(value) + text[b:]
    end = _abs(offs, d.end_lineno, d.end_col_offset) - 1
    return text[:end] + f', {repr(key)}: {repr(value)}' + text[end:]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--after', required=True, choices=('S05', 'S07', 'S08', 'S09'))
    ap.add_argument('--key', required=True, help="build key, e.g. 2024_c or 2022_v56c")
    ap.add_argument('--stages', required=True, help='the twin stages folder, e.g. ../stages_2024_c')
    a = ap.parse_args(argv)
    stages = os.path.abspath(os.path.join(BUILD, a.stages))
    per_script = UP.pins(a.after, stages)
    if a.after == 'S08':   # S09's H11 diff base: the last commit that touched the S08 STAMP (same value as S08_HEAD's source)
        per_script['s09_services.py']['S08_STAMP_HEAD'] = UP.stamp('S08', stages)[0]
    # every value must be there: an empty STAMP commit means the stage outputs were not committed first
    empty = [(s, n) for s, vals in per_script.items() for n, v in vals.items() if not v]
    if empty:
        raise SystemExit(f'empty pin values {empty}: commit the {a.after} outputs of {a.stages} first')
    for script, values in per_script.items():
        path = os.path.join(BUILD, script)
        text = open(path).read()
        if script == 's11_energy.py':
            text = rebind_dict_get(text, 'S09_TRAVEL_SHA', values['S09_TRAVEL_SHA'], a.key)
            print(f'{script} S09_TRAVEL_SHA[{a.key}] = {values["S09_TRAVEL_SHA"][:12]}')
        else:
            text, moved = rebind_tuple_pins(text, values, a.key)
            for n, _, x in moved:
                print(f'{script} {n}[{a.key}] = {str(x)[:40]}')
        ast.parse(text)   # the script must still parse
        open(path, 'w').write(text)


if __name__ == '__main__':
    main()
