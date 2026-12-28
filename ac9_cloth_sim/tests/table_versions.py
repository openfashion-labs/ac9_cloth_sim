"""The version columns of the management tables (saved names, UI text): one rule and one word for both.

A row is not given a version number while the add-on is being developed: the number of the next release is not
known then (a change may go to the next feature release, a fix release, or the one after). A new or changed row is
written UNRELEASED; when a release is fixed, the release tool (cloth_sim_dev/release/stamp_release.py in the
developer's repository) replaces UNRELEASED with the number in every table, in the same commit that writes the
number into blender_manifest.toml. So the manifest's version means "the last release fixed", and it is the only
place a table reads a number from (user 2026-12-01, the developer's review REVIEW_fable_version_source_2026-12-01).

Only public releases count; an internal test ZIP leaves the rows UNRELEASED. The rows there before the columns were
kept are BEFORE_COLUMNS ("0.5.0 以前").
"""
import os
import re
import sys

UNRELEASED = '未公開'
BEFORE_COLUMNS = '0.5.0 以前'          # the rows already in a table when its version columns were added
FIRST = '初めて出た版'
LAST = '最後に変わった版'
COLUMNS = (FIRST, LAST)


def carry(prev, changed, first_table=False):
    """(first version, last version) of a row.

    prev: the row in the last table ({column: text}) or None when the row is new; changed: a machine column differs
    from the last table (the source or, in the UI text table, the English or the Japanese). first_table: the table had
    no rows before (the rows are inherited, not new)."""
    if prev is None:
        v = BEFORE_COLUMNS if first_table else UNRELEASED
        return v, v
    first = prev.get(FIRST) or BEFORE_COLUMNS
    last = UNRELEASED if changed else (prev.get(LAST) or first)
    return first, last


def stamp(path, version):
    """Replace UNRELEASED with version in the version columns of the markdown table at path. Returns the number of
    cells replaced. Of the rest, only the summary line's count changes (other cells may hold the same word)."""
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError(f'a release version is X.Y.Z, not {version!r}')
    lines = open(path, encoding='utf-8').read().split('\n')
    cols, n = None, 0
    for i, line in enumerate(lines):
        if not line.startswith('|'):
            cols = None
            continue
        cells = _cells(line)
        if cols is None:
            cols = [k for k, c in enumerate(cells) if c in COLUMNS] if all(c in cells for c in COLUMNS) else []
            continue
        if not cols or set(line.replace('|', '').strip()) <= set('-: '):
            continue
        hit = [k for k in cols if k < len(cells) and cells[k] == UNRELEASED]
        if hit:
            for k in hit:
                cells[k] = version
            lines[i] = '| ' + ' | '.join(c.replace('|', '\\|') for c in cells) + ' |'
            n += len(hit)
    # the UI text table's summary line counts the rows whose last version is UNRELEASED: none is left
    count = re.compile(rf'({re.escape(LAST)}が{re.escape(UNRELEASED)} )\d+$')
    lines = [line if line.startswith('|') else count.sub(r'\g<1>0', line) for line in lines]
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lines))
    return n


def versions_in(path):
    """{version text: count} of the version columns of the table at path"""
    out = {}
    cols = None
    for line in open(path, encoding='utf-8').read().split('\n'):
        if not line.startswith('|'):
            cols = None
            continue
        cells = _cells(line)
        if cols is None:
            cols = [k for k, c in enumerate(cells) if c in COLUMNS] if all(c in cells for c in COLUMNS) else []
            continue
        if cols and not set(line.replace('|', '').strip()) <= set('-: '):
            for k in cols:
                if k < len(cells):
                    out[cells[k]] = out.get(cells[k], 0) + 1
    return out


def number(version_text):
    """(x, y, z) of '0.6.0' or '0.5.0 以前'; None for UNRELEASED or anything else"""
    m = re.match(r'(\d+)\.(\d+)\.(\d+)', version_text or '')
    return tuple(int(g) for g in m.groups()) if m else None


def released_version(addon_dir=None):
    """the manifest's version: the last release fixed (core/build_id reads it the same way)"""
    addon_dir = addon_dir or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, os.path.join(addon_dir, 'core'))
    try:
        import build_id
        return build_id._manifest_version(addon_dir)
    finally:
        sys.path.pop(0)


def _cells(line):
    return [c.strip().replace('\\|', '|') for c in re.split(r'(?<!\\)\|', line.strip())[1:-1]]
