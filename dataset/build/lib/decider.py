# File: lib/decider.py. Helper used by every stage that reads a config (decision) table.
# What it does: reads the "who decided" columns of a config row in the same way whether or not the file has them,
# so the private build (with *_by columns) and the public copy (without them) give identical results.
# Reads and writes nothing itself; pure functions on rows. No switch: always on.
"""Who decided a config row.

The private build records the decider of each config row in a *_by column (decided_by, approved_by, reviewed_by,
resolved_by). The public copy of the build ships without those columns: each decision there stands on its date,
basis and source. Every reader of a config file goes through this module, so both layouts are read the same way and
give the same results; a file either has a *_by column or it does not, and a blank one still stops the run.

Rows are dicts (csv.DictReader) or pandas itertuples() records.
"""
# The four column names that record a decider or reviewer. Any of them may be absent in the public layout.
BY_COLUMNS = ('decided_by', 'approved_by', 'reviewed_by', 'resolved_by')
# LEAD and BUILDER are name prefixes matched with startswith() on the *_by value; BUILDER marks rows the build code
# wrote itself, which need a person's sign-off at S16.
LEAD = 'lead'      # rows the lead decided in person
BUILDER = 'builder'  # rows written by the build itself, which a reviewer signs off at S16


def without(cols):
    """The columns with the *_by columns taken out."""
    return tuple(c for c in cols if c not in BY_COLUMNS)


def header_ok(found, expected):
    """True if the file's header is the expected one once the *_by columns are set aside on both sides."""
    found = tuple(found) if found is not None else ()
    return found == tuple(expected) or without(found) == without(expected)


def required(cols, found):
    """The required columns, less any *_by column the file does not carry."""
    found = set(found or ())
    return [c for c in cols if c in found or c not in BY_COLUMNS]


# has(): does this row (dict or itertuples record) carry the column at all?
def has(r, col='decided_by'):
    return col in r if isinstance(r, dict) else hasattr(r, col)


def by(r, col='decided_by'):
    """The decider, stripped; '' when the file has no such column."""
    if not has(r, col):
        return ''
    v = r[col] if isinstance(r, dict) else getattr(r, col)
    # A pandas NaN is a float that is not equal to itself (v != v); it is treated as blank.
    return '' if v is None or (isinstance(v, float) and v != v) else str(v).strip()


def blank(r, col='decided_by'):
    """True only when the file has the column and this row leaves it blank."""
    return has(r, col) and not by(r, col)


def filled(r, cols):
    """Every listed column is filled; a *_by column the file does not carry is skipped."""
    for c in cols:
        if c in BY_COLUMNS:
            if blank(r, c):
                return False
        # Non-decider columns: the value must be non-empty after stripping. Note: str() of a pandas NaN is 'nan', so a
        # NaN cell counts as filled here (only the *_by columns go through by(), which treats NaN as blank).
        elif not str((r[c] if isinstance(r, dict) else getattr(r, c)) or '').strip():
            return False
    return True


def by_lead(r, col='decided_by'):
    """The lead decided the row in person. Without the column every shipped row counts as decided."""
    return not has(r, col) or by(r, col).startswith(LEAD)


def by_builder(r, col='decided_by'):
    """The row was written by the build itself. Without the column no row is told apart."""
    return has(r, col) and by(r, col).startswith(BUILDER)


def label(r, col='decided_by', at='decided_at'):
    """'<decider> <date>' for logs and notes, or the date alone."""
    when = by(r, at) if has(r, at) else ''
    return ' '.join(x for x in (by(r, col), when) if x)


def layout(cols, rows):
    """The columns to write a copy of these rows with: cols, less any *_by column the rows do not carry."""
    # The first row decides the layout: a *_by column is kept only if the rows carry it.
    first = rows[0] if rows else {}
    return [c for c in cols if c not in BY_COLUMNS or c in first]
