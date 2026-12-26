"""An HD44780U on its pins, from Hitachi's data sheet (ADE-207-272(Z), Rev. 0.0).

SPDX-License-Identifier: Apache-2.0

It is told of every change of RS, E and D4 to D7, with the time, and works out what is on
the glass. It is as slow as the data sheet allows, and doesn't forgive: a command that comes
before the last one is done, or a pulse that is too short, is kept in `faults`.
"""
from __future__ import annotations

SLOW = 270 / 190                      # its clock is 270 kHz, and may be as slow as 190
EXEC_US, HOME_US = 37 * SLOW, 1520 * SLOW
POWER_US = 40_000                     # from 2.7 V
T_AS, T_PW, T_DSW, T_CYCLE = 0.06, 0.45, 0.195, 1.0  # in us, for a supply below 4.5 V, the slower ones


class Lcd:
    def __init__(self, floating: int = 0xF, eight_bit: bool = True, half: int | None = None, powered_us: float = 0.0):
        self.floating = floating      # what D0 to D3 read with nothing on them: the chip pulls them up
        self.eight_bit, self.half, self.half_rs = eight_bit, half, 0
        self.lines = 1                # after power-on: 8 bit, 1 line, display off
        self.on = False
        self.increment, self.entry_shift, self.shift = True, False, 0
        self.ddram, self.cgram = [0x20] * 0x80, [0] * 0x40
        self.at, self.in_cgram = 0, False
        self.ready_at = powered_us + POWER_US
        self.pins = {"rs": 0, "e": 0, "d": 0}
        self.changed = {"rs": 0.0, "d": 0.0}
        self.e_up = self.e_last = -1e9
        self.faults: list[str] = []
        self.commands: list[tuple[int, int]] = []
        self.busy_us = 0.0

    def set(self, now: float, rs: int, d: int, e: int) -> None:
        """The levels from now on, in us. RS and data that change together with E count as before it."""
        old = dict(self.pins)
        for name, value in (("rs", rs), ("d", d)):
            if value != old[name]:
                if old["e"]:
                    self.fault(now, f"{name} changed while E was high")
                self.changed[name] = now
        self.pins = {"rs": rs, "e": e, "d": d}
        if e and not old["e"]:
            if now - self.changed["rs"] < T_AS:
                self.fault(now, "RS set too late before E")
            if now - self.e_up < T_CYCLE:
                self.fault(now, "E again too soon")
            self.e_up = now
        if old["e"] and not e:
            if now - self.e_up < T_PW:
                self.fault(now, "E pulse too short")
            if now - self.changed["d"] < T_DSW:
                self.fault(now, "data set too late")
            self.nibble(now, rs, d)

    def fault(self, now: float, what: str) -> None:
        self.faults.append(f"{now:.1f} us: {what}")

    def nibble(self, now: float, rs: int, d: int) -> None:
        if now < self.ready_at:
            self.fault(now, f"not ready for another {self.ready_at - now:.1f} us")
        if self.eight_bit:
            self.byte(now, rs, d << 4 | self.floating)
        elif self.half is None:
            self.half, self.half_rs = d, rs
        else:
            high, self.half = self.half, None
            if rs != self.half_rs:
                self.fault(now, "RS changed within a byte")
            self.byte(now, rs, high << 4 | d)

    def byte(self, now: float, rs: int, value: int) -> None:
        self.commands.append((rs, value))
        took = EXEC_US
        if rs:
            took += 4 * SLOW
            if self.in_cgram:
                self.cgram[self.at & 0x3F] = value
            else:
                self.ddram[self.at] = value
            self.step(1 if self.increment else -1)
            if self.entry_shift and not self.in_cgram:
                self.shift += 1 if self.increment else -1
        elif value & 0x80:
            self.at, self.in_cgram = value & 0x7F, False
        elif value & 0x40:
            self.at, self.in_cgram = value & 0x3F, True
        elif value & 0x20:
            self.eight_bit, self.lines = bool(value & 0x10), 2 if value & 8 else 1
            self.half = None
        elif value & 0x10:
            way = 1 if value & 4 else -1
            if value & 8:
                self.shift -= way
            else:
                self.step(way)
        elif value & 0x08:
            self.on = bool(value & 4)
        elif value & 0x04:
            self.increment, self.entry_shift = bool(value & 2), bool(value & 1)
        elif value & 0x02:
            self.at, self.in_cgram, self.shift, took = 0, False, 0, HOME_US
        elif value & 0x01:
            self.ddram = [0x20] * 0x80
            self.at, self.in_cgram, self.shift, self.increment, took = 0, False, 0, True, HOME_US
        self.ready_at = now + took

    def step(self, way: int) -> None:
        if self.in_cgram:
            self.at = (self.at + way) & 0x3F
        elif self.lines == 1:
            self.at = (self.at + way) % 0x50
        else:                         # each line has 40 places, and one leads to the other
            place = (self.at & 0x3F) + (40 if self.at & 0x40 else 0)
            place = (place + way) % 80
            self.at = place if place < 40 else 0x40 + place - 40

    def glass(self) -> list[str]:
        """What can be read on it."""
        if not self.on:
            return [" " * 16] * 2
        n = 40 if self.lines == 2 else 80
        rows = [[self.ddram[(c + self.shift) % n] for c in range(16)]]
        rows.append([self.ddram[0x40 + (c + self.shift) % n] for c in range(16)] if self.lines == 2 else [0x20] * 16)
        return ["".join({0xDF: "°", 0xE4: "µ"}.get(v, chr(v) if 0x20 <= v < 0x7F else "?") for v in row) for row in rows]
