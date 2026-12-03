import math
import random
import time
import tkinter as tk


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
WIDTH = 900
HEIGHT = 720
BG_COLOR = "#000000"
FONT_FAMILY = "Consolas"
FONT_SIZE = 10
CELL_W = 10
CELL_H = 14
FPS_DELAY_MS = 30  # ~33 FPS

DENSITY_CHARS = " .:-=+*#%@"

# 3x5 bitmap font for "I LOVE YOU" inside the heart
BITMAP_FONT = {
    "I": [
        "#",
        "#",
        "#",
        "#",
        "#",
    ],
    "L": [
        "#  ",
        "#  ",
        "#  ",
        "#  ",
        "###",
    ],
    "O": [
        "###",
        "# #",
        "# #",
        "# #",
        "###",
    ],
    "V": [
        "# #",
        "# #",
        "# #",
        " # ",
        " # ",
    ],
    "E": [
        "###",
        "#  ",
        "###",
        "#  ",
        "###",
    ],
    "Y": [
        "# #",
        "# #",
        " # ",
        " # ",
        " # ",
    ],
    "U": [
        "# #",
        "# #",
        "# #",
        "# #",
        "###",
    ],
    " ": [
        " ",
        " ",
        " ",
        " ",
        " ",
    ],
}


def clamp(val, lo=0.0, hi=1.0):
    return max(lo, min(hi, val))


def rgb_hex(r, g, b):
    return f"#{int(clamp(r) * 255):02x}{int(clamp(g) * 255):02x}{int(clamp(b) * 255):02x}"


def lerp(a, b, t):
    return a + (b - a) * t


def ease_in_out_cubic(t):
    if t < 0.5:
        return 4.0 * t * t * t
    return 1.0 - pow(-2.0 * t + 2.0, 3) / 2.0


def ease_out_cubic(t):
    return 1.0 - pow(1.0 - t, 3)


def render_bitmap_text_mask(text, center_gx, center_gy):
    """Return a set of (gx, gy) grid coordinates for a crisp bitmap message."""
    rows = 5
    glyphs = [BITMAP_FONT[ch] for ch in text]
    total_w = sum(len(g[0]) for g in glyphs) + (len(glyphs) - 1)
    start_x = int(round(center_gx - total_w / 2))
    start_y = int(round(center_gy - rows / 2))

    coords = set()
    cx = start_x
    for g in glyphs:
        gw = len(g[0])
        for r in range(rows):
            for c in range(gw):
                if g[r][c] == "#":
                    coords.add((cx + c, start_y + r))
        cx += gw + 1
    return coords


# ---------------------------------------------------------------------------
# 3D Scene Builders
# ---------------------------------------------------------------------------
def build_flower_points():
    """
    Generate 3D points (x, y, z, nx, ny, nz, base_rgb) for a layered 3D rose/flower.
    """
    points = []
    # Layered rose petals using spherical/polar rings
    layers = [
        # (num_petals, radius_scale, y_offset, tilt, color_inner, color_outer, count_u, count_v)
        (5, 0.30, -0.15, 0.25, (1.0, 0.45, 0.60), (1.0, 0.72, 0.80), 42, 7),
        (5, 0.55, -0.05, 0.52, (0.95, 0.35, 0.52), (1.0, 0.78, 0.85), 56, 8),
        (6, 0.82, 0.08, 0.80, (0.88, 0.28, 0.46), (1.0, 0.84, 0.90), 70, 9),
        (7, 1.05, 0.20, 1.05, (0.78, 0.24, 0.42), (0.98, 0.88, 0.92), 80, 9),
    ]

    for num_petals, r_scale, y_off, tilt, c_in, c_out, nu, nv in layers:
        phase_shift = num_petals * 0.37
        for iu in range(nu):
            u = (iu / nu) * 2.0 * math.pi
            petal_wave = 0.5 + 0.5 * math.cos(num_petals * u + phase_shift)
            petal_shape = 0.65 + 0.35 * (petal_wave ** 0.7)
            for iv in range(nv):
                v = (iv + 0.5) / nv
                rad = r_scale * (0.25 + 0.75 * v) * petal_shape
                cup = math.sin(v * math.pi * 0.65) * tilt
                x = rad * math.cos(u)
                z = rad * math.sin(u)
                y = y_off - cup * 0.45 + 0.25 * (v ** 2)

                # Approximate outward normal
                nx = math.cos(u) * math.sin(tilt)
                nz = math.sin(u) * math.sin(tilt)
                ny = -math.cos(tilt)
                n_len = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                nx, ny, nz = nx / n_len, ny / n_len, nz / n_len

                col = (
                    lerp(c_in[0], c_out[0], v),
                    lerp(c_in[1], c_out[1], v),
                    lerp(c_in[2], c_out[2], v),
                )
                points.append((x, y, z, nx, ny, nz, col))

    # Small green-tinted calyx / stem base underneath
    for iu in range(28):
        u = (iu / 28) * 2.0 * math.pi
        for iv in range(5):
            v = iv / 4.0
            rad = 0.14 * (1.0 - 0.5 * v)
            x = rad * math.cos(u)
            z = rad * math.sin(u)
            y = 0.35 + v * 0.45
            points.append((x, y, z, math.cos(u), 0.2, math.sin(u), (0.35, 0.75, 0.45)))

    return points


def project_flower_to_grid(flower_pts, angle_y, angle_x, bloom=1.0):
    """
    Project 3D flower points onto a 2D ASCII grid dictionary {(gx, gy): (char, hex_color, z)}.
    """
    cols = WIDTH // CELL_W
    rows = HEIGHT // CELL_H
    cx = cols // 2
    cy = rows // 2

    cos_y, sin_y = math.cos(angle_y), math.sin(angle_y)
    cos_x, sin_x = math.cos(angle_x), math.sin(angle_x)

    # Light direction (top-front-left)
    lx, ly, lz = -0.35, -0.55, 0.75
    l_len = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / l_len, ly / l_len, lz / l_len

    z_buffer = {}
    scale_x = 23.0 * bloom
    scale_y = 16.5 * bloom

    for (px, py, pz, nx, ny, nz, col) in flower_pts:
        # Rotate around Y
        x1 = px * cos_y + pz * sin_y
        z1 = -px * sin_y + pz * cos_y
        y1 = py

        # Rotate around X
        y2 = y1 * cos_x - z1 * sin_x
        z2 = y1 * sin_x + z1 * cos_x
        x2 = x1

        # Rotate normal
        nx1 = nx * cos_y + nz * sin_y
        nz1 = -nx * sin_y + nz * cos_y
        ny2 = ny * cos_x - nz1 * sin_x
        nz2 = ny * sin_x + nz1 * cos_x
        nx2 = nx1

        # Perspective
        persp = 3.6 / (3.6 - z2)
        gx = int(round(cx + x2 * scale_x * persp))
        gy = int(round(cy + y2 * scale_y * persp))

        if 1 <= gx < cols - 1 and 1 <= gy < rows - 1:
            if (gx, gy) not in z_buffer or z2 > z_buffer[(gx, gy)][2]:
                diff = max(0.0, nx2 * lx + ny2 * ly + nz2 * lz)
                bright = clamp(0.28 + 0.72 * diff)
                ch_idx = int(bright * (len(DENSITY_CHARS) - 1))
                ch = DENSITY_CHARS[max(1, ch_idx)]
                r, g, b = col[0] * bright, col[1] * bright, col[2] * bright
                z_buffer[(gx, gy)] = (ch, rgb_hex(r, g, b), z2)

    return z_buffer


def build_teddy_grid():
    """
    Build the target ASCII grid for the 3D-shaded Teddy Bear holding a red heart
    with "I LOVE YOU" written inside.
    Returns list of dicts: {gx, gy, char, color, role}
    """
    cols = WIDTH // CELL_W
    rows = HEIGHT // CELL_H
    cx = cols / 2.0
    cy = rows / 2.0 + 1.0

    # Light direction
    lx, ly, lz = -0.35, -0.5, 0.8
    l_len = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / l_len, ly / l_len, lz / l_len

    # "I LOVE YOU" mask centered on the widest part of the heart
    heart_cy_grid = int(round(cy + 2.5))
    text_mask = render_bitmap_text_mask("I LOVE YOU", cx, heart_cy_grid)

    cells = []

    def eval_ellipsoid(x, y, ex, ey, rx, ry):
        dx = (x - ex) / rx
        dy = (y - ey) / ry
        d2 = dx * dx + dy * dy
        if d2 >= 1.0:
            return None
        dz = math.sqrt(1.0 - d2)
        return (dx, dy, dz, dz)

    # Coordinate space: normalized around teddy center, aspect-corrected
    for gy in range(2, rows - 2):
        for gx in range(2, cols - 2):
            # Normalized coords: x in ~[-1.5, 1.5], y in ~[-1.5, 1.5]
            x = (gx - cx) / 24.0
            y = (gy - cy) / 16.0

            best_z = -999.0
            best_part = None
            best_n = (0.0, 0.0, 1.0)

            # 1. Ears (behind head)
            for sign in (-1.0, 1.0):
                res = eval_ellipsoid(x, y, sign * 0.62, -0.98, 0.29, 0.28)
                if res:
                    nx, ny, nz, z = res
                    z_world = z * 0.25 - 0.15
                    if z_world > best_z:
                        best_z = z_world
                        best_n = (nx, ny, nz)
                        # Inner pink ear
                        inner = eval_ellipsoid(x, y, sign * 0.61, -0.97, 0.16, 0.15)
                        best_part = "pink" if inner else "fur"

            # 2. Torso / Belly
            res = eval_ellipsoid(x, y, 0.0, 0.42, 0.88, 0.72)
            if res:
                nx, ny, nz, z = res
                z_world = z * 0.65
                if z_world > best_z:
                    best_z = z_world
                    best_n = (nx, ny, nz)
                    best_part = "fur"

            # 3. Head
            res = eval_ellipsoid(x, y, 0.0, -0.58, 0.76, 0.56)
            if res:
                nx, ny, nz, z = res
                z_world = z * 0.68 + 0.08
                if z_world > best_z:
                    best_z = z_world
                    best_n = (nx, ny, nz)
                    best_part = "fur"

                    # Muzzle (brighter fur)
                    muz = eval_ellipsoid(x, y, 0.0, -0.42, 0.30, 0.20)
                    if muz:
                        best_part = "muzzle"
                        best_n = (muz[0], muz[1], muz[2])

                    # Nose
                    nose = eval_ellipsoid(x, y, 0.0, -0.49, 0.11, 0.075)
                    if nose:
                        best_part = "pink"
                        best_n = (nose[0], nose[1], nose[2])

                    # Eyes
                    for sign in (-1.0, 1.0):
                        eye = eval_ellipsoid(x, y, sign * 0.28, -0.66, 0.085, 0.085)
                        if eye:
                            best_part = "eye"
                            best_n = (eye[0], eye[1], eye[2])

            # 4. Legs / Feet
            for sign in (-1.0, 1.0):
                res = eval_ellipsoid(x, y, sign * 0.56, 1.02, 0.36, 0.25)
                if res:
                    nx, ny, nz, z = res
                    z_world = z * 0.45 + 0.22
                    if z_world > best_z:
                        best_z = z_world
                        best_n = (nx, ny, nz)
                        pad = eval_ellipsoid(x, y, sign * 0.56, 1.05, 0.22, 0.14)
                        best_part = "paw" if pad else "fur"

            # 5. Arms (hugging the heart)
            for sign in (-1.0, 1.0):
                # Tilted arm ellipse
                ax = x - sign * 0.76
                ay = y - 0.14
                ang = sign * 0.45
                rx_rot = ax * math.cos(ang) - ay * math.sin(ang)
                ry_rot = ax * math.sin(ang) + ay * math.cos(ang)
                d2 = (rx_rot / 0.30) ** 2 + (ry_rot / 0.36) ** 2
                if d2 < 1.0:
                    dz = math.sqrt(1.0 - d2)
                    z_world = dz * 0.42 + 0.34
                    if z_world > best_z:
                        best_z = z_world
                        best_n = (rx_rot / 0.30, ry_rot / 0.36, dz)
                        best_part = "fur"

            # 6. Big Red Heart on chest/belly
            hx = x / 0.88
            hy = -(y - 0.30) / 0.68  # flip y so heart points down
            heart_val = (hx * hx + hy * hy - 1.0) ** 3 - (hx * hx) * (hy ** 3)
            if heart_val <= 0.0:
                # Approximate pillowy depth
                dist_in = clamp(-heart_val * 0.65, 0.0, 1.0)
                hz = math.sqrt(dist_in)
                z_world = hz * 0.45 + 0.58
                if z_world > best_z:
                    best_z = z_world
                    best_n = (hx * 0.5, -hy * 0.5, hz)
                    best_part = "heart"

            if best_part is None:
                continue

            # Override with "I LOVE YOU" glowing text if inside the heart
            if (gx, gy) in text_mask and best_part == "heart":
                cells.append({
                    "gx": gx,
                    "gy": gy,
                    "char": "@",
                    "color": "#ffffff",
                    "role": "text",
                })
                continue

            # Compute 3D lighting
            nx, ny, nz = best_n
            n_len = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            nx, ny, nz = nx / n_len, ny / n_len, nz / n_len
            diff = max(0.0, nx * lx + ny * ly + nz * lz)
            bright = clamp(0.24 + 0.76 * diff)

            if best_part == "fur":
                # Frosty white-blue fur
                r = (0.58 + 0.40 * bright)
                g = (0.72 + 0.27 * bright)
                b = (0.90 + 0.10 * bright)
                color = rgb_hex(r * bright, g * bright, b * bright)
                ch_idx = int(bright * (len(DENSITY_CHARS) - 1))
                ch = DENSITY_CHARS[max(2, ch_idx)]
            elif best_part == "muzzle":
                color = rgb_hex(0.95 * bright, 0.96 * bright, 1.0 * bright)
                ch_idx = int(bright * (len(DENSITY_CHARS) - 1))
                ch = DENSITY_CHARS[max(3, ch_idx)]
            elif best_part == "pink":
                color = rgb_hex(1.0 * bright, 0.46 * bright, 0.56 * bright)
                ch = DENSITY_CHARS[max(4, int(bright * (len(DENSITY_CHARS) - 1)))]
            elif best_part == "paw":
                color = rgb_hex(0.88 * bright, 0.48 * bright, 0.52 * bright)
                ch = DENSITY_CHARS[max(3, int(bright * (len(DENSITY_CHARS) - 1)))]
            elif best_part == "eye":
                color = "#1a1a2e" if bright < 0.78 else "#ffffff"
                ch = "@" if bright < 0.78 else "*"
            elif best_part == "heart":
                r = 0.85 + 0.15 * bright
                g = 0.08 + 0.14 * bright
                b = 0.12 + 0.14 * bright
                color = rgb_hex(r * bright, g * bright, b * bright)
                ch_idx = int(bright * (len(DENSITY_CHARS) - 1))
                ch = DENSITY_CHARS[max(4, ch_idx)]
            else:
                continue

            cells.append({
                "gx": gx,
                "gy": gy,
                "char": ch,
                "color": color,
                "role": best_part,
            })

    return cells


# ---------------------------------------------------------------------------
# Main Tkinter Application
# ---------------------------------------------------------------------------
class TeddySurpriseApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Teddy Surprise")
        self.root.configure(bg=BG_COLOR)
        self.root.resizable(False, False)

        self.canvas = tk.Canvas(
            root,
            width=WIDTH,
            height=HEIGHT,
            bg=BG_COLOR,
            highlightthickness=0,
        )
        self.canvas.pack()

        self.font = (FONT_FAMILY, FONT_SIZE, "bold")
        self.flower_pts = build_flower_points()
        self.teddy_cells = build_teddy_grid()

        # Background twinkling stars
        self.stars = []
        for _ in range(95):
            sx = random.uniform(15, WIDTH - 15)
            sy = random.uniform(15, HEIGHT - 15)
            phase = random.uniform(0, 2 * math.pi)
            speed = random.uniform(1.5, 4.0)
            ch = random.choice([".", "+", "*"])
            item = self.canvas.create_text(
                sx, sy, text=ch, fill="#555566", font=(FONT_FAMILY, 9)
            )
            self.stars.append((item, phase, speed))

        # Particle pool (sized to cover teddy_cells)
        self.particles = []
        self.init_particles()

        self.start_time = time.perf_counter()
        self.explosion_prepared = False

        # Replay on click or Space/R
        self.canvas.bind("<Button-1>", lambda _e: self.restart())
        self.root.bind("<space>", lambda _e: self.restart())
        self.root.bind("<r>", lambda _e: self.restart())

        self.animate()

    def init_particles(self):
        # Create one canvas text item per teddy cell
        for cell in self.teddy_cells:
            item = self.canvas.create_text(
                WIDTH / 2,
                HEIGHT / 2,
                text="",
                fill="#000000",
                font=self.font,
            )
            self.particles.append({
                "item": item,
                "tx": cell["gx"] * CELL_W + CELL_W / 2,
                "ty": cell["gy"] * CELL_H + CELL_H / 2,
                "tchar": cell["char"],
                "tcolor": cell["color"],
                "role": cell["role"],
                # Explosion state (populated when flower explodes)
                "sx": WIDTH / 2,
                "sy": HEIGHT / 2,
                "ex": WIDTH / 2,
                "ey": HEIGHT / 2,
                "vx": 0.0,
                "vy": 0.0,
                "schar": "*",
                "scolor": "#ff88aa",
                "active_in_flower": False,
            })

    def restart(self):
        self.start_time = time.perf_counter()
        self.explosion_prepared = False

    def prepare_explosion(self, flower_grid):
        """Snapshot the flower's final frame into the particle pool and assign explosion trajectories."""
        flower_items = list(flower_grid.items())
        random.shuffle(flower_items)

        cx = WIDTH / 2.0
        cy = HEIGHT / 2.0

        for i, p in enumerate(self.particles):
            if i < len(flower_items):
                (gx, gy), (ch, color, _z) = flower_items[i]
                sx = gx * CELL_W + CELL_W / 2
                sy = gy * CELL_H + CELL_H / 2
                p["schar"] = ch
                p["scolor"] = color
                p["active_in_flower"] = True
            else:
                # Extra particles emerge from near the center during explosion
                ang = random.uniform(0, 2 * math.pi)
                rad = random.uniform(10, 90)
                sx = cx + math.cos(ang) * rad
                sy = cy + math.sin(ang) * rad
                p["schar"] = random.choice([".", "*", "+", ":"])
                p["scolor"] = "#ff99bb"
                p["active_in_flower"] = False

            p["sx"] = sx
            p["sy"] = sy

            # Outward radial velocity + slight swirl
            dx = sx - cx
            dy = sy - cy
            dist = math.sqrt(dx * dx + dy * dy) or 1.0
            speed = random.uniform(140, 360)
            angle_jitter = random.uniform(-0.45, 0.45)
            base_ang = math.atan2(dy, dx) + angle_jitter
            p["ex"] = sx + math.cos(base_ang) * speed
            p["ey"] = sy + math.sin(base_ang) * speed

        self.explosion_prepared = True

    def animate(self):
        now = time.perf_counter()
        t = now - self.start_time

        # Update twinkling stars
        for item, phase, speed in self.stars:
            twinkle = 0.5 + 0.5 * math.sin(t * speed + phase)
            v = int(60 + 185 * twinkle)
            self.canvas.itemconfig(item, fill=f"#{v:02x}{v:02x}{min(255, v + 15):02x}")

        # Phase timings (in seconds)
        T_FLOWER_END = 3.2
        T_EXPLODE_END = 4.3
        T_ASSEMBLE_END = 6.2

        if t < T_FLOWER_END:
            # Phase 1: Rotating & blooming 3D ASCII flower
            bloom = ease_out_cubic(clamp(t / 1.1))
            angle_y = t * 1.15
            angle_x = 0.55 + 0.15 * math.sin(t * 1.4)
            flower_grid = project_flower_to_grid(self.flower_pts, angle_y, angle_x, bloom)
            flower_list = list(flower_grid.items())

            for i, p in enumerate(self.particles):
                if i < len(flower_list):
                    (gx, gy), (ch, color, _z) = flower_list[i]
                    px = gx * CELL_W + CELL_W / 2
                    py = gy * CELL_H + CELL_H / 2
                    self.canvas.coords(p["item"], px, py)
                    self.canvas.itemconfig(p["item"], text=ch, fill=color)
                else:
                    self.canvas.itemconfig(p["item"], text="")

        elif t < T_EXPLODE_END:
            # Phase 2: Flower explodes into scattered ASCII particles
            if not self.explosion_prepared:
                angle_y = T_FLOWER_END * 1.15
                angle_x = 0.55 + 0.15 * math.sin(T_FLOWER_END * 1.4)
                flower_grid = project_flower_to_grid(self.flower_pts, angle_y, angle_x, 1.0)
                self.prepare_explosion(flower_grid)

            u = ease_out_cubic((t - T_FLOWER_END) / (T_EXPLODE_END - T_FLOWER_END))
            for p in self.particles:
                px = lerp(p["sx"], p["ex"], u)
                py = lerp(p["sy"], p["ey"], u)
                self.canvas.coords(p["item"], px, py)
                ch = p["schar"] if u < 0.5 else random.choice(["*", "+", ".", ":", "#"])
                self.canvas.itemconfig(p["item"], text=ch, fill=p["scolor"])

        elif t < T_ASSEMBLE_END:
            # Phase 3: Particles swirl and assemble into the Teddy Bear
            if not self.explosion_prepared:
                flower_grid = project_flower_to_grid(self.flower_pts, 3.6, 0.55, 1.0)
                self.prepare_explosion(flower_grid)

            raw_u = (t - T_EXPLODE_END) / (T_ASSEMBLE_END - T_EXPLODE_END)
            u = ease_in_out_cubic(clamp(raw_u))
            swirl = math.sin(u * math.pi) * 35.0

            for idx, p in enumerate(self.particles):
                px = lerp(p["ex"], p["tx"], u) + math.cos(u * 5.0 + idx * 0.13) * swirl * (1.0 - u)
                py = lerp(p["ey"], p["ty"], u) + math.sin(u * 5.0 + idx * 0.13) * swirl * (1.0 - u)
                self.canvas.coords(p["item"], px, py)
                if u > 0.65:
                    self.canvas.itemconfig(p["item"], text=p["tchar"], fill=p["tcolor"])
                else:
                    self.canvas.itemconfig(p["item"], text=p["schar"], fill=p["scolor"])

        else:
            # Phase 4: Teddy Bear breathing + heartbeat + subtle shimmer
            idle_t = t - T_ASSEMBLE_END
            breath_y = math.sin(idle_t * 2.0) * 2.5
            heart_pulse = 1.0 + 0.035 * math.sin(idle_t * 4.5)
            cx = WIDTH / 2.0
            cy = HEIGHT / 2.0 + 40.0

            for p in self.particles:
                px = p["tx"]
                py = p["ty"] + breath_y
                if p["role"] in ("heart", "text"):
                    px = cx + (px - cx) * heart_pulse
                    py = cy + (py - cy) * heart_pulse
                self.canvas.coords(p["item"], px, py)
                self.canvas.itemconfig(p["item"], text=p["tchar"], fill=p["tcolor"])

        self.root.after(FPS_DELAY_MS, self.animate)


def main():
    root = tk.Tk()
    TeddySurpriseApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
