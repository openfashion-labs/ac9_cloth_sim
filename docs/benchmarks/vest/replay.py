# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay both AC9 Phase Sim stages in a fresh worker. Run with Python and NumPy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import numpy as np

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--solver', required=True, type=Path, help='Path to the add-on solver/run_stages.py')
    parser.add_argument('--python', default=sys.executable, help='External worker Python executable')
    parser.add_argument('--backend', choices=['CUDA', 'HIP', 'VULKAN'], required=True)
    parser.add_argument('--out', type=Path, required=True, help='A new results directory for this trial')
    args = parser.parse_args()
    out = args.out.resolve()
    solver = args.solver.resolve(strict=True)
    sums = json.loads((HERE / 'inputs.sha256.json').read_text())
    for name, expected in sums.items():
        if hashlib.sha256((HERE / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Fixture checksum mismatch for {name}')
    env = dict(os.environ, AC9_COMPUTE_BACKEND=args.backend, AC9_ALLOW_CPU='0',
               AC9_REQUIRE_HIP='1' if args.backend == 'HIP' else '0', AC9_DRESS='1')
    for key in ('AC9_RESIDENT','AC9_TEST_SPLIT_GRAPH','AC9_TEST_SPLIT_SYNC','NEWTON_VBD_COMPRESSION_SCALE'):
        env.pop(key, None)
    out.mkdir(parents=True, exist_ok=False)
    dirs = []
    for index in (1, 2):
        directory = out / f's{index}'
        directory.mkdir()
        cfg = json.loads((HERE / f's{index}.json').read_text())
        cfg['pattern'] = str(HERE / 'pattern.npz')
        cfg['grab_file'] = str(out / 'grab.json')
        if dirs:
            cfg['init_from'] = str(dirs[-1] / 'frames.npy')
        (directory / 'config.json').write_text(json.dumps(cfg))
        dirs.append(directory)
    # The unmodified upstream solver has no backend field in its log. Verify the
    # selected Warp runtime separately, and require a real CUDA graph in both stages.
    preflight = {}
    if args.backend in ('HIP','CUDA'):
        code = ("import json, importlib.metadata as m, warp as w; w.init(); d=w.get_device(); "
                "print(json.dumps(dict(name=d.name, gpu=d.is_cuda, hip=bool(getattr(d,'is_hip',False)), "
                "arch=d.arch, warp=w.__version__, newton=m.version('newton'))))")
        check = subprocess.run([args.python, '-c', code], env=env, capture_output=True, text=True, check=True)
        preflight = json.loads(check.stdout.splitlines()[-1])
        if (not preflight['gpu'] or preflight['hip'] != (args.backend == 'HIP')
                or 'ZLUDA' in preflight['name'].upper()):
            raise RuntimeError(f'Unexpected device: {preflight}')
        if args.backend == 'CUDA':
            info = subprocess.run(['nvidia-smi','--query-gpu=name,driver_version,pci.bus_id',
                                   '--format=csv,noheader'], check=True, capture_output=True, text=True)
            preflight['nvidia_smi'] = info.stdout.strip().splitlines()
    command = list(map(str, [args.python, solver, HERE/'scene.idx.npz', HERE/'avatar.npz', *dirs]))
    with (out/'worker.txt').open('w') as console:
        start = time.perf_counter()
        proc = subprocess.run(command, env=env, stdout=console, stderr=subprocess.STDOUT)
        elapsed = time.perf_counter() - start
    proc.check_returncode()
    with np.load(HERE/'scene.idx.npz') as mesh:
        points = mesh['Xinit']
        a, b = mesh['E_st'].T
        triangles = mesh['F']
    stats = []
    for index, directory in enumerate(dirs, 1):
        log = json.loads((directory/'run_log.json').read_text())
        cfg = json.loads((directory/'config.json').read_text())
        frames = np.load(directory/'frames.npy', mmap_mode='r')
        if (log.get('error') or frames.shape != (cfg['frames'] + 1, *points.shape)
                or len(log['frame_s']) != cfg['frames'] or not np.isfinite(frames).all()):
            raise RuntimeError(f'Incomplete or invalid output from stage {index}')
        dev = log.get('device') or {}
        if dev and dev.get('backend') != args.backend.lower():
            raise RuntimeError(f'Unexpected solver device: {dev}')
        if args.backend == 'VULKAN' and (dev.get('backend') != 'vulkan' or dev.get('software',True)):
            raise RuntimeError('Vulkan stage requires a hardware device')
        if args.backend in ('HIP','CUDA') and log.get('graph') is not True:
            raise RuntimeError('Newton stage did not use GPU graph execution')
        stage = dict(frames=cfg['frames'], device=dev or preflight, substeps=cfg['substeps'],
                     iterations=cfg['iterations'])
        if args.backend in ('HIP', 'CUDA'):
            frame_ms = np.asarray(log['frame_s']) * 1000
            stage['newton_frame_loop_ms'] = dict(median=float(np.median(frame_ms)),
                                                 p95=float(np.percentile(frame_ms, 95)))
        stats.append(stage)
        last = frames[-1]
    gap = np.linalg.norm(last[a].astype(float) - last[b],axis=1)*1000
    mesh_path = out/'final.obj'
    with mesh_path.open('w',encoding='ascii') as f:
        f.write('# AC9 synthetic vest, meters, same vertex order as scene.idx.npz\n')
        np.savetxt(f,last,fmt='v %.9g %.9g %.9g')
        np.savetxt(f,triangles+1,fmt='f %d %d %d')
    result = dict(backend=args.backend, worker_seconds=elapsed, stages=stats, runtime=preflight,
                  system=platform.platform(), measured_frames=sum(s['frames'] for s in stats),
                  max_stitch_gap_mm=float(gap.max()), median_stitch_gap_mm=float(np.median(gap)),
                  input_sha256=sums)
    (out/'trial.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f'{args.backend}: {elapsed:.3f} seconds, widest stitch {gap.max():.3f} mm',flush=True)


if __name__ == '__main__':
    main()
