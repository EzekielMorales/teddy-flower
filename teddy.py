import math
import random
import time
import tkinter as tk
import bouquet

# ---------------------------------------------------------------------------
# High-density ASCII Grid Configuration (matches video proportions & density)
# ---------------------------------------------------------------------------
CW = 6
CH = 12
COLS = 136
ROWS = 64
WIDTH = COLS * CW   # 816
HEIGHT = ROWS * CH  # 768
CX = WIDTH * 0.5
BG_COLOR = "#000000"
FONT_FAMILY = "Consolas"
FONT_SIZE = 9
FPS_DELAY_MS = 28

# Box isometric dimensions (in pixels)
BW = 152.0          # half-width of box body
BH = 52.0           # isometric diamond half-depth
SHT = 148.0         # vertical wall height
LW = 166.0          # overhanging lid half-width
LH = 57.0           # overhanging lid diamond half-depth
LHT = 36.0          # lid rim height
Y0 = 246.0          # top corner Y of box body (lid sits around Y0)
FCY = Y0 + BH + SHT # center Y of floor diamond

# Color helpers
def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else (hi if v > hi else v)


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(e0, e1, x):
    t = clamp((x - e0) / (e1 - e0) if e1 != e0 else 0.0)
    return t * t * (3.0 - 2.0 * t)


def ease_out_cubic(t):
    t = clamp(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_cubic(t):
    t = clamp(t)
    return t * t * t


def ease_in_out_cubic(t):
    t = clamp(t)
    return 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) * 0.5


def sc(rgb, s):
    return (clamp(rgb[0] * s), clamp(rgb[1] * s), clamp(rgb[2] * s))


def mix(c1, c2, t):
    return (
        lerp(c1[0], c2[0], t),
        lerp(c1[1], c2[1], t),
        lerp(c1[2], c2[2], t),
    )


def rgb_hex(c):
    return f"#{int(clamp(c[0]) * 255):02x}{int(clamp(c[1]) * 255):02x}{int(clamp(c[2]) * 255):02x}"


# Deterministic hash per cell for organic ASCII texture
HS = [
    [((r * 73856093) ^ (c * 19349663)) & 0xFFFF for c in range(COLS)]
    for r in range(ROWS)
]

PAPER_TOP = (0.94, 0.42, 0.58)
PAPER_LEFT = (0.86, 0.34, 0.50)
PAPER_RIGHT = (0.64, 0.20, 0.34)
RIBBON_BRIGHT = (0.90, 0.95, 1.00)
RIBBON_EDGE = (0.62, 0.76, 0.96)
WARM_GLOW = (1.00, 0.62, 0.44)

# 4 unfolding box walls — matches PANELS from reference video
PANELS = [
    # (edge_origin, edge_vec, outward_dir, is_front)
    ((CX - BW, Y0 + BH + SHT), (BW, -BH), (-0.866, -0.5), False),
    ((CX, Y0 + SHT), (BW, BH), (0.866, -0.5), False),
    ((CX - BW, Y0 + BH + SHT), (BW, BH), (-0.866, 0.5), True),
    ((CX, Y0 + 2.0 * BH + SHT), (BW, -BH), (0.866, 0.5), True),
]

# Crisp 5-row bitmap font for "I LOVE YOU" inside the heart (serif "I" matching video!)
BITMAP_FONT = {
    "I": ["###", " # ", " # ", " # ", "###"],
    "L": ["#  ", "#  ", "#  ", "#  ", "###"],
    "O": ["###", "# #", "# #", "# #", "###"],
    "V": ["# #", "# #", "# #", " # ", " # "],
    "E": ["###", "#  ", "###", "#  ", "###"],
    "Y": ["# #", "# #", " # ", " # ", " # "],
    "U": ["# #", "# #", "# #", "# #", "###"],
    " ": ["   ", "   ", "   ", "   ", "   "],
}


def shade_char(bright, nx=0.0, ny=0.0, hval=0, directional=True):
    """Directional + density ASCII character selection matching reference."""
    if bright > 0.85:
        return "0@%"[hval % 3]
    if bright > 0.70:
        return "%0@"[hval % 3]
    if bright > 0.54:
        if directional and abs(nx) > 0.42 and (hval % 3 != 0):
            return "\\" if nx * ny >= 0 else "/"
        return "%#0"[hval % 3]
    if bright > 0.38:
        if directional and abs(nx) > 0.48 and (hval % 2 == 0):
            return "\\" if nx * ny >= 0 else "/"
        return "=%*"[hval % 3]
    if bright > 0.23:
        return "+*:"[hval % 3]
    return ":."[hval % 2]


# ---------------------------------------------------------------------------
# Gift Box, Bow Untying, Lid Lift, and 4-Wall Unfolding
# ---------------------------------------------------------------------------
def closed_box_body_cells():
    """Render the front-left and front-right isometric walls of the gift box."""
    out = {}
    top_cy = Y0 + BH
    for rr in range(ROWS):
        y = (rr + 0.5) * CH
        for cc in range(COLS):
            x = (cc + 0.5) * CW
            hv = HS[rr][cc]

            # Front-left wall: x in [CX - BW, CX]
            if CX - BW <= x < CX:
                u = (x - (CX - BW)) / BW  # 0 at left edge, 1 at center seam
                y_top = (Y0 + BH) + u * BH
                if y_top <= y <= y_top + SHT:
                    v = (y - y_top) / SHT  # 0 at top, 1 at bottom
                    rib_d = abs(u - 0.5)
                    if rib_d < 0.13:
                        rt = 1.0 - rib_d / 0.13
                        b = (0.78 + 0.22 * rt) * (1.0 - 0.22 * v)
                        col = sc(mix(RIBBON_EDGE, RIBBON_BRIGHT, rt), b)
                        ch = "0%\\:"[0 if rt > 0.55 else (1 if rt > 0.25 else 2)]
                    else:
                        edge_fade = smoothstep(0.0, 0.06, u) * smoothstep(1.0, 0.95, u)
                        b = (0.80 - 0.34 * v) * (0.74 + 0.26 * edge_fade)
                        col = sc(PAPER_LEFT, b)
                        ch = shade_char(b * 0.96, -0.3, 0.4, hv, directional=False)
                    out[(rr, cc)] = (ch, col)

            # Front-right wall: x in [CX, CX + BW]
            elif CX <= x <= CX + BW:
                u = (x - CX) / BW  # 0 at center seam, 1 at right edge
                y_top = (Y0 + 2.0 * BH) - u * BH
                if y_top <= y <= y_top + SHT:
                    v = (y - y_top) / SHT
                    rib_d = abs(u - 0.5)
                    if rib_d < 0.13:
                        rt = 1.0 - rib_d / 0.13
                        b = (0.72 + 0.22 * rt) * (1.0 - 0.25 * v)
                        col = sc(mix(RIBBON_EDGE, RIBBON_BRIGHT, rt), b)
                        ch = "0%\\:"[0 if rt > 0.6 else 1]
                    else:
                        edge_fade = smoothstep(0.0, 0.06, u) * smoothstep(1.0, 0.94, u)
                        b = (0.68 - 0.32 * v) * (0.72 + 0.28 * edge_fade)
                        col = sc(PAPER_RIGHT, b)
                        ch = shade_char(b * 0.94, 0.3, 0.4, hv, directional=False)
                    out[(rr, cc)] = (ch, col)
    return out


def lid_cells(dy_offset=0.0, fade=1.0):
    """Render overhanging isometric lid (top diamond + 2 front rims + cross ribbon)."""
    out = {}
    if fade <= 0.02:
        return out
    lid_cy = Y0 + BH - 12.0 + dy_offset

    min_r = max(0, int((lid_cy - LH - 4) // CH))
    max_r = min(ROWS, int((lid_cy + LH + LHT + 6) // CH) + 1)
    min_c = max(0, int((CX - LW - 4) // CW))
    max_c = min(COLS, int((CX + LW + 4) // CW) + 1)

    for rr in range(min_r, max_r):
        y = (rr + 0.5) * CH
        for cc in range(min_c, max_c):
            x = (cc + 0.5) * CW
            hv = HS[rr][cc]

            # 1. Lid front-left & front-right vertical rims (drawn first, top diamond overwrites)
            if CX - LW <= x < CX:
                u = (x - (CX - LW)) / LW
                y_edge = lid_cy + u * LH
                if y_edge <= y <= y_edge + LHT:
                    v = (y - y_edge) / LHT
                    rib_d = abs(u - 0.5)
                    if rib_d < 0.125:
                        rt = 1.0 - rib_d / 0.125
                        col = sc(mix(RIBBON_EDGE, RIBBON_BRIGHT, rt), (0.90 - 0.15 * v) * fade)
                        ch = "0%"[0 if rt > 0.5 else 1]
                    else:
                        b = (0.88 - 0.22 * v) * fade
                        col = sc(PAPER_TOP, b)
                        ch = shade_char(b, -0.5, 0.3, hv)
                    out[(rr, cc)] = (ch, col)
            elif CX <= x <= CX + LW:
                u = (x - CX) / LW
                y_edge = (lid_cy + LH) - u * LH
                if y_edge <= y <= y_edge + LHT:
                    v = (y - y_edge) / LHT
                    rib_d = abs(u - 0.5)
                    if rib_d < 0.125:
                        rt = 1.0 - rib_d / 0.125
                        col = sc(mix(RIBBON_EDGE, RIBBON_BRIGHT, rt), (0.80 - 0.15 * v) * fade)
                        ch = "0%"[0 if rt > 0.55 else 1]
                    else:
                        b = (0.72 - 0.20 * v) * fade
                        col = sc(mix(PAPER_TOP, PAPER_RIGHT, 0.45), b)
                        ch = shade_char(b, 0.5, 0.3, hv)
                    out[(rr, cc)] = (ch, col)

            # 2. Top isometric diamond of lid
            nx_d = (x - CX) / LW
            ny_d = (y - lid_cy) / LH
            if abs(nx_d) + abs(ny_d) <= 1.0:
                iu = 0.5 * (nx_d + ny_d)
                iv = 0.5 * (nx_d - ny_d)
                rib_d = min(abs(iu), abs(iv))
                if rib_d < 0.125:
                    rt = 1.0 - rib_d / 0.125
                    col = sc(mix(RIBBON_EDGE, RIBBON_BRIGHT, rt), (0.88 + 0.12 * rt) * fade)
                    ch = "0%\\"[0 if rt > 0.55 else (1 if rt > 0.2 else 2)]
                else:
                    grad = (0.86 - 0.18 * nx_d - 0.10 * ny_d) * fade
                    col = sc(PAPER_TOP, grad)
                    ch = shade_char(grad, nx_d, ny_d, hv)
                out[(rr, cc)] = (ch, col)

    return out


def bow_cells(untie_p=0.0, dy_offset=0.0):
    """
    Realistic ribbon untying matching reference frames (untie_2.0 -> 2.4 -> 2.6 -> 3.1):
    1. Sleek straight isometric-tilted satin ribbon tails pull outward from under the bow.
    2. Bow loops stay visible on top while tails extend (like untie_2.6), then tighten into knot & split!
    """
    out = {}
    knot_y = Y0 + BH - 22.0 + dy_offset

    # 1. Draw pulled straight satin ribbon tails FIRST so bow loops sit cleanly on top!
    if untie_p > 0.14:
        grow_u = ease_out_cubic(clamp((untie_p - 0.14) / 0.56))
        split_u = ease_in_cubic(clamp((untie_p - 0.76) / 0.24))
        outer_dist = lerp(65.0, WIDTH * 0.60, grow_u)
        inner_dist = lerp(0.0, WIDTH * 0.58, split_u)

        if outer_dist > inner_dist + 6.0:
            half_thick = 17.0 * (1.0 - 0.20 * split_u)
            for cc in range(COLS):
                x = (cc + 0.5) * CW
                dist_c = abs(x - CX)
                if inner_dist <= dist_c <= outer_dist:
                    center_y = (knot_y + 14.0) + 0.032 * (x - CX)
                    tip_fade = smoothstep(outer_dist, outer_dist - 32.0, dist_c)
                    loc_thick = max(7.0, half_thick * (0.48 + 0.52 * tip_fade))
                    r0 = max(0, int((center_y - loc_thick) // CH))
                    r1 = min(ROWS, int((center_y + loc_thick) // CH) + 1)
                    for rr in range(r0, r1):
                        y = (rr + 0.5) * CH
                        rt = 1.0 - abs(y - center_y) / loc_thick
                        if rt > 0.0:
                            b = (0.62 + 0.38 * rt) * (1.0 - 0.15 * split_u)
                            col = sc(mix(RIBBON_EDGE, RIBBON_BRIGHT, rt), b)
                            ch = "0\\%:"[0 if rt > 0.65 else (1 if rt > 0.38 else (2 if rt > 0.18 else 3))]
                            out[(rr, cc)] = (ch, col)

    # 2. Draw two upward-flaring hollow ribbon loops ON TOP (ease_in so loops stay puffy while tails extend!)
    loop_flatten = ease_in_cubic(clamp(untie_p / 0.78))
    loop_h = 1.0 - loop_flatten
    loop_w = 1.0 - 0.52 * loop_flatten

    if loop_h > 0.08:
        rx_outer = 78.0 * loop_w
        ry_outer = max(8.0, 38.0 * loop_h)

        min_r = max(0, int((knot_y - 130 * loop_h) // CH) - 2)
        max_r = min(ROWS, int((knot_y + 24) // CH) + 2)
        min_c = max(0, int((CX - 185 * loop_w) // CW) - 2)
        max_c = min(COLS, int((CX + 185 * loop_w) // CW) + 2)

        for rr in range(min_r, max_r):
            y = (rr + 0.5) * CH
            for cc in range(min_c, max_c):
                x = (cc + 0.5) * CW
                for sign in (-1.0, 1.0):
                    lcx = CX + sign * 64.0 * loop_w
                    lcy = knot_y - 42.0 * loop_h + (1.0 - loop_h) * 8.0
                    dx = x - lcx
                    dy = y - lcy
                    ang = sign * 0.50 * (0.35 + 0.65 * loop_h)
                    rx_p = dx * math.cos(ang) - dy * math.sin(ang)
                    ry_p = dx * math.sin(ang) + dy * math.cos(ang)
                    d = math.sqrt((rx_p / rx_outer) ** 2 + (ry_p / ry_outer) ** 2)
                    inner_hole = 0.36 * loop_h
                    if inner_hole <= d <= 1.0:
                        mid = 0.5 * (inner_hole + 1.0)
                        half_span = max(0.12, 0.5 * (1.0 - inner_hole))
                        ring_t = clamp(1.0 - abs(d - mid) / half_span)
                        b = 0.64 + 0.36 * ring_t
                        col = sc(mix(RIBBON_EDGE, RIBBON_BRIGHT, ring_t), b)
                        ch = "0\\%:"[0 if ring_t > 0.72 else (1 if ring_t > 0.42 else (2 if ring_t > 0.2 else 3))]
                        out[(rr, cc)] = (ch, col)

        ks = max(0.30, loop_w)
        for rr in range(max(0, int((knot_y - 16) // CH)), min(ROWS, int((knot_y + 16) // CH) + 1)):
            y = (rr + 0.5) * CH
            for cc in range(max(0, int((CX - 20) // CW)), min(COLS, int((CX + 20) // CW) + 1)):
                x = (cc + 0.5) * CW
                d = ((x - CX) / (16.0 * ks)) ** 2 + ((y - (knot_y + (1.0 - loop_h) * 8.0)) / (11.0 * max(0.35, loop_h))) ** 2
                if d <= 1.0:
                    rt = 1.0 - d
                    col = sc(mix(RIBBON_EDGE, RIBBON_BRIGHT, 0.85), 0.78 + 0.22 * rt)
                    out[(rr, cc)] = ("0%"[0 if rt > 0.5 else 1], col)

    return out


def flat_cells(psi, gi):
    """
    Exact 4-panel unfolding box geometry inspired by flat_cells(psi, gi) in frame_0.0.png!
    psi: 0.0 (vertical closed walls) -> pi/2 (unfolded flat outward on floor).
    gi: interior warm glow intensity (0 -> 1).
    """
    out = {}
    sp, cp = math.sin(psi), math.cos(psi)

    # 1. Interior base diamond on the floor
    for rr in range(max(0, int((FCY - BH) // CH)), min(ROWS, int((FCY + BH) // CH) + 1)):
        y = (rr + 0.5) * CH
        for cc in range(max(0, int((CX - BW) // CW)), min(COLS, int((CX + BW) // CW) + 1)):
            x = (cc + 0.5) * CW
            e = abs((x - CX) / BW) + abs((y - FCY) / BH)
            if e <= 1.0:
                if e > 0.92:
                    out[(rr, cc)] = ("#", sc(PAPER_TOP, 0.70))
                else:
                    col = mix(sc((0.32, 0.04, 0.07), 0.55 + 0.45 * gi), sc(WARM_GLOW, 0.55 * gi), (1.0 - e) ** 1.4)
                    ch = "%:-"[HS[rr][cc] % 3] if e > 0.48 else "%"
                    out[(rr, cc)] = (ch, col)

    # 2. 4 Hinged Panels (back two first, front two last for painter's order)
    for (ex0, ey0), (evx, evy), (ox, oy), is_front in PANELS:
        # Wall height vector as panel unfolds by angle psi
        vx = sp * ox * SHT * 0.92
        vy = sp * oy * SHT * 0.55 - cp * SHT
        det = evx * vy - evy * vx
        if abs(det) < 1e-6:
            continue

        corners = [
            (ex0 + u * evx + hh * vx, ey0 + u * evy + hh * vy)
            for u in (0.0, 1.0)
            for hh in (0.0, 1.0)
        ]
        xs = [q[0] for q in corners]
        ys = [q[1] for q in corners]

        r_min = max(0, int(min(ys) // CH))
        r_max = min(ROWS, int(max(ys) // CH) + 1)
        c_min = max(0, int(min(xs) // CW))
        c_max = min(COLS, int(max(xs) // CW) + 1)

        for rr in range(r_min, r_max):
            y = (rr + 0.5) * CH
            for cc in range(c_min, c_max):
                dx_ = (cc + 0.5) * CW - ex0
                dy_ = y - ey0
                u = (dx_ * vy - dy_ * vx) / det
                hh = (evx * dy_ - evy * dx_) / det
                if 0.0 <= u <= 1.0 and 0.0 <= hh <= 1.0:
                    rib_d = abs(u - 0.5)
                    # Fade panels slightly as they lay completely flat
                    flat_fade = 1.0 - 0.35 * smoothstep(0.65, 1.0, sp)
                    if is_front:
                        base_p = PAPER_LEFT if ox < 0 else PAPER_RIGHT
                        if rib_d < 0.13:
                            rt = 1.0 - rib_d / 0.13
                            col = sc(mix(RIBBON_EDGE, RIBBON_BRIGHT, rt), (0.72 + 0.22 * rt) * flat_fade)
                            ch = "0%\\"[0 if rt > 0.55 else 1]
                        else:
                            b = (0.72 - 0.25 * (1.0 - hh)) * flat_fade
                            col = sc(base_p, b)
                            ch = shade_char(b, ox, oy, HS[rr][cc])
                    else:
                        # Back panels: visible interior side as box opens
                        b = (0.38 + 0.32 * gi * (1.0 - hh)) * flat_fade
                        col = sc(mix((0.48, 0.12, 0.22), PAPER_TOP, 0.45), b)
                        ch = shade_char(b, ox, -0.4, HS[rr][cc])
                    out[(rr, cc)] = (ch, col)

    return out


# ---------------------------------------------------------------------------
# Sitting Plush Teddy Bear Builder (matches crop_teddy.png)
# ---------------------------------------------------------------------------
def render_bitmap_text(text, center_c, center_r):
    rows = 5
    gap = 1
    widths = [len(BITMAP_FONT[ch][0]) for ch in text]
    total_w = sum(widths) + gap * (len(text) - 1)
    start_c = int(round(center_c - total_w / 2.0))
    start_r = int(round(center_r - rows / 2.0))

    lit = set()
    halo = set()
    cc = start_c
    for ch_char, gw in zip(text, widths):
        if ch_char != " ":
            g = BITMAP_FONT[ch_char]
            for r in range(rows):
                for c in range(gw):
                    if g[r][c] == "#":
                        gr, gc = start_r + r, cc + c
                        lit.add((gr, gc))
                        for dr in (-1, 0, 1):
                            for dc in (-1, 0, 1):
                                halo.add((gr + dr, gc + dc))
        cc += gw + gap
    halo -= lit
    return lit, halo


def build_teddy_cells():
    """
    Build the exact sitting plush Teddy Bear from crop_teddy.png:
    - Periwinkle-blue / frosty-white shaded fur with directional ASCII chars
    - Cute small ears, bright specular eyes, bright muzzle + nose + rosy smile
    - Warm coral-red knitted upper chest/sweater & wide outstretched cozy arms
    - Rich crimson heart in center with glowing white + orange-halo "I LOVE YOU"
    - Two large forward-facing oval foot soles at the bottom with pink rims & white pads
    """
    center_c = COLS * 0.5
    center_r = ROWS * 0.52

    lx, ly, lz = -0.28, -0.42, 0.86
    l_len = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / l_len, ly / l_len, lz / l_len

    heart_r_center = int(round(center_r + 3.0))
    text_lit, text_halo = render_bitmap_text("I LOVE YOU", center_c, heart_r_center)

    def ellipsoid(x, y, ex, ey, rx, ry, rot=0.0):
        dx = x - ex
        dy = y - ey
        if rot != 0.0:
            ca, sa = math.cos(rot), math.sin(rot)
            dx, dy = dx * ca + dy * sa, -dx * sa + dy * ca
        nx = dx / rx
        ny = dy / ry
        d2 = nx * nx + ny * ny
        if d2 >= 1.0:
            return None
        nz = math.sqrt(1.0 - d2)
        if rot != 0.0:
            ca, sa = math.cos(-rot), math.sin(-rot)
            nx, ny = nx * ca + ny * sa, -nx * sa + ny * ca
        return (nx, ny, nz)

    cells = []

    for rr in range(3, ROWS - 2):
        for cc in range(4, COLS - 4):
            # Aspect-corrected normalized coords: x in ~[-1.4, 1.4], y in ~[-1.2, 1.2]
            x = (cc - center_c) / 38.0
            y = (rr - center_r) / 22.0
            hv = HS[rr][cc]

            best_z = -999.0
            part = None
            norm = (0.0, 0.0, 1.0)
            extra = 0.0

            # 1. Ears (cute wide-set round ears perched on top of chubby head)
            for s in (-1.0, 1.0):
                e = ellipsoid(x, y, s * 0.52, -0.89, 0.22, 0.145)
                if e:
                    zw = e[2] * 0.25 - 0.12
                    if zw > best_z:
                        best_z = zw
                        norm = e
                        inn = ellipsoid(x, y, s * 0.51, -0.88, 0.11, 0.075)
                        part = "inner_ear" if inn else "head_fur"

            # 2. Plump sitting torso / sweater upper chest + lower belly
            t_upper = ellipsoid(x, y, 0.0, 0.02, 0.76, 0.58)
            if t_upper:
                zw = t_upper[2] * 0.56
                if zw > best_z:
                    best_z = zw
                    norm = t_upper
                    part = "sweater" if y < -0.04 else "belly_fur"

            # 3. Chubby sitting thighs / lower body
            for s in (-1.0, 1.0):
                leg = ellipsoid(x, y, s * 0.40, 0.56, 0.44, 0.34, rot=s * 0.25)
                if leg:
                    zw = leg[2] * 0.52 + 0.08
                    if zw > best_z:
                        best_z = zw
                        norm = leg
                        part = "belly_fur"

            # 4. Outstretched cozy A-pose arms (matching wide plush silhouette in crop_teddy.png!)
            for s in (-1.0, 1.0):
                arm = ellipsoid(x, y, s * 0.80, 0.13, 0.50, 0.19, rot=s * 0.34)
                if arm:
                    zw = arm[2] * 0.44 + 0.16
                    if zw > best_z:
                        best_z = zw
                        norm = arm
                        dist_tip = abs(x)
                        part = "arm_warm" if (dist_tip > 0.88 or y > 0.20) else "sweater"

            # 5. Head (wide, soft chubby plush head matching crop_teddy.png)
            hd = ellipsoid(x, y, 0.0, -0.56, 0.74, 0.39)
            if hd:
                zw = hd[2] * 0.65 + 0.18
                if zw > best_z:
                    best_z = zw
                    norm = hd
                    part = "head_fur"

                    # Bright oval snout / muzzle
                    muz = ellipsoid(x, y, 0.0, -0.44, 0.26, 0.145)
                    if muz:
                        part = "muzzle"
                        norm = muz

                    # Cute small dark nose on top of muzzle
                    nose = ellipsoid(x, y, 0.0, -0.49, 0.068, 0.036)
                    if nose:
                        part = "nose"
                        norm = nose

                    # Warm rosy mouth / smile curve under nose
                    if abs(x) < 0.13 and -0.40 <= y <= -0.34:
                        smile_y = -0.385 + 0.85 * (x * x)
                        if abs(y - smile_y) < 0.024:
                            part = "smile"

                    # Two crisp eyes with bright white specular centers
                    for s in (-1.0, 1.0):
                        eye_outer = ellipsoid(x, y, s * 0.21, -0.56, 0.068, 0.056)
                        if eye_outer:
                            eye_spec = ellipsoid(x, y, s * 0.205, -0.565, 0.040, 0.035)
                            part = "eye_white" if eye_spec else "eye_dark"
                            norm = eye_outer

            # 7. Two wide forward-facing oval footpads / soles at bottom (matching crop_teddy.png!)
            for s in (-1.0, 1.0):
                sole = ellipsoid(x, y, s * 0.55, 0.88, 0.48, 0.175, rot=s * 0.10)
                if sole:
                    zw = sole[2] * 0.50 + 0.45
                    if zw > best_z:
                        best_z = zw
                        norm = sole
                        pad_in = ellipsoid(x, y, s * 0.55, 0.89, 0.31, 0.105, rot=s * 0.10)
                        pad_groove = ellipsoid(x, y, s * 0.55, 0.885, 0.36, 0.125, rot=s * 0.10)
                        if pad_in:
                            part = "sole_white"
                        elif pad_groove:
                            part = "sole_groove"
                        else:
                            part = "sole_pink"

            # 8. Center Wide Glowing Red Heart with crisp "I LOVE YOU"
            hx = x / 0.68
            hy = -(y - 0.14) / 0.45
            h_val = (hx * hx + hy * hy - 1.0) ** 3 - (hx * hx) * (hy ** 3)
            if h_val <= 0.0:
                hz = math.sqrt(clamp(-h_val * 0.75))
                zw = hz * 0.48 + 0.65
                if zw > best_z:
                    best_z = zw
                    norm = (hx * 0.55, -hy * 0.55, hz)
                    part = "heart"
                    extra = h_val
            else:
                extra = h_val

            if part is None:
                continue

            # Lighting
            nx, ny, nz = norm
            nl = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            nx, ny, nz = nx / nl, ny / nl, nz / nl
            diff = max(0.0, nx * lx + ny * ly + nz * lz)
            rim = (1.0 - nz) ** 2
            bright = clamp(0.24 + 0.76 * diff)

            if part == "heart":
                if (rr, cc) in text_lit:
                    ch = "0"
                    col = (1.0, 1.0, 1.0)
                    part = "heart_text"
                elif (rr, cc) in text_halo:
                    ch = ":"
                    col = (0.64, 0.10, 0.12)
                    part = "heart_halo"
                else:
                    hb = clamp(0.38 + 0.62 * diff)
                    col = sc((0.92, 0.16, 0.20), hb)
                    ch = shade_char(hb, nx, ny, hv)
            elif part == "head_fur":
                # Periwinkle-lavender fur (cool blue-violet edges, soft bright center)
                base = mix((0.46, 0.54, 0.90), (0.82, 0.87, 1.00), diff ** 1.3)
                col = sc(base, 0.32 + 0.68 * bright)
                ch = shade_char(bright * 0.92, nx, ny, hv)
            elif part == "inner_ear":
                col = sc((0.88, 0.44, 0.56), 0.45 + 0.55 * bright)
                ch = shade_char(bright * 0.8, nx, ny, hv)
            elif part == "muzzle":
                col = sc((0.92, 0.95, 1.00), 0.55 + 0.45 * bright)
                ch = "0%@"[hv % 3] if bright > 0.65 else shade_char(bright, nx, ny, hv)
            elif part == "nose":
                col = (0.18, 0.08, 0.12)
                ch = ":"
            elif part == "smile":
                col = (0.86, 0.34, 0.40)
                ch = "%"
            elif part == "eye_white":
                col = (1.0, 1.0, 1.0)
                ch = "0"
            elif part == "eye_dark":
                col = (0.08, 0.10, 0.18)
                ch = ":"
            elif part == "collar":
                col = sc((0.92, 0.30, 0.32), 0.48 + 0.52 * bright)
                ch = "0%="[hv % 3]
            elif part == "sweater":
                # Warm coral-crimson upper chest blending to periwinkle at outer sleeve
                sleeve_mix = smoothstep(0.38, 0.72, abs(x))
                c_warm = (0.88, 0.32, 0.34)
                c_cool = (0.50, 0.60, 0.95)
                base = mix(c_warm, c_cool, sleeve_mix)
                col = sc(base, 0.34 + 0.66 * bright)
                ch = shade_char(bright * 0.9, nx, ny, hv)
            elif part == "arm_warm":
                col = sc((0.86, 0.38, 0.44), 0.36 + 0.64 * bright)
                ch = shade_char(bright * 0.85, nx, ny, hv)
            elif part == "belly_fur":
                # Frosty white center highlights, periwinkle-blue outer contour
                edge_t = smoothstep(0.15, 0.75, rim + abs(x) * 0.45)
                base = mix((0.92, 0.96, 1.00), (0.48, 0.58, 0.94), edge_t)
                col = sc(base, 0.34 + 0.66 * bright)
                ch = shade_char(bright, nx, ny, hv)
            elif part == "sole_pink":
                col = sc((0.90, 0.40, 0.54), 0.45 + 0.55 * bright)
                ch = shade_char(bright * 0.88, nx, ny, hv)
            elif part == "sole_groove":
                col = (0.20, 0.10, 0.16)
                ch = ":"
            elif part == "sole_white":
                col = sc((0.92, 0.96, 1.00), 0.68 + 0.32 * bright)
                ch = "0%@"[hv % 3]
            else:
                continue

            cells.append((rr, cc, ch, col, part, extra))

    return cells


# ---------------------------------------------------------------------------
# Full Frame Compositor (shared logic between Tkinter & Web!)
# ---------------------------------------------------------------------------
SPARKLE_PALETTE = [
    (0.45, 0.92, 0.98),  # cyan
    (1.00, 0.54, 0.76),  # pink
    (1.00, 0.84, 0.42),  # gold
    (0.56, 0.94, 0.64),  # mint
    (0.76, 0.62, 1.00),  # lavender
    (1.00, 0.62, 0.48),  # coral
]


class SceneEngine:
    def __init__(self):
        self.closed_body = closed_box_body_cells()
        self.teddy_list = build_teddy_cells()

        # Precompute particle trajectories for each teddy cell (erupting from inside box!)
        rng = random.Random(42)
        self.teddy_particles = []
        for (rr, cc, ch, col, part, h_val) in self.teddy_list:
            tx = (cc + 0.5) * CW
            ty = (rr + 0.5) * CH
            h_norm = clamp((56 - rr) / 48.0)
            ang = rng.uniform(0, 2.0 * math.pi)
            sx = CX + math.cos(ang) * BW * 0.48 * rng.random()
            sy = FCY - 25.0 + math.sin(ang) * BH * 0.45 * rng.random()
            bx = lerp(sx, tx, 0.65) + rng.uniform(-95.0, 95.0)
            by = min(sy - rng.uniform(60.0, 260.0), ty + rng.uniform(-50.0, 50.0))
            spark_col = rng.choice(SPARKLE_PALETTE)
            d_ang = math.atan2(ty - HEIGHT * 0.5, tx - CX) + rng.uniform(-0.7, 0.7)
            d_spd = rng.uniform(80.0, 260.0)
            self.teddy_particles.append({
                "rr": rr, "cc": cc, "tx": tx, "ty": ty,
                "ch": ch, "col": col, "part": part, "h_val": h_val,
                "sx": sx, "sy": sy, "bx": bx, "by": by,
                "h_norm": h_norm,
                "jitter": rng.uniform(0.0, 0.16),
                "spark_col": spark_col,
                "spark_ch": rng.choice(["0", "%", "@", "*", "=", "/", "\\", "+"]),
                "dx_out": tx + math.cos(d_ang) * d_spd,
                "dy_out": ty + math.sin(d_ang) * d_spd - rng.uniform(60.0, 190.0),
            })

        # Ambient floating confetti sparkles around lower half & sides (like in crop_teddy.png!)
        self.confetti = []
        for _ in range(195):
            cx_off = rng.uniform(-390.0, 390.0)
            cy_off = rng.uniform(350.0, 745.0)
            self.confetti.append({
                "x": CX + cx_off,
                "y": cy_off,
                "vx": rng.uniform(-12.0, 12.0),
                "vy": rng.uniform(-16.0, 16.0),
                "phase": rng.uniform(0.0, 6.28),
                "col": rng.choice(SPARKLE_PALETTE),
                "ch": rng.choice(["0", "=", "*", "/", "\\", "%", "+", ":"]),
            })

        # Background stars
        self.stars = []
        for _ in range(55):
            sr = rng.randint(1, ROWS - 2)
            sc_ = rng.randint(1, COLS - 2)
            self.stars.append((sr, sc_, rng.uniform(0, 6.28), rng.uniform(1.5, 3.8), rng.choice([".", ":", "*"])))

    def compute_grid(self, t, open_t=None):
        """
        Return dict {(rr, cc): (char, hex_color)} for current frame.
        If open_t is None -> Gift Box idle waiting for click.
        If open_t >= 0 -> Full unfolding sequence from video!
        """
        grid = {}

        # 1. Background twinkling stars
        for sr, sc_, ph, spd, sch in self.stars:
            tw = 0.5 + 0.5 * math.sin(t * spd + ph)
            if tw > 0.25:
                v = 0.25 + 0.70 * tw
                grid[(sr, sc_)] = (sch, rgb_hex((v, v, min(1.0, v + 0.08))))

        if open_t is None:
            # Rock-steady gift box on exact grid cells with gentle satin shimmer (no row snapping!)
            shimmer = 0.94 + 0.06 * math.sin(t * 2.6)
            for (r, c), (ch, col) in self.closed_body.items():
                grid[(r, c)] = (ch, rgb_hex(sc(col, shimmer)))
            for (r, c), (ch, col) in lid_cells(0.0, 1.0).items():
                grid[(r, c)] = (ch, rgb_hex(sc(col, shimmer)))
            for (r, c), (ch, col) in bow_cells(0.0, 0.0).items():
                grid[(r, c)] = (ch, rgb_hex(sc(col, shimmer)))
            return grid

        # -------------------------------------------------------------------
        # Opening Timeline:
        # 0.00 - 1.35s: Bow loops flatten into knot & straight satin tails pull out & exit
        # 0.82 - 1.48s: Overhanging lid lifts & fades smoothly off the top
        # 1.45 - 2.85s: 4 box walls unfold outward (`flat_cells(psi, gi)`) + burst ring
        # 1.60 - 3.55s: Particles erupt from box & crystallize bottom-to-top into Teddy!
        # 3.55s+      : Zero-tear lub-dub heartbeat glow + twinkling pastel confetti!
        # -------------------------------------------------------------------
        if open_t < 1.62:
            # Draw open dark-crimson top interior underneath so when lid lifts, box looks hollow!
            for rr in range(max(0, int((Y0) // CH)), min(ROWS, int((Y0 + 2 * BH + 4) // CH) + 1)):
                y = (rr + 0.5) * CH
                for cc in range(max(0, int((CX - BW) // CW)), min(COLS, int((CX + BW) // CW) + 1)):
                    x = (cc + 0.5) * CW
                    e = abs((x - CX) / BW) + abs((y - (Y0 + BH)) / BH)
                    if e <= 1.0:
                        if e > 0.90:
                            grid[(rr, cc)] = ("#", rgb_hex(sc(PAPER_TOP, 0.68)))
                        else:
                            ic = sc((0.28, 0.04, 0.08), 0.45 + 0.45 * (1.0 - e))
                            grid[(rr, cc)] = (":%"[HS[rr][cc] % 2], rgb_hex(ic))

            for (r, c), (ch, col) in self.closed_body.items():
                grid[(r, c)] = (ch, rgb_hex(col))

            # Lid stays still until ribbon splits (1.02s), then lifts & fades cleanly (1.02 -> 1.58s)!
            lid_p = smoothstep(1.02, 1.58, open_t)
            lid_dy = -ease_in_cubic(lid_p) * 260.0
            lid_fade = 1.0 - smoothstep(0.35, 0.95, lid_p)
            if lid_fade > 0.02:
                for (r, c), (ch, col) in lid_cells(lid_dy, lid_fade).items():
                    grid[(r, c)] = (ch, rgb_hex(col))

            untie_p = clamp(open_t / 1.18)
            if untie_p < 1.0:
                for (r, c), (ch, col) in bow_cells(untie_p, 0.0).items():
                    grid[(r, c)] = (ch, rgb_hex(col))

        elif open_t < 2.98:
            unfold_u = ease_in_out_cubic(clamp((open_t - 1.62) / 0.95))
            psi = unfold_u * (math.pi * 0.5)
            gi = smoothstep(1.62, 2.10, open_t) * (1.0 - 0.5 * smoothstep(2.45, 2.98, open_t))
            fade_box = 1.0 - smoothstep(2.40, 2.98, open_t)
            for (r, c), (ch, col) in flat_cells(psi, gi).items():
                grid[(r, c)] = (ch, rgb_hex(sc(col, fade_box)))

            ring_u = (open_t - 1.60) / 0.75
            if 0.0 < ring_u < 1.0:
                ring_rx = 70.0 + ring_u * 340.0
                ring_ry = 28.0 + ring_u * 135.0
                ring_b = (1.0 - ring_u) * 0.75
                for i in range(64):
                    ang = (i / 64.0) * 2.0 * math.pi
                    rx_ = CX + math.cos(ang) * ring_rx
                    ry_ = (FCY - 40.0) + math.sin(ang) * ring_ry
                    rc = int(rx_ // CW)
                    rr = int(ry_ // CH)
                    if 0 <= rr < ROWS and 0 <= rc < COLS:
                        grid[(rr, rc)] = ("o", rgb_hex(sc((0.85, 0.80, 0.95), ring_b)))

        # Erupting particles & bottom-to-top Teddy assembly (1.60s+)
        if open_t >= 1.60:
            conf_alpha = smoothstep(2.05, 2.85, open_t)
            if conf_alpha > 0.02:
                for cf in self.confetti:
                    tw = 0.45 + 0.55 * math.sin(t * 3.8 + cf["phase"])
                    cx_p = cf["x"] + math.sin(t * 0.9 + cf["phase"]) * 14.0
                    cy_p = cf["y"] + math.cos(t * 0.8 + cf["phase"]) * 9.0
                    cc = int(cx_p // CW)
                    rr = int(cy_p // CH)
                    if 1 <= rr < ROWS - 1 and 1 <= cc < COLS - 1:
                        grid[(rr, cc)] = (cf["ch"], rgb_hex(sc(cf["col"], conf_alpha * tw * 0.88)))

            # Realistic double-pulse ("lub-dub") heartbeat without shifting/tearing grid cells!
            beat = 0.0
            if open_t >= 3.55:
                idle_t = open_t - 3.55
                ph = (idle_t % 1.18) / 1.18
                lub = math.exp(-(((ph - 0.14) / 0.065) ** 2))
                dub = 0.68 * math.exp(-(((ph - 0.31) / 0.078) ** 2))
                beat = clamp(lub + dub)

            for p in self.teddy_particles:
                start_delay = 1.60 + p["h_norm"] * 0.48 + p["jitter"]
                u = clamp((open_t - start_delay) / 1.15)
                if u <= 0.0:
                    continue

                if u < 1.0:
                    eu = ease_out_cubic(u)
                    om = 1.0 - eu
                    px = om * om * p["sx"] + 2.0 * om * eu * p["bx"] + eu * eu * p["tx"]
                    py = om * om * p["sy"] + 2.0 * om * eu * p["by"] + eu * eu * p["ty"]
                    rr = int(py // CH)
                    cc = int(px // CW)
                    if 0 <= rr < ROWS and 0 <= cc < COLS:
                        if eu < 0.72:
                            col = mix(p["spark_col"], p["col"], smoothstep(0.35, 0.72, eu))
                            grid[(rr, cc)] = (p["spark_ch"], rgb_hex(col))
                        else:
                            grid[(rr, cc)] = (p["ch"], rgb_hex(p["col"]))
                else:
                    # Locked onto exact (rr, cc): ZERO black gaps, ZERO row tearing!
                    rr, cc = p["rr"], p["cc"]
                    ch, col = p["ch"], p["col"]
                    part = p["part"]
                    hv_sdf = p["h_val"]

                    if beat > 0.01:
                        if part == "heart":
                            col = sc(
                                (min(1.0, col[0] * (1.0 + 0.28 * beat)),
                                 min(1.0, col[1] + 0.10 * beat),
                                 min(1.0, col[2] + 0.08 * beat)),
                                1.0,
                            )
                        elif part == "heart_halo":
                            col = mix(col, (0.98, 0.30, 0.22), 0.55 * beat)
                        elif part in ("sweater", "belly_fur") and rr <= 41 and 0.0 < hv_sdf <= 0.032:
                            # Tight 1-cell heart rim expansion & warm ruby aura (never bleeds to legs!)
                            rim_expand = clamp((0.024 * beat - hv_sdf) / max(0.006, 0.024 * beat))
                            aura = clamp((0.032 - hv_sdf) / 0.032) * beat * 0.45
                            col = mix(col, (0.95, 0.18, 0.22), max(rim_expand * 0.88, aura))
                            if rim_expand > 0.45:
                                ch = "%"

                    grid[(rr, cc)] = (ch, rgb_hex(col))

        return grid


# ---------------------------------------------------------------------------
# Fast Tkinter Renderer (draws onto a pre-allocated grid of active slots)
# ---------------------------------------------------------------------------
class TeddySurpriseApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Teddy Surprise")
        self.root.configure(bg=BG_COLOR)
        self.root.resizable(False, False)

        self.canvas = tk.Canvas(
            root, width=WIDTH, height=HEIGHT, bg=BG_COLOR, highlightthickness=0
        )
        self.canvas.pack()

        self.engine = SceneEngine()
        self.font = (FONT_FAMILY, FONT_SIZE, "bold")

        self.pool_size = 4600
        self.items = [
            self.canvas.create_text(-20, -20, text="", fill="#000000", font=self.font)
            for _ in range(self.pool_size)
        ]
        self.prev_active = 0

        self.hint_item = self.canvas.create_text(
            WIDTH * 0.5,
            HEIGHT - 18,
            text="Click the gift box to open",
            fill="#666677",
            font=(FONT_FAMILY, 9),
        )

        self.stage = "BOX"  # "BOX" -> "TEDDY" -> "BOUQUET"
        self.start_time = time.perf_counter()
        self.stage_start_time = 0.0

        self.canvas.bind("<Button-1>", lambda _e: self.handle_action(False))
        self.root.bind("<space>", lambda _e: self.handle_action(False))
        self.root.bind("<Return>", lambda _e: self.handle_action(False))
        self.root.bind("<r>", lambda _e: self.handle_action(True))

        self.animate()

    def handle_action(self, force_replay=False):
        now = time.perf_counter()
        if force_replay:
            self.stage = "BOX"
            self.start_time = now
            self.canvas.itemconfig(self.hint_item, text="Click the gift box to open")
            return

        if self.stage == "BOX":
            self.stage = "TEDDY"
            self.stage_start_time = now
            self.canvas.itemconfig(self.hint_item, text="")
        elif self.stage == "TEDDY":
            if now - self.stage_start_time > 3.6:
                self.stage = "BOUQUET"
                self.stage_start_time = now
                self.canvas.itemconfig(self.hint_item, text="")
        elif self.stage == "BOUQUET":
            if now - self.stage_start_time > 10.5:
                self.stage = "BOX"
                self.start_time = now
                self.canvas.itemconfig(self.hint_item, text="Click the gift box to open")

    def animate(self):
        now = time.perf_counter()
        t = now - self.start_time

        if self.stage == "BOX":
            grid = self.engine.compute_grid(t, None)
        elif self.stage == "TEDDY":
            st = now - self.stage_start_time
            grid = self.engine.compute_grid(t, st)
            if st > 3.7:
                self.canvas.itemconfig(self.hint_item, text="Click the teddy bear for a surprise")
        else:
            st = now - self.stage_start_time
            grid = bouquet.render_bouquet_to_dict(st, self.engine.teddy_particles)
            if st > 10.6:
                self.canvas.itemconfig(self.hint_item, text="Click or press R to replay")

        entries = list(grid.items())
        count = min(len(entries), self.pool_size)

        coords = self.canvas.coords
        itemconfig = self.canvas.itemconfig
        items = self.items

        for i in range(count):
            (rr, cc), (ch, hex_col) = entries[i]
            item = items[i]
            coords(item, (cc + 0.5) * CW, (rr + 0.5) * CH)
            itemconfig(item, text=ch, fill=hex_col)

        for i in range(count, self.prev_active):
            itemconfig(items[i], text="")
        self.prev_active = count

        self.root.after(FPS_DELAY_MS, self.animate)


def main():
    root = tk.Tk()
    TeddySurpriseApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
