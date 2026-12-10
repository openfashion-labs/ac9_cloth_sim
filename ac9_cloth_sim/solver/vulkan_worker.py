# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless Vulkan XPBD worker for the AC9 garment and stage file protocol."""

import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from arm_mask import arm_tris
from sew_first import GarmentHold, PieceSewing
from vulkan.device import Device
from vulkan.model import lengths, make_constraints, obstacles, representatives


def publish(path, data):
    tmp = path.with_name(path.stem + "_tmp" + path.suffix)
    if path.suffix == ".npy":
        np.save(tmp, data)
    else:
        tmp.write_text(data, encoding="utf8")
    os.replace(tmp, path)


class LiveFile:
    def __init__(self, path):
        self.path = Path(path)
        self.stamp = None
        self.value = {}

    def read(self):
        try:
            stamp = self.path.stat().st_mtime_ns
            if stamp == self.stamp:
                return False
            self.value = json.loads(self.path.read_text()) or {}
            self.stamp = stamp
        except FileNotFoundError:
            if self.stamp is None:
                return False
            self.value, self.stamp = {}, None
        except (OSError, ValueError):
            return False
        return True


def solve(idx_path, avatar_path, config_path, out):
    started = time.perf_counter()
    cfg = json.loads(config_path.read_text())
    # These features require extra DOFs or explicit target constraints in Newton.
    for key in (
        "weld",
        "bind_verts",
        "fold_turn",
        "stack_under",
        "lay",
        "one_layer",
        "anchor_ke",
        "elastic",
        "attach",
        "layers",
        "fold_deg",
        "fold_free",
        "bend_scale_pieces",
        "experimental_fold_terminal",
        "strengthen_pieces",
        "bound_coupling",
    ):
        if cfg.get(key):
            raise ValueError(
                f"Vulkan Compute does not support {key} yet. Choose HIP, CPU or CUDA for this job."
            )
    if (cfg.get("seam_bend") or {}).get("rest_deg_seams"):
        raise ValueError(
            "Vulkan Compute does not support prescribed seam folds. Choose a Newton backend."
        )
    with np.load(idx_path) as data, np.load(cfg["pattern"]) as pattern:
        x = data["Xinit"].astype(np.float64) * 0.001
        names = pattern["names"]
        spacing = float(pattern["h"]) * 0.001
        vp = np.searchsorted(data["offs"], np.arange(len(x)), side="right") - 1
        active = np.isin(names, cfg.get("active_pieces", names))
        if cfg.get("init_from"):
            take = np.isin(names[vp], cfg.get("init_from_pieces", names))
            x[take] = np.load(cfg["init_from"], mmap_mode="r")[-1, take]
        faces, fp = data["F"], data["fp"]
        static = faces[np.isin(names[fp], cfg.get("static_pieces", []))]
        faces, fp = faces[active[fp]], fp[active[fp]]
        if not len(faces):
            raise ValueError("Place at least one garment piece before simulating.")
        edges = data["E_st"]
        labels = data.get("E_seam", np.full(len(edges), ""))
        off = data.get("E_st_off", np.empty((0, 2), np.int32))
        off_labels = data.get("E_seam_off", np.full(len(off), ""))
        enabled = np.arange(len(edges) + len(off)) < len(edges)
        edges = np.concatenate((edges, off), axis=0)
        labels = np.concatenate((labels, off_labels))
        if cfg.get("temp_stitches"):
            temp = np.load(cfg["temp_stitches"]).reshape(-1, 2)
            edges = np.concatenate((edges, temp))
            labels = np.concatenate((labels, np.full(len(temp), "")))
            enabled = np.r_[enabled, np.ones(len(temp), bool)]
        use = active[vp[edges]].all(axis=1)
        edges, labels, enabled = edges[use], labels[use], enabled[use]
        constraints, colors, seam_colors, stitch_rows, inv_mass = make_constraints(
            x,
            data["flat"].astype(np.float64) * 0.001,
            faces,
            fp,
            edges,
            enabled,
            names,
            cfg,
        )

    with np.load(avatar_path) as avatar:
        body, body_f = avatar["body_co"].astype(np.float64), avatar["body_tri"]
    centers = body[body_f].mean(axis=1) * 1000
    z0, z1, xmax = cfg.get("crop", [-np.inf, np.inf, np.inf])
    use = (centers[:, 2] > z0) & (centers[:, 2] < z1) & (abs(centers[:, 0]) < xmax)
    if cfg.get("drop_arms"):
        use &= ~arm_tris(centers, cfg["drop_arms"])
    body_f = body_f[use]
    if len(static):
        body_f = np.concatenate((body_f, static + len(body)))
        body = np.concatenate((body, x))
    obs, nodes = obstacles(body, body_f)
    p = np.zeros((len(x), 6, 4), np.float32)
    p[:, 0, :3] = x
    frozen = np.isin(names, cfg.get("frozen_pieces", []))
    p[:, 0, 3] = np.where(frozen[vp], 0, inv_mass)
    group = p.view(np.int32)[:, 5]
    group[:, 0] = active[vp]
    group[:, 1] = representatives(edges[enabled], len(x))
    group[:, 2] = 1
    cell = max(2 * spacing, 0.005)
    clearance = float(cfg.get("particle_radius", 0.0015))
    substeps = max(1, int(cfg["substeps"]))
    iterations = max(1, int(cfg["iterations"]))
    dt = 1 / (float(cfg["fps"]) * substeps)
    params = np.zeros((3, 4), np.float32)
    gravity = float(cfg.get("gravity_z", -9.81))
    params[0] = [
        dt,
        gravity,
        np.exp(-2 * dt) * float(cfg.get("air_damp", 1)) ** (1 / substeps),
        1,
    ]
    params[1] = [
        cfg.get("body_gap", 0.002) + clearance,
        cfg.get("body_mu", 0.5),
        2 * clearance + cfg.get("self_gap", 0.00015),
        cell,
    ]
    buckets = 1 << (2 * len(faces) - 1).bit_length()
    params.view(np.int32)[2] = [len(nodes), buckets, len(faces), len(x)]
    arrays = (
        p,
        constraints,
        obs,
        nodes,
        faces[:, [0, 1, 2, 0]].astype(np.int32),
        np.zeros(buckets + len(faces), np.int32),
        params,
    )
    stage = Device(arrays)
    try:
        particles, rows, _, _, _, _, params = stage.views
        group = particles.view(np.int32)[:, 5]
        q = particles[:, 0, :3]
        starts = np.cumsum([0] + colors[:-1])
        sweep = [(2, first, count) for first, count in zip(starts, colors)]
        seam_starts = sum(colors) + np.cumsum([0] + seam_colors[:-1])
        seams = [(2, first, count) for first, count in zip(seam_starts, seam_colors)]
        passes = [(0, 0, len(q)), (1, 0, len(rows))] + (sweep + seams) * iterations
        passes += (
            [
                (3, 0, len(q)),
                (4, 0, buckets),
                (5, 0, len(faces)),
                (6, 0, len(q)),
                (7, 0, len(q)),
                (3, 0, len(q)),
            ]
            + seams
            + [(8, 0, len(q))]
        )
        stage.record(passes * substeps)
        log = {
            "cfg": cfg,
            "device": stage.info,
            "solver": "XPBD",
            "substeps": substeps,
            "iterations": iterations,
            "frame_s": [],
        }
        print("Vulkan Compute", stage.info, flush=True)
        live = bool(cfg.get("live"))
        limit = 10**9 if live else int(cfg["frames"])
        if limit < 1:
            raise ValueError("The stage must have a positive frame count.")
        period = max(1, int(cfg.get("live_every", 2)))
        keep = cfg.get("live_keep", {})
        ramp = int(cfg.get("stitch_ramp_frames", 0))
        history = [q.copy()]
        retained = 0
        gravity_frame = 0
        sewing_cfg = cfg.get("sew_first") if live else None
        sewing = None
        hold = None
        if sewing_cfg:
            sewing = PieceSewing(
                edges[enabled],
                vp,
                len(names),
                sewing_cfg.get("gap_max_mm", 3),
                sewing_cfg.get("max_frames", 600),
            )
            hold = GarmentHold(len(q), sewing_cfg.get("hold_stall", 60))
        controls = LiveFile(cfg.get("params_file") or out / "params.json")
        grab = LiveFile(cfg.get("grab_file") or out / "grab.json")
        grab_ids = np.empty(0, np.intp)
        for f in range(1, limit + 1):
            before = time.perf_counter()
            if live and controls.read():
                edit = controls.value
                if "gravity" in edit:
                    gravity = -9.81 if edit["gravity"] else 0.0
                if "frozen" in edit:
                    frozen = np.isin(names, edit["frozen"])
                    particles[:, 0, 3] = np.where(frozen[vp], 0, inv_mass)
                next_enabled = (
                    ~np.isin(labels, edit["seams_off"])
                    if "seams_off" in edit
                    else enabled
                )
                if not np.array_equal(enabled, next_enabled):
                    enabled = next_enabled
                    rows[stitch_rows, 1, 2] = enabled
                    group[:, 1] = representatives(edges[enabled], len(q))
                    if sewing is not None:
                        sewing = PieceSewing(
                            edges[enabled],
                            vp,
                            len(names),
                            sewing.gap_mm,
                            sewing.max_frames,
                        )
            if live and grab.read():
                particles[grab_ids, 3, 3] = 0
                ids = np.asarray(grab.value.get("verts", []), np.intp)
                if len(ids) and "target" in grab.value:
                    if not np.array_equal(ids, grab_ids):
                        relative = q[ids] - q[ids].mean(axis=0)
                    particles[ids, 3, :3] = relative + grab.value["target"]
                    particles[ids, 3, 3] = 0.35
                grab_ids = ids
            if sewing is not None:
                sewing.step(f, q)
                floating = sewing.floating()
                waiting = (sewing.sewn_frame < 0) | (
                    f < sewing.sewn_frame + sewing_cfg.get("relax_frames", 24)
                )
                group[:, 2] = ~waiting[vp]
                if sewing_cfg.get("hold"):
                    hold.update(f, floating, frozen, vp, inv_mass, sewing.hist.get(f))
                    particles[:, 0, 3] = np.where(frozen[vp] | hold.mask, 0, inv_mass)
                if not waiting.any():
                    gravity_frame = f
                    log["sew_first"] = {
                        "all_gravity_frame": f,
                        "closed_by": sewing.all_closed_by,
                    }
                    sewing = None
            params[0, 1] = gravity
            remaining = max(0.0, 1 - f / max(ramp, 1))
            params[0, 3] = (
                remaining**2
                if cfg.get("stitch_ramp_shape") == "ease_out"
                else remaining
            )
            stage.step()
            if not np.isfinite(q).all():
                raise ValueError(f"Non-finite Vulkan particle positions at frame {f}")
            log["frame_s"].append(round(time.perf_counter() - before, 5))
            if not live or (
                (
                    keep.get("all")
                    or (
                        keep.get("sew")
                        and (sewing is not None or f <= max(gravity_frame, ramp) + 30)
                    )
                )
                and len(history) - 1 < keep.get("cap", 1500)
            ):
                history.append(q.copy())
                retained = f
            if f == 1 or f % period == 0:
                publish(out / "live.npy", q)
            publish(out / "progress.txt", f"{f} {limit}")
            if (out / "stop").exists():
                (out / "stop_seen").touch()
                log["stopped_at"] = f
                break
        if retained != f:
            history.append(q.copy())
        publish(out / "live.npy", q)
        publish(out / "frames.npy", np.stack(history))
        if live:
            log["live_keep"] = {
                "all": bool(keep.get("all")),
                "sew": bool(keep.get("sew")),
                "kept": len(history) - 2,
                "end": f,
            }
        log["t_total"] = time.perf_counter() - started
        publish(out / "run_log.json", json.dumps(log))
    finally:
        stage.close()


if __name__ == "__main__":
    solve(*(Path(p) for p in sys.argv[1:]))
