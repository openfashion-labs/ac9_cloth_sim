"""Topology evidence has one issuing owner and no unreviewed mesh topology writers."""
import ast
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]


class MaterialTopologyOwnership(unittest.TestCase):
    def test_material_mesh_copies_pass_through_storage_role_isolation(self):
        # Scan every package module, not one writer or a list of local names.
        # Mesh-typed inputs and aliases of object.data retain that capability.
        allowed={('placed_view.py','private_material_copy'),
                 ('placed_view.py','__init__'),  # PreparedResetBackup's dressed garment, not a placed input
                 ('dress.py','apply_frame_drop'), # dressed garment cache retirement
                 ('dress.py','_obstacle_arrays')} # obstacle-only temporary triangulation
        found=[]
        for path in ROOT.rglob('*.py'):
            if 'tests' in path.relative_to(ROOT).parts:continue
            tree=ast.parse(path.read_text(encoding='utf8'))
            for fn in (n for n in ast.walk(tree) if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef))):
                aliases={a.arg for a in fn.args.args if a.annotation is not None and ast.unparse(a.annotation).endswith('.Mesh')}
                def material(expr):
                    return ((isinstance(expr,ast.Attribute) and expr.attr=='data')
                            or (isinstance(expr,ast.Name) and expr.id in aliases))
                for _ in range(4):
                    for node in ast.walk(fn):
                        if isinstance(node,ast.Assign) and material(node.value):
                            aliases.update(t.id for t in node.targets if isinstance(t,ast.Name))
                for node in ast.walk(fn):
                    if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and node.func.attr=='copy' and material(node.func.value):
                        found.append((path.relative_to(ROOT).as_posix(),fn.name,ast.unparse(node.func.value)))
        self.assertEqual(sorted(found),sorted([
            ('placed_view.py','private_material_copy','mesh'),
            ('placed_view.py','__init__','self.g.data'),
            ('dress.py','apply_frame_drop','g.data'),
            ('dress.py','_obstacle_arrays','ob.data')]))
        self.assertTrue(all((p,f) in allowed for p,f,_ in found))

    def test_only_the_output_validator_can_issue_a_topology_record(self):
        writers=[]
        for path in ROOT.glob('*.py'):
            tree=ast.parse(path.read_text(encoding='utf8'))
            for node in ast.walk(tree):
                if (isinstance(node,ast.Subscript) and isinstance(node.ctx,ast.Store)
                        and isinstance(node.slice,ast.Constant) and node.slice.value=='ac9_material_topology'):
                    writers.append(path.name)
        self.assertEqual(writers,['shape_sync.py'])

    def test_placed_mesh_construction_and_reflection_are_reviewed_together(self):
        tree=ast.parse((ROOT/'placed_view.py').read_text(encoding='utf8'))
        writers=[]
        for node in ast.walk(tree):
            if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)):
                own=[]
                def scan(n):
                    if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n is not node:return
                    if isinstance(n,ast.Call):
                        if isinstance(n.func,ast.Attribute):own.append(n.func.attr)
                        elif isinstance(n.func,ast.Name):own.append(n.func.id)
                    for child in ast.iter_child_nodes(n):scan(child)
                scan(node)
                if set(own)&{'from_pydata','flip_normals'}:
                    writers.append(node.name)
                    self.assertIn('stamp_mesh',own,node.name)
        self.assertEqual(sorted(writers),['_mesh','converted','remesh_candidate','split_pair'])


if __name__=='__main__':unittest.main()
