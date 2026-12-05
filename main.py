#!/usr/bin/env python3
"""news-image-20261206 -- "The World in One Day: Sunday 6 December 2026".

Stdlib-only Python 3.13 program. It reads data/stories.json (resolved
relative to this file, never from the working directory) and draws one
1024x1024 newspaper front page summing up Sunday 6 December 2026,
then writes entry.png with a hand-rolled PNG encoder (zlib). No
network, no dependencies, no randomness: every run writes the same
bytes. Text is rendered with a 5x7 bitmap font stored as rows of
"0"/"1" strings; pictures are small shape-drawn scenes. Input and
output directories come from MAKEFUN_INPUT_DIR / MAKEFUN_OUTPUT_DIR
environment variables, falling back to ./input and ./output.
"""

import json
import math
import os
import struct
import zlib
from pathlib import Path

NAVY = (13, 38, 66)
RED = (178, 34, 34)
GOLD = (201, 141, 44)
INK = (18, 18, 18)
MUTED = (96, 96, 96)
PAPER = (244, 240, 228)
WHITE = (255, 255, 255)
TEAL = (13, 110, 102)
PURPLE = (104, 38, 208)
BLUE = (27, 72, 204)
GREEN = (19, 120, 56)
ORANGE = (186, 60, 10)
SLATE = (68, 80, 100)
BROWN = (138, 60, 12)
MAGENTA = (150, 20, 72)
SKY = (56, 130, 190)
CREAM = (250, 246, 236)


class Canvas:
    """A plain RGB buffer with a few drawing primitives."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.pix = bytearray(w * h * 3)
        self.rect(0, 0, w, h, bg)

    def px(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.pix[i], self.pix[i + 1], self.pix[i + 2] = c

    def rect(self, x, y, w, h, c):
        x0, y0 = max(x, 0), max(y, 0)
        x1, y1 = min(x + w, self.w), min(y + h, self.h)
        for yy in range(y0, y1):
            base = (yy * self.w + x0) * 3
            for xx in range(x0, x1):
                i = base + (xx - x0) * 3
                self.pix[i], self.pix[i + 1], self.pix[i + 2] = c

    def box(self, x, y, w, h, c, t=2):
        self.rect(x, y, w, t, c)
        self.rect(x, y + h - t, w, t, c)
        self.rect(x, y, t, h, c)
        self.rect(x + w - t, y, t, h, c)

    def seg(self, x0, y0, x1, y1, c):
        dx = abs(x1 - x0)
        dy = -abs(y1 - y0)
        sx = 1 if x0 < x1 else -1
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        x, y = x0, y0
        while True:
            self.px(x, y, c)
            if x == x1 and y == y1:
                return
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x += sx
            if e2 <= dx:
                err += dx
                y += sy

    def disc(self, cx, cy, r, c, ring=False):
        for yy in range(-r, r + 1):
            for xx in range(-r, r + 1):
                d = xx * xx + yy * yy
                if ring:
                    if d <= r * r and d >= (r - 2) * (r - 2):
                        self.px(cx + xx, cy + yy, c)
                elif d <= r * r:
                    self.px(cx + xx, cy + yy, c)

    def tri(self, x0, y0, x1, y1, x2, y2, c):
        lo_x, hi_x = min(x0, x1, x2), max(x0, x1, x2)
        lo_y, hi_y = min(y0, y1, y2), max(y0, y1, y2)
        d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if d == 0:
            return
        for yy in range(lo_y, hi_y + 1):
            for xx in range(lo_x, hi_x + 1):
                a = ((y1 - y2) * (xx - x2) + (x2 - x1) * (yy - y2)) / d
                b = ((y2 - y0) * (xx - x2) + (x0 - x2) * (yy - y2)) / d
                if a >= 0 and b >= 0 and a + b <= 1:
                    self.px(xx, yy, c)

    def glyph(self, x, y, ch, s, c):
        rows = FONT.get(ch, FONT["?"])
        for r in range(7):
            bits = rows[r]
            for col in range(5):
                if bits[col] == "1":
                    self.rect(x + col * s, y + r * s, s, s, c)

    def text(self, x, y, s, scale, c):
        cx = x
        for ch in s:
            self.glyph(cx, y, ch, scale, c)
            cx += 6 * scale

    def text_w(self, s, scale):
        return len(s) * 6 * scale - scale

    def wrap(self, s, scale, maxw):
        lines = []
        cur = ""
        for word in s.split(" "):
            nxt = f"{cur} {word}" if cur else word
            if self.text_w(nxt, scale) <= maxw or not cur:
                cur = nxt
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        return lines

    def centered(self, y, s, scale, c, cx=None):
        cx = self.w // 2 if cx is None else cx
        self.text(cx - self.text_w(s, scale) // 2, y, s, scale, c)


# ------------------------------------------------------------------ font
# 5x7 bitmap font. Each glyph is 7 rows of 5 "0"/"1" characters.
FONT = {
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01110", "10001", "10000", "10000", "10000", "10001", "01110"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01110", "10001", "10000", "10111", "10001", "10001", "01111"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["01110", "00100", "00100", "00100", "00100", "00100", "01110"],
    "J": ["00111", "00010", "00010", "00010", "00010", "10010", "01100"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "Q": ["01110", "10001", "10001", "10001", "10101", "10010", "01101"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "10101", "01010"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "Z": ["11111", "00001", "00010", "00100", "01000", "10000", "11111"],
    "a": ["00000", "00000", "01110", "00001", "01111", "10001", "01111"],
    "b": ["10000", "10000", "10110", "11001", "10001", "10001", "11110"],
    "c": ["00000", "00000", "01110", "10000", "10000", "10001", "01110"],
    "d": ["00001", "00001", "01101", "10011", "10001", "10001", "01111"],
    "e": ["00000", "00000", "01110", "10001", "11111", "10000", "01110"],
    "f": ["00110", "01001", "01000", "11110", "01000", "01000", "01000"],
    "g": ["00000", "01111", "10001", "10001", "01111", "00001", "01110"],
    "h": ["10000", "10000", "10110", "11001", "10001", "10001", "10001"],
    "i": ["00100", "00000", "01100", "00100", "00100", "00100", "01110"],
    "j": ["00010", "00000", "00110", "00010", "00010", "10010", "01100"],
    "k": ["10000", "10000", "10010", "10100", "11000", "10100", "10010"],
    "l": ["01100", "00100", "00100", "00100", "00100", "00100", "01110"],
    "m": ["00000", "00000", "11010", "10101", "10101", "10101", "10101"],
    "n": ["00000", "00000", "10110", "11001", "10001", "10001", "10001"],
    "o": ["00000", "00000", "01110", "10001", "10001", "10001", "01110"],
    "p": ["00000", "00000", "11110", "10001", "11110", "10000", "10000"],
    "q": ["00000", "00000", "01101", "10011", "01111", "00001", "00001"],
    "r": ["00000", "00000", "10110", "11001", "10000", "10000", "10000"],
    "s": ["00000", "00000", "01111", "10000", "01110", "00001", "11110"],
    "t": ["01000", "01000", "11100", "01000", "01000", "01000", "00110"],
    "u": ["00000", "00000", "10001", "10001", "10001", "10011", "01101"],
    "v": ["00000", "00000", "10001", "10001", "10001", "01010", "00100"],
    "w": ["00000", "00000", "10001", "10101", "10101", "10101", "01010"],
    "x": ["00000", "00000", "10001", "01010", "00100", "01010", "10001"],
    "y": ["00000", "00000", "10001", "10001", "01111", "00001", "01110"],
    "z": ["00000", "00000", "11111", "00010", "00100", "01000", "11111"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "11110", "00001", "00001", "10001", "01110"],
    "6": ["00110", "01000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00010", "01100"],
    "!": ["00100", "00100", "00100", "00100", "00100", "00000", "00100"],
    '"': ["01010", "01010", "00000", "00000", "00000", "00000", "00000"],
    "#": ["01010", "01010", "11111", "01010", "11111", "01010", "01010"],
    "$": ["00100", "01111", "10100", "01110", "00101", "11110", "00100"],
    "%": ["11001", "11010", "00010", "00100", "01000", "01011", "10011"],
    "&": ["01100", "10010", "10100", "01000", "10101", "10010", "01101"],
    "'": ["00100", "00100", "01000", "00000", "00000", "00000", "00000"],
    "(": ["00010", "00100", "01000", "01000", "01000", "00100", "00010"],
    ")": ["01000", "00100", "00010", "00010", "00010", "00100", "01000"],
    "*": ["00000", "00100", "10101", "01110", "10101", "00100", "00000"],
    "+": ["00000", "00100", "00100", "11111", "00100", "00100", "00000"],
    ",": ["00000", "00000", "00000", "00000", "01100", "00100", "01000"],
    "-": ["00000", "00000", "00000", "01110", "00000", "00000", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    "/": ["00001", "00010", "00010", "00100", "01000", "01000", "10000"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    ";": ["00000", "01100", "01100", "00000", "01100", "00100", "01000"],
    "<": ["00010", "00100", "01000", "10000", "01000", "00100", "00010"],
    "=": ["00000", "00000", "11111", "00000", "11111", "00000", "00000"],
    ">": ["01000", "00100", "00010", "00001", "00010", "00100", "01000"],
    "?": ["01110", "10001", "00001", "00110", "00100", "00000", "00100"],
    "@": ["01110", "10001", "10111", "10101", "10110", "10000", "01110"],
    "[": ["01110", "01000", "01000", "01000", "01000", "01000", "01110"],
    "\\": ["10000", "01000", "01000", "00100", "00010", "00010", "00001"],
    "]": ["01110", "00010", "00010", "00010", "00010", "00010", "01110"],
    "^": ["00100", "01010", "10001", "00000", "00000", "00000", "00000"],
    "_": ["00000", "00000", "00000", "00000", "00000", "00000", "11111"],
    "`": ["00100", "01000", "00000", "00000", "00000", "00000", "00000"],
    "{": ["00010", "00100", "00100", "01100", "00100", "00100", "00010"],
    "|": ["00100", "00100", "00100", "00100", "00100", "00100", "00100"],
    "}": ["01000", "00100", "00100", "00110", "00100", "00100", "01000"],
    "~": ["00000", "00000", "01001", "10110", "00000", "00000", "00000"],
    "–": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "—": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    "·": ["00000", "00000", "00000", "01100", "01100", "00000", "00000"],
    "•": ["00000", "00000", "01100", "01100", "01100", "00000", "00000"],
    "°": ["01100", "10010", "10010", "01100", "00000", "00000", "00000"],
    "’": ["00100", "00100", "01000", "00000", "00000", "00000", "00000"],
    "‘": ["00100", "00100", "00010", "00000", "00000", "00000", "00000"],
    "“": ["01010", "01010", "00000", "00000", "00000", "00000", "00000"],
    "”": ["01010", "01010", "00000", "00000", "00000", "00000", "00000"],
}

KICKERS = {
    "MARKETS": RED,
    "GULF": RED,
    "LEBANON": ORANGE,
    "PAKISTAN": BROWN,
    "CHINA": RED,
    "GAMBIA": GREEN,
    "USA": NAVY,
    "INDIA": TEAL,
    "SPORT": GOLD,
    "CULTURE": PURPLE,
    "WORLD": SLATE,
    "AFRICA": GREEN,
    "TECH": PURPLE,
}


def kicker_color(k):
    return KICKERS.get(k, NAVY)


# -------------------------------------------------------------- pictograms
# Each scene is drawn inside a square of side `s` at (x, y); u = s / 64.
def draw_art(cv, kind, x, y, s, color):
    u = s / 64.0
    cx, cy = x + s // 2, y + s // 2
    if kind == "chart":
        # Axes, a falling line, a down arrow, shrinking bars.
        cv.rect(x + int(6 * u), y + int(8 * u), int(3 * u), int(50 * u), INK)
        cv.rect(x + int(6 * u), y + int(55 * u), int(54 * u), int(3 * u), INK)
        pts = [(10, 14), (20, 20), (30, 18), (40, 34), (50, 44), (58, 56)]
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            cv.seg(x + int(ax * u), y + int(ay * u),
                   x + int(bx * u), y + int(by * u), RED)
            cv.seg(x + int(ax * u) + 1, y + int(ay * u),
                   x + int(bx * u) + 1, y + int(by * u), RED)
        cv.tri(x + int(50 * u), y + int(48 * u), x + int(58 * u),
               y + int(48 * u), x + int(58 * u), y + int(60 * u), RED)
        cv.tri(x + int(58 * u), y + int(48 * u), x + int(64 * u),
               y + int(48 * u), x + int(58 * u), y + int(60 * u), RED)
        for bx, bh in ((14, 26), (26, 18), (38, 10)):
            cv.rect(x + int(bx * u), y + int(56 * u) - int(bh * u),
                    int(8 * u), int(bh * u), color)
        cv.disc(x + int(12 * u), y + int(12 * u), int(5 * u), GOLD)
    elif kind == "jet":
        # Fighter jet silhouette over sea, parachute above.
        cv.disc(cx, y + int(10 * u), int(6 * u), WHITE)
        cv.seg(cx - int(6 * u), y + int(10 * u), cx - int(2 * u),
               y + int(22 * u), WHITE)
        cv.seg(cx + int(6 * u), y + int(10 * u), cx + int(2 * u),
               y + int(22 * u), WHITE)
        cv.tri(x + int(8 * u), y + int(34 * u), x + int(56 * u),
               y + int(34 * u), x + int(32 * u), y + int(46 * u), NAVY)
        cv.rect(x + int(28 * u), y + int(28 * u), int(8 * u),
                int(14 * u), NAVY)
        cv.seg(x + int(20 * u), y + int(40 * u), x + int(44 * u),
               y + int(40 * u), RED)
        for wx in (2, 18, 34, 50):
            cv.seg(x + int(wx * u), y + int(56 * u),
                   x + int((wx + 10) * u), y + int(52 * u), BLUE)
    elif kind == "blast":
        # Starburst over a building silhouette, smoke puffs above.
        for k in range(8):
            a = k * math.pi / 4
            x1 = cx + int(math.cos(a) * 8 * u)
            y1 = cy + int(math.sin(a) * 8 * u)
            x2 = cx + int(math.cos(a) * 26 * u)
            y2 = cy + int(math.sin(a) * 26 * u)
            cv.seg(x1, y1, x2, y2, ORANGE)
        cv.disc(cx, cy, int(9 * u), GOLD)
        cv.disc(cx - int(14 * u), y + int(6 * u), int(4 * u), MUTED)
        cv.disc(cx + int(12 * u), y + int(2 * u), int(5 * u), MUTED)
        cv.rect(x + int(8 * u), y + int(46 * u), int(48 * u),
                int(14 * u), NAVY)
        cv.rect(x + int(20 * u), y + int(38 * u), int(8 * u),
                int(8 * u), NAVY)
    elif kind == "shield":
        # Riot shield and helmet shapes, sparks above.
        cv.rect(x + int(14 * u), y + int(16 * u), int(36 * u),
                int(34 * u), NAVY)
        cv.rect(x + int(20 * u), y + int(22 * u), int(24 * u),
                int(6 * u), WHITE)
        cv.disc(cx, y + int(38 * u), int(5 * u), GOLD)
        for sx, sy in ((10, 8), (54, 6), (58, 16), (8, 20)):
            cv.disc(x + int(sx * u), y + int(sy * u), int(2 * u), ORANGE)
        cv.rect(x + int(24 * u), y + int(52 * u), int(16 * u),
                int(8 * u), SLATE)
    elif kind == "flame":
        # Tunnel mouth with flame and smoke.
        cv.rect(x + int(8 * u), y + int(20 * u), int(48 * u),
                int(36 * u), INK)
        cv.tri(cx, y + int(24 * u), cx - int(10 * u), y + int(48 * u),
               cx + int(10 * u), y + int(48 * u), ORANGE)
        cv.tri(cx, y + int(34 * u), cx - int(5 * u), y + int(48 * u),
               cx + int(5 * u), y + int(48 * u), GOLD)
        cv.disc(cx - int(16 * u), y + int(10 * u), int(4 * u), MUTED)
        cv.disc(cx + int(14 * u), y + int(6 * u), int(5 * u), MUTED)
        cv.rect(x + int(4 * u), y + int(56 * u), int(56 * u),
                int(4 * u), SLATE)
    elif kind == "ballot":
        # Ballot box with a marble dropping in, check mark.
        cv.rect(x + int(14 * u), y + int(30 * u), int(36 * u),
                int(26 * u), NAVY)
        cv.rect(x + int(10 * u), y + int(24 * u), int(44 * u),
                int(6 * u), NAVY)
        cv.disc(cx, y + int(12 * u), int(6 * u), color)
        cv.seg(x + int(20 * u), y + int(44 * u), x + int(28 * u),
               y + int(52 * u), WHITE)
        cv.seg(x + int(28 * u), y + int(52 * u), x + int(44 * u),
               y + int(34 * u), WHITE)
    elif kind == "globe":
        # Globe with meridians and a star.
        cv.disc(cx, cy, int(24 * u), BLUE, ring=True)
        cv.disc(cx, cy, int(24 * u), SKY)
        cv.rect(cx - int(2 * u), y + int(10 * u), int(4 * u),
                int(44 * u), WHITE)
        cv.seg(x + int(12 * u), y + int(20 * u), x + int(52 * u),
               y + int(20 * u), WHITE)
        cv.seg(x + int(12 * u), y + int(44 * u), x + int(52 * u),
               y + int(44 * u), WHITE)
        cv.disc(cx + int(12 * u), cy - int(10 * u), int(3 * u), GOLD)
    elif kind == "building":
        # Two towers, one leaning, debris and smoke.
        cv.rect(x + int(10 * u), y + int(18 * u), int(14 * u),
                int(38 * u), NAVY)
        cv.seg(x + int(38 * u), y + int(22 * u), x + int(48 * u),
               y + int(56 * u), INK)
        cv.seg(x + int(48 * u), y + int(22 * u), x + int(54 * u),
               y + int(56 * u), INK)
        cv.rect(x + int(36 * u), y + int(50 * u), int(20 * u),
                int(6 * u), INK)
        cv.disc(x + int(16 * u), y + int(8 * u), int(4 * u), MUTED)
        cv.disc(x + int(28 * u), y + int(4 * u), int(3 * u), MUTED)
    elif kind == "knight":
        # Chess knight: L-shaped piece with a mane notch.
        cv.rect(x + int(18 * u), y + int(44 * u), int(28 * u),
                int(12 * u), INK)
        cv.rect(x + int(22 * u), y + int(30 * u), int(16 * u),
                int(14 * u), INK)
        cv.tri(x + int(22 * u), y + int(30 * u), x + int(38 * u),
               y + int(30 * u), x + int(44 * u), y + int(10 * u), INK)
        cv.tri(x + int(44 * u), y + int(10 * u), x + int(50 * u),
               y + int(18 * u), x + int(44 * u), y + int(30 * u), INK)
        cv.disc(x + int(40 * u), y + int(16 * u), int(2 * u), WHITE)
        cv.seg(x + int(24 * u), y + int(34 * u), x + int(34 * u),
               y + int(34 * u), WHITE)
    elif kind == "bat":
        # Cricket bat and ball.
        cv.seg(x + int(20 * u), y + int(12 * u), x + int(40 * u),
               y + int(44 * u), BROWN)
        cv.rect(x + int(34 * u), y + int(38 * u), int(14 * u),
                int(18 * u), BROWN)
        cv.disc(x + int(50 * u), y + int(14 * u), int(5 * u), RED)
        cv.seg(x + int(8 * u), y + int(56 * u), x + int(56 * u),
               y + int(56 * u), GREEN)
    elif kind == "wheel":
        # Race car wheel and speed lines.
        cv.disc(cx, cy, int(20 * u), INK)
        cv.disc(cx, cy, int(12 * u), SLATE)
        cv.disc(cx, cy, int(4 * u), GOLD)
        for ly in (14, 24, 34):
            cv.seg(x + int(6 * u), y + int(ly * u), x + int(20 * u),
                   y + int(ly * u), RED)
    elif kind == "clock":
        # Clock face, hands near midnight.
        cv.disc(cx, cy, int(22 * u), WHITE, ring=True)
        cv.disc(cx, cy, int(22 * u), CREAM)
        cv.seg(cx, cy, cx, y + int(14 * u), INK)
        cv.seg(cx, cy, x + int(44 * u), y + int(28 * u), INK)
        cv.disc(cx, cy, int(3 * u), RED)
        for tx in (12, 32, 52):
            cv.rect(x + int(tx * u), y + int(8 * u), int(2 * u),
                    int(4 * u), INK)
    elif kind == "flower":
        # Henna flower: petals around a centre.
        for k in range(6):
            a = k * math.pi / 3
            px = cx + int(math.cos(a) * 14 * u)
            py = cy + int(math.sin(a) * 14 * u)
            cv.disc(px, py, int(7 * u), MAGENTA)
        cv.disc(cx, cy, int(6 * u), GOLD)
    elif kind == "palette":
        # Artist palette with dabs of paint.
        cv.disc(cx, cy, int(22 * u), BROWN)
        cv.disc(cx + int(12 * u), cy + int(10 * u), int(6 * u), CREAM)
        for dx, dy, col in ((-12, -8, RED), (0, -12, BLUE),
                            (12, -4, GREEN), (-10, 8, GOLD)):
            cv.disc(cx + int(dx * u), cy + int(dy * u), int(4 * u), col)
        cv.seg(cx, cy, x + int(50 * u), y + int(46 * u), INK)
    elif kind == "ship":
        # Tanker hull, containers, funnel smoke, waves.
        cv.rect(x + int(6 * u), y + int(36 * u), int(52 * u),
                int(11 * u), INK)
        cv.rect(x + int(12 * u), y + int(24 * u), int(12 * u),
                int(12 * u), color)
        cv.rect(x + int(26 * u), y + int(28 * u), int(12 * u),
                int(8 * u), SLATE)
        cv.rect(x + int(44 * u), y + int(20 * u), int(6 * u),
                int(16 * u), RED)
        cv.disc(x + int(47 * u), y + int(13 * u), max(2, int(4 * u)), MUTED)
        cv.disc(x + int(40 * u), y + int(9 * u), max(2, int(3 * u)), MUTED)
        for wx in (2, 18, 34, 50):
            cv.seg(x + int(wx * u), y + int(56 * u),
                   x + int((wx + 10) * u), y + int(52 * u), BLUE)
    else:
        cv.disc(cx, cy, int(20 * u), color, ring=True)
        cv.disc(cx, cy, int(6 * u), color)


# -------------------------------------------------------------- PNG encoder
def encode_png(cv):
    raw = bytearray()
    stride = cv.w * 3
    for y in range(cv.h):
        raw.append(0)
        raw += cv.pix[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 9)

    def chunk(tag, data):
        out = struct.pack(">I", len(data)) + tag + data
        out += struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        return out

    ihdr = struct.pack(">IIBBBBB", cv.w, cv.h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", comp) + chunk(b"IEND", b""))


# -------------------------------------------------------------- layout
def draw_card(cv, x, y, w, h, story):
    cv.rect(x, y, w, h, WHITE)
    cv.box(x, y, w, h, INK, 2)
    art = story.get("art", "globe")
    col = kicker_color(story["kicker"])
    # Art on the left, text on the right.
    art_s = h - 16 if w > 400 else 96
    cv.rect(x + 8, y + 8, art_s, art_s, CREAM)
    cv.box(x + 8, y + 8, art_s, art_s, SLATE, 1)
    draw_art(cv, art, x + 8, y + 8, art_s, col)
    tx = x + 8 + art_s + 10
    tw = w - (tx - x) - 10
    cy = y + 10
    cv.text(tx, cy, story["kicker"], 2, col)
    cy += 18
    for line in cv.wrap(story["headline"], 2, tw):
        cv.text(tx, cy, line, 2, INK)
        cy += 16
    cy += 2
    max_deck = max(1, (y + h - 20 - cy) // 10)
    for line in cv.wrap(story["deck"], 1, tw)[:max_deck]:
        cv.text(tx, cy, line, 1, MUTED)
        cy += 10
    src = f"{story['source']} - 6 Dec 2026"
    if cv.text_w(src, 1) > tw:
        src = story["source"]
    cv.text(tx, y + h - 14, src, 1, SLATE)


def draw_strip(cv, x, y, w, h, story):
    cv.rect(x, y, w, h, WHITE)
    cv.box(x, y, w, h, INK, 2)
    col = kicker_color(story["kicker"])
    art_s = h - 12
    draw_art(cv, story.get("art", "globe"), x + 6, y + 6, art_s, col)
    tx = x + 6 + art_s + 8
    tw = w - (tx - x) - 8
    cv.text(tx, y + 8, story["kicker"], 1, col)
    lines = cv.wrap(story["headline"], 1, tw)
    cy = y + 20
    for line in lines[:2]:
        cv.text(tx, cy, line, 1, INK)
        cy += 10
    cv.text(tx, y + h - 12, story["source"], 1, SLATE)

def main():
    here = Path(__file__).resolve().parent
    data = json.loads((here / "data" / "stories.json").read_text())
    out_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR") or "")
    if not out_dir or str(out_dir) == ".":
        out_dir = here / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "entry.png"

    W, H = 1024, 1024
    cv = Canvas(W, H, PAPER)

    # Masthead.
    cv.rect(0, 0, W, 96, NAVY)
    cv.text(24, 18, data["masthead"], 5, WHITE)
    cv.text(24, 62, data["dateline"], 2, GOLD)
    cv.text(24, 80, data["tagline"], 1, WHITE)
    cv.rect(0, 96, W, 4, GOLD)

    # Lead story: full width, art right.
    lead = data["lead"]
    lx, ly, lw, lh = 24, 108, W - 48, 220
    cv.rect(lx, ly, lw, lh, WHITE)
    cv.box(lx, ly, lw, lh, INK, 3)
    art_s = lh - 24
    ax = lx + lw - art_s - 12
    cv.rect(ax, ly + 12, art_s, art_s, CREAM)
    cv.box(ax, ly + 12, art_s, art_s, SLATE, 1)
    draw_art(cv, lead["art"], ax, ly + 12, art_s, RED)
    tx = lx + 16
    tw = lw - art_s - 44
    cv.text(tx, ly + 16, lead["kicker"] + "  -  LEAD STORY", 2, RED)
    cy = ly + 40
    for line in cv.wrap(lead["headline"], 4, tw):
        cv.text(tx, cy, line, 4, INK)
        cy += 34
    cy += 6
    for line in cv.wrap(lead["deck"], 2, tw):
        cv.text(tx, cy, line, 2, MUTED)
        cy += 18
    cv.text(tx, ly + lh - 18, lead["source"] + " - 6 Dec 2026", 2, SLATE)

    # Duo row: two medium cards.
    duo = data["duo"]
    dy, dh = 340, 150
    dw = (W - 48 - 16) // 2
    for i, story in enumerate(duo):
        draw_card(cv, 24 + i * (dw + 16), dy, dw, dh, story)

    # Grid: 3 columns x 2 rows.
    grid = data["grid"]
    gy = 502
    gh = 148
    gw = (W - 48 - 32) // 3
    for i, story in enumerate(grid):
        r, c = divmod(i, 3)
        draw_card(cv, 24 + c * (gw + 16), gy + r * (gh + 10), gw, gh, story)

    # Strip: 6 one-liners in 2 rows of 3.
    strip = data["strip"]
    sy = 820
    sh = 56
    sw = (W - 48 - 32) // 3
    for i, story in enumerate(strip):
        r, c = divmod(i, 3)
        draw_strip(cv, 24 + c * (sw + 16), sy + r * (sh + 6), sw, sh, story)

    # Ticker + footer.
    fy = sy + 2 * sh + 6 + 10
    cv.rect(24, fy, W - 48, 24, NAVY)
    tick = "ALSO: " + "  |  ".join(data["ticker"])
    lines = cv.wrap(tick, 1, W - 48 - 16)
    cv.text(32, fy + 7, lines[0], 1, WHITE)
    foot = data["sources"]
    cv.centered(fy + 32, foot, 1, SLATE)
    cv.centered(fy + 46, "Every story dated Sunday 6 December 2026 (UTC).", 1, MUTED)

    png = encode_png(cv)
    out_path.write_bytes(png)
    print(f"wrote {out_path} {len(png)} bytes {W}x{H}")


if __name__ == "__main__":
    main()
