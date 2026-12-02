# SPDX-License-Identifier: GPL-3.0-or-later
"""English source terms and their product meaning, independent of dictionary values."""
import re

BINDINGS = (
    (r'\bBack to Adjusted Shape\b', '調整した形に戻す', 0),
    (r'\bBack to Placed Shape\b', '配置した形に戻す', 0),
    (r'\badjusted shapes?\b', '調整した形', re.I),
    (r'\bplaced shapes?\b', '配置した形', re.I),
)

# This legacy scripting helper materializes start objects and preserves hand
# edits (placement.AC9_OT_SimShowPlaced/show_placed); it is not reset_placed.
# Its English label is retained; the Japanese describes Adjusted Shapes.
EXCEPTIONS = {'Make Placed Shapes': 'Legacy show_placed start-shape helper preserves existing hand edits; not Back to Placed Shape'}


def violations(entries):
    checked, errors = 0, []
    for source, translation in entries.items():
        for pattern, expected, flags in BINDINGS:
            if re.search(pattern, source, flags):
                checked += 1
                if expected not in translation and source not in EXCEPTIONS:
                    errors.append((source, expected, translation))
    return checked, errors
