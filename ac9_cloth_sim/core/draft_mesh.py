# SPDX-License-Identifier: GPL-3.0-or-later
"""Draft: Simulate at a coarser particle distance while the pattern is edited (user 2026-12-21, DECISIONS
cloth-sim-draft-mesh-pair-2026-12-21, APPROVED the same day; TRIAL on the work branch).

The draft distance is the finish distance (Particle Distance) times a round factor that brings it near 12 mm
(floor(12 / finish): 6 -> 12, 5 -> 10, 4 -> 12, 3 -> 12; Fable DESIGN_fable_draft_product section 3). Only the pairs
measured to work are on (USABLE); others keep the finish distance and the panel row says why. Pieces that would get
fewer than SMALL_VERTS points at the draft distance stay at the finish distance (pattern_build reads FINE, set here
whenever the distance is asked for; dress._build_key keys it). No bpy."""

DRAFT_NEAR_MM = 12.0
USABLE = (6.0,)          # measured 12/21 on the real garment and the standard one; 4 and 5 mm fail to mesh (12/21)
SMALL_VERTS = 200

# the finish distance the current draft keeps its small pieces at (None: no draft) -- read by pattern_build.build
FINE = [None]


def draft_mm(finish):
    """The draft distance for this finish distance, or None when there is none (coarser than 6 mm, or not measured)."""
    f = float(finish)
    if not any(abs(f - u) < 1e-6 for u in USABLE):
        return None
    n = int(DRAFT_NEAR_MM // f)
    return f * n if n >= 2 else None


def sim_mm(finish, draft_on):
    d = draft_mm(finish) if draft_on else None
    FINE[0] = float(finish) if d else None
    return d if d else float(finish)


def mark(mesh, h):
    """A result's job.json mesh info, marked as a Draft's run (draft_of_mm: its finish distance) when it was meshed at
    a draft distance: the 3D view's "Draft N mm" reads the mark (overlay._job_h). Every result writer that meshes
    calls it -- a run's prepare and a pattern edit's carry (Fable REVIEW_fable_draft_impl_recheck A-1). Returns mesh."""
    if FINE[0] and float(h) > FINE[0] + 1e-9:
        mesh['draft_of_mm'] = float(FINE[0])
    return mesh


def piece_mm(own, finish, draft, area_mm2):
    """One piece's distance while Draft is on (draft: the draft distance, finish: Particle Distance, own: the piece's
    own distance or None, area_mm2: its flat area). Its own distance takes the draft's factor (5 at 6 -> 10 at 12: left
    as set a 4-5 mm piece beside 12 mm pieces failed to mesh, the user's try 12/21); a piece that would get fewer than
    SMALL_VERTS points keeps the finish distance, or its own when coarser (Fable DESIGN_fable_draft_switch A2).
    pattern_build and the AC9 Piece panel read it, so the panel says the distance the build uses."""
    f, h = float(finish), float(draft)
    d = float(own) * h / f if own else h
    if area_mm2 * 2.0 / (3 ** 0.5 * d * d) < SMALL_VERTS:
        return max(float(own or f), f)
    return d


def outline_area(B):
    """The flat area (mm2) of a closed outline's points B (n x 2+)."""
    import numpy as np
    B = np.asarray(B, float)[:, :2]
    return 0.5 * abs(float(np.dot(B[:, 0], np.roll(B[:, 1], -1)) - np.dot(B[:, 1], np.roll(B[:, 0], -1))))
