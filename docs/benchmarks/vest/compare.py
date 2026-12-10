# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare AC9 replay endpoints with identical topology, in scene coordinates."""
import argparse
from pathlib import Path

import numpy as np


def mesh(path, points, triangles):
    vertices, faces = [], []
    with path.open(encoding='ascii') as lines:
        for line in lines:
            fields = line.split()
            if fields[:1] == ['v']:
                vertices.append([float(value) for value in fields[1:4]])
            if fields[:1] == ['f']:
                faces.append([int(value)-1 for value in fields[1:]])
    vertices = np.asarray(vertices)
    if (vertices.shape != points.shape or not np.array_equal(faces, triangles)
            or not np.isfinite(vertices).all()):
        raise ValueError(f'{path} is not a finite endpoint with the frozen vest topology')
    return vertices


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('candidate', type=Path)
    args = parser.parse_args()
    with np.load(Path(__file__).with_name('scene.idx.npz')) as job:
        pts, faces = job['Xinit'], job['F']
        a, b = job['E_st'].T
    ref = mesh(args.reference, pts, faces)
    candidate = mesh(args.candidate, pts, faces)
    distance = 1000*np.linalg.norm(candidate-ref,axis=1)
    print(f'Vertex distances (mm): median {np.median(distance):.3f}, '
          f'95th percentile {np.percentile(distance,95):.3f}, maximum {distance.max():.3f}')
    for name, verts in [('Reference',ref),('Candidate',candidate)]:
        gaps = 1000*np.linalg.norm(verts[a]-verts[b],axis=1)
        print(f'{name} stitch gaps (mm): median {np.median(gaps):.3f}, maximum {gaps.max():.3f}')


if __name__ == '__main__':
    main()
