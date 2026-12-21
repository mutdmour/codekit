#!/usr/bin/env python3
"""Small, dependency-free SVG diagram library for teachme study guides.

Copy this file next to your generator script, then:

    from diagrams import Diagram, sequence_diagram, save_all

    def big_picture():
        d = Diagram(1000, 500, "Big picture")
        d.box("api", 40, 80, 200, 60, "**API\\nreceives requests", "server")
        d.box("db", 400, 80, 200, 80, "**Database", "muted", "db")
        d.arrow("api", "db", "saves")
        return d

    save_all({"big-picture": big_picture()}, __file__)

Text: "\\n" breaks lines, a line starting with "**" is bold.
Styles: default, accent, server, muted, go, warn, stop.
Shapes: rect, pill, diamond, db.
Arrows: route around boxes with start=(x, y), via=[(x, y), ...], end=(x, y).
Every save prints layout warnings (arrows through boxes, overlapping labels,
overflowing text, lines through the title or group labels). Fix them all.
"""
import os
import shutil
import subprocess
from xml.sax.saxutils import escape

FONT = "Helvetica, Arial, sans-serif"
CHAR_W = 0.56
MEASURE_W = 0.52
TITLE_BAND = 48
STYLES = {
    "default": ("#ffffff", "#475569", "#0f172a"),
    "accent": ("#ede9fe", "#7c3aed", "#3b0764"),
    "server": ("#e0f2fe", "#0284c7", "#0c4a6e"),
    "muted": ("#f1f5f9", "#94a3b8", "#334155"),
    "go": ("#dcfce7", "#16a34a", "#14532d"),
    "warn": ("#fef3c7", "#d97706", "#78350f"),
    "stop": ("#fee2e2", "#dc2626", "#7f1d1d"),
}
ARROW_COLORS = {"solid": "#475569", "trust": "#7c3aed", "back": "#16a34a", "warn": "#d97706"}


def text_width(line, size):
    bold = line.startswith("**")
    return len(line.strip("*")) * (size + (1 if bold else 0)) * MEASURE_W


def rects_overlap(a, b, pad=0):
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax + pad < bx + bw and bx + pad < ax + aw and ay + pad < by + bh and by + pad < ay + ah


def inside(box, px, py, margin=3):
    x, y, w, h, shape = box
    if shape == "diamond":
        cx, cy = x + w / 2, y + h / 2
        return abs(px - cx) / (w / 2 - margin) + abs(py - cy) / (h / 2 - margin) < 1
    return x + margin < px < x + w - margin and y + margin < py < y + h - margin


def segment_points(pts, step=4):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        n = max(1, int(max(abs(x2 - x1), abs(y2 - y1)) / step))
        for i in range(n + 1):
            yield x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n


class Diagram:
    def __init__(self, w, h, title=None):
        self.w, self.h, self.title = w, h, title
        self.boxes = {}
        self.texts = {}
        self.groups = []
        self.arrows = []
        self.labels = []
        self.under = []
        self.over = []
        self.markers = set()

    def box(self, key, x, y, w, h, text, style="default", shape="rect", size=15):
        self.boxes[key] = (x, y, w, h, shape)
        self.texts[key] = (text, size)
        fill, stroke, ink = STYLES[style]
        if shape == "diamond":
            cx, cy = x + w / 2, y + h / 2
            pts = f"{cx},{y} {x + w},{cy} {cx},{y + h} {x},{cy}"
            self.over.append(f'<polygon points="{pts}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        elif shape == "pill":
            self.over.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h / 2}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        elif shape == "db":
            e = 10
            self.over.append(
                f'<path d="M{x},{y + e} A{w / 2},{e} 0 0 1 {x + w},{y + e} L{x + w},{y + h - e} '
                f'A{w / 2},{e} 0 0 1 {x},{y + h - e} Z" fill="{fill}" stroke="{stroke}" stroke-width="2"/>'
                f'<path d="M{x},{y + e} A{w / 2},{e} 0 0 0 {x + w},{y + e}" fill="none" stroke="{stroke}" stroke-width="2"/>')
        else:
            self.over.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        self.text(x + w / 2, y + h / 2 + (6 if shape == "db" else 0), text, ink, size)

    def text(self, cx, cy, text, ink="#0f172a", size=15, anchor="middle"):
        lines = text.split("\n")
        lh = size * 1.25
        top = cy - lh * (len(lines) - 1) / 2
        for i, line in enumerate(lines):
            bold = line.startswith("**")
            sz = size + 1 if bold else size
            self.over.append(
                f'<text x="{cx}" y="{top + i * lh + sz * 0.35}" text-anchor="{anchor}" font-family="{FONT}" '
                f'font-size="{sz}" font-weight="{"bold" if bold else "normal"}" fill="{ink}">{escape(line.strip("*"))}</text>')

    def group(self, x, y, w, h, label):
        self.groups.append((label, (x + 12, y + 8, len(label) * 14 * 0.55 + 4, 20)))
        self.under.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="none" stroke="#94a3b8" stroke-width="2" stroke-dasharray="7 5"/>')
        self.under.append(f'<text x="{x + 14}" y="{y + 22}" font-family="{FONT}" font-size="14" font-weight="bold" fill="#475569">{escape(label)}</text>')

    def _edge(self, key, tx, ty):
        x, y, w, h, shape = self.boxes[key]
        cx, cy = x + w / 2, y + h / 2
        dx, dy = tx - cx, ty - cy
        if dx == 0 and dy == 0:
            return cx, cy
        if shape == "diamond":
            t = 1 / (abs(dx) / (w / 2) + abs(dy) / (h / 2))
        else:
            t = min((w / 2) / abs(dx) if dx else float("inf"), (h / 2) / abs(dy) if dy else float("inf"))
        return cx + dx * t, cy + dy * t

    def _anchor(self, key, side):
        x, y, w, h, _ = self.boxes[key]
        return {"top": (x + w / 2, y), "bottom": (x + w / 2, y + h), "left": (x, y + h / 2),
                "right": (x + w, y + h / 2)}[side]

    def _center(self, key):
        x, y, w, h, _ = self.boxes[key]
        return x + w / 2, y + h / 2

    def arrow(self, a, b, label=None, dashed=False, frm=None, to=None, color="#475569",
              label_at=0.5, label_dx=0, label_dy=0, via=None, start=None, end=None):
        p1 = start or (self._anchor(a, frm) if frm else self._edge(a, *self._center(b)))
        p2 = end or (self._anchor(b, to) if to else self._edge(b, *self._center(a)))
        pts = [p1] + list(via or []) + [p2]
        self.arrows.append((a, b, pts))
        dash = ' stroke-dasharray="6 5"' if dashed else ""
        d = "M" + " L".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        self.markers.add(color)
        self.under.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2"{dash} marker-end="url(#arr{color[1:]})"/>')
        if label:
            seg = len(pts) - 1
            i = min(int(label_at * seg), seg - 1)
            t = label_at * seg - i
            lx = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t + label_dx
            ly = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t + label_dy
            self.label(lx, ly, label)

    def label(self, lx, ly, label, size=13):
        lines = label.split("\n")
        wdt = max(len(s) for s in lines) * size * CHAR_W + 12
        hgt = len(lines) * size * 1.25 + 6
        self.labels.append((label, (lx - wdt / 2, ly - hgt / 2, wdt, hgt)))
        self.over.append(f'<rect x="{lx - wdt / 2}" y="{ly - hgt / 2}" width="{wdt}" height="{hgt}" rx="5" fill="#ffffff" stroke="#e2e8f0"/>')
        self.text(lx, ly, label, "#334155", size)

    def lint(self):
        warnings = []
        for key, (text, size) in self.texts.items():
            x, y, w, h, shape = self.boxes[key]
            usable = w * (0.7 if shape == "diamond" else 1) - 8
            if any(text_width(line, size) > usable for line in text.split("\n")):
                warnings.append(f"text overflows box '{key}'")
        for a, b, pts in self.arrows:
            points = list(segment_points(pts))
            for key, box in self.boxes.items():
                if key not in (a, b) and any(inside(box, px, py) for px, py in points):
                    warnings.append(f"arrow {a}→{b} crosses box '{key}'")
            for name, rect in self.groups:
                if any(inside((*rect, "rect"), px, py, margin=0) for px, py in points):
                    warnings.append(f"arrow {a}→{b} crosses group label '{name}'")
            if self.title and any(py < TITLE_BAND for _, py in points):
                warnings.append(f"arrow {a}→{b} runs through the title")
        for i, (name, rect) in enumerate(self.labels):
            for key, (x, y, w, h, _) in self.boxes.items():
                if rects_overlap(rect, (x, y, w, h), pad=2):
                    warnings.append(f"label '{name}' overlaps box '{key}'")
            for other, orect in self.labels[i + 1:]:
                if rects_overlap(rect, orect):
                    warnings.append(f"labels '{name}' and '{other}' overlap")
        return warnings

    def svg(self):
        defs = "".join(
            f'<marker id="arr{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
            f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for c in sorted(self.markers))
        title = ""
        if self.title:
            title = f'<text x="24" y="34" font-family="{FONT}" font-size="20" font-weight="bold" fill="#0f172a">{escape(self.title)}</text>'
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}">'
                f'<defs>{defs}</defs><rect width="100%" height="100%" fill="#ffffff"/>{title}'
                + "".join(self.under) + "".join(self.over) + "</svg>")

    def save(self, name, svg_dir, png_dir, png=True):
        os.makedirs(svg_dir, exist_ok=True)
        os.makedirs(png_dir, exist_ok=True)
        svg_path = os.path.join(svg_dir, f"{name}.svg")
        with open(svg_path, "w") as f:
            f.write(self.svg())
        if png:
            if not shutil.which("rsvg-convert"):
                raise SystemExit("rsvg-convert not found (brew install librsvg)")
            subprocess.run(["rsvg-convert", "-z", "2", svg_path, "-o", os.path.join(png_dir, f"{name}.png")], check=True)
        return self.lint()


def sequence_diagram(title, lanes, msgs, lane_w=150, step=46):
    """lanes: [(key, label, style)]; msgs: [(from, to, text[, "solid"|"trust"|"back"|"warn"])]."""
    w = 40 + lane_w * len(lanes)
    h = 110 + step * len(msgs) + 30
    d = Diagram(w, h, title)
    xs = {}
    for i, (key, text, style) in enumerate(lanes):
        cx = 20 + lane_w * i + lane_w / 2
        xs[key] = cx
        d.box(key, cx - lane_w / 2 + 8, 52, lane_w - 16, 46, text, style, size=14)
        d.under.append(f'<line x1="{cx}" y1="98" x2="{cx}" y2="{h - 16}" stroke="#cbd5e1" stroke-width="2" stroke-dasharray="4 4"/>')
    for n, (a, b, text, *opt) in enumerate(msgs, 1):
        y = 130 + step * (n - 1)
        kind = opt[0] if opt else "solid"
        color = ARROW_COLORS.get(kind, ARROW_COLORS["solid"])
        d.markers.add(color)
        x1, x2 = xs[a], xs[b]
        if a == b:
            d.under.append(f'<path d="M{x1},{y - 8} h40 v18 h-36" fill="none" stroke="{color}" stroke-width="2" marker-end="url(#arr{color[1:]})"/>')
            d.text(x1 + 50, y, f"{n}. {text}", size=13, anchor="start")
            continue
        sgn = 1 if x2 > x1 else -1
        dash = ' stroke-dasharray="6 5"' if kind == "back" else ""
        d.under.append(f'<line x1="{x1}" y1="{y + 8}" x2="{x2 - sgn * 4}" y2="{y + 8}" stroke="{color}" stroke-width="2"{dash} marker-end="url(#arr{color[1:]})"/>')
        d.text((x1 + x2) / 2, y - 6, f"{n}. {text}", size=13)
    return d


def save_all(diagrams, script_file, png_dir=None, png=True):
    """Save {name: Diagram}. SVGs go next to the script, PNGs to ../img by default. Prints warnings."""
    here = os.path.dirname(os.path.abspath(script_file))
    png_dir = png_dir or os.path.join(os.path.dirname(here), "img")
    total = 0
    for name, d in diagrams.items():
        for warning in d.save(name, here, png_dir, png=png):
            print(f"WARN {name}: {warning}")
            total += 1
    print(f"saved {len(diagrams)} diagrams to {png_dir}, {total} warnings")
    return total
