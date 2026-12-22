#!/usr/bin/env python3
"""Corgi astronaut slurping ramen in zero gravity.

Pure-stdlib procedural illustration: own scanline rasterizer at 2x
supersampling, box downsample, own PNG encoder (zlib/struct).
Deterministic: seeded star field, no time, no randomness elsewhere.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
SS = 2
CW, CH = W * SS, H * SS
OUT = (59, 42, 38)          # warm dark outline
buf = bytearray(CW * CH * 3)
_clip = None                # (cx, cy, r) in supersampled coords


def C(hexs):
    return tuple(int(hexs[i:i + 2], 16) for i in (0, 2, 4))


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def set_clip(cx, cy, r):
    global _clip
    _clip = None if cx is None else (cx * SS, cy * SS, r * SS)


def span(y, x0, x1, col):
    if y < 0 or y >= CH:
        return
    if _clip:
        cx, cy, r = _clip
        dy = y - cy
        if abs(dy) >= r:
            return
        dx = int(math.sqrt(r * r - dy * dy))
        x0, x1 = max(x0, cx - dx), min(x1, cx + dx)
    x0, x1 = max(0, x0), min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    buf[i:i + (x1 - x0 + 1) * 3] = bytes(col) * (x1 - x0 + 1)


def blend_span(y, x0, x1, col, alpha):
    if y < 0 or y >= CH:
        return
    if _clip:
        cx, cy, r = _clip
        dy = y - cy
        if abs(dy) >= r:
            return
        dx = int(math.sqrt(r * r - dy * dy))
        x0, x1 = max(x0, cx - dx), min(x1, cx + dx)
    x0, x1 = max(0, x0), min(CW - 1, x1)
    ia = 1.0 - alpha
    for x in range(x0, x1 + 1):
        i = (y * CW + x) * 3
        buf[i] = int(buf[i] * ia + col[0] * alpha)
        buf[i + 1] = int(buf[i + 1] * ia + col[1] * alpha)
        buf[i + 2] = int(buf[i + 2] * ia + col[2] * alpha)


def ellipse(cx, cy, rx, ry, col, rot=0.0, alpha=None):
    cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
    if rot == 0.0:
        for y in range(int(cy - ry), int(cy + ry) + 1):
            t = (y - cy) / ry
            if abs(t) >= 1:
                continue
            dx = int(rx * math.sqrt(1 - t * t))
            if alpha is None:
                span(y, int(cx - dx), int(cx + dx), col)
            else:
                blend_span(y, int(cx - dx), int(cx + dx), col, alpha)
        return
    a, b = rx, ry
    ca, sa = math.cos(rot), math.sin(rot)
    ext = math.sqrt((a * ca) ** 2 + (b * sa) ** 2)
    exty = math.sqrt((a * sa) ** 2 + (b * ca) ** 2)
    # quadratic in x for each row: ((x ca + y sa)/a)^2 + ((-x sa + y ca)/b)^2 = 1
    for yy in range(int(cy - exty), int(cy + exty) + 1):
        y = yy - cy
        A = (ca / a) ** 2 + (sa / b) ** 2
        B = 2 * y * (ca * sa / a ** 2 - sa * ca / b ** 2)
        Cc = (y * sa / a) ** 2 + (y * ca / b) ** 2 - 1
        disc = B * B - 4 * A * Cc
        if disc < 0:
            continue
        sq = math.sqrt(disc)
        x0 = int(cx + (-B - sq) / (2 * A))
        x1 = int(cx + (-B + sq) / (2 * A))
        if alpha is None:
            span(yy, x0, x1, col)
        else:
            blend_span(yy, x0, x1, col, alpha)


def circle(cx, cy, r, col, alpha=None):
    ellipse(cx, cy, r, r, col, alpha=alpha)


def poly(pts, col, alpha=None):
    p = [(x * SS, y * SS) for x, y in pts]
    ys = [q[1] for q in p]
    for y in range(int(min(ys)), int(max(ys)) + 1):
        xs = []
        for i in range(len(p)):
            x0, y0 = p[i]
            x1, y1 = p[(i + 1) % len(p)]
            if (y0 <= y < y1) or (y1 <= y < y0):
                xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            if alpha is None:
                span(y, int(xs[i]), int(xs[i + 1]), col)
            else:
                blend_span(y, int(xs[i]), int(xs[i + 1]), col, alpha)


def line(p1, p2, w, col, alpha=None):
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy) or 1
    nx, ny = -dy / n * w / 2, dx / n * w / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col, alpha)
    circle(x1, y1, w / 2, col, alpha)
    circle(x2, y2, w / 2, col, alpha)


def polyline(pts, w, col, alpha=None):
    for i in range(len(pts) - 1):
        line(pts[i], pts[i + 1], w, col, alpha)


def arc(cx, cy, r, a0, a1, w, col, ry=None, alpha=None):
    ry = r if ry is None else ry
    steps = max(8, int(abs(a1 - a0) * r / 4))
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
            cy + ry * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    polyline(pts, w, col, alpha)


def rect(x, y, w, h, col, alpha=None):
    poly([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], col, alpha)


def rrect(x, y, w, h, r, col, alpha=None):
    rect(x + r, y, w - 2 * r, h, col, alpha)
    rect(x, y + r, w, h - 2 * r, col, alpha)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, col, alpha)


def wave(p1, p2, amp, waves, phase=0.0, n=60):
    pts = []
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    ln = math.hypot(dx, dy) or 1
    nx, ny = -dy / ln, dx / ln
    for i in range(n + 1):
        t = i / n
        off = amp * math.sin(phase + t * waves * 2 * math.pi) * math.sin(math.pi * min(1, t * 1.15))
        pts.append((p1[0] + dx * t + nx * off, p1[1] + dy * t + ny * off))
    return pts


def bez(p0, p1, p2, n=40):
    return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
             (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1])
            for t in (i / n for i in range(n + 1))]


def outlined_ellipse(cx, cy, rx, ry, col, ow=5, rot=0.0):
    ellipse(cx, cy, rx + ow, ry + ow, OUT, rot)
    ellipse(cx, cy, rx, ry, col, rot)


# ---------------------------------------------------------------- scene
def draw():
    # cabin background: vertical gradient + warm glow layers
    top, bot = C("1d3a52"), C("0c1e33")
    for y in range(CH):
        span(y, 0, CW - 1, lerp(top, bot, y / CH))
    for r, t in ((520, .10), (420, .14), (330, .18), (250, .22)):
        ellipse(370, 500, r, r * .92, lerp(C("1d3a52"), C("f2b26b"), t))
    # wall panels + rivets + lights
    for x in (60, 940):
        rect(x, 0, 4, 1024, C("0a1828"), alpha=.55)
    rect(0, 905, 1024, 4, C("0a1828"), alpha=.55)
    for i in range(9):
        circle(62, 70 + i * 110, 5, C("7fa3bd"))
        circle(942, 70 + i * 110, 5, C("7fa3bd"))
    for i, col in enumerate(("ff6b5e", "ffd166", "6ee7a0")):
        circle(95 + i * 34, 62, 9, C(col))
        circle(92 + i * 34, 59, 3, C("ffffff"))
    # sticky notes + photo, bottom-left corner
    for (x, y, col, rot) in ((52, 742, "ffd166", -.12), (118, 772, "ff9fb2", .1),
                             (66, 822, "9be7c4", .06)):
        pts = [(x + dx * math.cos(rot) - dy * math.sin(rot),
                y + dx * math.sin(rot) + dy * math.cos(rot))
               for dx, dy in ((0, 0), (58, 0), (58, 58), (0, 58))]
        poly(pts, C(col))
        for k in range(3):
            line((x + 9, y + 14 + k * 14), (x + 44 - k * 7, y + 14 + k * 14), 4, C("8a6d3b"), alpha=.6)

    # ---- porthole window (right) ----
    wx, wy, wr = 728, 392, 302
    circle(wx, wy, wr + 14, C("8a6a3f"))
    circle(wx, wy, wr, C("d9b878"))
    circle(wx, wy, wr - 26, C("f4e3bb"))
    circle(wx, wy, wr - 40, C("0a1430"))
    set_clip(wx, wy, wr - 40)
    for y in range((wy - wr) * SS, (wy + wr) * SS):
        t = (y / SS - (wy - wr)) / (2 * wr)
        span(y, (wx - wr) * SS, (wx + wr) * SS,
             lerp(C("060d26"), C("173a6e"), max(0.0, min(1.0, t))))
    rng = random.Random(20261223)
    for _ in range(190):
        sx, sy = rng.uniform(wx - wr, wx + wr), rng.uniform(wy - wr, wy + wr)
        if math.hypot(sx - wx, sy - wy) > wr - 48:
            continue
        r = rng.choice((1.6, 2.2, 3.0, 4.2))
        circle(sx, sy, r, C(rng.choice(("ffffff", "cfe6ff", "ffe9b8"))),
               alpha=rng.uniform(.55, 1))
    for sx, sy in ((560, 210), (880, 180), (640, 620), (905, 560)):
        polyline([(sx - 13, sy), (sx + 13, sy)], 3.5, C("ffffff"), alpha=.85)
        polyline([(sx, sy - 13), (sx, sy + 13)], 3.5, C("ffffff"), alpha=.85)
        circle(sx, sy, 4, C("ffffff"))
    # Earth
    ex, ey, er = 782, 548, 196
    circle(ex, ey, er + 13, C("57c8f2"), alpha=.35)
    circle(ex, ey, er + 6, C("8fdcff"), alpha=.5)
    circle(ex, ey, er, C("1f6fd6"))
    set_clip(ex, ey, er)
    ellipse(ex - 70, ey + 60, 150, 120, C("2b86e8"))          # ocean light
    for (cx, cy, rx, ry, rot, col) in (
            (705, 465, 58, 40, -.5, "3fae5a"), (660, 505, 34, 26, .4, "57bd6b"),
            (775, 425, 46, 30, .3, "57bd6b"), (850, 495, 50, 62, .4, "3fae5a"),
            (820, 575, 36, 30, -.3, "8fd07a"), (735, 595, 40, 52, .5, "57bd6b"),
            (700, 660, 30, 22, .2, "d9c27a"), (865, 645, 52, 32, -.3, "d9c27a"),
            (790, 520, 26, 20, -.4, "8fd07a")):
        ellipse(cx, cy, rx, ry, C(col), rot)
    for (cx, cy, rx, ry, rot) in ((715, 440, 62, 15, -.35), (845, 530, 58, 14, .25),
                                  (745, 655, 58, 13, -.2), (870, 440, 40, 11, .5),
                                  (680, 600, 40, 11, .3), (800, 475, 44, 12, -.15)):
        ellipse(cx, cy, rx, ry, C("ffffff"), rot, alpha=.95)
        ellipse(cx - rx * .45, cy - 6, rx * .42, ry * .75, C("ffffff"), rot, alpha=.85)
    ellipse(ex + 105, ey + 30, 130, 200, C("0a2a5e"), alpha=.22)  # night side
    set_clip(wx, wy, wr - 40)
    arc(ex, ey, er + 3, math.pi * .75, math.pi * 1.75, 7, C("bdf0ff"), alpha=.9)
    # crescent moon + satellite
    circle(578, 232, 30, C("f6ead0"))
    circle(592, 222, 26, C("0d1c42"))
    for mx, my in ((562, 248), (570, 218)):
        circle(mx, my, 5, C("e3d3ac"))
    line((872, 268), (920, 240), 5, C("cfe0f2"))
    rrect(888, 238, 26, 18, 5, C("e8f2fc"))
    poly([(852, 262), (884, 246), (892, 260), (860, 276)], C("3d7bd6"))
    poly([(918, 232), (950, 216), (958, 230), (926, 246)], C("3d7bd6"))
    # glass sheen
    ellipse(wx - 120, wy - 150, 150, 62, C("ffffff"), -.6, alpha=.10)
    set_clip(None, None, None)
    arc(wx, wy, wr - 40, 0, 2 * math.pi, 6, OUT)
    for i in range(12):
        a = i * math.pi / 6 + .13
        bx, by = wx + (wr - 13) * math.cos(a), wy + (wr - 13) * math.sin(a)
        circle(bx, by, 9, C("8a6a3f"))
        circle(bx - 3, by - 3, 3.5, C("ffe9b8"))

    # control panel bottom-right
    rrect(742, 812, 222, 128, 18, C("274b66"))
    rrect(742, 812, 222, 128, 18, C("274b66"))
    arc(853, 876, 128, math.pi, 2 * math.pi, 0.1, C("274b66"))  # noop keep
    for i, col in enumerate(("ff6b5e", "ffd166", "6ee7a0", "57c8f2")):
        circle(782 + i * 48, 852, 15, C(col))
        circle(777 + i * 48, 847, 5, C("ffffff"), alpha=.8)
    for i in range(4):
        rrect(768 + i * 48, 888, 34, 12, 6, C("57c8f2") if i < 3 else C("33566e"))
    # floor curve
    ellipse(512, 1150, 760, 260, C("12293f"))
    arc(512, 1150, 760, math.pi * 1.08, math.pi * 1.92, 5, C("2c5878"), ry=260)

    for i in range(7):
        circle(120 + i * 130, 958 - (i % 2) * 14, 7, C("57c8f2"), alpha=.5)
    polyline(bez((30, 930), (512, 880), (994, 930)), 5, C("2c5878"), alpha=.8)
    # ---- backpack + hose (behind body) ----
    rrect(128, 512, 138, 248, 34, OUT)
    rrect(136, 520, 122, 232, 28, C("dfe9f2"))
    rrect(136, 520, 122, 58, 28, C("ff8a4c"))
    rect(136, 552, 122, 10, C("ff8a4c"))
    for i, col in enumerate(("ff6b5e", "6ee7a0", "57c8f2")):
        circle(168 + i * 34, 622, 11, C(col))
    rrect(156, 662, 82, 62, 12, C("b9cbdd"))
    polyline(bez((240, 545), (150, 430), (215, 360)), 26, OUT)
    polyline(bez((240, 545), (150, 430), (215, 360)), 17, C("9fb8cc"))
    polyline(bez((240, 545), (150, 430), (215, 360)), 6, C("d7e6f2"))

    # ---- legs / boots (kicking) ----
    line((300, 790), (238, 878), 74, OUT)
    line((300, 790), (238, 878), 60, C("f4f7fa"))
    line((300, 790), (238, 878), 60, C("f4f7fa"))
    ellipse(222, 898, 58, 34, OUT, -.5)
    ellipse(222, 898, 50, 27, C("ff8a4c"), -.5)
    ellipse(205, 910, 34, 14, C("e06a2e"), -.5)
    line((455, 785), (545, 845), 74, OUT)
    line((455, 785), (545, 845), 60, C("f4f7fa"))
    ellipse(578, 858, 58, 34, OUT, .45)
    ellipse(578, 858, 50, 27, C("ff8a4c"), .45)
    ellipse(596, 870, 34, 14, C("e06a2e"), .45)

    # ---- suit body ----
    outlined_ellipse(365, 655, 192, 178, C("f7fafc"), 6, rot=-.16)
    ellipse(430, 735, 140, 105, C("dbe7f0"), -.16)             # shade
    ellipse(300, 580, 120, 95, C("ffffff"), -.16)              # light
    arc(365, 655, 192, math.pi * .15, math.pi * .85, 5, OUT, ry=178)
    # belly panel + chest stripe + patch + buttons
    ellipse(385, 700, 105, 92, C("eef4f9"), -.1)
    polyline(bez((235, 600), (370, 545), (505, 610)), 30, C("ff8a4c"))
    polyline(bez((235, 618), (370, 563), (505, 628)), 7, C("ffd166"))
    circle(292, 592, 40, OUT)
    circle(292, 592, 34, C("1d4e89"))
    poly([(292, 569), (304, 599), (280, 599)], C("ffffff"))   # rocket
    circle(292, 587, 6, C("57c8f2"))
    poly([(280, 599), (270, 611), (282, 609)], C("ff6b5e"))
    poly([(304, 599), (314, 611), (302, 609)], C("ff6b5e"))
    poly([(286, 601), (298, 601), (292, 617)], C("ffd166"))
    for sx, sy in ((268, 573), (316, 577), (272, 607)):
        circle(sx, sy, 3.5, C("ffe9b8"))
    for i, col in enumerate(("ff6b5e", "57c8f2", "6ee7a0")):
        circle(352 + i * 40, 660, 13, C(col))
        circle(348 + i * 40, 656, 4, C("ffffff"), alpha=.85)
    rrect(288, 700, 92, 16, 8, C("b9cbdd"))
    polyline(bez((400, 640), (415, 710), (405, 775)), 6, C("b9cbdd"))
    # belt
    polyline(bez((215, 760), (370, 805), (520, 750)), 20, C("33566e"))
    rrect(348, 768, 46, 30, 8, C("ffd166"))

    # tail nub peeking left
    outlined_ellipse(182, 720, 42, 34, C("f59a4e"), 5, rot=.5)
    ellipse(168, 732, 24, 18, C("fff3e2"), .5)

    # ---- left arm reaching across toward the cup ----
    line((250, 655), (400, 752), 66, OUT)
    line((250, 655), (400, 752), 53, C("f4f7fa"))
    line((400, 752), (500, 720), 62, OUT)
    line((400, 752), (500, 720), 49, C("eef4f9"))
    line((468, 732), (492, 724), 54, C("ff8a4c"))
    ellipse(528, 718, 34, 30, OUT, -.3)                        # paw
    ellipse(528, 718, 27, 23, C("f59a4e"), -.3)
    for dx, dy in ((-14, -16), (2, -22), (16, -14)):
        circle(528 + dx, 718 + dy, 11, OUT)
        circle(528 + dx, 718 + dy, 8, C("f7ab63"))

    # ---- ears (behind head) ----
    for pts, inner in (
            ([(238, 300), (196, 118), (252, 108), (348, 222)], [(248, 262), (228, 150), (258, 148), (316, 224)]),
            ([(438, 238), (512, 96), (562, 122), (538, 300)], [(462, 232), (512, 136), (536, 152), (518, 262)])):
        poly(pts, OUT)
        cx = sum(p[0] for p in pts) / 4
        cy = sum(p[1] for p in pts) / 4
        poly([(cx + (x - cx) * .93, cy + (y - cy) * .93) for x, y in pts], C("f08a3c"))
        poly(inner, C("ffb3a0"))
        poly([(cx + (x - cx) * .55, cy + (y - cy) * .55) for x, y in inner], C("ff8f7d"))

    # ---- head ----
    outlined_ellipse(365, 378, 172, 152, C("f59a4e"), 6, rot=-.06)
    ellipse(300, 300, 110, 80, C("f7ab63"), -.3)               # light
    ellipse(365, 330, 52, 105, C("fff3e2"), -.06)              # white blaze
    ellipse(408, 452, 102, 74, C("fff6ea"), -.08)              # muzzle
    ellipse(262, 458, 48, 40, C("f6a259"), alpha=.55)          # soft cheek shade
    # cheeks
    ellipse(262, 428, 30, 18, C("ff9d8a"), alpha=.75)
    ellipse(492, 408, 26, 16, C("ff9d8a"), alpha=.75)
    # closed happy eyes (arcs) + brows
    arc(300, 378, 30, math.pi * 1.08, math.pi * 1.92, 11, OUT)
    arc(438, 362, 30, math.pi * 1.08, math.pi * 1.92, 11, OUT)
    arc(300, 338, 26, math.pi * 1.15, math.pi * 1.8, 7, C("c96a28"))
    arc(438, 322, 26, math.pi * 1.15, math.pi * 1.8, 7, C("c96a28"))
    # nose + open grin + tongue
    outlined_ellipse(468, 424, 30, 22, C("33272a"), 4, rot=-.15)
    ellipse(458, 416, 10, 6, C("ffffff"), -.4, alpha=.85)
    poly(bez((398, 462), (448, 512), (502, 452)) + bez((502, 452), (452, 478), (398, 462))[::-1],
         C("7a2e2e"))
    ellipse(452, 496, 34, 28, C("ff7d9c"), .25)                # tongue
    ellipse(452, 500, 20, 13, C("ff9db4"), .25)
    line((452, 478), (456, 504), 4, C("e05a7d"))
    arc(398, 462, 34, math.pi * .1, math.pi * .75, 8, OUT, ry=26)
    # forehead tuft
    for pts in ([(330, 238), (352, 196), (368, 240)], [(362, 236), (392, 198), (398, 242)]):
        poly(pts, C("f08a3c"))

    # noodle strand wrapped around left ear
    polyline(wave((196, 196), (300, 150), 16, 1.6), 11, C("d99a2b"))
    polyline(wave((196, 196), (300, 150), 16, 1.6), 7, C("ffd166"))
    polyline(wave((300, 150), (352, 232), 13, 1.2, 1.0), 11, C("d99a2b"))
    polyline(wave((300, 150), (352, 232), 13, 1.2, 1.0), 7, C("ffd166"))

    # ---- bubble helmet over head ----
    hx, hy, hr = 368, 362, 212
    circle(hx, hy, hr, C("bfe9ff"), alpha=.13)
    arc(hx, hy, hr, 0, 2 * math.pi, 7, C("dff4ff"), alpha=.9)
    arc(hx, hy, hr - 9, math.pi * 1.02, math.pi * 1.62, 15, C("ffffff"), alpha=.55)
    arc(hx, hy, hr - 30, math.pi * 1.12, math.pi * 1.42, 8, C("ffffff"), alpha=.4)
    arc(hx, hy, hr - 12, math.pi * -.12, math.pi * .3, 9, C("ffffff"), alpha=.3)
    ellipse(hx - 128, hy - 138, 52, 20, C("ffffff"), -.7, alpha=.5)
    # neck ring
    ellipse(368, 552, 128, 34, OUT)
    ellipse(368, 548, 122, 29, C("c8d8e6"))
    ellipse(368, 542, 122, 24, C("eef4f9"))
    for i in range(7):
        circle(272 + i * 32, 550, 6, C("8fa9bd"))

    # ---- ramen cup (floating, tilted) ----
    cupx, cupy = 668, 690
    # steam heart above cup
    heart = []
    for i in range(61):
        t = i / 60 * 2 * math.pi
        heart.append((742 + 34 * 16 * math.sin(t) ** 3 / 16,
                      528 - 34 * (13 * math.cos(t) - 5 * math.cos(2 * t)
                                  - 2 * math.cos(3 * t) - math.cos(4 * t)) / 16))
    polyline(heart + [heart[0]], 12, C("ffffff"), alpha=.75)
    polyline(wave((618, 600), (600, 528), 13, 1.4), 8, C("ffffff"), alpha=.55)
    polyline(wave((668, 596), (656, 516), 13, 1.4, 2.0), 8, C("ffffff"), alpha=.45)
    # cup body
    body = [(cupx - 98, cupy - 52), (cupx + 98, cupy - 66),
            (cupx + 72, cupy + 92), (cupx - 66, cupy + 98)]
    poly(body, OUT)
    cxm = sum(p[0] for p in body) / 4
    cym = sum(p[1] for p in body) / 4
    poly([(cxm + (x - cxm) * .94, cym + (y - cym) * .95) for x, y in body], C("fff6ea"))
    band = [(cupx - 92, cupy - 6), (cupx + 93, cupy - 20),
            (cupx + 86, cupy + 34), (cupx - 84, cupy + 44)]
    poly(band, C("e83e35"))
    for i in range(5):                                          # band pattern dots
        circle(cupx - 62 + i * 32, cupy + 12 - i * 2, 8, C("ffd166"))
    circle(cupx, cupy + 68, 21, C("e83e35"))                    # logo disc
    polyline(wave((cupx - 13, cupy + 68), (cupx + 13, cupy + 68), 5, 1.5), 5, C("ffffff"))
    # peeled lid flapping
    poly([(cupx + 60, cupy - 64), (cupx + 150, cupy - 118),
          (cupx + 168, cupy - 84), (cupx + 92, cupy - 44)], OUT)
    poly([(cupx + 66, cupy - 62), (cupx + 146, cupy - 110),
          (cupx + 160, cupy - 86), (cupx + 94, cupy - 48)], C("ffd166"))
    poly([(cupx + 92, cupy - 58), (cupx + 140, cupy - 96),
          (cupx + 150, cupy - 84), (cupx + 104, cupy - 52)], C("e83e35"))
    # broth surface + noodles in cup
    ellipse(cupx, cupy - 58, 100, 30, OUT, -.07)
    ellipse(cupx, cupy - 58, 93, 25, C("f2a541"), -.07)
    ellipse(cupx, cupy - 60, 82, 20, C("ffc46b"), -.07)
    for (ox, oy, ph) in ((-45, -62, 0), (0, -56, 2), (42, -64, 4)):
        polyline(wave((cupx + ox - 30, cupy + oy), (cupx + ox + 30, cupy + oy), 6, 2, ph),
                 7, C("ffe08a"))
    for ox, oy in ((-58, -52), (18, -70), (60, -50)):
        circle(cupx + ox, cupy + oy, 7, C("57bd6b"))
        circle(cupx + ox, cupy + oy, 3.5, C("dff5d8"))

    # ---- right arm + paw holding chopsticks ----
    line((505, 615), (592, 548), 78, OUT)
    line((505, 615), (592, 548), 64, C("f4f7fa"))
    ellipse(608, 536, 36, 32, OUT, -.4)
    ellipse(608, 536, 29, 25, C("f59a4e"), -.4)
    # chopsticks from paw up-left to noodle bundle
    for (tx, ty) in ((500, 438), (526, 466)):
        line((652, 508), (tx, ty), 16, C("6e421c"))
        line((652, 508), (tx, ty), 9, C("b57a38"))
    for dx, dy in ((-16, -18), (0, -25), (15, -16)):           # toes over sticks
        circle(608 + dx, 536 + dy, 12, OUT)
        circle(608 + dx, 536 + dy, 9, C("f7ab63"))

    # ---- noodles: slurp strand mouth->sticks, hanging bundle sticks->cup ----
    for off, ph, wdt in ((-9, 0.0, 12), (0, 1.7, 13), (9, 3.4, 12)):
        pts = wave((492, 466 + off), (522, 460 + off), 10, 1.1, ph)
        polyline(pts, wdt, C("d99a2b"))
        polyline(pts, wdt - 4, C("ffd166"))
    for i, (sx, exx, ph) in enumerate(((508, 612, 0.0), (522, 652, 1.6),
                                       (534, 690, 3.1), (516, 592, 4.4))):
        pts = wave((sx, 452 + i * 6), (exx, 630), 15, 2.4, ph)
        polyline(pts, 11, C("d99a2b"))
        polyline(pts, 7, C("ffd166"))
    # one escaped strand looping in air
    pts = bez((560, 420), (640, 350), (700, 430)) + bez((700, 430), (640, 480), (585, 455))[1:]
    polyline(pts, 11, C("d99a2b"))
    polyline(pts, 7, C("ffe08a"))

    # ---- escaped toppings spiralling ----
    # halved egg
    outlined_ellipse(118, 430, 34, 43, C("fffaf0"), 5, rot=.5)
    circle(124, 436, 18, C("ff9f2e"))
    circle(118, 429, 6, C("ffc46b"))
    # narutomaki
    circle(102, 292, 30, OUT)
    circle(102, 292, 25, C("fffaf0"))
    spiral = [(102 + (3 + i * .36) * math.cos(i * .55),
               292 + (3 + i * .36) * math.sin(i * .55)) for i in range(46)]
    polyline(spiral, 5.5, C("ff8fab"))
    # green onion rings + broth droplets + sparkles
    for (x, y, r) in ((215, 520, 13), (845, 760, 12), (600, 300, 11), (120, 620, 12)):
        circle(x, y, r, C("57bd6b"))
        circle(x, y, r * .55, C("dff5d8"))
    for (x, y, r) in ((575, 640, 15), (760, 600, 12), (500, 350, 11),
                      (180, 480, 12), (820, 470, 10), (640, 815, 13), (300, 140, 10)):
        circle(x, y, r, C("f2a541"))
        circle(x - r * .35, y - r * .35, r * .38, C("ffe1a8"))
    for sx, sy in ((150, 160), (880, 700), (520, 210), (90, 880)):
        polyline([(sx - 14, sy), (sx + 14, sy)], 4, C("ffe9b8"), alpha=.9)
        polyline([(sx, sy - 14), (sx, sy + 14)], 4, C("ffe9b8"), alpha=.9)
    # motion arcs around corgi + cup
    arc(365, 560, 300, math.pi * .72, math.pi * 1.02, 6, C("9fd8f2"), ry=330, alpha=.55)
    arc(668, 690, 150, math.pi * -.25, math.pi * .28, 6, C("9fd8f2"), ry=140, alpha=.55)
    arc(668, 690, 178, math.pi * .95, math.pi * 1.35, 6, C("9fd8f2"), ry=165, alpha=.4)
    # vignette corners
    for r, a in ((980, .10), (900, .12)):
        ellipse(512, 512, r, r, C("04101f"), alpha=0)  # placeholder no-op


def downsample():
    out = bytearray(W * H * 3)
    stride = CW * 3
    for y in range(H):
        r0 = (2 * y) * stride
        r1 = r0 + stride
        o = y * W * 3
        row0, row1 = buf[r0:r0 + stride], buf[r1:r1 + stride]
        for x in range(W):
            i, j = x * 6, o + x * 3
            out[j] = (row0[i] + row0[i + 3] + row1[i] + row1[i + 3]) >> 2
            out[j + 1] = (row0[i + 1] + row0[i + 4] + row1[i + 1] + row1[i + 4]) >> 2
            out[j + 2] = (row0[i + 2] + row0[i + 5] + row1[i + 2] + row1[i + 5]) >> 2
    return out


def write_png(path, pixels):
    raw = bytearray()
    for y in range(H):
        raw.append(0)
        raw += pixels[y * W * 3:(y + 1) * W * 3]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(png)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or os.environ.get("OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    for name in os.listdir(out_dir):          # clear contents only, never the dir
        p = os.path.join(out_dir, name)
        if os.path.isfile(p):
            os.remove(p)
    draw()
    write_png(os.path.join(out_dir, "entry.png"), downsample())


if __name__ == "__main__":
    main()
