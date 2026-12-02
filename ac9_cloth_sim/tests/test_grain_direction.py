"""Independent constitutive invariants: layout rotation changes BW axes, never Xinit."""
import ast
import sys
import tempfile
import unittest
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'solver'))
import resident_runner as RR


class GrainDirection(unittest.TestCase):
    def test_fixed_shape_warp_weft_shear_and_half_turn(self):
        tree = ast.parse((ROOT / 'solver/newton_vbd.py').read_text(encoding='utf8'))
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'poses_from_flat_all')
        flat = np.array([[0., 0.], [100., 0.], [0., 100.]])
        x = np.array([[0., 0., 0.], [.11, 0., 0.], [0., .1, 0.]])
        for degrees, expected in ((0, (1.1, 1., 0.)), (45, (np.sqrt(1.105), np.sqrt(1.105), .105)),
                                  (90, (1., 1.1, 0.)), (180, (1.1, 1., 0.))):
            a = np.radians(degrees); r = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
            for reflection in (np.eye(2), np.diag([-1., 1.])):
                display = flat @ r.T @ reflection + [216., -81.]
                env = dict(np=np, MEMBRANE_BW=True, WELD=None, d={'flat': display}, F=np.array([[0, 1, 2]]))
                exec(compile(ast.Module(body=[fn], type_ignores=[]), str(ROOT / 'solver/newton_vbd.py'), 'exec'), env)
                poses = np.empty((1, 2, 2)); env['poses_from_flat_all'](poses)
                grad = x[1:].T @ poses[0]
                observed = (*np.linalg.norm(grad, axis=0), abs(grad[:, 0] @ grad[:, 1]))
                np.testing.assert_allclose(observed, expected, atol=1e-12)

    def test_resident_key_includes_material_direction_even_with_same_world_shape(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder); flat = np.array([[0., 0.], [100., 0.], [0., 100.]])
            np.savez(p/'body.npz', V=np.zeros((3, 3)))
            keys = []
            for degrees in (0, 45, 90, 180):
                a = np.radians(degrees); r = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
                np.savez(p/'scene.npz', flat=flat@r.T, F=np.array([[0, 1, 2]]), Xinit=np.zeros((3, 3)))
                keys.append(RR.structure_key(str(p/'scene.npz'), str(p/'body.npz'), {'membrane': 'bw'}))
            self.assertEqual(len(set(keys)), 4)


if __name__ == '__main__':
    unittest.main()
