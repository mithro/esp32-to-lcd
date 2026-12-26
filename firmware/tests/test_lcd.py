"""What the simulated LCD shows, and whether each step gave it the time it needs.

SPDX-License-Identifier: Apache-2.0
"""
import itertools

import pytest

SCREEN = ["ESP32 LCD  1.2.3", "No WiFi  0:00:12"]


def test_after_power_on(board):
    b = board()
    b.start()
    b.text(*SCREEN)
    assert b.lcd.glass() == SCREEN
    assert b.lcd.faults == []
    assert not b.lcd.eight_bit and b.lcd.lines == 2


def test_the_simulated_lcd_notices_a_start_that_is_too_early(board):
    b = board()
    b.start(wait_ms=20)
    assert "not ready" in b.lcd.faults[0]


@pytest.mark.parametrize("floating", [0x0, 0x5, 0xF])
@pytest.mark.parametrize("half", [None, *range(16)])
def test_the_esp32_restarted_and_the_lcd_did_not(board, half, floating):
    """It may be left in 4-bit mode, with any first half of a byte in it."""
    b = board(eight_bit=False, half=half, floating=floating, powered_us=-1e9)
    b.lcd.ddram[:] = [0x58] * 0x80
    b.start()
    b.text(*SCREEN)
    assert b.lcd.glass() == SCREEN
    # A first half that was a character has RS high, the second half has it low
    assert [f for f in b.lcd.faults if "RS changed within a byte" not in f] == []


@pytest.mark.parametrize("command", [0x01, 0x04, 0x05, 0x07, 0x08, 0x18, 0x1C, 0x20, 0x30, 0x38, 0x45, 0xC5])
def test_a_disturbance_is_gone_after_the_next_set_up(board, command):
    """Whatever stray command got through: shifted, one line, off, 8 bit, cleared."""
    b = board()
    b.start()
    b.text(*SCREEN)
    for _ in range(3):
        b.lcd.byte(b.now, 0, command)
        b.now += 5000
    b.start(wait_ms=0, clear=False)
    assert b.lcd.glass() == SCREEN


def test_a_loose_wire_is_put_right(board):
    b = board()
    b.start()
    b.text(*SCREEN)
    count = itertools.count()
    b.garble = lambda rs, four, e: (rs, four, e if next(count) % 7 else 0)   # some pulses are missing
    b.text("this gets lost", "somewhere")
    b.garble = None
    b.now += 1e6
    b.start(wait_ms=0, clear=False)
    assert b.lcd.glass() == ["this gets lost  ", "somewhere       "]


def test_putting_right_does_not_blank_it(board):
    b = board()
    b.start()
    b.text(*SCREEN)
    b.lcd.commands.clear()
    b.start(wait_ms=0, clear=False)
    assert b.lcd.faults == []
    assert (0, 0x01) not in b.lcd.commands and (0, 0x08) not in b.lcd.commands


def test_nothing_is_sent_when_nothing_changed(board):
    b = board()
    b.start()
    assert b.text(*SCREEN)
    before = b.now
    assert not b.text(*SCREEN)
    assert b.now == before


def test_off_and_on(board):
    b = board()
    b.start()
    b.text(*SCREEN, on=False)
    assert b.lcd.glass() == [" " * 16] * 2
    b.text(*SCREEN)
    assert b.lcd.glass() == SCREEN


@pytest.mark.parametrize("text, glass", [
    ("Hello", ["Hello", ""]),
    ("0123456789abcdefghij", ["0123456789abcdef", "ghij"]),
    ("0123456789abcdef0123456789abcdefXYZ", ["0123456789abcdef", "0123456789abcdef"]),
    ("one\ntwo\nthree", ["one", "two"]),
    ("21.5 °C 3 µA", ["21.5 °C 3 µA", ""]),
    ("naïve – 漢 🙂 x", ["na?ve ? ? ? x", ""]),
    (b"\xdf and a cut \xc3", ["° and a cut ?", ""]),
    ("", ["", ""]),
])
def test_text(board, text, glass):
    b = board()
    b.start()
    b.text("x" * 32)
    b.text(text)
    assert [line.rstrip() for line in b.lcd.glass()] == glass
    assert b.lcd.faults == []


def test_text_at_a_place(board):
    b = board()
    b.start()
    b.text("0123456789abcdef", "0123456789abcdef")
    for row, col, text in ((0, 14, b"XYZ"), (1, 15, b"??"), (0, 40, b"no"), (7, 0, b"no"), (-1, 0, b"no"), (0, -3, b"no")):
        b.lib.host_print(row, col, text)
    b.lib.host_show(1)
    assert b.lcd.glass() == ["0123456789abcdXY", "Z123456789abcde?"]


def test_how_long_it_takes(board):
    """Tasmota's main loop stands still for this long."""
    b = board()
    b.start()
    before = b.now
    b.text(*SCREEN)
    assert b.now - before < 4000
    before = b.now
    b.start(wait_ms=0, clear=False)
    assert b.now - before < 15000


def test_contrast(library):
    duty = [library.host_duty(c) for c in range(101)]
    assert duty[100] == 0 and duty[0] == 511
    assert all(a > b for a, b in zip(duty, duty[1:]))
    assert library.host_duty(1000) == 0


def test_brightness(library):
    on = [library.host_light(b) for b in range(101)]
    assert on[0] == 0 and on[1] == 1 and on[100] == 1023
    assert all(a <= b for a, b in zip(on, on[1:])) and all(o > 0 for o in on[1:])
    assert library.host_light(1000) == 1023


def test_a_contrast_kept_by_0_1_0_looks_the_same(library):
    """Its PWM took duties of 0 to 255, but got (100 - contrast) * 1023 / 200 of them."""
    for old in range(101):
        new = library.host_from_010(old)
        volts_then = min((100 - old) * 1023 // 200, 255) / 256
        volts_now = library.host_duty(new) / 1024
        assert 0 <= new <= 100
        if old >= 75:                 # below, it was more than 0.2.0 can do, and nothing could be read
            assert abs(volts_then - volts_now) < 0.02, old
