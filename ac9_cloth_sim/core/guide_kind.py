# SPDX-License-Identifier: GPL-3.0-or-later
"""What a placement guide is (no bpy, numpy only): its kind, its side and its left / right partner.

The six guides found on the body (core/body_axes.guides) are known by their reserved keys and carry no attributes,
so a spec holding only them is saved exactly as before. A guide a person adds (guide_add.py: at the 3D cursor, or along
bones they chose) carries its attributes in its own dict:

    'kind':   'custom'                       (the six: 'torso', 'neck', 'arm', 'leg' from their key)
    'side':   'L' | 'R' | ''                 (the avatar's own left / right; '' on the center)
    'mirror': key of its partner guide       (absent: none)
    'source': 'cursor' | 'bones'             (the six: 'detect')
    'bones':  {'armature': name, 'names': [bone, ...]}   (source 'bones': measured again from them on Detect)
    'part':   which part of a body it is, of PARTS       (absent: 'other')
    'part_no': its number among the guides of that part and side   (absent: 1)
    'name':   its name as shown                          (absent: its key without _L / _R)

part, part_no and side say which guide of any body it is, so an item preset finds the same one on another pattern
(ident, find; user 2026-12-24, docs/design/DESIGN_guide_part_2026-12-24.md). 'kind' does not follow the part: the
dressing reads kind (sleeves), and part is read by nothing but the names shown and the presets.

Nothing else tells a guide's kind or side from its name: a person may call a guide "arm2" or "Wing_L", and a check
like name.startswith('arm') would take it for an arm (tests/test_guide_kind.py counts such checks outside this file).
"""

AUTO = ('torso', 'neck', 'arm_L', 'arm_R', 'leg_L', 'leg_R')
_AUTO_KIND = {'torso': 'torso', 'neck': 'neck', 'arm_L': 'arm', 'arm_R': 'arm', 'leg_L': 'leg', 'leg_R': 'leg'}
_AUTO_SIDE = {'arm_L': 'L', 'arm_R': 'R', 'leg_L': 'L', 'leg_R': 'R'}
_AUTO_MIRROR = {'arm_L': 'arm_R', 'arm_R': 'arm_L', 'leg_L': 'leg_R', 'leg_R': 'leg_L'}
# not a guide's key: the six, 'flat' (a placement's guide for a piece laid flat, core/spec.is_flat) and 'PLACED' (the
# seam path's choice "where the piece is placed", operators.py)
RESERVED = frozenset(AUTO) | {'flat', 'PLACED', ''}
SHAPE_KEYS = ('o', 'R', 'r', 'h0', 'h1', 'points', 'full', 'shape', 'ry', 'lid')   # what a guide's shape is; the rest says what it is
ATTR_KEYS = ('kind', 'side', 'mirror', 'source', 'bones', 'anchors', 'trim', 'part', 'part_no', 'name')
PARTS = ('torso', 'neck', 'head', 'arm', 'leg', 'tail', 'wing', 'other')
# 'trim': False on both guides of a pair when "Trim Guides at Center" is off (user 2026-12-18); absent is on, so the six
# still carry no attributes until a person turns it off, and Rebuild Auto Guides turns it on again


def is_auto(name):
    return name in _AUTO_KIND


def kind(name, g=None):
    """'torso' | 'neck' | 'arm' | 'leg' | 'custom'."""
    if name in _AUTO_KIND:
        return _AUTO_KIND[name]
    return (g or {}).get('kind') or 'custom'


def side(name, g=None):
    """'L' | 'R' | '' (the avatar's own left / right)."""
    if name in _AUTO_SIDE:
        return _AUTO_SIDE[name]
    s = (g or {}).get('side') or ''
    return s if s in ('L', 'R') else ''


def source(name, g=None):
    if name in _AUTO_KIND:
        return 'detect'
    return (g or {}).get('source') or 'cursor'


def base_name(name, g=None):
    """A pair's shared name in a key: Sleeve for Sleeve_L / Sleeve_R; the key itself for the rest."""
    if side(name, g) in ('L', 'R') and name[-2:] in ('_L', '_R'):
        return name[:-2]
    return name


def shown_name(name, g=None):
    """The guide's name as the person gave it: both of a pair, and the numbered ones of one name, share it."""
    return (g or {}).get('name') or base_name(name, g)


def part(name, g=None):
    """One of PARTS: the six's from their key, a person's guide's as chosen ('other' until then)."""
    if name in _AUTO_KIND:
        return _AUTO_KIND[name]
    p = (g or {}).get('part')
    return p if p in PARTS else 'other'


def part_no(name, g=None):
    if name in _AUTO_KIND:
        return 1
    try:
        return max(1, int((g or {}).get('part_no') or 1))
    except (TypeError, ValueError):
        return 1


def ident(name, g=None):
    """(part, name, number, side): which guide of a body it is. The name only for the part 'other', '' for the rest."""
    p = part(name, g)
    return p, shown_name(name, g) if p == 'other' else '', part_no(name, g), side(name, g)


def find(guides, ident_):
    """The key of the guide that is ident_ (a list too, as read from a file), or None."""
    want = tuple(ident_)
    return next((k for k, g in (guides or {}).items() if ident(k, g) == want), None)


def next_no(guides, part_, shown, sides, skip=()):
    """The smallest number free on every one of sides, among the guides of part_ (of 'other': those named shown)."""
    group = (part_, shown if part_ == 'other' else '')
    used = set()
    for k, g in (guides or {}).items():
        p, n, no, sd = ident(k, g)
        if k not in skip and (p, n) == group and sd in sides:
            used.add(no)
    no = 1
    while no in used:
        no += 1
    return no


def key_of(shown, no, side_, guides=()):
    """A key not yet in guides that reads as the guide: Spine, Spine_2, Wing_2_L; Wing.001_L when Wing_L is another's
    (the side stays last, as bones are named)."""
    base, end = shown + (f"_{no}" if no > 1 else ""), f"_{side_}" if side_ else ""
    key, i = base + end, 0
    while key in guides:
        i += 1
        key = f"{base}.{i:03d}{end}"
    return key


def labeled(g, key, shown, part_, no):
    """g with its name, part and number written (only what its key and the defaults do not say)."""
    g = {k: v for k, v in g.items() if k not in ('name', 'part', 'part_no')}
    if part_ != 'other':
        g['part'] = part_
    if no != 1:
        g['part_no'] = int(no)
    if base_name(key, g) != shown:
        g['name'] = shown
    return g


def relabel(guides, new):
    """guides (in place) with new = {key: (shown name, part, number)} written, and their keys made to read so. Returns
    {old key: new key} of those whose key changed; the partners' names follow."""
    # a key that says it already is kept (an older file's Guide.001 too)
    moves = {k: k for k, (shown, _p, no) in new.items() if (shown, no) == (shown_name(k, guides[k]), part_no(k, guides[k]))}
    taken = (set(guides) - set(new)) | set(moves)
    for k, (shown, _p, no) in new.items():
        if k not in moves:
            moves[k] = key_of(shown, no, side(k, guides[k]), taken)
            taken.add(moves[k])
    rows = [(moves.get(k, k), labeled(g, moves[k], *new[k]) if k in new else g) for k, g in guides.items()]
    guides.clear()
    for k, g in rows:
        guides[k] = dict(g, mirror=moves[g['mirror']]) if g.get('mirror') in moves else g
    return {a: b for a, b in moves.items() if a != b}


def renumber(guides, name, no):
    """{key: number} that gives guide `name` (and its partner) number no, the guides that have it taking name's in
    exchange (user 2026-12-24); None when one of the six has it (they stay number 1)."""
    was = part_no(name, guides[name])
    if no == was:
        return {}
    group = ident(name, guides[name])[:2]
    row = {k: ident(k, g) for k, g in guides.items()}

    def pair(k):
        return {k} | ({partner(guides, k)} - {None})

    sets = {no: pair(name), was: set()}         # number -> the guides that take it
    grown = True
    while grown:
        grown = False
        for to, frm in ((no, was), (was, no)):
            # on the sides where number `to` arrives, a guide that has it leaves for the other number
            sides = {row[k][3] for k in sets[to]}
            for k, r in row.items():
                if r[:2] == group and r[2] == to and r[3] in sides and k not in sets[frm]:
                    sets[frm] |= pair(k)
                    grown = True
    out = {k: n for n, ks in sets.items() for k in ks}
    return None if any(is_auto(k) for k in out) else out


def without_same(guides, others):
    """guides without those that are the same guide of a body as one of others (ident), their partners too."""
    have = {ident(k, g) for k, g in others.items()}
    out = {k for k, g in guides.items() if k not in others and ident(k, g) in have}
    out |= {partner(guides, k) for k in out}
    return {k: g for k, g in guides.items() if k not in out}


def partner(guides, name):
    """The key of name's left / right partner among guides, or None (none, or it is gone)."""
    if name in _AUTO_MIRROR:
        p = _AUTO_MIRROR[name]
    else:
        p = ((guides or {}).get(name) or {}).get('mirror')
    return p if p and p in (guides or {}) and p != name else None


def partner_name(name, guides=None):
    """partner() for a guide key alone, as before guides had attributes: the six's partners; a person's guide's from
    guides when given. A name with no partner maps to itself (what a mirror keeps)."""
    if name in _AUTO_MIRROR:
        return _AUTO_MIRROR[name]
    return partner(guides, name) or name


def attached(name, g=None):
    """True when the guide belongs to the body (shown, placed round and simulated only with a body, user 2026-11-30):
    the six and those made along its bones. A guide added at the 3D cursor stands on its own (a bag with no body)."""
    return source(name, g) != 'cursor'


def custom(guides):
    """{key: guide} of the guides a person added."""
    return {k: g for k, g in (guides or {}).items() if not is_auto(k)}


def auto(guides):
    return {k: g for k, g in (guides or {}).items() if is_auto(k)}


def vertical(name, g=None):
    """The torso and the neck: upright axes, their center lines front and back."""
    return kind(name, g) in ('torso', 'neck')


def shape_of(g):
    return {k: g[k] for k in SHAPE_KEYS if k in g}


def attrs_of(g):
    return {k: g[k] for k in ATTR_KEYS if k in (g or {})}


def valid_name(name, guides=()):
    """'' when name may be a new guide's key, else why not."""
    name = (name or '').strip()
    if not name:
        return "empty"
    if name in RESERVED:
        return "reserved"
    if name in (guides or ()):
        return "taken"
    return ''


def unique_name(name, guides=()):
    """name, or name.001, name.002 ... not yet a key in guides nor reserved."""
    name = (name or '').strip() or 'Guide'
    if name not in RESERVED and name not in (guides or ()):
        return name
    k = 1
    while f"{name}.{k:03d}" in (guides or ()):
        k += 1
    return f"{name}.{k:03d}"


def on_arm(spec, name):
    """True when pieces round guide `name` are sleeves to the stages (core/recipe.groups): an arm guide, or a person's
    guide whose axis' middle lies in an arm -- within 1.35 x an arm guide's radius of its axis, beyond 1.4 x the
    torso's half width at the armpit on that side, and below the armpit. A guide made along the arm's bones is
    grouped as the arm guide is, one for a tail or a bag as the torso is. Only the grouping: the arms are always in
    the collision body (user 2026-12-15)."""
    gs = spec.get('guides') or {}
    k = kind(name, gs.get(name))
    if k == 'arm':
        return True
    if k != 'custom' or name not in gs:
        return False
    import numpy as np
    g = gs[name]
    ez = np.asarray(g['R'], float)[2]
    mid = np.asarray(g['o'], float) + 0.5 * (float(g['h0']) + float(g['h1'])) * ez
    body = spec.get('body', {})
    half = float(body.get('torso_half_width_armpit', 120.0))
    zmax = float(body.get('z_armpit', 1e9))
    for k_ in ('arm_L', 'arm_R'):
        a = gs.get(k_)
        if a is None:
            continue
        o = np.asarray(a['o'], float)
        d = np.asarray(a['R'], float)[2]
        d = d / np.linalg.norm(d)
        v = mid - o
        r = float(np.linalg.norm(v - (v @ d) * d))
        if r < 1.35 * float(a['r']) and abs(mid[0]) > 1.4 * half and np.sign(mid[0]) == np.sign(o[0]) and mid[2] < zmax:
            return True
    return False


SPLIT_TILT_DEG = 30.0     # split_plane: each axis within this of vertical (an auto leg guide is vertical, 0 deg)
SPLIT_MIRROR_TOL = 0.15   # split_plane: the partner's mirror image within this share of the radius (place and radius)


def trim_on(g):
    """"Trim Guides at Center" as guide g holds it: on unless set off (absent is on)."""
    return (g or {}).get('trim', True) is not False


def _axis_mid(x):
    """(the axis' middle, its direction pointing up) of guide x, mm."""
    import numpy as np
    ez = np.asarray(x.get('R', np.eye(3)), float)[2]
    ez = ez / max(np.linalg.norm(ez), 1e-12)
    mid = np.asarray(x['o'], float) + 0.5 * (float(x.get('h0', 0.0)) + float(x.get('h1', 0.0))) * ez
    return mid, ez if ez[2] >= 0 else -ez


def guide_side(g, cx=0.0):
    """+1 / -1: the side of the plane x = cx guide g's axis middle is on (0 on it)."""
    import numpy as np
    return float(np.sign(_axis_mid(g)[0][0] - cx))


def split_status(guides, name, cx=0.0):
    """Whether "Trim Guides at Center" works on guide `name` and why not (user 2026-12-16 / 12-18, DECISIONS
    cloth-sim-mirror-guide-split-2026-12-16, docs/design/DESIGN_ui_rules_2026-12-17.md: the switch's row and its info
    mark read this). A dict:
      'state': 'on' (it works) | 'no_pair' | 'box' (the switch greyed: it cannot work, the next step is said)
               | 'off' (the person turned it off) | 'tilt' | 'side' | 'place' | 'radius' | 'turn' (on, not working)
      'plane': (cx, side) when 'on', else None
      'value', 'limit': the measure that failed and its limit (deg or mm), when one did
      'overlap': 'on' only -- the guides' own cylinders overlap (a hint: what is cut is the vertices laid across the
                 plane, and the radius a piece is wrapped at is not the guide's r)
    The same answer from either guide of the pair (Fable 2026-12-16): every measure is symmetric in the two."""
    import numpy as np
    gs = guides or {}
    g, p = gs.get(name), gs.get(partner(gs, name) or '')
    out = {'state': 'no_pair', 'plane': None, 'value': None, 'limit': None, 'overlap': False}
    if not g or not p or 'r' not in g or 'r' not in p:
        return out
    if g.get('shape') == 'box' or p.get('shape') == 'box':       # core/guide_shape.BOX (no import: numpy only here)
        return dict(out, state='box')
    if not (trim_on(g) and trim_on(p)):
        return dict(out, state='off')
    (ma, ea), (mb, eb) = _axis_mid(g), _axis_mid(p)
    tilt = max(float(np.degrees(np.arccos(min(1.0, e[2])))) for e in (ea, eb))
    if tilt > SPLIT_TILT_DEG:
        return dict(out, state='tilt', value=tilt, limit=SPLIT_TILT_DEG)
    side = float(np.sign(ma[0] - cx))
    if side == 0 or np.sign(mb[0] - cx) != -side:
        return dict(out, state='side')
    ra, rb = float(g['r']), float(p['r'])
    tol = SPLIT_MIRROR_TOL * min(ra, rb)
    flip = np.array([-1.0, 1.0, 1.0])
    off = float(np.linalg.norm(ma - np.array([2.0 * cx - mb[0], mb[1], mb[2]])))
    if off > tol:
        return dict(out, state='place', value=off, limit=tol)
    if abs(ra - rb) > tol:
        return dict(out, state='radius', value=abs(ra - rb), limit=tol)
    chord = float(np.linalg.norm(ea - eb * flip))
    lim = float(np.sin(np.radians(SPLIT_TILT_DEG)))
    if chord > lim:
        def deg(c):
            return float(np.degrees(2.0 * np.arcsin(min(1.0, c / 2.0))))
        return dict(out, state='turn', value=deg(chord), limit=deg(lim))
    overlap = float(np.hypot(*(ma - mb)[:2])) < ra + rb
    return dict(out, state='on', plane=(float(cx), side), overlap=overlap)


def split_plane(guides, name, cx=0.0):
    """(cx, side) when the pieces round guide `name` keep to their side of the center plane x = cx, else None
    (user 2026-12-16, DECISIONS cloth-sim-mirror-guide-split-2026-12-16): the guide has a left / right partner (the
    auto legs and arms, or a person's guide with its Mirror set -- never one that only looks alike), both are
    cylinders with "Trim Guides at Center" on (user 2026-12-18), both axes stand within SPLIT_TILT_DEG of vertical,
    and the partner is the guide's mirror image about the plane within SPLIT_MIRROR_TOL of the radius. side: +1 the
    guide is on +x of the plane, -1 on -x. Whether the two overlap is not asked here: the caller cuts only the
    vertices laid across the plane, so where nothing crosses nothing moves (the radius a piece is wrapped at is not
    the guide's r: 92-109 mm on a 77.5 mm leg guide, 2026-12-16). split_status says why not."""
    return split_status(guides, name, cx)['plane']


def trim_frame(guides, name, cx=0.0):
    """The center plane's frame where guide `name` and its partner are trimmed, as 4 line segments (mm), or [] when
    the switch does not work on them or their cylinders do not overlap (user 2026-12-16: drawn only while one of the
    pair is picked in Edit Guides). Tall as the height both guides span, deep as the wider one."""
    import numpy as np
    st = split_status(guides, name, cx)
    if st['state'] != 'on' or not st['overlap']:
        return []
    gs = guides or {}
    zs, ys, r = [], [], 0.0
    for k in (name, partner(gs, name)):
        x = gs[k]
        mid, ez = _axis_mid(x)
        o = np.asarray(x['o'], float)
        ez0 = np.asarray(x.get('R', np.eye(3)), float)[2]
        ez0 = ez0 / max(np.linalg.norm(ez0), 1e-12)
        ends = [o + float(x.get('h0', 0.0)) * ez0, o + float(x.get('h1', 0.0)) * ez0]
        zs.append((min(e[2] for e in ends), max(e[2] for e in ends)))
        ys.append(mid[1])
        r = max(r, float(x['r']))
    z0, z1 = max(a for a, _ in zs), min(b for _, b in zs)
    if z1 <= z0:
        return []
    y = float(np.mean(ys))
    c = [np.array([cx, y - r, z0]), np.array([cx, y + r, z0]), np.array([cx, y + r, z1]), np.array([cx, y - r, z1])]
    return [(c[i], c[(i + 1) % 4]) for i in range(4)]


SIDE_GAP = 3.0           # own_side: mm a cut piece keeps on its side of the center plane (as 2026-09-28 to 12-15)


def mostly_on_side(X, plane):
    """True when the piece's vertices lie on average on the guide's side of the plane (own_side cuts only such a
    piece; one lying mostly across, a gusset meant to span the center, is left as laid and not said)."""
    import numpy as np
    cx, side = plane
    return len(X) > 0 and side * (float(np.asarray(X, float)[:, 0].mean()) - cx) > 0


def own_side(X, plane, gap=SIDE_GAP):
    """X (n x 3, mm) with the vertices laid across the plane from split_plane (or within gap of it) put back onto it,
    gap in; the rest unmoved. A piece lying mostly on the other side (a gusset meant to span it) is left as laid.
    Returns (X, how many moved)."""
    import numpy as np
    if plane is None or X is None or not len(X):
        return X, 0
    cx, side = plane
    X = np.asarray(X, float)
    if not mostly_on_side(X, plane):
        return X, 0
    m = side * (X[:, 0] - cx) < gap
    if not m.any():
        return X, 0
    X = X.copy()
    X[m, 0] = cx + side * gap
    return X, int(m.sum())
