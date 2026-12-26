#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Draw the wiring of a 1602A character LCD to an ESP32-C3 SuperMini.

SPDX-License-Identifier: Apache-2.0

    uv run scripts/draw_wiring.py

Writes docs/images/wiring.svg. The output is the same every time; CI checks that it
matches what is committed.

The LCD is seen from the front and stood on end, so that its pins are on the right with
VSS at the top. The SuperMini is seen from above, chip side up. Pins are drawn 2.54 mm
apart on both. Warnings and explanations belong in the docs, not in here.
"""
from __future__ import annotations

import pathlib
from xml.sax.saxutils import escape

OUT = pathlib.Path(__file__).resolve().parent.parent / "docs" / "images"
P = 56.0                                         # px between two pins
INK, OFF, PAD = "#1a1a2e", "#9aa0a6", "#e8c25a"
TITLE = "1602A LCD to ESP32-C3 SuperMini"
COLOURS = {"black": "#1f1f1f", "red": "#e02b2b", "brown": "#8b5a2b", "orange": "#f58a1f", "yellow": "#f7d117",
           "green": "#2e9e44", "blue": "#2b6fd6", "grey": "#8d939b", "white": "#ffffff"}
LCD = [("VSS", "black"), ("VDD", "red"), ("V0", "brown"), ("RS", "orange"), ("RW", "black"), ("E", "yellow"), ("D0", ""), ("D1", ""),
       ("D2", ""), ("D3", ""), ("D4", "green"), ("D5", "blue"), ("D6", "grey"), ("D7", "white"), ("A", "red"), ("K", "black")]
# The SuperMini with its USB-C at the bottom: pads from the top down
LEFT = ["0", "1", "2", "3", "4", "3.3", "G", "5V"]
RIGHT = ["21", "20", "10", "9", "8", "7", "6", "5"]
GOES_TO = {"VSS": "G", "VDD": "5V", "V0": "10", "RS": "0", "RW": "G", "E": "1", "D4": "3", "D5": "5", "D6": "6", "D7": "7", "A": "5V", "K": "4"}


class Svg:
    def __init__(self) -> None:
        self.o: list[str] = []

    def rect(self, x, y, w, h, fill="none", stroke=INK, sw=2.0, rx=0.0, dash=""):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.o.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:.1f}"{d}/>')

    def circle(self, x, y, r, fill="none", stroke=INK, sw=2.0):
        self.o.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw:.1f}"/>')

    def text(self, x, y, s, size=24.0, weight=400, fill=INK, anchor="start"):
        self.o.append(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size:.0f}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{escape(s)}</text>')

    def path(self, pts, stroke, sw, bridge=None):
        d = "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)
        if bridge:
            x, y = bridge
            up = f" L{x:.1f} {pts[2][1]:.1f}"
            d = d.replace(up, f" L{x:.1f} {y + 17:.1f} A17 17 0 0 0 {x:.1f} {y - 17:.1f}{up}")
        self.o.append(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{sw:.1f}" stroke-linejoin="round" stroke-linecap="round"/>')

    def wire(self, colour, *lines, bridge=None):
        """bridge is where the first line goes over another of the same colour: up, with a bow to the right."""
        for width, stroke in ((19, "#fff"), (12, INK), (8.4, COLOURS[colour])):
            for pts in lines:
                self.path(pts, stroke, width, bridge if pts is lines[0] else None)

    def join(self, x, y, colour):
        self.circle(x, y, 9, COLOURS[colour], INK, 2.2)

    def pad(self, x, y, used):
        self.circle(x, y, 13, PAD if used else OFF, "#0b0d12", 1.5)
        self.circle(x, y, 6, "#fff", "#0b0d12", 1)


def draw_lcd(v: Svg, x: float, y: float) -> dict[str, tuple[float, float]]:
    """x is where its pins are. Returns them by name."""
    top, height = y - 1.1 * P, 17.2 * P
    v.rect(x - 400, top, 430, height, "#155d3b", "#0b0d12", 2.5, 8)
    v.rect(x - 380, top + 24, 196, height - 48, "#1b1d22", "#0b0d12", 1.5, 6)
    v.rect(x - 342, top + 62, 120, height - 124, "#b5cc4a", "#0b0d12", 1.5, 3)
    pins = {}
    for i, (name, colour) in enumerate(LCD):
        py = y + i * P
        pins[name] = (x, py)
        v.pad(x, py, bool(colour))
        v.text(x - 24, py + 8, name, 24, 700, "#fff" if colour else "#7fae97", "end")
        if colour:
            v.text(x - 92, py + 7, colour, 20, 400, "#fff", "end")
    return pins


def draw_esp(v: Svg, x: float, y: float) -> dict[str, tuple[float, float]]:
    """x is its left column of pads, y its top one."""
    across = 6 * P
    v.rect(x - 28, y - 0.75 * P, across + 56, 8.75 * P, "#1f2430", "#0b0d12", 2.5, 8)
    v.rect(x + across / 2 - 100, y + 6.2 * P, 200, 2.2 * P, "#b9bdc5", "#0b0d12", 1.5, 10)
    v.text(x + across / 2, y + 7.5 * P, "USB-C", 20, 600, INK, "middle")
    v.rect(x + across / 2 - 66, y + 2.4 * P, 132, 132, "#30384a", "#0b0d12", 1.5, 3)
    v.text(x + across / 2, y + 3.4 * P, "ESP32", 20, 600, "#fff", "middle")
    v.text(x + across / 2, y + 3.95 * P, "C3", 20, 600, "#fff", "middle")
    v.rect(x + across / 2 - 77, y - 0.5 * P, 154, 1.0 * P, "none", OFF, 1.5, 2, "5 4")
    v.text(x + across / 2, y + 6, "antenna", 16, 400, OFF, "middle")
    pads = {}
    for names, px, side in ((LEFT, x, 1), (RIGHT, x + across, -1)):
        for i, name in enumerate(names):
            py = y + i * P
            pads[name] = (px, py)
            used = name in GOES_TO.values()
            v.pad(px, py, used)
            v.text(px + side * 22, py + 8, name, 22, 700, "#fff" if used else OFF, "start" if side > 0 else "end")
    return pads


def part(v: Svg, x: float, y: float, words: str) -> None:
    v.rect(x - 58, y - 24, 116, 48, "#faeeda", INK, 2.2, 7)
    v.text(x, y + 8, words, 22, 600, INK, "middle")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    v = Svg()
    v.text(60, 62, TITLE, 36, 700)
    lx, ly = 460.0, 178.0
    ex, ey = lx + 560, ly + 4.5 * P
    pins = draw_lcd(v, lx, ly)
    pads = draw_esp(v, ex, ey)

    def y(name):
        return pins[name][1]

    black, red = lx + 80, lx + 118                 # what G and 5V are shared along
    light = lx + 154                               # K, on its way up to 4
    right = pads["10"][0] + 72                     # the wires that go round to the far side
    low = y("K") + 26
    cap, one_k = lx + 250, lx + 440
    v.wire("black", [pins["VSS"], (cap, y("VSS"))], [(black, y("VSS")), (black, pads["G"][1]), pads["G"]], [pins["RW"], (black, y("RW"))])
    v.wire("red", [pins["VDD"], (red, y("VDD")), (red, y("A")), pins["A"]], [(red, pads["5V"][1]), pads["5V"]])
    v.wire("brown", [pins["V0"], (right, y("V0")), (right, pads["10"][1]), pads["10"]], [(cap, y("VSS")), (cap + 100, y("VSS")), (cap + 100, y("V0"))])
    v.wire("orange", [pins["RS"], (ex - 80, y("RS")), (ex - 80, pads["0"][1]), pads["0"]])
    v.wire("yellow", [pins["E"], (ex - 120, y("E")), (ex - 120, pads["1"][1]), pads["1"]])
    v.wire("green", [pins["D4"], (ex - 120, y("D4")), (ex - 120, pads["3"][1]), pads["3"]])
    v.wire("black", [pins["K"], (light, y("K")), (light, pads["4"][1]), pads["4"]], bridge=(light, pads["G"][1]))
    for i, (name, pad) in enumerate((("D5", "5"), ("D6", "6"), ("D7", "7"))):
        down, across, up = lx + 290 - 40 * i, low + 40 * i - 40, right + 40 * i
        v.wire(COLOUR_OF[name], [pins[name], (down, y(name)), (down, across), (up, across), (up, pads[pad][1]), pads[pad]])
    for jx, jy, colour in ((black, y("VSS"), "black"), (black, y("RW"), "black"), (red, pads["5V"][1], "red"), (cap + 100, y("V0"), "brown")):
        v.join(jx, jy, colour)
    part(v, cap, y("VSS"), "10 \u00b5F")
    v.text(cap + 78, y("VSS") - 18, "+", 28, 700)
    part(v, one_k, y("V0"), "1k")
    for name, colour in LCD:
        if colour:
            v.circle(*pins[name], 14, COLOURS[colour], INK, 2.2)
            v.circle(*pads[GOES_TO[name]], 14, COLOURS[colour], INK, 2.2)

    w, h = right + 80 + 60, low + 100
    label = TITLE + ": " + "; ".join(f"{c} wire, {n} to {GOES_TO[n]}" for n, c in LCD if c) + "; 1k between V0 and 10, and 10 \u00b5F from V0 (plus) to G"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" height="{h:.0f}" font-family="Inter, Helvetica, Arial, sans-serif" '
           f'role="img" aria-label="{escape(label)}"><title>{escape(TITLE)}</title><rect width="{w:.0f}" height="{h:.0f}" fill="#fff"/>\n' + "\n".join(v.o) + "\n</svg>\n")
    (OUT / "wiring.svg").write_text(svg, encoding="utf-8")
    print("wrote docs/images/wiring.svg")


COLOUR_OF = dict(LCD)

if __name__ == "__main__":
    main()
