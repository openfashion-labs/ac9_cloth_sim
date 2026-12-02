# SPDX-License-Identifier: GPL-3.0-or-later
"""Why an imported seam is flagged (the seam's 'check' in the spec): the one table of the kinds, their stored text and
what the panel says about them.

The stored text stays English and fixed (files saved before keep reading, and other readers such as the companion
take it as it is); the panel shows `describe()`, translated, which says what to do. A seam the import switched off
itself (AUTO_OFF) is not a person's setting: a better answer from the 3D drape may replace it.
"""
import re

from ..i18n import tx

# kind: (stored text with {0} for the number, pattern that reads it back)
_STORED = {
    'lengths': ("lengths differ x{0:.2f}: switched off, check it", r"^lengths differ x([0-9.]+)"),
    'drape_gap': ("apart {0:.1f} mm on the 3D drape: switched off, check it", r"^apart ([0-9.]+) mm on the 3D drape"),
    'not_on_drape': ("not found on the 3D drape: check it", r"^not found on the 3D drape"),
    'shared_line': ("shared line: other pieces use the same line number", r"^shared line"),
}
AUTO_OFF = ('lengths', 'drape_gap')


def make(kind, value=None):
    text = _STORED[kind][0]
    return text.format(value) if value is not None else text


def kind(check):
    """(the kind of a stored check, or '' for one this table does not know: a hand-written or other note)."""
    for k, (_, pat) in _STORED.items():
        if re.match(pat, check or ''):
            return k
    return ''


def _value(check, k):
    m = re.match(_STORED[k][1], check or '')
    try:
        return float(m.group(1)) if m and m.groups() else None
    except ValueError:
        return None


def describe(check):
    """The panel's sentences for a stored check: what happened and what to do. An unknown note is shown as it is."""
    k = kind(check)
    v = _value(check, k) if k else None
    if k == 'lengths':
        return [tx("Its two sides differ in length x{0:.2f}, so it came in switched off", v or 0.0),
                tx("If that is meant (gathered or eased), switch it on"),
                tx("Read with the 3D drape FBX, the seams are decided by it, whatever their lengths")]
    if k == 'drape_gap':
        return [tx("Its two sides are {0:.1f} mm apart on the 3D drape, so it came in switched off", v or 0.0),
                tx("If they are sewn (a pocket sitting off the body), switch it on")]
    if k == 'not_on_drape':
        return [tx("Not found on the 3D drape FBX: check that it is sewn")]
    if k == 'shared_line':
        return [tx("Other pieces use the same line number: check its partner")]
    return [check] if check else []
