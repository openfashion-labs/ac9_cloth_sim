# SPDX-License-Identifier: GPL-3.0-or-later
"""A BOM read twice, the first read's pieces deleted: its record and its empty items go, and a piece moves to
another item without an error (user 2026-12-24: KeyError 'pieces' on Move to AC9 Item)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from ac9_cloth_sim.core import item as I                                                     # noqa: E402


def spec():
    pc = lambda n, g, s: {'name': n, 'garment': g, 'bom': {'src': s}}
    src = lambda: {'kind': 'bom', 'path': 'a.xml'}
    return {'source': src(), 'sources': {'src1': src(), 'src2': src()}, 'seams': [],
            'garments': [{'id': 'G1', 'name': 'A', 'source': 'bom', 'src': 'src1', 'check': 'not sure'},
                         {'id': 'G2', 'name': 'B', 'source': 'bom', 'src': 'src2'},
                         {'id': 'G3', 'name': 'C', 'source': 'bom', 'src': 'src2'}],
            'pieces': [pc('p', 'G2', 'src2'), pc('q', 'G3', 'src2'), pc('r', 'G3', 'src2')]}


sp = spec()
assert list(I.bom_sources(sp)) == ['src2'], I.bom_sources(sp)       # a read with no piece is not updated or shown
I.move_to(sp, {'q'}, 'G2')
assert list(sp['sources']) == ['src2'] and [g['id'] for g in sp['garments']] == ['G2', 'G3'], sp
assert [p['garment'] for p in sp['pieces']] == ['G2', 'G2', 'G3']

sp = spec()
sp['pieces'][0]['garment'] = 'G1'       # the gone read's item holds a piece of the other one: it stays
assert I.drop_gone_boms(sp)
assert [(g['id'], g['src']) for g in sp['garments']] == [('G1', 'src2'), ('G2', 'src2'), ('G3', 'src2')], sp['garments']
assert not I.drop_gone_boms(sp)

sp = spec()
sp['pieces'] = []                       # every piece deleted: the pattern is left as it is
assert not I.drop_gone_boms(sp) and len(sp['garments']) == 3
print("test_item_gone_bom: ok")
