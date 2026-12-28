# SPDX-License-Identifier: GPL-3.0-or-later
"""Draw the add-on's own icons (user 2026-11-29: the Pair heading had the mirror icon of the one-piece symmetry, and
several tools shared one icon or showed another icon in the sidebar than in the toolbar).

Writes icons/<name>.dat (the toolbar) and icons/<name>.png (a layout's icon, the same triangles) in Blender's triangle icon format (what WorkSpaceTool.bl_icon and
bpy.app.icons.new_triangles_from_file read): b'VCO\\0', width, height, x, y (one byte each), then the triangles'
corners as byte pairs (x, y; y up, 0..255), then each corner's RGBA. Blender's own icons use the same colors: light
gray for the thing itself, green for what a tool adds, purple for what it edits, orange / blue for a mark.

    python tools/make_icons.py [--preview out.png]     (no bpy; the preview needs Pillow)

Not packaged (blender_manifest paths_exclude "/tools/"); the .dat files it writes are.
"""
import math
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(os.path.dirname(HERE), 'icons')

W = (229, 229, 229, 255)        # the thing (Blender's light gray)
D = (144, 144, 144, 255)        # the piece around an inner mark
G = (117, 255, 175, 255)        # what is added
P = (217, 175, 245, 255)        # what is edited
O = (255, 176, 43, 255)         # stitches, a placed piece, a link
B = (138, 203, 255, 255)        # a measuring tape
LW = 14                          # a stroke's width


class Icon:
    def __init__(self):
        self.tris = []

    def tri(self, a, b, c, col):
        self.tris.append(((a, b, c), col))

    def quad(self, a, b, c, d, col):
        self.tri(a, b, c, col)
        self.tri(a, c, d, col)

    def disc(self, c, r, col, n=12):
        pts = [(c[0] + r * math.cos(2 * math.pi * k / n), c[1] + r * math.sin(2 * math.pi * k / n)) for k in range(n)]
        for k in range(n):
            self.tri(c, pts[k], pts[(k + 1) % n], col)

    def line(self, p, q, col, w=LW, caps=True):
        dx, dy = q[0] - p[0], q[1] - p[1]
        L = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / L * w / 2, dx / L * w / 2
        self.quad((p[0] + nx, p[1] + ny), (q[0] + nx, q[1] + ny), (q[0] - nx, q[1] - ny), (p[0] - nx, p[1] - ny), col)
        if caps:
            self.disc(p, w / 2, col, 8)
            self.disc(q, w / 2, col, 8)

    def poly(self, pts, col, w=LW, closed=True):
        n = len(pts)
        for k in range(n if closed else n - 1):
            self.line(pts[k], pts[(k + 1) % n], col, w)

    def dashed(self, p, q, col, w=LW, parts=3):
        for k in range(parts):
            a, b = k / parts, (k + 0.55) / parts
            self.line(lerp(p, q, a), lerp(p, q, b), col, w)

    def fill(self, pts, col):                    # convex
        for k in range(1, len(pts) - 1):
            self.tri(pts[0], pts[k], pts[k + 1], col)

    def ellipse(self, c, rx, ry, col, w=LW, a0=0.0, a1=2 * math.pi, n=28):
        closed = abs(a1 - a0 - 2 * math.pi) < 1e-6
        m = n if closed else n + 1
        pts = [(c[0] + rx * math.cos(a0 + (a1 - a0) * k / n), c[1] + ry * math.sin(a0 + (a1 - a0) * k / n))
               for k in range(m)]
        self.poly(pts, col, w, closed)

    def plus(self, c, s, col, w=20):
        self.line((c[0] - s, c[1]), (c[0] + s, c[1]), col, w, caps=False)
        self.line((c[0], c[1] - s), (c[0], c[1] + s), col, w, caps=False)

    def arrow(self, p, q, col, w=LW, head=26):
        dx, dy = q[0] - p[0], q[1] - p[1]
        L = math.hypot(dx, dy)
        ux, uy = dx / L, dy / L
        base = (q[0] - ux * head, q[1] - uy * head)
        self.line(p, base, col, w)
        self.tri(q, (base[0] - uy * head * 0.6, base[1] + ux * head * 0.6),
                 (base[0] + uy * head * 0.6, base[1] - ux * head * 0.6), col)

    def data(self):
        coords, cols = bytearray(), bytearray()
        for pts, col in self.tris:
            for x, y in pts:
                coords += bytes((min(255, max(0, round(x))), min(255, max(0, round(y)))))
                cols += bytes(col)
        return b'VCO\x00' + struct.pack('<4B', 255, 255, 0, 0) + bytes(coords) + bytes(cols)


def lerp(p, q, t):
    return (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)


PIECE = [(58, 48), (196, 40), (214, 168), (150, 222), (40, 190)]       # a pattern piece (y up)


def draw_piece():
    i = Icon()
    i.poly(PIECE[:4], W, closed=False)
    i.dashed(PIECE[3], PIECE[4], G, parts=2)
    i.line(PIECE[4], PIECE[0], W)
    for p in PIECE[:4]:
        i.disc(p, 13, W)
    i.disc(PIECE[4], 15, G)
    return i


def rect_piece():
    i = Icon()
    i.poly([(88, 32), (224, 32), (224, 168), (88, 168)], W)
    i.plus((52, 204), 30, G)
    return i


def ellipse_piece():
    i = Icon()
    i.ellipse((154, 102), 70, 66, W)
    i.plus((52, 204), 30, G)
    return i


def _outline(i):
    i.poly(PIECE, D, w=10)


def internal_line():
    i = Icon()
    _outline(i)
    i.line((88, 92), (168, 170), G)
    i.disc((88, 92), 14, W)
    i.disc((168, 170), 14, W)
    return i


def internal_rect():
    i = Icon()
    _outline(i)
    i.poly([(88, 88), (166, 88), (166, 160), (88, 160)], G)
    return i


def internal_ellipse():
    i = Icon()
    _outline(i)
    i.ellipse((126, 124), 44, 40, G)
    return i


def _stitches(i, x0, x1, ys, col=O):
    for y in ys:
        i.line((x0, y), (x1, y), col, 12)


def edit_seams():
    i = Icon()
    i.line((66, 36), (66, 220), W)
    i.line((190, 36), (190, 220), W)
    _stitches(i, 92, 164, (64, 104, 144, 184))
    for p in ((66, 36), (66, 220), (190, 36), (190, 220)):
        i.disc(p, 15, P)
    return i


def add_seam():
    i = Icon()
    i.line((104, 36), (104, 220), W)
    i.line((214, 36), (214, 220), W)
    _stitches(i, 128, 190, (60, 100, 140, 180))
    i.plus((46, 204), 28, G)
    return i


def add_seam_mn():
    i = Icon()
    i.line((104, 36), (104, 220), W)
    i.line((214, 36), (214, 116), W)
    i.line((214, 140), (214, 220), W)
    _stitches(i, 128, 190, (60, 96, 160, 196))
    i.plus((46, 204), 28, G)
    return i


def _body(i, x0=70, x1=186):
    i.line((x0, 30), (x0, 226), W)
    i.line((x1, 30), (x1, 226), W)


def tape_around():
    i = Icon()
    _body(i)
    i.ellipse((128, 128), 74, 24, B)
    return i


def tape_along():
    i = Icon()
    body = [(60 + 120 * t + 20 * math.sin(math.pi * t), 226 - 190 * t) for t in [k / 10 for k in range(11)]]
    i.poly(body, W, closed=False)
    tape = [(x + 34, y + 6) for x, y in body[1:10]]
    i.poly(tape, B, closed=False)
    i.line((tape[0][0] - 14, tape[0][1] - 6), (tape[0][0] + 14, tape[0][1] + 6), B, 10)
    i.line((tape[-1][0] - 14, tape[-1][1] - 6), (tape[-1][0] + 14, tape[-1][1] + 6), B, 10)
    return i


def tape_straight():
    i = Icon()
    a, b = (58, 72), (198, 184)
    i.line(a, b, B)
    for p in (a, b):
        i.disc(p, 18, W)
    return i


def edit_measure():
    i = Icon()
    _body(i, 46, 150)
    i.ellipse((98, 128), 70, 22, B)
    i.arrow((212, 128), (212, 222), P, 12, 30)
    i.arrow((212, 128), (212, 34), P, 12, 30)
    return i


def place_3d():
    i = Icon()
    c, rx, ry = 128, 78, 22
    i.ellipse((c, 196), rx, ry, W)
    i.line((c - rx, 196), (c - rx, 62), W)
    i.line((c + rx, 196), (c + rx, 62), W)
    i.ellipse((c, 62), rx, ry, W, a0=math.pi, a1=2 * math.pi, n=16)
    n = 10                                     # a piece wrapped round the front, filled
    top = [(c + 54 * math.cos(math.pi * (1.15 + 0.7 * k / n)), 160 + 18 * math.sin(math.pi * (1.15 + 0.7 * k / n)))
           for k in range(n + 1)]
    bot = [(x, y - 64) for x, y in top]
    for k in range(n):
        i.quad(bot[k], bot[k + 1], top[k + 1], top[k], O)
    return i


def pair():
    i = Icon()
    left = [(34, 62), (92, 52), (96, 204), (28, 212)]
    i.poly(left, W)
    i.poly([(256 - x, y) for x, y in left], W)
    i.ellipse((116, 130), 18, 12, O, w=10, n=16)
    i.ellipse((140, 130), 18, 12, O, w=10, n=16)
    return i


def _button(i, c, r=54):
    """A sewing button: a disc with four holes."""
    i.disc(c, r, W, 20)
    for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        i.disc((c[0] + dx * r * 0.33, c[1] + dy * r * 0.33), r * 0.15, D, 8)


def edit_buttons():
    i = Icon()
    _button(i, (98, 152))
    i.line((168, 70), (214, 70), O, 16)          # its hole (a slit)
    i.dashed((134, 116), (176, 82), O, 8, 2)     # the button to its hole
    for p in ((44, 98), (152, 206)):
        i.disc(p, 14, P)
    return i


def add_button():
    i = Icon()
    _button(i, (150, 150))
    i.plus((46, 204), 28, G)
    return i


SHIRT = [(128, 206), (154, 214), (172, 236), (246, 190), (216, 132), (188, 148), (188, 20), (128, 20)]
# the right half, neck to hem: the left is its mirror


def state_on(col=W):
    """A piece's Active: a filled T-shirt, the pair of Off's outline (user 2026-12-24: Blender's play mark read as a
    button that starts something, and as the arrow of Select Pieces beside it)."""
    i = Icon()
    for m in (lambda p: p, lambda p: (256 - p[0], p[1])):
        n, s, t, u, v, w, x, h = (m(p) for p in SHIRT)
        i.fill([(128, h[1]), x, w, s, n], col)              # the body and the shoulder over it
        i.fill([s, w, v, u, t], col)                        # the sleeve
    return i


def state_off(col=W, alpha=158):
    """A piece's Off: the same T-shirt's outline, faint (user 2026-12-25). Dashes, before it, looked crooked or heavier
    in one place at this size wherever their gaps fell. alpha 255: the row whose piece is Off."""
    i = Icon()
    i.poly(SHIRT + [(256 - x, y) for x, y in SHIRT[-2:0:-1]], col[:3] + (alpha,), 15)
    return i


# drawn in a layout only, in the text's two colors (Blender's own icons follow the theme, a picture does not)
LAYOUT_ICONS = {'state_on': state_on, 'state_on_dark': lambda: state_on((40, 40, 40, 255)),
                'state_off': state_off, 'state_off_dark': lambda: state_off((40, 40, 40, 255)),
                'state_off_on': lambda: state_off(W, 255),
                'state_off_on_dark': lambda: state_off((40, 40, 40, 255), 255)}
ICONS = {f.__name__: f for f in (draw_piece, rect_piece, ellipse_piece, internal_line, internal_rect, internal_ellipse,
                                 edit_seams, add_seam, add_seam_mn, tape_around, tape_along, tape_straight,
                                 edit_measure, place_3d, pair, edit_buttons, add_button)}


BLENDER_ICONS = ("ops.transform.transform", "ops.gpencil.edit_bend")   # Blender's own, in the table (icons.py)
DEFAULT_DATAFILES = r"C:/Program Files/Blender Foundation/Blender 5.2/5.2/datafiles/icons"


def read_dat(path):
    """(triangles, colors) of a .dat: [((x, y) * 3, rgba)]."""
    b = open(path, 'rb').read()
    n = (len(b) - 8) // 18
    c, col = b[8:8 + n * 6], b[8 + n * 6:]
    return [(tuple((c[(i * 3 + j) * 2], c[(i * 3 + j) * 2 + 1]) for j in range(3)), tuple(col[i * 12:i * 12 + 4]))
            for i in range(n)]


def png(tris, path, size=64, ss=4):
    """The same triangles as a small picture, for a layout's icon (a triangle icon in a label is drawn at the
    toolbar's size and runs over the text; Blender pads its own tool header with spaces for that)."""
    from PIL import Image, ImageDraw
    S = size * ss
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for pts, col in tris:
        d.polygon([(x * S / 256, S - y * S / 256) for x, y in pts], fill=tuple(col))
    im.resize((size, size), Image.LANCZOS).save(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    made = {}
    for name, f in ICONS.items():
        icon = f()
        open(os.path.join(OUT, f"ac9.{name}.dat"), 'wb').write(icon.data())
        made[name] = icon
    try:
        for name, icon in made.items():
            png(icon.tris, os.path.join(OUT, f"ac9.{name}.png"))
        for name, f in LAYOUT_ICONS.items():
            png(f().tris, os.path.join(OUT, f"ac9.{name}.png"))
        src = sys.argv[sys.argv.index('--datafiles') + 1] if '--datafiles' in sys.argv else DEFAULT_DATAFILES
        for name in BLENDER_ICONS:
            png(read_dat(os.path.join(src, name + ".dat")), os.path.join(OUT, name + ".png"))
    except ImportError:
        sys.exit("Pillow is needed for the .png icons")
    print(f"{len(made)} icons in {OUT}")
    if '--preview' in sys.argv:
        from PIL import Image, ImageDraw
        out = sys.argv[sys.argv.index('--preview') + 1]
        names = list(made)
        rows = []
        for S in (96, 40, 20):
            im = Image.new('RGB', ((S + 16) * len(names), S + 16), (40, 40, 40))
            d = ImageDraw.Draw(im)
            for k, n in enumerate(names):
                for pts, col in made[n].tris:
                    d.polygon([(8 + k * (S + 16) + x * S / 256, 8 + S - y * S / 256) for x, y in pts], fill=col[:3])
            rows.append(im)
        sheet = Image.new('RGB', (rows[0].width, sum(r.height for r in rows)), (40, 40, 40))
        y = 0
        for r in rows:
            sheet.paste(r, (0, y))
            y += r.height
        sheet.save(out)


if __name__ == '__main__':
    main()
