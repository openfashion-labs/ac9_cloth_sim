# SPDX-License-Identifier: GPL-3.0-or-later
"""Clones (core/clones.py) under every edit of a piece, one edit after another. Runs without Blender.

A link once broke silently because one edit left the piece dragged a little different from its clones and only the edit
after it showed (2026-12-25). So each edit is made as the editor makes it (the pattern asked for the mirror corners first,
edit_copy, the edit, the strict sync) twice on one member, then on a turned one, then on the last, with Symmetric Edit
off and on: the group stays whole, or the edit is refused with the pattern as it was. A new edit function of the lists
below has to be put into the table (test_every_edit_is_in_the_table)."""
import copy
import inspect
import unittest

import numpy as np

from ac9_cloth_sim.core import (clones as CL, draft as D, iline as IL, line_notch as LN, spec as S, trace as TR,
                                zippers as Z)


def pattern(symmetric):
    """A front with a curved hem, an open line, a dense line, a closed line, a notch and a notch on the line, and two
    clones, the second turned; each member sewn on its bottom edge to a strip of its own."""
    sp = S.new_spec('t')
    D.add_polygon(sp, [[0, 0], [100, 0], [200, 0], [200, 150], [0, 150]], name='A')
    D.piece(sp, 'A')['mirror_edit'] = symmetric
    for P, closed in (([[50, 40], [150, 40]], False), ([[60, 70], [100, 75], [140, 70]], False),
                      ([[80, 100], [120, 100], [120, 120], [80, 120]], True)):
        D.add_internal(sp, 'A', P, closed=closed, mirror=False)
    D.add_notch(sp, 'A', edges(sp, 'A')[3], 0.3)
    LN.add(sp, 'A', lines(sp, 'A')[1], 0.4)
    b = CL.clone(sp, ['A'])[0]['A']
    c = CL.clone(sp, [b])[0][b]
    D.move_piece(sp, b, deg=35.0, shift=(30.0, 700.0))
    D.move_piece(sp, c, deg=-110.0, shift=(40.0, -700.0))
    for k, n in enumerate(('A', b, c)):
        D.add_polygon(sp, [[2000, 200 * k], [2300, 200 * k], [2300, 200 * k + 50], [2000, 200 * k + 50]], name=f'S{k}')
        e, f = edges(sp, n)[0], edges(sp, f'S{k}')[2]
        sp['seams'].append({'id': f'U{k}', 'a': {'piece': n, 'from': [e, 0.0], 'to': [e, 0.5], 'dir': 1},
                            'b': {'piece': f'S{k}', 'from': [f, 0.0], 'to': [f, 0.5], 'dir': 1}, 'source': 'user'})
    return sp, ['A', b, c]


def edges(sp, n):
    return [e['id'] for e in D.piece(sp, n)['edges']]


def lines(sp, n):
    return [it['id'] for it in D.piece(sp, n)['internals']]


def notch(sp, n):
    return D.piece(sp, n)['notches'][0]['id']


def line_notch(sp, n):
    return next((it['id'], it['notches'][0]['id']) for it in D.piece(sp, n)['internals'] if it.get('notches'))


def at(sp, n, i):
    return np.mean(np.asarray(D.internal(D.piece(sp, n), lines(sp, n)[i])['pts'], float), 0)


def half_line(sp, n, k):
    """A line from the center line outward (its mirror image comes with it when edited symmetrically)."""
    c, u = D.self_axis(D.piece(sp, n))
    q = c + u * (60.0 - 4.0 * k)
    return D.add_internal(sp, n, [q, q + np.array([u[1], -u[0]]) * 30.0])


def dense_line(sp, n, k):
    """A curve read in as points."""
    a = np.linspace(0.0, np.pi, 41)
    return D.add_internal(sp, n, at(sp, n, 2) + np.c_[(8.0 + k) * np.cos(a), 5.0 * np.sin(a)], mirror=False)


# (the function(s) of the edit, the edit(spec, piece, k-th time))
EDITS = {
    'move_corners': lambda s, n, k: D.move_corners(s, n, {2: (6.0 + k, 4.0)}),
    'move_edge': lambda s, n, k: D.move_edge(s, n, edges(s, n)[2], (5.0, 3.0 + k)),
    'make_curve': lambda s, n, k: D.make_curve(s, n, edges(s, n)[min(k + 1, 4)]),
    'make_straight': lambda s, n, k: (D.make_curve if k % 2 == 0 else D.make_straight)(s, n, edges(s, n)[2]),
    'set_handle': lambda s, n, k: (D.make_curve(s, n, edges(s, n)[2]) if not D.piece(s, n)['edges'][2].get('ctrl') else 0,
                                   D.set_handle(s, n, edges(s, n)[2], 1,
                                                np.asarray(D.piece(s, n)['edges'][2]['ctrl'][0], float) + (4.0, k))),
    'set_smooth': lambda s, n, k: (D.make_curve(s, n, edges(s, n)[2]), D.set_smooth(s, n, 3, bool(k % 2))),
    'split_edge': lambda s, n, k: D.split_edge(s, n, edges(s, n)[0], 0.6),
    'join_at_corner': lambda s, n, k: (D.split_edge(s, n, edges(s, n)[2], 0.5) if k % 2 == 0 else
                                       D.join_at_corner(s, n, 3)),
    'move_piece': lambda s, n, k: D.move_piece(s, n, deg=13.0 + k, shift=(5.0, -3.0)),
    'transform_piece': lambda s, n, k: D.transform_piece(s, n, deg=7.0, spin=True),
    'transform_group': lambda s, n, k: D.transform_group(s, [n], deg=5.0, k=(1.1, 1.1)),
    'scale_piece': lambda s, n, k: D.scale_piece(s, n, 1.05 + 0.01 * k, 1.0),
    'symmetrize': lambda s, n, k: (D.move_corners(s, n, {2: (9.0, 5.0)}), D.symmetrize(s, n, 'LEFT' if k % 2 else 'RIGHT')),
    'move_internal': lambda s, n, k: D.move_internal(s, n, lines(s, n)[0], 'end', (3.0, 2.0 + k)),
    'add_internal': lambda s, n, k: D.add_internal(s, n, [at(s, n, 2) + (0, 0), at(s, n, 2) + (5.0 + k, 4.0)]),
    'delete_internal': lambda s, n, k: (D.add_internal(s, n, [at(s, n, 0), at(s, n, 0) + (5.0, 4.0)]) if k % 2 else
                                        D.delete_internal(s, n, lines(s, n)[-1])),
    'set_hole': lambda s, n, k: D.set_hole(s, n, lines(s, n)[2], not k % 2),
    'carry_fold': None,                      # folds are each piece's own (spec['folds'])
    'add_notch': lambda s, n, k: D.add_notch(s, n, edges(s, n)[2], 0.2 + 0.1 * k),
    'move_notch': lambda s, n, k: D.move_notch(s, n, notch(s, n), edges(s, n)[3], 0.35 + 0.02 * k),
    'remove_notch': lambda s, n, k: (D.add_notch(s, n, edges(s, n)[2], 0.4), D.remove_notch(s, n, notch(s, n))),
    'add_offset_internal': None,             # add_internal with its points kept
    'join_lines': None,                      # lines that meet end to end: join_nodes below draws them
    'join_axis_halves': lambda s, n, k: D.join_axis_halves(s, n, half_line(s, n, k)),
    'mirror_lines': None,                    # asks only
    'iline.set_smooth': lambda s, n, k: (IL.toggle_curve_all(s, n, lines(s, n)[1]),
                                         IL.set_smooth(s, n, lines(s, n)[1], 1, bool(k % 2))),
    'iline.move_node': lambda s, n, k: IL.move_node(s, n, lines(s, n)[1], 0, (3.0, 1.0 + k)),
    'iline.move_nodes': lambda s, n, k: IL.move_nodes(s, n, lines(s, n)[2], {0: (2.0, 1.0), 1: (1.0, 2.0 + k)}),
    'iline.set_handle': lambda s, n, k: (0 if D.piece(s, n)['internals'][0].get('ctrl') or k else
                                         IL.toggle_curve_all(s, n, lines(s, n)[0]),
                                         IL.set_handle(s, n, lines(s, n)[0], 0, 0, at(s, n, 0) + (3.0, 5.0 + k))),
    'iline.insert_node': lambda s, n, k: IL.insert_node(s, n, lines(s, n)[0], at(s, n, 0) + (3.0 * k, 0.0)),
    'iline.delete_node': lambda s, n, k: (IL.insert_node(s, n, lines(s, n)[0], at(s, n, 0)) if k % 2 == 0 else
                                          IL.delete_node(s, n, lines(s, n)[0], 1)),
    'iline.toggle_curve': lambda s, n, k: IL.toggle_curve(s, n, lines(s, n)[0], at(s, n, 0)),
    'iline.toggle_curve_all': lambda s, n, k: IL.toggle_curve_all(s, n, lines(s, n)[1]),
    'iline.add_shape': lambda s, n, k: IL.add_shape(s, n, [at(s, n, 2) + (0, 0), at(s, n, 2) + (6.0 + k, 0),
                                                           at(s, n, 2) + (0, 7.0)], [None] * 3),
    'line_notch.add': lambda s, n, k: LN.add(s, n, lines(s, n)[0], 0.2 + 0.05 * k),
    'line_notch.move': lambda s, n, k: LN.move(s, n, *line_notch(s, n), 0.3 + 0.03 * k),
    'line_notch.remove': lambda s, n, k: (LN.add(s, n, lines(s, n)[1], 0.25 + 0.05 * k),
                                         LN.remove(s, n, *line_notch(s, n))),
    'trace.trace_line': None,                # trace_pieces runs it
    'trace.trace_pieces': lambda s, n, k: (dense_line(s, n, k), TR.trace_pieces(s, [n])),
    'zippers.replace_edges': None,           # called by split_edge and join_at_corner
    'zippers.extend': None,                  # finds edges only
    'zippers.free_edges': None,
    'zippers.front_edge': None,
    # what ends or refuses the link by design has its own tests (test_clones.Group, Review)
    'mirror_copy': None, 'delete_piece': None, 'set_pair_plane': None, 'match_twin': None, 'restore_pair': None,
    'unlink_pattern_pair': None, 'clone_shape': None, 'clone_shapes': None,
}
READS = {'piece', 'twin_of', 'twin_line', 'twin_corner_map', 'outline_sides', 'point_refs', 'has_partner',
         'internal_mesh_notes', 'internal_problems', 'hole_problems', 'notch_snap_arcs', 'snap_notch',
         'zippers.check_join', 'line_notch.to_outline'}


def drag(sp, name, fn, k):
    """One edit as the editor commits it. The members, and whether it was refused."""
    for pc in sp['pieces']:                                  # as the drawing asks, of the shown pieces only
        if pc['name'] == name:
            D.symmetric_edit(pc)
    was = copy.deepcopy(sp)
    new = D.edit_copy(sp, {name})
    try:
        fn(new, name, k)
        CL.sync(new, sp, strict=True)
    except ValueError:
        return sp, was
    return new, None


def guarded(fn):
    """fn, a line or notch it wants being gone a refusal."""
    def run(s, n, k):
        try:
            fn(s, n, k)
        except (IndexError, StopIteration, KeyError) as exc:
            raise ValueError(str(exc)) from None
    return run


class Edits(unittest.TestCase):
    def test_every_edit_is_in_the_table(self):
        found = set()
        for mod, pre in ((D, ''), (IL, 'iline.'), (LN, 'line_notch.'), (TR, 'trace.'), (Z, 'zippers.')):
            for k, f in vars(mod).items():
                if inspect.isfunction(f) and f.__module__ == mod.__name__ and not k.startswith('_') and \
                        list(inspect.signature(f).parameters)[:2] in (['spec', 'name'], ['spec', 'piece'],
                                                                      ['spec', 'names']):
                    found.add(pre + k)
        found -= {'edit_copy', 'mirror_group', 'duplicate_group', 'problems', 'seam_lengths', 'zippers.entries'}
        self.assertEqual(sorted(found - set(EDITS) - READS), [], "new edits of a piece: try them on clones here")

    def test_the_link_stays_whatever_the_edits_mixed(self):
        """Every edit in turn on one pattern, the member changing each time."""
        rng = np.random.default_rng(5)
        todo = [w for w, fn in EDITS.items() if fn]
        for symmetric in (False, True):
            sp, names = pattern(symmetric)
            applied = 0
            for k, i in enumerate(rng.integers(0, len(todo), 120)):
                before = S.check(sp)
                new, was = drag(sp, names[int(rng.integers(0, 3))], guarded(EDITS[todo[i]]), k % 5)
                if S.check(new) != before:                   # the edits left a pattern the editor would not keep
                    continue
                sp, applied = new, applied + (was is None)
                self.assertEqual([g['members'] for g in sp.get('clones') or []], [names], todo[i])
                self.assertEqual(CL.apart(sp), [], todo[i])
            self.assertGreater(applied, 60)

    def test_one_edit_after_another_keeps_the_link(self):
        done = {}
        for what, fn in EDITS.items():
            for symmetric in (False, True) if fn else ():
                sp, names = pattern(symmetric)
                for k, i in enumerate((0, 0, 1, 2, 0)):
                    with self.subTest(edit=what, symmetric=symmetric, step=k):
                        before = copy.deepcopy(sp['pieces'])
                        sp, was = drag(sp, names[i], fn, k)
                        if was is not None:
                            self.assertEqual(sp, was)        # refused: nothing written
                        elif sp['pieces'] != before:
                            done[what] = done.get(what, 0) + 1
                        self.assertEqual([g['members'] for g in sp.get('clones') or []], [names])
                        self.assertEqual(CL.apart(sp), [])
                        self.assertEqual(S.check(sp), [])
                        a = D.piece(sp, names[0])
                        for m in names[1:]:
                            b = D.piece(sp, m)
                            self.assertTrue(CL.same_aids(a, b, *CL.same_shape(a, b)))
                            if a.get('mirror_edit'):         # switched off, a turned piece keeps no slant
                                self.assertEqual(D.self_mirror_map(a) is None, D.self_mirror_map(b) is None)
        # an edit refused every time, or changing nothing, would prove nothing
        self.assertEqual([w for w, fn in EDITS.items() if fn and done.get(w, 0) < 4], [], done)


if __name__ == '__main__':
    unittest.main()
