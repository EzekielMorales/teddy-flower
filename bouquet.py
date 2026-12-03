import math
import numpy as np

CW, CH = 6, 12
COLS, ROWS = 136, 64
TAU = 2.0 * math.pi

WAIST = np.array([0.0, -0.44, 0.0], dtype=np.float32)
DOME = np.array([0.0, -0.16, 0.02], dtype=np.float32)
BOTTOM_Y = -0.88
BQ_ASCII = " .:-=+*xrctvzuonea08&$Q#B%@"


def _smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _build_rose_layout():
    pos_list, dir_list, turn_list = [], [], []
    rings = [
        (1, 0.08, 0.56, 0.0),
        (6, 0.48, 0.56, 0.32),
        (12, 0.90, 0.57, 0.14),
    ]
    for count, tilt, rad, ph in rings:
        for i in range(count):
            a = ph + (TAU * i / count)
            d = np.array([
                math.sin(tilt) * math.sin(a),
                math.cos(tilt) * 0.92 - 0.16 * math.sin(tilt) * math.cos(a),
                math.sin(tilt) * math.cos(a) * 0.92 + 0.28 * math.cos(tilt),
            ], dtype=np.float32)
            d /= np.linalg.norm(d)
            p = DOME + d * rad
            ref = np.array([0.0, 1.0, 0.0], dtype=np.float32) if abs(d[1]) < 0.9 else np.array([1.0, 0.0, 0.0], dtype=np.float32)
            side = np.cross(ref, d)
            side /= np.linalg.norm(side)
            fwd = np.cross(d, side)
            spin = (len(pos_list) * 2.39996) % TAU
            cs, sn = math.cos(spin), math.sin(spin)
            s2 = cs * side + sn * fwd
            f2 = -sn * side + cs * fwd
            pos_list.append(p)
            dir_list.append(d)
            turn_list.append(np.stack([s2, d, f2], axis=0))
    return np.array(pos_list), np.array(dir_list), np.array(turn_list)


ROSE_POS, ROSE_DIR, ROSE_TURN = _build_rose_layout()
N_ROSES = len(ROSE_POS)

_N_ANG, _N_ALONG = 195, 14
_ang_1d = np.linspace(0.20, 5.5 * TAU, _N_ANG, dtype=np.float32)
_al_1d = np.linspace(0.05, 1.0, _N_ALONG, dtype=np.float32)
_ANGLE, _ALONG = np.meshgrid(_ang_1d, _al_1d, indexing="ij")
_OUTER_FLAT = ((_ang_1d / (5.5 * TAU))[:, None] * np.ones_like(_ALONG)).ravel()
_ALONG_FLAT = _ALONG.ravel()
_PETAL_LIP = (_ALONG > 0.90).ravel()
_ROSE_AO = (0.18 + 0.85 * (_ALONG_FLAT ** 0.82)).astype(np.float32)
_ROSE_COL = np.where(
    _PETAL_LIP[:, None],
    np.array([1.00, 0.42, 0.48], dtype=np.float32),
    np.array([0.68, 0.06, 0.12], dtype=np.float32) * (1.0 - _OUTER_FLAT[:, None])
    + np.array([1.00, 0.18, 0.26], dtype=np.float32) * _OUTER_FLAT[:, None],
)
_PETALS_CACHE = {}
_ROSE_SCALE = 0.205


def _get_rose_petals(open_val):
    key = round(float(np.clip(open_val, 0.0, 1.0)) * 24) / 24
    if key not in _PETALS_CACHE:
        spread = 1.4 + 4.2 * key
        lean = (math.pi / 2.0) * np.exp(-_ANGLE / (spread * math.pi))
        mod_term = np.mod(3.6 * _ANGLE, TAU) / math.pi
        width = 1.0 - 0.5 * (1.25 * (1.0 - mod_term) ** 2 - 0.25)
        cup = 1.95653 * (_ALONG ** 2) * ((1.27689 * _ALONG - 1.0) ** 2) * np.sin(lean)
        r = width * (_ALONG * np.sin(lean) + cup * np.cos(lean))
        y = width * (_ALONG * np.cos(lean) - cup * np.sin(lean))
        p = np.stack([r * np.sin(_ANGLE), y, r * np.cos(_ANGLE)], axis=-1) * _ROSE_SCALE
        w_bud = float(_smooth(key / 0.7))
        p[..., 0] *= 0.72 + 0.28 * w_bud
        p[..., 2] *= 0.72 + 0.28 * w_bud
        p[..., 1] *= 0.66 + 0.34 * w_bud

        dp_da = np.gradient(p, axis=0)
        dp_dl = np.gradient(p, axis=1)
        n = np.cross(dp_dl, dp_da)
        out_hint = np.stack([np.sin(_ANGLE), np.full_like(_ANGLE, 0.45), np.cos(_ANGLE)], axis=-1)
        n = np.where(np.sum(n * out_hint, axis=-1, keepdims=True) < 0, -n, n)
        n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-6
        _PETALS_CACHE[key] = (p.reshape(-1, 3).astype(np.float32), n.reshape(-1, 3).astype(np.float32))
    return _PETALS_CACHE[key]


def _build_static():
    stem_p, stem_n, stem_t = [], [], []
    for k in range(11):
        spot = np.array([0.030 * math.sin(1.7 * k), 0.0, 0.030 * math.cos(1.7 * k)], dtype=np.float32) * ((k + 1) / 11.0) ** 0.5
        top = WAIST + spot + np.array([0.0, 0.10, 0.0], dtype=np.float32)
        end = WAIST + spot * 2.1 + np.array([0.0, BOTTOM_Y - WAIST[1], 0.0], dtype=np.float32)
        u = np.linspace(0.0, 1.0, 46, dtype=np.float32)[:, None]
        curve = end + (top - end) * u
        for ia in range(7):
            ang = TAU * ia / 7.0
            off = np.array([math.cos(ang), 0.0, math.sin(ang)], dtype=np.float32)
            stem_p.append(curve + 0.015 * off)
            stem_n.append(np.broadcast_to(off, curve.shape).copy())
            stem_t.append(u[:, 0] * 0.42)

    for k in range(N_ROSES):
        base = ROSE_POS[k] - ROSE_DIR[k] * 0.03
        start = WAIST + np.array([0.0, 0.08, 0.0], dtype=np.float32)
        bend = np.array([0.35 * base[0], 0.5 * (start[1] + base[1]), 0.35 * base[2]], dtype=np.float32)
        u = np.linspace(0.0, 1.0, 24, dtype=np.float32)[:, None]
        curve = (1 - u) ** 2 * start + 2 * (1 - u) * u * bend + (u ** 2) * base
        for ia in range(4):
            ang = TAU * ia / 4.0
            off = np.array([math.cos(ang), 0.15, math.sin(ang)], dtype=np.float32)
            off /= np.linalg.norm(off)
            stem_p.append(curve + 0.013 * off)
            stem_n.append(np.broadcast_to(off, curve.shape).copy())
            stem_t.append(0.32 + u[:, 0] * 0.42)

    fol_a, fol_tilt = np.meshgrid(np.linspace(0, TAU, 88, endpoint=False), np.linspace(0.08, 1.05, 20))
    fol_r = 0.50 + 0.016 * np.sin(7 * fol_a + 14 * fol_tilt)
    fol_p = DOME + fol_r[..., None] * np.stack([
        np.sin(fol_tilt) * np.sin(fol_a),
        np.cos(fol_tilt) * 0.90 - 0.14 * np.sin(fol_tilt) * np.cos(fol_a),
        np.sin(fol_tilt) * np.cos(fol_a) * 0.90 + 0.24 * np.cos(fol_tilt),
    ], axis=-1)
    fol_n = fol_p - DOME
    fol_n /= np.linalg.norm(fol_n, axis=-1, keepdims=True) + 1e-6
    fol_t = 0.40 + 0.35 * (fol_tilt / 1.05)

    leaf_p, leaf_n, leaf_t = [], [], []
    for idx_l, la in enumerate([-1.52, -1.32, -1.14, -0.96, 0.96, 1.14, 1.32, 1.52]):
        ul, wl = np.meshgrid(np.linspace(0, 1, 20), np.linspace(-1, 1, 7))
        base_l = np.array([0.56 * math.sin(la), -0.14 + 0.05 * (idx_l % 2), 0.32 * math.cos(la) + 0.12], dtype=np.float32)
        side_l = np.array([-math.cos(la) * 0.3, 0.85, math.sin(la) * 0.3], dtype=np.float32)
        side_l /= np.linalg.norm(side_l)
        half_w = 0.052 * np.sin(math.pi * np.minimum(ul * 1.25, 1.0)) * ((1.0 - ul) ** 0.55)
        pts = (
            base_l[:, None, None]
            + np.stack([np.full_like(ul, math.sin(la)) * 0.26 * ul, 0.02 * ul - 0.09 * (ul ** 2), np.full_like(ul, math.cos(la)) * 0.14 * ul], axis=0)
            + side_l[:, None, None] * (wl * half_w)[None, :, :]
        )
        pts = np.moveaxis(pts, 0, -1).reshape(-1, 3)
        nrm = np.broadcast_to(np.array([0.35 * math.sin(la), 0.72, 0.60], dtype=np.float32), pts.shape).copy()
        nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
        leaf_p.append(pts)
        leaf_n.append(nrm)
        leaf_t.append(0.52 + 0.32 * ul.ravel())

    pa, pv = np.meshgrid(np.linspace(0, TAU, 200, endpoint=False), np.linspace(0, 1, 36))
    back_t = (1.0 - np.cos(pa)) * 0.5
    p_top = -0.34 + 0.83 * (back_t ** 0.85) + 0.032 * np.cos(9.0 * pa)
    p_r = (0.076 + (0.42 + 0.44 * back_t) * (pv ** 0.78)) * (1.0 + 0.065 * pv * np.cos(9.0 * pa))
    p_y = WAIST[1] + pv * (p_top - WAIST[1])
    pap_grid = np.stack([p_r * np.sin(pa), p_y, p_r * np.cos(pa) - 0.04], axis=-1)
    dp_a = np.gradient(pap_grid, axis=1)
    dp_v = np.gradient(pap_grid, axis=0)
    pap_n = np.cross(dp_a, dp_v)
    out_pap = np.stack([np.sin(pa), np.zeros_like(pa), np.cos(pa)], axis=-1)
    pap_n = np.where(np.sum(pap_n * out_pap, axis=-1, keepdims=True) < 0, -pap_n, pap_n)
    pap_n /= np.linalg.norm(pap_n, axis=-1, keepdims=True) + 1e-6
    pap_rim = (pv > 0.955).ravel()
    pap_wrap = (1.0 + np.cos(pa)) * 0.5
    pap_t = (0.45 + 0.50 * (0.6 * pap_wrap + 0.4 * pv)).ravel()

    rib_y = WAIST[1] - 0.03
    ra, rw = np.meshgrid(np.linspace(0, TAU, 96, endpoint=False), np.linspace(-1, 1, 7))
    rib_band = np.stack([0.095 * np.sin(ra), rib_y + 0.027 * rw, 0.095 * np.cos(ra) + 0.02], axis=-1).reshape(-1, 3)
    rib_bn = np.stack([np.sin(ra), np.full_like(ra, 0.18), np.cos(ra)], axis=-1).reshape(-1, 3)
    rib_bn /= np.linalg.norm(rib_bn, axis=-1, keepdims=True)
    rib_pts, rib_nrms = [rib_band], [rib_bn]
    for sgn in (-1.0, 1.0):
        lt = np.linspace(0, TAU, 42)
        for wv in (-0.015, -0.005, 0.005, 0.015):
            lp = np.stack([sgn * 0.098 * (1.0 - np.cos(lt)) * 0.65, rib_y + 0.046 * np.sin(lt) + wv, 0.135 + 0.025 * np.sin(lt * 0.5)], axis=-1)
            ln = np.broadcast_to(np.array([sgn * 0.25, 0.35, 0.90], dtype=np.float32), lp.shape).copy()
            ln /= np.linalg.norm(ln, axis=-1, keepdims=True)
            rib_pts.append(lp)
            rib_nrms.append(ln)
        ut = np.linspace(0, 1, 20)
        for wv in (-0.012, 0.0, 0.012):
            tp = np.stack([sgn * (0.022 + 0.068 * ut) + wv, rib_y - 0.15 * ut, 0.135 - 0.012 * ut], axis=-1)
            tn = np.broadcast_to(np.array([sgn * 0.2, 0.2, 0.95], dtype=np.float32), tp.shape).copy()
            tn /= np.linalg.norm(tn, axis=-1, keepdims=True)
            rib_pts.append(tp)
            rib_nrms.append(tn)

    return {
        "stem_p": np.concatenate(stem_p).astype(np.float32),
        "stem_n": np.concatenate(stem_n).astype(np.float32),
        "stem_t": np.concatenate(stem_t).astype(np.float32),
        "fol_p": fol_p.reshape(-1, 3).astype(np.float32),
        "fol_n": fol_n.reshape(-1, 3).astype(np.float32),
        "fol_t": fol_t.ravel().astype(np.float32),
        "leaf_p": np.concatenate(leaf_p).astype(np.float32),
        "leaf_n": np.concatenate(leaf_n).astype(np.float32),
        "leaf_t": np.concatenate(leaf_t).astype(np.float32),
        "pap_p": pap_grid.reshape(-1, 3).astype(np.float32),
        "pap_n": pap_n.reshape(-1, 3).astype(np.float32),
        "pap_rim": pap_rim,
        "pap_t": pap_t.astype(np.float32),
        "rib_p": np.concatenate(rib_pts).astype(np.float32),
        "rib_n": np.concatenate(rib_nrms).astype(np.float32),
    }


_STATIC = _build_static()
_STARS_RNG = np.random.default_rng(21).random((210, 6))
_POPS_RNG = np.random.default_rng(13).random((N_ROSES, 14, 4))
_FALL_RNG = np.random.default_rng(37).random((18, 8))


def render_bouquet_to_dict(bq_t, teddy_particles):
    """Return {(rr, cc): (char, hex_color)} for the 3D blooming rose bouquet stage."""
    out = {}
    grid_z = np.full((ROWS, COLS), 1e9, dtype=np.float32)

    # 1. Dissolving Teddy sparks during first 1.05s
    if bq_t < 1.05:
        u = bq_t / 1.05
        du = 4 * u * u * u if u < 0.5 else 1 - ((-2 * u + 2) ** 3) * 0.5
        fade_t = float(1.0 - _smooth((du - 0.35) / 0.65))
        for p in teddy_particles[::2]:
            px = p["tx"] + (p["dx_out"] - p["tx"]) * du
            py = p["ty"] + (p["dy_out"] - p["ty"]) * du
            rr, cc = int(py // CH), int(px // CW)
            if 1 <= rr < ROWS - 1 and 1 <= cc < COLS - 1:
                c_mix = float(_smooth((du - 0.1) / 0.6))
                r_ = int(min(255, (p["col"][0] * (1 - c_mix) + p["spark_col"][0] * c_mix) * fade_t * 255))
                g_ = int(min(255, (p["col"][1] * (1 - c_mix) + p["spark_col"][1] * c_mix) * fade_t * 255))
                b_ = int(min(255, (p["col"][2] * (1 - c_mix) + p["spark_col"][2] * c_mix) * fade_t * 255))
                out[(rr, cc)] = (p["ch"] if du < 0.3 else p["spark_ch"], f"#{r_:02x}{g_:02x}{b_:02x}")

    t = max(0.0, bq_t - 0.45)

    # 2. Background drifting stars + 8-ray flares
    for i in range(len(_STARS_RNG)):
        g = _STARS_RNG[i]
        sc_i = int(g[0] * (COLS - 4)) + 2
        sr_i = int(((g[1] + t * 0.008 * (0.5 + g[3])) % 1.0) * (ROWS - 4)) + 2
        beat = 2.5 + 4.5 * g[3]
        peak = max(0.0, 1.0 - abs(((t / beat + g[4]) % 1.0) - 0.5) * beat / 0.28)
        glow = 0.25 + 0.35 * g[5] + (peak ** 1.4) * 0.85
        v = int(min(255, glow * 214))
        if (sr_i, sc_i) not in out:
            out[(sr_i, sc_i)] = ("+" if glow > 0.55 else ".", f"#{v:02x}{max(0, v - 8):02x}{min(255, v + 12):02x}")
        if i < 14 and peak > 0.35:
            reach = int(2 + 4 * peak)
            fv = int(min(255, peak * 195))
            for d in range(1, reach + 1):
                fd = 1.0 - d / (reach + 1.0)
                hc = f"#{int(fv * fd):02x}{int(fv * 0.88 * fd):02x}{int(fv * 0.92 * fd):02x}"
                if sr_i - d >= 1:
                    out[(sr_i - d, sc_i)] = ("|", hc)
                if sr_i + d < ROWS - 1:
                    out[(sr_i + d, sc_i)] = ("|", hc)
                if sc_i - d * 2 >= 1:
                    out[(sr_i, sc_i - d * 2)] = ("-", hc)
                if sc_i + d * 2 < COLS - 1:
                    out[(sr_i, sc_i + d * 2)] = ("-", hc)
                if d <= reach - 1:
                    if sr_i - d >= 1 and sc_i - d * 2 >= 1:
                        out[(sr_i - d, sc_i - d * 2)] = ("\\", hc)
                    if sr_i - d >= 1 and sc_i + d * 2 < COLS - 1:
                        out[(sr_i - d, sc_i + d * 2)] = ("/", hc)
                    if sr_i + d < ROWS - 1 and sc_i - d * 2 >= 1:
                        out[(sr_i + d, sc_i - d * 2)] = ("/", hc)
                    if sr_i + d < ROWS - 1 and sc_i + d * 2 < COLS - 1:
                        out[(sr_i + d, sc_i + d * 2)] = ("\\", hc)

    if bq_t < 0.5:
        return out

    yaw = 0.18 * math.sin(t * 0.52)
    pitch = 0.22 + 0.03 * math.cos(t * 0.41)
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    R_cam = np.array([[cy, 0.0, sy], [sp * sy, cp, -sp * cy], [-cp * sy, sp, cp * cy]], dtype=np.float32)
    light = np.array([-0.28, 0.58, 0.76], dtype=np.float32)
    light /= np.linalg.norm(light)

    grow_p = float(np.clip(t / 3.8, 0.0, 1.0))
    focal, cam_dist = 2.65, 2.55
    mid_r, mid_c = ROWS * 0.44, COLS * 0.50
    scale_x, scale_y = ROWS * (CH / CW) * 0.45, ROWS * 0.45

    def splat(pts, nrms, base_cols, ao=None, contour_mask=None):
        if len(pts) == 0:
            return
        pv = pts @ R_cam.T
        nv = nrms @ R_cam.T
        depth = cam_dist - pv[:, 2]
        valid = depth > 0.4
        if not np.any(valid):
            return
        pv, nv, depth, base_cols = pv[valid], nv[valid], depth[valid], base_cols[valid]
        if ao is not None:
            ao = ao[valid]
        if contour_mask is not None:
            contour_mask = contour_mask[valid]

        inv_z = focal / depth
        cc = np.round(mid_c + pv[:, 0] * inv_z * scale_x).astype(np.int32)
        rr = np.round(mid_r - pv[:, 1] * inv_z * scale_y).astype(np.int32)
        in_b = (rr >= 1) & (rr < ROWS - 1) & (cc >= 1) & (cc < COLS - 1)
        if not np.any(in_b):
            return
        rr, cc, depth, nv, base_cols = rr[in_b], cc[in_b], depth[in_b], nv[in_b], base_cols[in_b]
        if ao is not None:
            ao = ao[in_b]
        use_contour = contour_mask[in_b] if contour_mask is not None else np.zeros(len(rr), dtype=bool)

        diff = np.clip(nv @ light, 0.0, 1.0)
        facing = np.clip(nv[:, 2], 0.0, 1.0)
        shade = 0.24 + 0.66 * diff + 0.18 * ((1.0 - facing) ** 2)
        if ao is not None:
            shade = shade * ao
        shade = np.clip(shade, 0.07, 1.0)
        rgb = np.clip(base_cols * shade[:, None] * 255.0, 0, 255).astype(np.uint8)
        ramp_idx = np.clip((shade * (len(BQ_ASCII) - 1)).astype(np.int32), 1, len(BQ_ASCII) - 1)

        for idx in range(len(rr)):
            r_i, c_i, z_i = int(rr[idx]), int(cc[idx]), float(depth[idx])
            if z_i < grid_z[r_i, c_i]:
                grid_z[r_i, c_i] = z_i
                rv, gv, bv = int(rgb[idx, 0]), int(rgb[idx, 1]), int(rgb[idx, 2])
                if use_contour[idx]:
                    ang_2d = math.atan2(float(nv[idx, 1]), float(nv[idx, 0])) % math.pi
                    ch = "|" if (ang_2d < 0.38 or ang_2d > 2.76) else ("/" if ang_2d < 1.18 else ("-" if ang_2d < 1.96 else "\\"))
                else:
                    ch = BQ_ASCII[int(ramp_idx[idx])]
                out[(r_i, c_i)] = (ch, f"#{rv:02x}{gv:02x}{bv:02x}")

    for key_p, key_n, key_t, col_v in [
        ("stem_p", "stem_n", "stem_t", [0.24, 0.78, 0.32]),
        ("fol_p", "fol_n", "fol_t", [0.09, 0.44, 0.16]),
        ("leaf_p", "leaf_n", "leaf_t", [0.20, 0.78, 0.30]),
    ]:
        m = _STATIC[key_t] <= grow_p
        if np.any(m):
            c_arr = np.broadcast_to(np.array(col_v, dtype=np.float32), (int(np.sum(m)), 3))
            splat(_STATIC[key_p][m], _STATIC[key_n][m], c_arr)

    m = _STATIC["pap_t"] <= grow_p
    if np.any(m):
        rim_m = _STATIC["pap_rim"][m]
        c_pap = np.where(rim_m[:, None], np.array([0.54, 0.55, 0.60], dtype=np.float32), np.array([0.25, 0.25, 0.29], dtype=np.float32))
        splat(_STATIC["pap_p"][m], _STATIC["pap_n"][m], c_pap, contour_mask=rim_m)

    if grow_p > 0.72:
        fr = float(_smooth((grow_p - 0.72) / 0.25))
        c_rib = np.broadcast_to(np.array([0.96 * fr, 0.76 * fr, 0.26 * fr], dtype=np.float32), _STATIC["rib_p"].shape)
        splat(_STATIC["rib_p"], _STATIC["rib_n"], c_rib)

    for k in range(N_ROSES):
        bud_app = 0.45 + 0.38 * (k / N_ROSES)
        if grow_p < bud_app:
            continue
        bud_sc = float(_smooth((grow_p - bud_app) / 0.14))
        rose_start = 3.7 + k * 0.23
        op = float(_smooth((t - rose_start) / 1.35))
        rp, rn = _get_rose_petals(op)
        splat((rp * bud_sc) @ ROSE_TURN[k] + ROSE_POS[k], rn @ ROSE_TURN[k], _ROSE_COL, ao=_ROSE_AO)

        age = t - (rose_start + 0.85 * 1.35)
        if 0.0 < age < 1.35:
            gp = _POPS_RNG[k]
            head = ROSE_POS[k] + ROSE_DIR[k] * 0.12
            s_fade = (1.0 - age / 1.35) ** 1.2
            for si in range(len(gp)):
                pa_, up_, spd_ = gp[si, 0] * TAU, 0.38 + 0.65 * gp[si, 1], 0.32 + 0.40 * gp[si, 2]
                spos = head + np.array([math.cos(pa_) * spd_ * age, up_ * age - 0.85 * age * age, math.sin(pa_) * spd_ * age], dtype=np.float32)
                spv = spos @ R_cam.T
                sd = cam_dist - spv[2]
                if sd > 0.4:
                    inv_z = focal / sd
                    scc, srr = int(round(mid_c + spv[0] * inv_z * scale_x)), int(round(mid_r - spv[1] * inv_z * scale_y))
                    if 1 <= srr < ROWS - 1 and 1 <= scc < COLS - 1 and sd < grid_z[srr, scc]:
                        scol = (255, 225, 130) if gp[si, 3] > 0.5 else (255, 190, 200)
                        out[(srr, scc)] = ("*" if s_fade > 0.5 else "+", f"#{int(scol[0]*s_fade):02x}{int(scol[1]*s_fade):02x}{int(scol[2]*s_fade):02x}")

    fall_poses = [("(", ")"), ("/", ""), ("-", ""), ("\\", ""), ("{", "}"), ("<", ">")]
    fall_turn = [0, 1, 2, 3, 4, 3, 2, 1]
    if t >= 8.2:
        for k in range(len(_FALL_RNG)):
            fg = _FALL_RNG[k]
            since = t - 8.2 - k * (4.8 / len(_FALL_RNG))
            if since < 0:
                continue
            age = since % 4.8
            rk = int(fg[0] * N_ROSES)
            fpos = ROSE_POS[rk] + np.array([
                0.12 * math.cos(fg[1] * TAU) + 0.22 * (fg[2] - 0.5) * age + 0.06 * math.sin(age * (2 + 2 * fg[3])),
                -0.05 - 0.28 * age,
                0.12 * math.sin(fg[1] * TAU) + 0.18 * (fg[5] - 0.5) * age + 0.05 * math.cos(age * (2 + fg[6])),
            ], dtype=np.float32)
            fpv = fpos @ R_cam.T
            fd = cam_dist - fpv[2]
            if fd > 0.4:
                inv_z = focal / fd
                fcc, frr = int(round(mid_c + fpv[0] * inv_z * scale_x)), int(round(mid_r - fpv[1] * inv_z * scale_y))
                ffade = float(_smooth(age / 0.3) * _smooth((4.8 - age) / 0.6))
                if 1 <= frr < ROWS - 1 and 1 <= fcc < COLS - 2 and ffade > 0.1 and fd < grid_z[frr, fcc]:
                    pose = fall_poses[fall_turn[int(age * (3 + 3 * fg[3]) + fg[4] * 8) % len(fall_turn)]]
                    hc = f"#{int(235*ffade):02x}{int(48*ffade):02x}{int(66*ffade):02x}"
                    out[(frr, fcc)] = (pose[0], hc)
                    if pose[1]:
                        out[(frr, fcc + 1)] = (pose[1], hc)

    if t >= 8.5:
        msg = "F O R   Y O U   <3"
        shown = min(len(msg), int((t - 8.5) * 10.0))
        msg_row = ROWS - 7
        start_col = (COLS - len(msg)) // 2
        for rc in range(msg_row - 1, msg_row + 2):
            for cc_ in range(start_col - 2, start_col + len(msg) + 2):
                out.pop((rc, cc_), None)
        ph = ((t - 8.5) % 1.12) / 1.12
        beat = min(1.0, math.exp(-(((ph - 0.14) / 0.065) ** 2)) + 0.65 * math.exp(-(((ph - 0.30) / 0.08) ** 2)))
        for idx_m in range(shown):
            ch_m = msg[idx_m]
            if ch_m == " ":
                continue
            mc = start_col + idx_m
            if idx_m >= len(msg) - 2:
                rv, gv, bv = int(min(255, 214 + 41 * beat)), int(41 + 56 * beat), int(56 + 51 * beat)
                out[(msg_row, mc)] = (ch_m, f"#{rv:02x}{gv:02x}{bv:02x}")
            else:
                sh = 0.86 + 0.14 * math.sin(t * 3.5 + idx_m * 0.5)
                wv = int(245 * sh)
                out[(msg_row, mc)] = (ch_m, f"#{wv:02x}{wv:02x}{min(255, wv + 8):02x}")

    return out
