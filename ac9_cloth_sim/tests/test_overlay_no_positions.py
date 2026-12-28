# SPDX-License-Identifier: GPL-3.0-or-later
"""The garment's seam ladders (overlay._garment_segments) are kept while only the points move: the functions that
make them must not read the points' positions (Blender not needed, AST). One who makes them read the positions
keys the cache by them too (overlay.mesh_signature), or lists the function here with the reason."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NO_POSITIONS = {
    'overlay.py': ('_garment_segments', '_ladder_content', '_layout_texts', '_seam_index', '_scene_seam_index', '_display_layouts', '_same_sewing',
                   '_side_verts', '_covered', '_material_points'),
    'blend_record.py': ('mesh_key', 'record_valid', 'dressed_spec_text'),
}


def reads_positions(fn):
    """'co' read in bulk (foreach_get('co', ...)) or as an attribute (.co) anywhere in the function."""
    for node in ast.walk(fn):
        if isinstance(node, ast.Attribute) and node.attr == 'co':
            return node.lineno
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'foreach_get'
                and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value in ('co', 'position')):
            return node.lineno
        if isinstance(node, ast.Constant) and node.value == 'position':
            return node.lineno
    return None


class LaddersReadNoPositions(unittest.TestCase):
    def test_the_ladders_never_read_the_points(self):
        for name, functions in NO_POSITIONS.items():
            tree = ast.parse((ROOT / name).read_text(encoding='utf-8'))
            found = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
            for fn in functions:
                with self.subTest(file=name, function=fn):
                    self.assertIn(fn, found, f'{name}: {fn} is gone: update this list')
                    self.assertIsNone(reads_positions(found[fn]), f'{name}:{fn} reads the positions')


if __name__ == '__main__':
    unittest.main()
