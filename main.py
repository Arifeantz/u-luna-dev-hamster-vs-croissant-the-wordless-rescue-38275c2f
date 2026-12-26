#!/usr/bin/env python3
"""The Great Croissant Haul - one wordless comedy picture.

A tiny determined hamster drags an enormous croissant across a cozy
kitchen counter on a checkered napkin sled, away from an empty plate
and toward its little round door.  Pure standard library: a small
supersampled software rasterizer plus a zlib PNG encoder.
"""
import math
import os
import struct
import zlib

S = 2                      # supersample factor
W = 1024 * S
H = 1024 * S
buf = bytearray(W * H * 3)

# palette -----------------------------------------------------------------
INK = (92, 52, 32)
CREAM = (255, 243, 220)


def _blend(x, y, r, g, b, a):
    if a >= 0.999:
        i = (y * W + x) * 3
        buf[i] = r
        buf[i + 1] = g
        buf[i + 2] = b
    elif a > 0.003:
        i = (y * W + x) * 3
        ia = 1.0 - a
        buf[i] = int(r * a + buf[i] * ia)
        buf[i + 1] = int(g * a + buf[i + 1] * ia)
        buf[i + 2] = int(b * a + buf[i + 2] * ia)


def _clamp(v):
    return 0 if v < 0 else 255 if v > 255 else int(v)


def rect(x, y, w, h, color, alpha=1.0, grad_to=None):
    x0, y0 = max(0, int(x * S)), max(0, int(y * S))
    x1, y1 = min(W, int((x + w) * S)), min(H, int((y + h) * S))
    r, g, b = color
    for yy in range(y0, y1):
        if grad_to is not None:
            t = (yy - y0) / max(1, y1 - y0)
            rr = _clamp(r + (grad_to[0] - r) * t)
            gg = _clamp(g + (grad_to[1] - g) * t)
            bb = _clamp(b + (grad_to[2] - b) * t)
        else:
            rr, gg, bb = r, g, b
        if alpha >= 0.999:
            row = bytes((rr, gg, bb)) * (x1 - x0)
            i = (yy * W + x0) * 3
            buf[i:i + len(row)] = row
        else:
            for xx in range(x0, x1):
                _blend(xx, yy, rr, gg, bb, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0, shade=0.0):
    """Filled rotated ellipse; shade lightens the top-left, darkens base."""
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    r, g, b = color
    th = math.radians(rot)
    ct, st = math.cos(th), math.sin(th)
    ext = math.hypot(rx, ry) + 2
    x0, x1 = max(0, int(cx - ext)), min(W - 1, int(cx + ext))
    y0, y1 = max(0, int(cy - ext)), min(H - 1, int(cy + ext))
    for yy in range(y0, y1 + 1):
        dy = yy - cy
        for xx in range(x0, x1 + 1):
            dx = xx - cx
            lx = dx * ct + dy * st
            ly = -dx * st + dy * ct
            u = lx / rx
            v = ly / ry
            if u * u + v * v <= 1.0:
                if shade:
                    f = 1.0 + shade * (-0.55 * v - 0.25 * u)
                    _blend(xx, yy, _clamp(r * f), _clamp(g * f),
                           _clamp(b * f), alpha)
                else:
                    _blend(xx, yy, r, g, b, alpha)


def soft_shadow(cx, cy, rx, ry, alpha=0.30):
    cx, cy, rx, ry = cx * S, cy * S, rx * S, ry * S
    x0, x1 = max(0, int(cx - rx)), min(W - 1, int(cx + rx))
    y0, y1 = max(0, int(cy - ry)), min(H - 1, int(cy + ry))
    for yy in range(y0, y1 + 1):
        v = (yy - cy) / ry
        for xx in range(x0, x1 + 1):
            u = (xx - cx) / rx
            d = u * u + v * v
            if d < 1.0:
                _blend(xx, yy, 70, 38, 22, alpha * (1.0 - d) ** 1.5)


def poly(points, color, alpha=1.0, grad_to=None):
    pts = [(x * S, y * S) for x, y in points]
    ys = [p[1] for p in pts]
    y0, y1 = max(0, int(min(ys))), min(H - 1, int(max(ys)))
    r, g, b = color
    n = len(pts)
    for yy in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x1, y1p = pts[i]
            x2, y2p = pts[(i + 1) % n]
            if (y1p <= yy < y2p) or (y2p <= yy < y1p):
                xs.append(x1 + (yy - y1p) * (x2 - x1) / (y2p - y1p))
        xs.sort()
        if grad_to is not None:
            t = (yy - y0) / max(1, y1 - y0)
            rr = _clamp(r + (grad_to[0] - r) * t)
            gg = _clamp(g + (grad_to[1] - g) * t)
            bb = _clamp(b + (grad_to[2] - b) * t)
        else:
            rr, gg, bb = r, g, b
        for i in range(0, len(xs) - 1, 2):
            xa = max(0, int(xs[i]))
            xb = min(W - 1, int(xs[i + 1]))
            if alpha >= 0.999 and xb >= xa:
                row = bytes((rr, gg, bb)) * (xb - xa + 1)
                j = (yy * W + xa) * 3
                buf[j:j + len(row)] = row
            else:
                for xx in range(xa, xb + 1):
                    _blend(xx, yy, rr, gg, bb, alpha)


def line(p1, p2, width, color, alpha=1.0):
    x1, y1 = p1[0] * S, p1[1] * S
    x2, y2 = p2[0] * S, p2[1] * S
    hw = width * S / 2.0
    r, g, b = color
    x0 = max(0, int(min(x1, x2) - hw - 1))
    x3 = min(W - 1, int(max(x1, x2) + hw + 1))
    y0 = max(0, int(min(y1, y2) - hw - 1))
    y3 = min(H - 1, int(max(y1, y2) + hw + 1))
    dx, dy = x2 - x1, y2 - y1
    ll = dx * dx + dy * dy or 1.0
    for yy in range(y0, y3 + 1):
        for xx in range(x0, x3 + 1):
            t = ((xx - x1) * dx + (yy - y1) * dy) / ll
            t = 0.0 if t < 0 else 1.0 if t > 1 else t
            px, py = x1 + t * dx, y1 + t * dy
            if (xx - px) ** 2 + (yy - py) ** 2 <= hw * hw:
                _blend(xx, yy, r, g, b, alpha)


def polyline(points, width, color, alpha=1.0):
    for i in range(len(points) - 1):
        line(points[i], points[i + 1], width, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, width, color, alpha=1.0, rot=0.0):
    steps = max(8, int(abs(a1 - a0) / 4))
    th = math.radians(rot)
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        lx, ly = rx * math.cos(a), ry * math.sin(a)
        pts.append((cx + lx * math.cos(th) - ly * math.sin(th),
                    cy + lx * math.sin(th) + ly * math.cos(th)))
    polyline(pts, width, color, alpha)


def outlined_ellipse(cx, cy, rx, ry, color, rot=0.0, shade=0.35, ow=4):
    ellipse(cx, cy, rx + ow, ry + ow, INK, rot=rot)
    ellipse(cx, cy, rx, ry, color, rot=rot, shade=shade)


# scene -------------------------------------------------------------------
def background():
    rect(0, 0, 1024, 660, (252, 226, 188), grad_to=(244, 196, 152))
    # warm kitchen tiles, soft and low contrast
    for row in range(7):
        y = 36 + row * 88
        off = -70 if row % 2 else 0
        for col in range(8):
            x = off + col * 150
            tone = (250, 222, 182) if (row + col) % 2 else (246, 210, 168)
            rect(x + 4, y + 4, 142, 80, tone, alpha=0.55)
    # arched morning window, upper left
    poly([(78, 430), (78, 190), (110, 108), (190, 66), (272, 108),
          (304, 190), (304, 430)], INK)
    poly([(90, 418), (90, 196), (118, 122), (190, 84), (264, 122),
          (292, 196), (292, 418)], (255, 214, 150), grad_to=(168, 216, 232))
    ellipse(150, 168, 44, 44, (255, 240, 180), alpha=0.95)
    ellipse(150, 168, 30, 30, (255, 226, 130))
    ellipse(238, 150, 52, 20, (255, 252, 244), alpha=0.85)
    ellipse(206, 162, 40, 17, (255, 252, 244), alpha=0.8)
    poly([(90, 418), (90, 372), (150, 338), (226, 352), (292, 386),
          (292, 418)], (146, 190, 140), alpha=0.85)   # distant hill
    line((191, 84), (191, 418), 10, (146, 96, 58))
    line((90, 262), (292, 262), 10, (146, 96, 58))
    rect(64, 418, 254, 22,  (150, 100, 60))
    rect(64, 418, 254, 7, (196, 142, 92))
    # plant on the sill
    poly([(238, 418), (248, 378), (292, 378), (300, 418)], (196, 96, 66))
    for dx, dy, rot in ((-26, -46, -40), (0, -62, 0), (28, -44, 42),
                        (-12, -30, -18), (16, -28, 20)):
        ellipse(270 + dx, 378 + dy, 13, 30, (86, 150, 92), rot=rot, shade=0.3)
    # hanging utensils, soft silhouettes top right
    for x, kind in ((700, 0), (772, 1), (844, 0)):
        line((x, 0), (x, 92), 5, (150, 104, 70), alpha=0.75)
        if kind == 0:
            ellipse(x, 140, 27, 46, (196, 150, 104), alpha=0.9, shade=0.25)
            ellipse(x, 140, 17, 34, (222, 182, 132), alpha=0.9)
        else:
            rect(x - 8, 92, 16, 74, (196, 150, 104), alpha=0.9)
            for k in range(4):
                line((x - 18 + k * 12, 166), (x - 18 + k * 12, 208),
                     6, (196, 150, 104), alpha=0.9)
    # wooden counter
    rect(0, 646, 1024, 378, (196, 138, 86), grad_to=(146, 94, 54))
    rect(0, 646, 1024, 12, (232, 182, 124))
    for i, y in enumerate((724, 812, 906)):
        line((0, y), (1024, y + 6), 5, (128, 80, 44), alpha=0.55)
    for x, y, ln in ((90, 700, 210), (560, 756, 260), (160, 862, 300),
                     (640, 946, 280), (60, 966, 220), (820, 700, 150)):
        arc(x + ln / 2, y, ln / 2, 9, 180, 360, 3, (160, 106, 62), alpha=0.5)
    # diagonal morning light
    poly([(110, 120), (330, 90), (760, 660), (430, 680)],
         (255, 236, 180), alpha=0.13)
    poly([(90, 300), (240, 280), (620, 700), (380, 710)],
         (255, 236, 180), alpha=0.10)


def scale_props():
    # giant jam jar, far left behind the plate
    soft_shadow(96, 664, 78, 16, 0.28)
    outlined_ellipse(96, 560, 62, 96, (214, 74, 84), shade=0.4)
    ellipse(96, 500, 58, 34, (236, 110, 116), shade=0.3)
    rect(44, 440, 104, 34, (240, 190, 92))
    rect(44, 440, 104, 10, (255, 220, 140))
    for x in range(56, 146, 16):
        line((x, 444), (x, 470), 4, (196, 140, 60), alpha=0.7)
    ellipse(74, 548, 14, 52, (255, 210, 205), alpha=0.55, rot=8)
    ellipse(96, 586, 31, 34, (255, 240, 220), alpha=0.95)  # blank label
    poly([(96, 612), (78, 590), (82, 570), (96, 578), (110, 570),
          (114, 590)], (226, 84, 92))                       # strawberry
    ellipse(96, 570, 13, 7, (86, 150, 92))
    for x, y in ((88, 588), (102, 592), (95, 600)):
        ellipse(x, y, 2.5, 3.5, (255, 220, 200))
    # giant mug far behind, mostly a scale cue at the back edge
    soft_shadow(676, 664, 74, 15, 0.25)
    poly([(604, 486), (716, 486), (706, 654), (614, 654)], INK)
    poly([(611, 493), (709, 493), (701, 646), (620, 646)],
         (64, 156, 162), grad_to=(38, 112, 122))
    ellipse(660, 493, 49, 13, (110, 66, 38))
    ellipse(660, 491, 39, 9, (146, 92, 52))
    ellipse(634, 570, 11, 56, (190, 236, 234), alpha=0.5, rot=4)


def plate_and_crumbs():
    soft_shadow(126, 756, 138, 24, 0.30)
    ellipse(126, 742, 132, 40, INK)
    ellipse(126, 738, 126, 37, (250, 248, 242), shade=0.18)
    ellipse(126, 740, 92, 25, (226, 232, 234))
    ellipse(126, 738, 84, 21, (240, 244, 244))
    arc(126, 738, 112, 31, 15, 165, 4, (150, 196, 206), alpha=0.9)
    # a few lonely crumbs left on the empty plate
    for x, y, r in ((126, 734, 7), (168, 744, 5), (196, 732, 6), (146, 748, 4)):
        ellipse(x, y, r, r * 0.7, (216, 150, 72), shade=0.3)
    # crumb trail: the long road already dragged, across the foreground
    trail = [(210, 812, 8), (268, 838, 6), (330, 856, 9), (398, 868, 6),
             (468, 876, 8), (540, 884, 6), (606, 892, 5), (252, 796, 5),
             (430, 892, 5), (660, 900, 5)]
    for x, y, r in trail:
        ellipse(x, y + 3, r, r * 0.45, (110, 66, 36), alpha=0.35)
        ellipse(x, y, r, r * 0.68, (226, 164, 84), shade=0.35)
        ellipse(x - r * 0.3, y - r * 0.25, r * 0.35, r * 0.25,
                (255, 214, 140))


def napkin_sled():
    soft_shadow(418, 806, 272, 34, 0.34)
    # checkered cloth, slight perspective, front flap folded down
    top = [(176, 724), (648, 706), (694, 788), (138, 806)]
    poly(top, (252, 246, 232))
    cols, rows = 9, 3
    for r_i in range(rows):
        for c_i in range(cols):
            if (r_i + c_i) % 2:
                continue
            def pt(u, v):
                tx = top[0][0] + (top[1][0] - top[0][0]) * u
                ty = top[0][1] + (top[1][1] - top[0][1]) * u
                bx = top[3][0] + (top[2][0] - top[3][0]) * u
                by = top[3][1] + (top[2][1] - top[3][1]) * u
                return (tx + (bx - tx) * v, ty + (by - ty) * v)
            u0, u1 = c_i / cols, (c_i + 1) / cols
            v0, v1 = r_i / rows, (r_i + 1) / rows
            poly([pt(u0, v0), pt(u1, v0), pt(u1, v1), pt(u0, v1)],
                 (216, 74, 74), alpha=0.88)
    polyline([top[3], top[2]], 5, INK, alpha=0.8)
    poly([(138, 806), (694, 788), (688, 830), (150, 848)], (244, 232, 214))
    for i in range(9):
        x = 168 + i * 62
        if i % 2 == 0:
            poly([(x, 804 - i * 2), (x + 58, 802 - i * 2),
                  (x + 56, 830 - i * 2), (x + 2, 832 - i * 2)],
                 (216, 74, 74), alpha=0.85)
    polyline([(150, 848), (688, 830)], 5, INK, alpha=0.8)
    # curled front corners the rope ties to
    ellipse(676, 764, 26, 17, (252, 246, 232), rot=-18, shade=0.25)
    ellipse(676, 764, 15, 9, (216, 74, 74), rot=-18)


SEGMENTS = [  # cx, cy, rx, ry, rot  (ends first, fat middle last)
    (196, 702, 60, 38, -38), (624, 702, 60, 38, 38),
    (242, 640, 80, 60, -30), (578, 640, 80, 60, 30),
    (312, 580, 100, 84, -17), (508, 580, 100, 84, 17),
    (410, 548, 122, 104, 0),
]


def croissant():
    soft_shadow(410, 748, 258, 36, 0.30)
    # solid baked body under the segments, so the crescent has real mass
    outlined_ellipse(410, 622, 242, 138, (228, 150, 60), shade=0.4, ow=5)
    ellipse(410, 696, 214, 62, (196, 112, 42), alpha=0.38)
    for cx, cy, rx, ry, rot in SEGMENTS:
        outlined_ellipse(cx, cy, rx, ry, (238, 166, 68), rot=rot,
                         shade=0.42, ow=5)
        # baked darker base of each segment
        ellipse(cx, cy + ry * 0.48, rx * 0.8, ry * 0.44,
                (198, 114, 42), alpha=0.5, rot=rot)
        # flaky layer arcs hugging the top of each segment
        for k, sc in enumerate((0.8, 0.6)):
            arc(cx, cy + ry * 0.18, rx * sc, ry * sc, 205, 335, 5,
                (255, 210, 128) if k else (204, 124, 48),
                alpha=0.8, rot=rot)
        # glossy highlight
        ellipse(cx - rx * 0.34, cy - ry * 0.5, rx * 0.34, ry * 0.15,
                (255, 234, 174), alpha=0.9, rot=rot - 14)
    # deep grooves where the rolled segments meet
    for (x0, y0), (xc, yc), (x1, y1) in (
            ((262, 552), (238, 632), (252, 712)),
            ((348, 466), (326, 566), (340, 668)),
            ((472, 466), (494, 566), (480, 668)),
            ((558, 552), (582, 632), (568, 712))):
        pts = []
        for i in range(13):
            t = i / 12
            pts.append(((1 - t) ** 2 * x0 + 2 * (1 - t) * t * xc + t * t * x1,
                        (1 - t) ** 2 * y0 + 2 * (1 - t) * t * yc + t * t * y1))
        polyline(pts, 6, (156, 84, 32), alpha=0.45)
        polyline([(x + 6, y) for x, y in pts], 3, (255, 214, 140), alpha=0.55)
    # toasted spots + falling crumbs + warm steam
    for x, y, r in ((386, 496, 13), (452, 526, 10), (332, 546, 9),
                    (512, 556, 11), (262, 620, 8), (560, 624, 8)):
        ellipse(x, y, r, r * 0.6, (176, 96, 36), alpha=0.5, rot=-12)
    for x, y, r in ((300, 700, 7), (540, 692, 6), (430, 722, 5)):
        ellipse(x, y, r, r * 0.7, (226, 164, 84), shade=0.3)
    for x in (352, 430, 500):
        pts = [(x + 15 * math.sin(i / 2.2), 424 - i * 13) for i in range(7)]
        polyline(pts, 8, (255, 255, 255), alpha=0.45)


def hamster_house():
    soft_shadow(932, 812, 104, 22, 0.32)
    # little wooden house the haul is heading for
    poly([(852, 812), (852, 612), (932, 536), (1012, 612), (1012, 812)],
         INK)
    poly([(860, 806), (860, 618), (932, 550), (1004, 618), (1004, 806)],
         (172, 116, 70), grad_to=(138, 88, 50))
    poly([(838, 626), (932, 532), (1026, 626), (996, 640), (932, 574),
          (868, 640)], (196, 84, 66))
    for x in (884, 932, 980):
        line((x, 640), (x, 800), 4, (116, 72, 40), alpha=0.6)
    # round door, warm light inside, welcome mat step
    ellipse(932, 716, 58, 66, INK)
    ellipse(932, 716, 50, 58, (84, 48, 34))
    ellipse(932, 726, 40, 48, (255, 196, 104), alpha=0.95, shade=0.2)
    ellipse(932, 748, 34, 30, (255, 224, 150))
    ellipse(966, 716, 6, 6, (240, 190, 92))
    ellipse(932, 814, 76, 15, (216, 74, 74), shade=0.2)
    ellipse(932, 810, 58, 10, (252, 246, 232))
    # round window with a plant
    ellipse(932, 616, 27, 27, INK)
    ellipse(932, 616, 21, 21, (255, 220, 150))
    line((932, 596), (932, 636), 4, (146, 96, 58))
    line((912, 616), (952, 616), 4, (146, 96, 58))


def rope():
    # two taut strands from napkin corner to the harness, slight sag
    for p1, p2 in (((668, 750), (742, 664)), ((682, 782), (748, 692))):
        mid = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2 + 9)
        pts = []
        for i in range(13):
            t = i / 12
            pts.append(((1 - t) ** 2 * p1[0] + 2 * (1 - t) * t * mid[0]
                        + t * t * p2[0],
                        (1 - t) ** 2 * p1[1] + 2 * (1 - t) * t * mid[1]
                        + t * t * p2[1]))
        polyline(pts, 15, (122, 82, 44))
        polyline(pts, 9, (202, 156, 96))
        for i in range(1, 7):
            x, y = pts[i * 2 - 1]
            line((x - 6, y + 6), (x + 6, y - 6), 3, (146, 104, 58),
                 alpha=0.85)
    ellipse(672, 766, 13, 11, (172, 126, 72), shade=0.3)   # knot
    ellipse(742, 668, 12, 12, (240, 190, 92), shade=0.3)   # brass ring
    ellipse(742, 668, 6, 6, (150, 104, 44))


def hamster():
    soft_shadow(782, 820, 104, 20, 0.34)
    fur = (238, 166, 92)
    dark = (204, 124, 62)
    # skid marks and dust behind the braced feet
    for y in (812, 830):
        line((648, y), (716, y - 4), 4, (120, 74, 40), alpha=0.5)
    for x, y, r in ((656, 796, 15), (682, 780, 11), (700, 806, 9)):
        ellipse(x, y, r, r * 0.72, (250, 232, 205), alpha=0.75)
    # tail up, round and proud
    outlined_ellipse(704, 642, 18, 18, (250, 214, 178), ow=4)
    # hind leg stretched back, foot flat and skidding
    line((742, 742), (700, 798), 30, INK)
    line((742, 742), (700, 798), 22, dark)
    outlined_ellipse(692, 806, 30, 13, (250, 214, 178), rot=-6, ow=4)
    for i in range(3):
        line((664 + i * 4, 800 + i * 5), (652 + i * 4, 798 + i * 5),
             3, INK, alpha=0.7)
    # front leg bent, foot planted ahead
    line((800, 744), (826, 788), 28, INK)
    line((800, 744), (826, 788), 20, dark)
    line((826, 788), (818, 812), 24, INK)
    line((826, 788), (818, 812), 17, fur)
    outlined_ellipse(832, 816, 29, 12, (250, 214, 178), rot=4, ow=4)
    # body leaning hard into the pull (~45 degrees)
    outlined_ellipse(772, 688, 72, 92, fur, rot=38, shade=0.38, ow=5)
    ellipse(748, 652, 52, 66, dark, alpha=0.75, rot=38)      # back patch
    ellipse(796, 716, 44, 62, (255, 240, 214), rot=38, shade=0.15)  # belly
    # red harness strap the rope pulls on
    polyline([(728, 646), (760, 702), (792, 750)], 22, (196, 52, 52))
    polyline([(728, 646), (760, 702), (792, 750)], 8, (232, 96, 88))
    ellipse(742, 668, 12, 12, (240, 190, 92), shade=0.3)     # brass ring
    ellipse(742, 668, 6, 6, (150, 104, 44))
    # arm reaching forward-down, paw clenched with effort
    line((812, 690), (856, 734), 26, INK)
    line((812, 690), (856, 734), 18, fur)
    outlined_ellipse(862, 740, 17, 15, (250, 214, 178), ow=4)
    # ear, flattened back with effort
    outlined_ellipse(788, 552, 27, 27, dark, ow=4)
    ellipse(790, 554, 15, 15, (248, 170, 170))
    ellipse(790, 554, 8, 8, (238, 138, 150))
    # head, cheeks puffed to bursting
    outlined_ellipse(818, 612, 64, 58, fur, rot=18, shade=0.36, ow=5)
    ellipse(796, 640, 44, 36, (255, 240, 214), rot=14)       # puffed cheek
    ellipse(852, 642, 30, 26, (255, 240, 214), rot=10)
    ellipse(772, 626, 17, 13, (248, 164, 150), alpha=0.85)   # blush of effort
    # squeezed-shut determined eye + slanted brow
    arc(828, 604, 15, 11, 195, 345, 6, INK)
    line((806, 574), (844, 590), 8, INK)
    # nose and gritted teeth tucked at the mouth corner
    poly([(876, 620), (896, 633), (874, 647)], (238, 118, 138))
    ellipse(862, 660, 16, 11, (120, 52, 44), rot=8)          # grimace
    rect(850, 650, 25, 9, (255, 255, 255))                   # gritted teeth
    line((850, 659), (875, 659), 3, INK)
    line((862, 650), (862, 659), 3, INK, alpha=0.8)
    # sweat drops flying off
    for x, y, r, rot in ((748, 548, 13, -30), (716, 584, 10, -48),
                         (776, 516, 11, -14), (692, 668, 8, -60)):
        poly([(x, y - r * 1.7), (x - r * 0.75, y + r * 0.5),
              (x + r * 0.75, y + r * 0.5)], (110, 196, 236))
        ellipse(x, y + r * 0.35, r * 0.78, r * 0.78, (110, 196, 236),
                shade=0.3)
        ellipse(x - r * 0.28, y + r * 0.1, r * 0.26, r * 0.26,
                (230, 250, 255))


def foreground():
    # a giant fork abandoned in the near foreground: scale + depth
    line((84, 982), (318, 896), 26, (110, 74, 48), alpha=0.35)
    line((78, 972), (312, 886), 22, (196, 204, 212))
    line((78, 972), (312, 886), 9, (232, 238, 244))
    ellipse(352, 874, 52, 30, (196, 204, 212), rot=-20, shade=0.2)
    for i in range(4):
        off = (i - 1.5) * 17
        line((382 + off * 0.35, 856 + off), (440 + off * 0.35, 838 + off),
             10, (206, 214, 222))
    # soft vignette corners
    for cx, cy in ((0, 0), (1024, 0), (0, 1024), (1024, 1024)):
        soft_shadow(cx, cy, 330, 330, 0.16)
    # a few crumbs in the near foreground for depth
    for x, y, r in ((120, 930, 13), (300, 962, 10), (700, 940, 11),
                    (920, 916, 9)):
        ellipse(x, y + 4, r, r * 0.4, (110, 66, 36), alpha=0.35)
        ellipse(x, y, r, r * 0.66, (226, 164, 84), shade=0.35)


def render():
    background()
    scale_props()
    plate_and_crumbs()
    hamster_house()
    napkin_sled()
    croissant()
    hamster()
    rope()          # taut strands drawn over the flank so the pull reads
    foreground()


def write_png(path):
    # box downsample 2x -> 1024x1024, Sub filter, zlib
    raw = bytearray()
    for y in range(1024):
        raw.append(1)
        prev = (0, 0, 0)
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        for x in range(1024):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            px = ((buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) >> 2,
                  (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4] + 2) >> 2,
                  (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5] + 2) >> 2)
            raw += bytes(((px[0] - prev[0]) & 255,
                          (px[1] - prev[1]) & 255,
                          (px[2] - prev[2]) & 255))
            prev = px

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

    png = (b"\x89PNG\r\n\x1a\n" +
           chunk(b"IHDR", struct.pack(">IIBBBBB", 1024, 1024, 8, 2, 0, 0, 0)) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
           chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    render()
    write_png(os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
