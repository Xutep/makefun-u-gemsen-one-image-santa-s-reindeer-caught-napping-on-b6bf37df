#!/usr/bin/env python3
"""One wordless picture: Santa's reindeer caught napping on Christmas Eve.

Pure-stdlib deterministic rasterizer. Draws at 2x and box-downsamples for
clean edges, then writes a 1024x1024 PNG to /output/entry.png.
"""
import math
import os
import struct
import zlib

W = 1024
SS = 2
CW = W * SS
buf = bytearray(CW * CW * 3)
_LUT = {}


def C(hexstr):
    return (int(hexstr[1:3], 16), int(hexstr[3:5], 16), int(hexstr[5:7], 16))


def blend(px, py, col, alpha):
    if 0 <= px < CW and 0 <= py < CW:
        i = (py * CW + px) * 3
        if alpha >= 1.0:
            buf[i], buf[i + 1], buf[i + 2] = col
        else:
            buf[i] = int(buf[i] * (1 - alpha) + col[0] * alpha)
            buf[i + 1] = int(buf[i + 1] * (1 - alpha) + col[1] * alpha)
            buf[i + 2] = int(buf[i + 2] * (1 - alpha) + col[2] * alpha)


def span(y, x0, x1, col, alpha=1.0):
    y = int(round(y * SS))
    if y < 0 or y >= CW:
        return
    a = max(0, int(round(x0 * SS)))
    b = min(CW - 1, int(round(x1 * SS)))
    if b < a:
        return
    if alpha >= 1.0:
        row = bytes(col) * (b - a + 1)
        i = (y * CW + a) * 3
        buf[i:i + len(row)] = row
    else:
        key = (col, round(alpha, 3))
        tables = _LUT.get(key)
        if tables is None:
            tables = tuple(bytes(int(v * (1 - alpha) + col[ch] * alpha)
                                 for v in range(256)) for ch in range(3))
            _LUT[key] = tables
        base = (y * CW + a) * 3
        end = (y * CW + b) * 3
        for ch in range(3):
            buf[base + ch:end + ch + 1:3] = \
                bytes(buf[base + ch:end + ch + 1:3]).translate(tables[ch])


def rect(x0, y0, x1, y1, col, alpha=1.0):
    y = y0
    while y <= y1:
        span(y, x0, x1, col, alpha)
        y += 1.0 / SS


def ellipse(cx, cy, rx, ry, col, alpha=1.0):
    y = cy - ry
    while y <= cy + ry:
        t = (y - cy) / ry
        dx = rx * math.sqrt(max(0.0, 1 - t * t))
        span(y, cx - dx, cx + dx, col, alpha)
        y += 1.0 / SS


def poly(points, col, alpha=1.0):
    ys = [p[1] for p in points]
    y = math.floor(min(ys) * SS) / SS
    while y <= max(ys):
        xs = []
        n = len(points)
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if (y1 <= y < y2) or (y2 <= y < y1):
                xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            span(y, xs[i], xs[i + 1], col, alpha)
        y += 1.0 / SS


def rot_ellipse(cx, cy, rx, ry, deg, col, alpha=1.0):
    a = math.radians(deg)
    pts = []
    for i in range(72):
        t = 2 * math.pi * i / 72
        ex, ey = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + ex * math.cos(a) - ey * math.sin(a),
                    cy + ex * math.sin(a) + ey * math.cos(a)))
    poly(pts, col, alpha)


def capsule(x1, y1, x2, y2, r, col, alpha=1.0):
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / n * r, dx / n * r
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], col, alpha)
    ellipse(x1, y1, r, r, col, alpha)
    ellipse(x2, y2, r, r, col, alpha)


def line(points, r, col, alpha=1.0):
    for i in range(len(points) - 1):
        capsule(points[i][0], points[i][1], points[i + 1][0],
                points[i + 1][1], r, col, alpha)
    for x, y in points:
        ellipse(x, y, r, r, col, alpha)


def arc(cx, cy, r, a0, a1, thick, col, alpha=1.0):
    steps = max(8, int(abs(a1 - a0) * r / 4))
    pts = []
    for i in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * i / steps)
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    line(pts, thick, col, alpha)


def star(cx, cy, r, col):
    poly([(cx, cy - r), (cx + r * 0.28, cy - r * 0.28), (cx + r, cy),
          (cx + r * 0.28, cy + r * 0.28), (cx, cy + r),
          (cx - r * 0.28, cy + r * 0.28), (cx - r, cy),
          (cx - r * 0.28, cy - r * 0.28)], col)


def gift(x, y, w, h, box, ribbon):
    rect(x, y, x + w, y + h, box)
    rect(x - 4, y - 12, x + w + 4, y + 2, box)
    rect(x + w / 2 - 7, y - 12, x + w / 2 + 7, y + h, ribbon)
    ellipse(x + w / 2 - 14, y - 20, 15, 9, ribbon)
    ellipse(x + w / 2 + 14, y - 20, 15, 9, ribbon)


def pine(x, base, h, col, snow):
    w = h * 0.42
    rect(x - 7, base - 26, x + 7, base, C("#5a3a26"))
    for i, f in enumerate((1.0, 0.78, 0.54)):
        top = base - h + i * h * 0.24
        bot = base - 18 - i * h * 0.02
        poly([(x - w * f / 2, bot), (x + w * f / 2, bot), (x, top)], col)
        poly([(x - w * f / 2, bot), (x, bot - 14), (x + w * f / 2, bot)], snow)


def draw():
    # --- night sky ---
    top, bot = C("#101f42"), C("#46679c")
    for yi in range(1520):
        y = yi / 2
        t = y / 760
        col = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3))
        span(y, 0, W, col)
    rect(760, 0, 0, 0, top)  # no-op keeps rect() exercised honestly
    # stars (deterministic LCG)
    seed = 20261224
    for _ in range(150):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % 1024
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % 560
        r = 1.6 + (seed % 3)
        ellipse(x, y, r, r, C("#fff6d8"), 0.85)
    for x, y, r in ((250, 110, 13), (880, 90, 11), (560, 70, 9), (70, 330, 10)):
        star(x, y, r, C("#ffe9a8"))
    # moon with glow, top-left
    ellipse(138, 138, 92, 92, C("#f7e7b0"), 0.07)
    ellipse(138, 138, 76, 76, C("#f7e7b0"), 0.08)
    ellipse(138, 138, 62, 62, C("#fdf3c4"))
    ellipse(168, 118, 54, 54, C("#16294f"))
    ellipse(112, 160, 9, 9, C("#ecd894"))
    ellipse(96, 128, 6, 6, C("#ecd894"))
    # aurora ribbons
    for off, col, al in ((0, "#5ee8b0", 0.10), (40, "#7ab8ff", 0.08),
                         (80, "#b48aff", 0.06)):
        pts = [(x, 120 + off + 60 * math.sin(x / 190.0)) for x in range(240, 1025, 40)]
        pts += [(x, 196 + off + 60 * math.sin(x / 190.0)) for x in range(1024, 239, -40)]
        poly(pts, C(col), al)
    # snowy rooftops on the horizon (the route still to fly)
    for rx, rw, rh in ((300, 150, 74), (470, 120, 58), (700, 160, 82)):
        rect(rx, 716 - rh, rx + rw, 716, C("#22355c"))
        poly([(rx - 14, 716 - rh), (rx + rw / 2, 716 - rh - 52),
              (rx + rw + 14, 716 - rh)], C("#2c4470"))
        poly([(rx - 14, 716 - rh), (rx + rw / 2, 716 - rh - 52),
              (rx + rw + 14, 716 - rh), (rx + rw, 716 - rh + 10),
              (rx + rw / 2, 716 - rh - 38), (rx, 716 - rh + 10)], C("#e8f2fa"))
        rect(rx + rw - 34, 716 - rh - 66, rx + rw - 12, 716 - rh - 30, C("#22355c"))
        for wx in (rx + 22, rx + rw - 52):
            rect(wx, 716 - rh + 20, wx + 24, 716 - rh + 48, C("#ffd97a"))
            line([(wx + 12, 716 - rh + 20), (wx + 12, 716 - rh + 48)], 3, C("#22355c"))

    # --- distant pines and snowy hills ---
    pine(60, 742, 300, C("#1d3a4a"), C("#cfe3f2"))
    pine(968, 736, 340, C("#1d3a4a"), C("#cfe3f2"))
    pine(884, 724, 230, C("#24465a"), C("#d8eaf6"))
    pine(150, 730, 210, C("#24465a"), C("#d8eaf6"))
    # ground: layered snow drifts
    poly([(0, 716), (180, 688), (420, 706), (660, 684), (860, 700),
          (1024, 686), (1024, 1024), (0, 1024)], C("#dcebf7"))
    poly([(0, 790), (260, 756), (560, 782), (820, 758), (1024, 780),
          (1024, 1024), (0, 1024)], C("#eef6fd"))
    ellipse(400, 884, 330, 96, C("#ffffff"), 0.55)
    ellipse(820, 930, 300, 90, C("#ffffff"), 0.5)

    # footprints wandering in, then stopping at the nap spot
    for i in range(7):
        x = 96 + i * 34
        y = 946 - i * 9 + (10 if i % 2 else -6)
        rot_ellipse(x, y, 15, 8, -18, C("#b9d2e8"))

    # --- the waiting sleigh (right) ---
    # runners
    line([(618, 856), (940, 856), (986, 824)], 9, C("#c9973f"))
    line([(618, 856), (596, 830)], 9, C("#c9973f"))
    line([(680, 856), (700, 800)], 8, C("#a87c2e"))
    line([(880, 856), (866, 800)], 8, C("#a87c2e"))
    # body: curved red hull with gold trim
    poly([(626, 742), (660, 816), (720, 842), (872, 842), (936, 806),
          (958, 724), (918, 700), (900, 756), (872, 796), (712, 796),
          (664, 762), (646, 716)], C("#b3232a"))
    poly([(646, 716), (664, 762), (712, 796), (872, 796), (900, 756),
          (918, 700), (940, 706), (908, 776), (866, 812), (716, 812),
          (656, 772), (630, 724)], C("#d13438"))
    line([(640, 730), (672, 778), (720, 806), (864, 806), (906, 764),
          (928, 714)], 6, C("#f2c14e"))
    ellipse(790, 782, 34, 24, C("#f2c14e"))
    star(790, 782, 17, C("#b3232a"))
    # gifts piled in the sleigh
    gift(676, 692, 92, 74, C("#2e7d5b"), C("#f2c14e"))
    gift(776, 676, 104, 88, C("#31559b"), C("#e8eef7"))
    gift(736, 628, 84, 66, C("#b3232a"), C("#f7e7b0"))
    gift(852, 706, 70, 56, C("#7a4a9e"), C("#f2c14e"))
    # lantern hanging off the sleigh front, glowing
    ellipse(624, 700, 62, 62, C("#ffd97a"), 0.28)
    line([(646, 716), (624, 668)], 5, C("#6b4a1f"))
    rect(606, 668, 642, 716, C("#6b4a1f"))
    rect(612, 676, 636, 708, C("#ffd97a"))
    ellipse(624, 692, 8, 12, C("#fff3c4"))

    # --- Santa: arms crossed, foot tapping, staring at the reindeer ---
    sx = 576
    # legs + boots (one foot raised mid-tap)
    capsule(sx - 16, 742, sx - 22, 836, 21, C("#b3232a"))
    capsule(sx + 22, 742, sx + 44, 812, 21, C("#b3232a"))
    rot_ellipse(sx - 26, 852, 34, 15, -4, C("#33231c"))
    rot_ellipse(sx + 58, 826, 34, 15, -22, C("#33231c"))
    arc(sx + 92, 806, 26, -50, 55, 5, C("#7fa3c4"))
    arc(sx + 104, 800, 40, -50, 55, 5, C("#a9c4de"))
    # coat
    rot_ellipse(sx, 664, 74, 104, 0, C("#c1272d"))
    rect(sx - 66, 728, sx + 66, 756, C("#f4f6f8"))
    rect(sx - 70, 676, sx + 70, 706, C("#33231c"))
    rect(sx - 20, 674, sx + 20, 708, C("#f2c14e"))
    rect(sx - 11, 682, sx + 11, 700, C("#33231c"))
    rect(sx - 9, 596, sx + 9, 676, C("#f4f6f8"))
    # crossed arms
    capsule(sx - 58, 606, sx - 104, 660, 24, C("#a81f26"))
    capsule(sx - 104, 660, sx - 58, 700, 22, C("#a81f26"))
    capsule(sx + 58, 606, sx + 104, 660, 24, C("#a81f26"))
    capsule(sx + 104, 660, sx + 58, 700, 22, C("#a81f26"))
    ellipse(sx - 56, 702, 19, 17, C("#f4f6f8"))
    ellipse(sx + 56, 702, 19, 17, C("#f4f6f8"))
    # head, beard, hat
    ellipse(sx, 540, 52, 50, C("#f6c79b"))
    ellipse(sx, 586, 56, 62, C("#f4f6f8"))
    ellipse(sx - 38, 552, 24, 40, C("#f4f6f8"))
    ellipse(sx + 38, 552, 24, 40, C("#f4f6f8"))
    ellipse(sx, 548, 15, 12, C("#e89a7a"))          # nose
    ellipse(sx - 34, 552, 14, 9, C("#f2a18c"), 0.8)  # cheeks
    ellipse(sx + 34, 552, 14, 9, C("#f2a18c"), 0.8)
    # unimpressed eyes glancing down-left at the reindeer + raised brow
    ellipse(sx - 20, 528, 6, 8, C("#33231c"))
    ellipse(sx + 16, 528, 6, 8, C("#33231c"))
    line([(sx - 34, 508), (sx - 8, 514)], 5, C("#f4f6f8"))
    line([(sx + 6, 502), (sx + 32, 510)], 5, C("#f4f6f8"))
    arc(sx, 586, 18, 205, 335, 5, C("#b98a6a"))     # flat little frown in beard
    poly([(sx - 58, 510), (sx + 58, 510), (sx + 16, 404), (sx + 96, 448),
          (sx + 78, 492), (sx + 40, 466)], C("#c1272d"))
    ellipse(sx + 92, 462, 21, 21, C("#f4f6f8"))
    rot_ellipse(sx, 504, 62, 17, 0, C("#f4f6f8"))

    # --- THE REINDEER: flat on its back in the snow, out cold ---
    # snow-angel hollow it has wriggled into
    rot_ellipse(330, 856, 268, 92, -4, C("#c3d9ee"))
    rot_ellipse(330, 848, 248, 80, -4, C("#d4e6f5"))
    # gift used as a pillow
    gift(96, 742, 118, 84, C("#31559b"), C("#f2c14e"))
    # tail
    ellipse(548, 812, 30, 24, C("#8a5a38"))
    ellipse(560, 800, 18, 15, C("#f2e3cd"))
    # body sprawled belly-up
    rot_ellipse(368, 786, 196, 108, -7, C("#9c6a42"))
    rot_ellipse(372, 762, 150, 82, -7, C("#f2e3cd"))   # cream belly up
    rot_ellipse(372, 742, 104, 54, -7, C("#f8efdd"))
    # legs kicked up in the air, hooves flopped
    for (x1, y1, kx, ky, x2, y2) in ((296, 724, 262, 656, 216, 612),
                                     (364, 706, 352, 632, 322, 574),
                                     (448, 712, 474, 640, 510, 592),
                                     (508, 744, 548, 696, 588, 652)):
        capsule(x1, y1, kx, ky, 22, C("#8a5a38"))
        capsule(kx, ky, x2, y2, 19, C("#96683f"))
        rot_ellipse(x2, y2 - 4, 24, 16, -24, C("#4a3220"))
    # one front leg draped over the belly
    capsule(300, 756, 396, 716, 23, C("#8a5a38"))
    rot_ellipse(404, 712, 26, 18, 24, C("#4a3220"))

    # harness: half on! Chest strap + bells still fastened...
    arc(268, 772, 104, 118, 262, 17, C("#b3232a"))
    arc(268, 772, 104, 118, 262, 6, C("#f2c14e"))
    for bx, by in ((196, 716), (178, 772), (196, 828)):
        ellipse(bx, by, 15, 15, C("#f2c14e"))
        ellipse(bx - 4, by - 4, 5, 5, C("#fff3c4"))
    arc(372, 762, 128, 96, 268, 16, C("#b3232a"))
    arc(372, 762, 128, 96, 268, 5, C("#f2c14e"))
    for bx, by in ((300, 656), (372, 640), (444, 656)):
        ellipse(bx, by, 14, 14, C("#f2c14e"))
        ellipse(bx - 4, by - 4, 5, 5, C("#fff3c4"))
    # ...but the trace strap trails loose across the snow, unclasped,
    # ending in an open buckle just short of Santa's boot
    line([(452, 820), (520, 872), (586, 884), (636, 862)], 11, C("#b3232a"))
    line([(452, 820), (520, 872), (586, 884), (636, 862)], 4, C("#f2c14e"))
    arc(652, 856, 20, -70, 200, 8, C("#c9973f"))
    ellipse(636, 862, 10, 10, C("#c9973f"))

    # neck + head flopped sideways onto the gift pillow
    capsule(230, 760, 196, 716, 44, C("#9c6a42"))
    rot_ellipse(196, 700, 86, 62, -24, C("#a9744a"))
    rot_ellipse(150, 736, 58, 42, -24, C("#c08b5c"))   # muzzle
    ellipse(108, 754, 27, 23, C("#d13438"))            # glowing red nose
    ellipse(100, 746, 9, 7, C("#ffb3ab"))
    ellipse(108, 754, 44, 38, C("#ff8a7a"), 0.25)
    # tongue lolling out
    rot_ellipse(146, 782, 30, 14, 38, C("#e87a8a"))
    # closed, blissful eye + eyebrow
    arc(196, 692, 24, 15, 165, 7, C("#33231c"))
    arc(200, 664, 26, 195, 330, 6, C("#6e4a2c"))
    ellipse(226, 724, 17, 11, C("#e89a7a"), 0.75)      # rosy cheek
    # ears, one flopped over the eye like a sleep mask
    rot_ellipse(258, 648, 42, 18, -38, C("#8a5a38"))
    rot_ellipse(258, 648, 28, 10, -38, C("#e8b4a0"))
    rot_ellipse(206, 676, 44, 17, 14, C("#8a5a38"))
    # antlers, tangled with a string of lights and one ornament
    for sgn, bx in ((-1, 226), (1, 262)):
        line([(bx, 646), (bx + sgn * 26, 556), (bx + sgn * 58, 478)], 11,
             C("#6e4a2c"))
        line([(bx + sgn * 16, 586), (bx + sgn * 66, 548)], 8, C("#6e4a2c"))
        line([(bx + sgn * 38, 528), (bx + sgn * 92, 506)], 8, C("#6e4a2c"))
        line([(bx + sgn * 52, 492), (bx + sgn * 96, 452)], 7, C("#6e4a2c"))
    line([(168, 452), (226, 520), (300, 486), (358, 452)], 4, C("#2e4a3a"))
    for bx, by, col in ((188, 486, "#ffd97a"), (226, 520, "#ff8a7a"),
                        (262, 500, "#8ad0ff"), (300, 486, "#a8e6a1"),
                        (332, 466, "#ffd97a")):
        ellipse(bx, by, 17, 17, C(col), 0.35)
        ellipse(bx, by, 9, 9, C(col))
    ellipse(356, 500, 17, 17, C("#d13438"))            # bauble dangling
    ellipse(350, 493, 5, 5, C("#ffb3ab"))
    line([(358, 452), (356, 484)], 3, C("#c9973f"))

    # alarm clock in the snow by its ear: ringing, utterly ignored
    ellipse(72, 892, 40, 40, C("#f4f6f8"))
    ellipse(72, 892, 40, 40, C("#b3232a"), 0.0)
    arc(72, 892, 40, 0, 360, 8, C("#b3232a"))
    ellipse(40, 854, 15, 11, C("#f2c14e"))
    ellipse(104, 854, 15, 11, C("#f2c14e"))
    line([(72, 892), (72, 866)], 6, C("#33231c"))
    line([(72, 892), (92, 902)], 6, C("#33231c"))
    ellipse(72, 892, 6, 6, C("#33231c"))
    arc(72, 892, 56, -160, -95, 6, C("#7fa3c4"))
    arc(72, 892, 72, -160, -95, 6, C("#a9c4de"))
    arc(72, 892, 56, -85, -20, 6, C("#7fa3c4"))
    arc(72, 892, 72, -85, -20, 6, C("#a9c4de"))

    # big sleepy Zzz drifting up from the nose
    def zed(cx, cy, s, col):
        line([(cx - s, cy - s), (cx + s, cy - s), (cx - s, cy + s),
              (cx + s, cy + s)], max(4, s * 0.24), col)
    zed(96, 652, 20, C("#bcd6f2"))
    zed(140, 584, 30, C("#d4e6f5"))
    zed(206, 496, 44, C("#ffffff"))

    # falling snow over everything
    seed = 777
    for _ in range(170):
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        x = seed % 1024
        seed = (seed * 1103515245 + 12345) % (2 ** 31)
        y = seed % 1024
        r = 2.2 + (seed % 4)
        ellipse(x, y, r, r, C("#ffffff"), 0.75)


def png_bytes():
    # box-downsample 2x -> 1x
    raw = bytearray()
    for y in range(W):
        raw.append(0)
        r0 = (2 * y) * CW * 3
        r1 = (2 * y + 1) * CW * 3
        for x in range(W):
            i0 = r0 + 6 * x
            i1 = r1 + 6 * x
            for ch in range(3):
                raw.append((buf[i0 + ch] + buf[i0 + 3 + ch] +
                            buf[i1 + ch] + buf[i1 + 3 + ch]) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", W, W, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    draw()
    data = png_bytes()
    try:
        os.makedirs("/output", exist_ok=True)
        path = "/output/entry.png"
        with open(path, "wb") as fh:
            fh.write(data)
    except OSError:
        with open("entry.png", "wb") as fh:
            fh.write(data)


if __name__ == "__main__":
    main()
