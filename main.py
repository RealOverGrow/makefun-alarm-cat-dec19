#!/usr/bin/env python3
"""World's Worst Alarm Clock: Wake the Cat.

A twin-bell alarm clock character rings its bells, blasts a megaphone and
sweats with effort beside a bed, while an orange tabby in earmuffs sleeps
blissfully through all of it, one paw draped over the clock's snooze button.
No text, letters or numbers anywhere in the picture.

Pure-stdlib procedural renderer (no PIL). Writes a 1024x1024 PNG to
$OUTPUT_DIR/entry.png (default /output) and asserts the file exists.
Any failure in the detailed render falls back to a simpler valid image.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2
OUT_DIR = os.environ.get("OUTPUT_DIR") or os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
OUT_PATH = os.path.join(OUT_DIR, "entry.png")

INK = (62, 40, 48)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


class Canvas:
    def __init__(self, w, h, ss):
        self.w, self.h, self.ss = w * ss, h * ss, ss
        self.px = bytearray(self.w * self.h * 3)

    def span(self, y, x0, x1, col):
        yy = int(round(y * self.ss))
        if yy < 0 or yy >= self.h:
            return
        a = max(0, int(round(x0 * self.ss)))
        b = min(self.w - 1, int(round(x1 * self.ss)))
        if b < a:
            return
        row = yy * self.w * 3
        self.px[row + a * 3:row + (b + 1) * 3] = bytes(col) * (b - a + 1)

    def rect(self, x0, y0, x1, y1, col, col2=None):
        y = y0
        while y <= y1:
            c = lerp(col, col2, (y - y0) / max(1, y1 - y0)) if col2 else col
            self.span(y, x0, x1, c)
            y += 1 / self.ss

    def poly(self, pts, col, col2=None):
        ys = [p[1] for p in pts]
        y0, y1 = min(ys), max(ys)
        y = y0
        n = len(pts)
        while y <= y1:
            xs = []
            for i in range(n):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % n]
                if (ay <= y < by) or (by <= y < ay):
                    xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
            xs.sort()
            c = lerp(col, col2, (y - y0) / max(1, y1 - y0)) if col2 else col
            for i in range(0, len(xs) - 1, 2):
                self.span(y, xs[i], xs[i + 1], c)
            y += 1 / self.ss

    def ellipse(self, cx, cy, rx, ry, col, col2=None, ang=0.0):
        pts = []
        ca, sa = math.cos(ang), math.sin(ang)
        for i in range(80):
            t = 2 * math.pi * i / 80
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        self.poly(pts, col, col2)

    def circle(self, cx, cy, r, col, col2=None):
        self.ellipse(cx, cy, r, r, col, col2)

    def ring(self, cx, cy, r, width, col, a0=0.0, a1=2 * math.pi):
        steps = max(12, int(abs(a1 - a0) * r / 3))
        for i in range(steps + 1):
            t = a0 + (a1 - a0) * i / steps
            self.circle(cx + r * math.cos(t), cy + r * math.sin(t), width / 2, col)

    def line(self, x0, y0, x1, y1, width, col):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(2, int(dist / 2))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, width / 2, col)

    def curve(self, pts, width, col):
        # Catmull-Rom through pts, stamped as a thick polyline.
        ext = [pts[0]] + list(pts) + [pts[-1]]
        prev = None
        for i in range(len(ext) - 3):
            p0, p1, p2, p3 = ext[i:i + 4]
            for j in range(21):
                t = j / 20
                x = 0.5 * ((2 * p1[0]) + (-p0[0] + p2[0]) * t +
                           (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t * t +
                           (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t ** 3)
                y = 0.5 * ((2 * p1[1]) + (-p0[1] + p2[1]) * t +
                           (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t * t +
                           (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t ** 3)
                if prev:
                    self.line(prev[0], prev[1], x, y, width, col)
                prev = (x, y)

    def grain(self, amount=7, seed=1234567):
        # Deterministic per-pixel grain: paper texture + honest PNG weight.
        s = seed
        px = self.px
        for i in range(0, len(px), 3):
            s = (s * 1103515245 + 12345) & 0x7FFFFFFF
            d = ((s >> 9) % (2 * amount + 1)) - amount
            px[i] = max(0, min(255, px[i] + d))
            px[i + 1] = max(0, min(255, px[i + 1] + d))
            px[i + 2] = max(0, min(255, px[i + 2] + d))

    def downsample(self):
        ss, w, h = self.ss, self.w // self.ss, self.h // self.ss
        out = bytearray(w * h * 3)
        src = self.px
        for y in range(h):
            for x in range(w):
                r = g = b = 0
                for dy in range(ss):
                    base = ((y * ss + dy) * self.w + x * ss) * 3
                    for dx in range(ss):
                        j = base + dx * 3
                        r += src[j]; g += src[j + 1]; b += src[j + 2]
                o = (y * w + x) * 3
                n = ss * ss
                out[o] = r // n; out[o + 1] = g // n; out[o + 2] = b // n
        return bytes(out)


def draw_room(c):
    # Dawn wall, warmer toward the window on the left.
    c.rect(0, 0, 1024, 760, (250, 205, 160), (238, 166, 140))
    for x in range(0, 1024, 64):  # wallpaper stripes
        c.rect(x, 0, x + 26, 760, (246, 196, 152))
    for gx in range(32, 1024, 64):  # wallpaper dot sprigs
        for gy in range(48, 740, 92):
            c.circle(gx, gy, 4, (232, 168, 132))
            c.circle(gx + 9, gy + 7, 3, (232, 168, 132))
    # Floor boards.
    c.rect(0, 760, 1024, 1024, (172, 112, 78), (138, 84, 56))
    for y in range(792, 1024, 44):
        c.line(0, y, 1024, y, 3, (118, 70, 46))
    for i, x in enumerate(range(60, 1024, 190)):
        c.line(x, 760 + (i % 3) * 44, x - 30, 1024, 3, (126, 76, 50))
    for i in range(46):  # wood grain strokes
        x = (i * 173) % 1000 + 10
        y = 778 + (i * 61) % 230
        c.curve([(x, y), (x + 42, y + 3), (x + 88, y - 2)], 2, (150, 94, 62))
    # Window with sunrise, top left.
    c.rect(58, 58, 392, 452, (112, 70, 58))
    c.rect(76, 76, 374, 434, (255, 190, 120), (255, 140, 110))
    c.circle(150, 392, 86, (255, 226, 150))          # sun, half risen
    c.circle(150, 392, 64, (255, 240, 180))
    for cx, cy, s in [(268, 150, 1.0), (318, 228, 0.7), (120, 130, 0.6)]:
        for dx, dy, r in [(-38, 6, 24), (0, -8, 32), (40, 8, 24)]:
            c.ellipse(cx + dx * s, cy + dy * s, r * s, r * 0.55 * s, (255, 214, 178))
    for bx, by in [(300, 120), (338, 96), (262, 84)]:  # distant birds, no letters
        c.ring(bx - 10, by, 11, 4, (150, 84, 84), math.pi * 1.08, math.pi * 1.92)
        c.ring(bx + 10, by, 11, 4, (150, 84, 84), math.pi * 1.08, math.pi * 1.92)
    c.poly([(76, 434), (190, 352), (300, 434)], (214, 120, 104))   # hills
    c.poly([(220, 434), (322, 368), (374, 434)], (196, 104, 96))
    c.rect(218, 76, 232, 434, (112, 70, 58))          # muntins
    c.rect(76, 246, 374, 260, (112, 70, 58))
    # Curtains, billowing as if the ringing shook them.
    for side, x0 in [(0, 44), (1, 356)]:
        pts = [(x0, 44), (x0 + 62, 44), (x0 + 48, 210), (x0 + 70, 330),
               (x0 + 40, 478), (x0 - 6, 478), (x0 + 14, 300), (x0 - 4, 170)]
        c.poly(pts, (196, 84, 96), (160, 62, 80))
        for k in range(4):
            c.curve([(x0 + 12 + k * 13, 60), (x0 + 8 + k * 13, 240),
                     (x0 + 16 + k * 10, 450)], 5, (168, 68, 84))
    c.line(30, 42, 420, 42, 10, (96, 60, 50))
    c.circle(28, 42, 13, (196, 150, 84)); c.circle(422, 42, 13, (196, 150, 84))
    # Tilted picture frame (shaken crooked): a tiny fish portrait, no words.
    c.poly([(742, 84), (946, 118), (922, 286), (718, 252)], (112, 70, 58))
    c.poly([(758, 102), (928, 132), (908, 268), (738, 238)], (214, 232, 226))
    c.ellipse(832, 188, 52, 26, (240, 150, 84), ang=0.16)
    c.poly([(878, 176), (908, 152), (904, 206)], (226, 124, 66))
    c.circle(800, 182, 6, INK)
    c.ring(782, 150, 9, 4, (140, 190, 196))
    c.ring(764, 128, 6, 3, (140, 190, 196))
    # Rug.
    c.ellipse(540, 948, 430, 86, (178, 92, 102))
    c.ellipse(540, 948, 372, 66, (206, 128, 124))
    c.ellipse(540, 948, 300, 48, (228, 168, 140))
    for i in range(28):
        t = i / 28 * 2 * math.pi
        c.circle(540 + 336 * math.cos(t), 948 + 57 * math.sin(t), 6, (246, 214, 170))


def draw_bed(c):
    # Headboard and mattress: the cat owns the right two-thirds.
    c.rect(430, 398, 992, 700, (128, 80, 62), (104, 62, 48))
    for x in range(462, 980, 74):
        c.rect(x, 424, x + 34, 688, (142, 92, 70))
    c.circle(448, 396, 24, (150, 98, 74)); c.circle(974, 396, 24, (150, 98, 74))
    c.ellipse(700, 742, 330, 46, (90, 52, 48))        # shadow under bed
    c.rect(96, 648, 986, 806, (250, 240, 222), (236, 220, 196))  # mattress
    c.rect(96, 786, 986, 830, (150, 96, 72))          # bed base
    for x in (140, 920):
        c.rect(x, 830, x + 30, 902, (118, 72, 54))
    # Pillow under the cat's head, dented by bliss.
    c.ellipse(782, 612, 196, 78, (255, 250, 238), (240, 228, 208))
    c.ellipse(782, 600, 168, 60, (255, 253, 246))
    for i in range(16):
        t = i / 16 * 2 * math.pi
        c.circle(782 + 182 * math.cos(t), 612 + 70 * math.sin(t), 5, (232, 214, 190))
    # Blanket: teal with stitched diamonds, rumpled over the cat's belly.
    c.poly([(96, 700), (520, 668), (986, 700), (986, 812), (96, 812)],
           (72, 150, 152), (52, 122, 128))
    c.curve([(96, 700), (330, 676), (620, 690), (986, 700)], 12, (96, 178, 178))
    for gx in range(150, 980, 86):
        for gy in (730, 776):
            c.poly([(gx, gy - 17), (gx + 24, gy), (gx, gy + 17), (gx - 24, gy)],
                   (246, 214, 150))
            c.circle(gx, gy, 5, (240, 150, 110))
    for i in range(20):  # blanket fold strokes
        x = 130 + i * 44
        c.curve([(x, 706), (x + 14, 750), (x + 4, 800)], 4, (58, 132, 136))
    # A few feathers shaken loose from the pillow, drifting.
    for fx, fy, a in [(560, 470, 0.5), (640, 398, -0.4), (452, 540, 0.9),
                      (700, 330, 0.2), (380, 430, -0.8)]:
        c.ellipse(fx, fy, 19, 7, (255, 252, 244), ang=a)
        c.line(fx - 17 * math.cos(a), fy - 17 * math.sin(a),
               fx + 19 * math.cos(a), fy + 19 * math.sin(a), 3, (226, 210, 188))


def draw_clock(c):
    cx, cy, r = 292, 516, 158
    # Sound arcs blasting right, toward the cat (drawn first, behind all).
    for rr, wdt, col in [(196, 13, (240, 120, 90)), (246, 11, (246, 156, 96)),
                         (296, 9, (250, 188, 110))]:
        c.ring(cx + 60, cy - 30, rr, wdt, col, -0.62, 0.52)
    for rr, col in [(70, (240, 120, 90)), (104, (246, 156, 96))]:
        c.ring(cx - 128, cy - 178, rr, 9, col, math.pi * 0.72, math.pi * 1.42)
        c.ring(cx + 128, cy - 178, rr, 9, col, math.pi * 1.58, math.pi * 2.28)
    # Legs and shoes, braced on the mattress, knees knocking.
    c.line(cx - 74, cy + 138, cx - 104, cy + 196, 24, (84, 56, 66))
    c.line(cx + 74, cy + 138, cx + 118, cy + 196, 24, (84, 56, 66))
    c.ellipse(cx - 118, cy + 206, 46, 20, (66, 44, 58))
    c.ellipse(cx + 134, cy + 206, 46, 20, (66, 44, 58))
    c.ellipse(cx - 128, cy + 198, 26, 10, (96, 66, 80))
    c.ellipse(cx + 124, cy + 198, 26, 10, (96, 66, 80))
    for sx in (cx - 168, cx + 196):  # knock lines by the shoes
        c.line(sx, cy + 176, sx - 16, cy + 150, 7, (196, 120, 96))
        c.line(sx, cy + 204, sx - 22, cy + 204, 7, (196, 120, 96))
    # Left arm flailing out with a cymbal it is also crashing.
    c.curve([(cx - 140, cy + 30), (cx - 216, cy + 6), (cx - 232, cy - 62)],
            26, (206, 72, 72))
    c.circle(cx - 234, cy - 70, 24, (255, 240, 220))
    c.ellipse(cx - 238, cy - 112, 58, 19, (244, 190, 92), ang=-0.45)
    c.ellipse(cx - 238, cy - 118, 41, 12, (252, 214, 130), ang=-0.45)
    c.circle(cx - 238, cy - 120, 12, (222, 160, 70))
    for i in range(5):  # cymbal spark lines
        t = -2.7 + i * 0.5
        c.line(cx - 238 + 68 * math.cos(t), cy - 112 + 38 * math.sin(t),
               cx - 238 + 92 * math.cos(t), cy - 112 + 54 * math.sin(t),
               6, (240, 170, 80))
    # Bells on top, with ghost copies mid-shake.
    for sgn in (-1, 1):
        bx, by = cx + sgn * 128, cy - 178
        c.line(cx + sgn * 84, cy - 128, bx, by + 26, 16, (120, 84, 70))
        for off, col in [(-16, (246, 204, 140)), (16, (246, 204, 140))]:
            c.ellipse(bx + sgn * off, by, 58, 44, col, ang=sgn * 0.55)
        c.ellipse(bx, by, 62, 46, (250, 198, 96), (232, 164, 66), ang=sgn * 0.55)
        c.ellipse(bx - sgn * 14, by - 16, 34, 18, (255, 226, 150), ang=sgn * 0.55)
        c.circle(bx + sgn * 40, by + 30, 13, (206, 140, 60))
    # Hammer between the bells, blurred mid-swing, and the snooze button.
    c.line(cx, cy - 150, cx - 44, cy - 212, 12, (120, 84, 70))
    c.circle(cx - 50, cy - 218, 17, (150, 104, 84))
    c.line(cx, cy - 150, cx + 44, cy - 212, 8, (196, 160, 140))
    c.rect(cx - 34, cy - 172, cx + 34, cy - 148, (120, 84, 70))
    c.ellipse(cx, cy - 174, 40, 15, (240, 120, 110))
    # Body: red rim, cream face. Dot markers only -- no numerals.
    c.circle(cx, cy, r + 14, (150, 44, 52))
    c.circle(cx, cy, r, (216, 72, 72), (188, 54, 60))
    c.circle(cx, cy, r - 30, (255, 246, 226), (250, 232, 202))
    for i in range(12):
        t = i / 12 * 2 * math.pi
        big = i % 3 == 0
        c.circle(cx + (r - 52) * math.cos(t), cy + (r - 52) * math.sin(t),
                 10 if big else 6, (150, 74, 66))
    # Hands near seven-ish, trembling double images.
    for off, col, wdt in [(7, (226, 190, 170), 9), (0, INK, 13)]:
        c.line(cx + off, cy, cx + 66 + off, cy - 58, wdt, col)
        c.line(cx + off, cy, cx - 34 + off, cy + 84, wdt, col)
    c.circle(cx, cy, 15, (216, 72, 72))
    c.circle(cx, cy, 7, (255, 240, 220))
    # Face: eyes straining toward the cat, mouth wide open mid-shout.
    for ex in (cx - 52, cx + 52):
        c.ellipse(ex, cy - 58, 27, 32, (255, 255, 252))
        c.circle(ex + 13, cy - 52, 12, INK)
        c.circle(ex + 17, cy - 57, 4, (255, 255, 255))
    c.curve([(cx - 82, cy - 104), (cx - 52, cy - 120), (cx - 24, cy - 106)], 9, INK)
    c.curve([(cx + 24, cy - 112), (cx + 54, cy - 126), (cx + 82, cy - 108)], 9, INK)
    c.ellipse(cx - 88, cy + 6, 24, 15, (250, 168, 148))
    c.ellipse(cx + 92, cy + 2, 24, 15, (250, 168, 148))
    c.ellipse(cx + 16, cy + 62, 40, 34, (122, 44, 52))       # open mouth
    c.ellipse(cx + 16, cy + 80, 26, 16, (238, 128, 138))     # tongue
    c.poly([(cx - 16, cy + 36), (cx + 48, cy + 36), (cx + 42, cy + 54),
            (cx - 10, cy + 54)], (255, 252, 246))            # top teeth
    # Sweat drops flying off in every direction.
    for sx, sy, a in [(cx - 176, cy - 96, -0.7), (cx + 178, cy - 120, 0.7),
                      (cx - 196, cy + 18, -1.2), (cx + 150, cy - 196, 0.4),
                      (cx - 120, cy - 226, -0.4)]:
        c.ellipse(sx, sy, 13, 19, (140, 206, 240), ang=a)
        c.circle(sx - 4, sy - 6, 4, (220, 244, 255))
    # Right arm thrusting a megaphone at the cat, low in the gap between them.
    c.curve([(cx + 138, cy + 60), (cx + 196, cy + 96), (cx + 232, cy + 92)],
            26, (206, 72, 72))
    c.circle(cx + 238, cy + 92, 23, (255, 240, 220))
    # The megaphone itself is drawn last (draw_megaphone) so the cat's
    # body cannot swallow it; it blasts straight into that belly.


def draw_cat(c):
    # Tail curling off the bed edge, striped, tip twitching in a dream.
    c.curve([(884, 700), (962, 736), (958, 828), (884, 856), (830, 818)],
            44, (244, 150, 72))
    for tx, ty in [(940, 756), (950, 812), (902, 848)]:
        c.line(tx - 16, ty - 18, tx + 14, ty + 16, 13, (214, 106, 44))
    c.circle(826, 814, 25, (255, 238, 214))
    # Body sprawled on its back/side, belly up, utterly unbothered.
    c.ellipse(752, 664, 216, 118, (248, 160, 80), (238, 140, 64), ang=-0.08)
    c.ellipse(742, 688, 148, 80, (255, 240, 218), ang=-0.08)   # cream belly
    for i in range(7):  # back stripes
        x = 610 + i * 44
        c.curve([(x, 578 + abs(i - 3) * 7), (x + 10, 612), (x + 2, 640)],
                11, (218, 112, 46))
    for i in range(90):  # fur strokes on the orange
        x = 560 + (i * 37) % 380
        y = 574 + (i * 53) % 150
        on_body = ((x - 752) / 210) ** 2 + ((y - 664) / 112) ** 2 < 0.92
        on_belly = ((x - 742) / 150) ** 2 + ((y - 688) / 82) ** 2 < 1.0
        if on_body and not on_belly:
            c.line(x, y, x + 13, y + 5, 3, (252, 178, 102))
    # Hind paws kicked up in the air, toe beans showing.
    for px, py, a in [(884, 560, 0.5), (930, 624, 0.9)]:
        c.curve([(px - 52, py + 66), (px - 18, py + 28), (px, py)], 46, (248, 160, 80))
        c.ellipse(px, py, 38, 32, (255, 240, 218), ang=a)
        c.ellipse(px, py + 8, 15, 12, (244, 150, 160))
        for dx, dy in [(-22, -14), (-7, -22), (9, -22), (23, -13)]:
            c.circle(px + dx, py + dy, 7, (244, 150, 160))
    # Front paw draped lazily over its own face; the other hugs a toy fish.
    c.curve([(640, 648), (592, 612), (578, 562)], 42, (248, 160, 80))
    c.ellipse(576, 550, 34, 28, (255, 240, 218), ang=0.4)
    for dx in (-16, 0, 16):
        c.line(576 + dx, 530, 576 + dx, 546, 5, (218, 140, 100))
    c.ellipse(700, 742, 54, 26, (120, 196, 204), ang=-0.25)     # toy fish
    c.poly([(748, 730), (782, 706), (780, 756)], (96, 172, 184))
    c.circle(668, 736, 6, INK)
    c.curve([(700, 700), (716, 728), (706, 752)], 38, (248, 160, 80))
    c.ellipse(704, 756, 30, 24, (255, 240, 218))
    # Head: big, round, sunk into the pillow.
    hx, hy = 742, 512
    for sgn in (-1, 1):  # ears, one folded flat by the pillow
        ex = hx + sgn * 88
        c.poly([(ex - 44, hy - 66), (ex + sgn * 16, hy - 152), (ex + 46, hy - 52)],
               (248, 160, 80))
        c.poly([(ex - 22, hy - 72), (ex + sgn * 10, hy - 124), (ex + 26, hy - 62)],
               (250, 190, 178))
    c.ellipse(hx, hy, 138, 116, (250, 168, 88), (242, 146, 68))
    for i in range(5):  # forehead stripes
        x = hx - 56 + i * 28
        c.curve([(x, hy - 104), (x + 4, hy - 78), (x, hy - 58)], 9, (218, 112, 46))
    for sgn in (-1, 1):  # cheek stripes
        for k in range(3):
            c.curve([(hx + sgn * 132, hy + 6 + k * 26), (hx + sgn * 104, hy + 12 + k * 26),
                     (hx + sgn * 84, hy + 8 + k * 26)], 8, (218, 112, 46))
    c.ellipse(hx, hy + 52, 76, 52, (255, 242, 222))             # muzzle
    # Earmuffs: the whole joke's armour. Band over the head, pink cups.
    c.ring(hx, hy - 6, 128, 20, (196, 84, 110), math.pi * 1.04, math.pi * 1.96)
    for sgn in (-1, 1):
        ex = hx + sgn * 128
        c.ellipse(ex, hy - 2, 34, 52, (244, 140, 168))
        c.ellipse(ex, hy - 2, 22, 38, (250, 176, 196))
        c.circle(ex, hy - 2, 9, (255, 226, 236))
    # Closed blissful eyes, tiny nose, smug sleepy smile, tongue tip.
    for sgn in (-1, 1):
        c.ring(hx + sgn * 56, hy - 26, 27, 9, INK, math.pi * 0.12, math.pi * 0.88)
    c.poly([(hx - 14, hy + 34), (hx + 14, hy + 34), (hx, hy + 50)], (238, 116, 132))
    c.ring(hx - 17, hy + 44, 19, 7, INK, math.pi * 0.08, math.pi * 0.72)
    c.ring(hx + 17, hy + 44, 19, 7, INK, math.pi * 0.28, math.pi * 0.92)
    c.ellipse(hx, hy + 76, 15, 11, (244, 150, 160))
    c.ellipse(hx - 82, hy + 40, 26, 16, (252, 186, 152))
    c.ellipse(hx + 82, hy + 40, 26, 16, (252, 186, 152))
    for sgn in (-1, 1):  # whiskers, drooping with sleep
        for k, dy in enumerate((-6, 12, 30)):
            c.curve([(hx + sgn * 58, hy + 40 + dy), (hx + sgn * 118, hy + 34 + dy + k * 6),
                     (hx + sgn * 168, hy + 48 + dy + k * 10)], 4, (255, 250, 240))
    # Empty sleep bubbles drifting up -- sound goes in, nothing comes out.
    for bx, by, br in [(668, 372, 17), (630, 316, 25), (578, 248, 36)]:
        c.ring(bx, by, br, 7, (170, 210, 226))
        c.circle(bx - br * 0.36, by - br * 0.36, max(4, br * 0.18), (226, 244, 250))


def draw_megaphone(c):
    mx, my = 538, 602
    c.poly([(mx, my - 26), (mx + 118, my - 74), (mx + 118, my + 62),
            (mx, my + 22)], (244, 190, 92), (226, 160, 66))
    c.ellipse(mx + 118, my - 6, 20, 68, (252, 214, 130))
    c.ellipse(mx + 118, my - 6, 12, 50, (196, 128, 54))
    c.poly([(mx + 30, my - 34), (mx + 66, my - 48), (mx + 66, my + 34),
            (mx + 30, my + 26)], (216, 72, 72))
    c.line(mx + 6, my + 22, mx - 6, my + 58, 12, (120, 84, 70))
    c.circle(mx - 8, my + 6, 23, (255, 240, 220))  # gripping hand, on top
    for rr, col in [(40, (240, 120, 90)), (68, (246, 156, 96))]:
        c.ring(mx + 126, my - 6, rr, 10, col, -0.72, 0.72)


def encode_png(rgb, w, h):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def render():
    c = Canvas(W, H, SS)
    draw_room(c)
    draw_bed(c)
    draw_clock(c)
    draw_cat(c)
    draw_megaphone(c)
    c.grain(amount=5)
    return encode_png(c.downsample(), W, H)


def fallback():
    # Degraded but valid: dawn room, red clock blob, orange cat blob.
    c = Canvas(W, H, 1)
    c.rect(0, 0, 1024, 1024, (250, 205, 160), (238, 166, 140))
    c.rect(96, 648, 986, 830, (72, 150, 152))
    c.circle(292, 516, 170, (216, 72, 72))
    c.circle(292, 516, 128, (255, 246, 226))
    c.ellipse(752, 620, 220, 130, (248, 160, 80))
    c.ellipse(742, 512, 138, 116, (250, 168, 88))
    c.grain(amount=8)
    return encode_png(bytes(c.px), W, H)


def main():
    try:
        data = render()
        if len(data) < 20000:
            raise ValueError("render too small")
    except Exception:
        data = fallback()
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT_PATH, "wb") as fh:
        fh.write(data)
    assert os.path.isfile(OUT_PATH), "entry.png was not written"
    size = os.path.getsize(OUT_PATH)
    assert size > 20000, "entry.png suspiciously small"
    with open(OUT_PATH, "rb") as fh:
        head = fh.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    width, height = struct.unpack(">II", head[16:24])
    assert (width, height) == (W, H), "wrong dimensions"
    print("wrote %s (%d bytes, %dx%d)" % (OUT_PATH, size, width, height))


if __name__ == "__main__":
    main()
