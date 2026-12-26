"""What the LCD says about itself, screen by screen, as somebody in front of it sees it.

SPDX-License-Identifier: Apache-2.0
"""
import ctypes

import pytest

OFF, NONE, SETUP, CONNECTING, CONNECTED = range(5)
TICK = 50


class Screen:
    """The LCD with time running. `seen` holds each new screen: when, how, and its two lines."""

    def __init__(self, board, chosen=-1, net=NONE, ssid="", ip="", start=1000):
        self.b, self.ui, self.now = board, board.lib, start
        self.ui.host_ui_state.restype = ctypes.c_char_p
        self.b.start()
        self.net(net, ssid, ip)
        self.ui.host_ui_open(chosen, self.now)
        self.seen, self.level, self.saved = [], None, []
        self.run(0)

    def net(self, net, ssid="", ip=""):
        self.ui.host_ui_net(net, ssid.encode(), ip.encode(), b"0.3.0")

    def tick(self):
        self.level = self.ui.host_ui_tick(self.now)
        saved = self.ui.host_ui_saved()
        if saved >= 0:
            self.saved.append(saved)
        self.b.lib.host_show(1)
        lines = tuple(line.rstrip() for line in self.b.lcd.glass())
        if not self.seen or self.seen[-1][1:] != (self.level, *lines):
            self.seen.append((self.now, self.level, *lines))

    def run(self, seconds):
        end = self.now + seconds * 1000
        self.tick()
        while self.now < end:
            self.now += TICK
            self.tick()

    def press(self):
        self.ui.host_ui_press(self.now)
        self.tick()

    def until(self, *lines, limit=200):
        end = self.now + limit * 1000
        while self.lines != lines:
            assert self.now < end, f"{lines} never came, only {self.seen}"
            self.run(TICK / 1000)

    @property
    def lines(self):
        return self.seen[-1][2:]

    @property
    def state(self):
        return self.ui.host_ui_state().decode()

    def take(self):
        """The screens since the last time, without the time and the contrast."""
        out = [s[2:] for s in self.seen]
        self.seen = self.seen[-1:]
        return out


EXPLAIN = [("Next: I try each", "contrast level"), ("Press BOOT when", "text looks clear")]
ASK = ("Is this clear?", "Then press BOOT")


@pytest.fixture
def screen(board):
    return lambda **how: Screen(board(), **how)


def test_a_new_board(screen):
    s = screen()
    assert (s.lines, s.level, s.state) == (("ESP32 LCD  0.3.0", "Starting"), 60, "starting")
    s.until(*EXPLAIN[0])
    assert (s.level, s.state) == (60, "about to try contrast levels")
    s.until("Trying contrast", "level 100%")
    assert s.state == "trying contrast levels"
    assert s.take()[:3] == [("ESP32 LCD  0.3.0", "Starting"), *EXPLAIN]


def test_nothing_moves_before_it_is_explained(screen):
    s = screen()
    s.until("Trying contrast", "level 100%")
    before = s.seen[:-1]
    assert {level for _, level, *_ in before} == {60}
    assert s.seen[-1][0] - before[1][0] == 8000      # that is how long there was to read it


def test_trying_goes_there_and_back_without_a_jump(screen):
    s = screen()
    s.until("Trying contrast", "level 100%")
    s.take()
    s.until("Contrast not set", "BOOT: try levels")
    levels = [100, *range(95, 39, -5), *range(45, 101, 5)]
    shown = [x for x in s.seen if x[2] == "Trying contrast"]
    assert [x[1] for x in shown] == levels
    assert all(x[3] == f"level {x[1]}%" for x in shown)              # what it says is what it is
    assert {b[0] - a[0] for a, b in zip(shown, shown[1:])} == {5000}
    assert {x[2:] for x in s.seen} - {x[2:] for x in shown} == {ASK, ("Contrast not set", "BOOT: try levels")}
    assert s.level == 60 and s.saved == []           # nobody pressed: back to one that can be read


@pytest.mark.parametrize("wait, kept", [(0.4, 80), (0.6, 75), (3, 75), (4.9, 75)])
def test_boot_keeps_what_was_clear(screen, wait, kept):
    """Whoever presses right after a change had made up their mind before it."""
    s = screen()
    s.until("Trying contrast", "level 75%")
    s.run(wait)
    s.press()
    assert (s.lines, s.level, s.saved, s.state) == (("Contrast saved", f"at level {kept}%"), kept, [kept], "contrast saved")
    s.take()
    s.run(8.1)
    after = s.take()
    assert after[1] == ("To change it,", "press BOOT again") and after[2][0] == "WiFi not set up"
    assert (s.level, s.saved) == (kept, [kept])


def test_boot_while_it_explains_keeps_what_is_there(screen):
    s = screen()
    s.until(*EXPLAIN[1])
    s.press()
    assert s.saved == [60] and s.lines == ("Contrast saved", "at level 60%")


def test_boot_later_starts_again_and_loses_nothing(screen):
    s = screen(chosen=72)
    s.run(5)
    assert (s.level, s.saved) == (72, [])
    s.press()
    assert (s.lines, s.level) == (EXPLAIN[0], 72)
    s.until("Trying contrast", "level 100%")
    s.run(130)
    assert (s.level, s.saved, s.state) == (72, [], "WiFi not set up")


def test_no_contrast_yet_is_said_between_the_others(screen):
    s = screen(net=CONNECTED, ssid="Example", ip="192.0.2.7")
    s.until("Contrast not set", "BOOT: try levels")
    s.take()
    s.run(15.9)
    assert s.take() == [("Contrast not set", "BOOT: try levels"), ("Open in browser:", "192.0.2.7"),
                        ("Contrast not set", "BOOT: try levels"), ("WiFi connected", "Example")]


@pytest.mark.parametrize("net, ssid, ip, state, want", [
    (OFF, "Example", "", "WiFi off", [("WiFi is off", "On for   0:00:0")]),
    (NONE, "", "", "WiFi not set up", [("WiFi not set up", "On for   0:00:0")]),
    (SETUP, "tasmota-0A1B2C-6956", "192.0.2.1", "WiFi not set up, set-up network open",
     [("WiFi not set up.", "To do it, join"), ("tasmota-0A1B2C-6", "956"), ("and then open", "192.0.2.1")]),
    (CONNECTING, "Example", "", "WiFi connecting", [("WiFi connecting", "On for   0:00:0"), ("Trying to join", "Example")]),
    (CONNECTED, "Example", "192.0.2.7", "WiFi connected", [("Open in browser:", "192.0.2.7"), ("WiFi connected", "Example")]),
])
def test_the_wifi(screen, net, ssid, ip, state, want):
    s = screen(chosen=60, net=net, ssid=ssid, ip=ip, start=0)
    s.run(2.5)
    s.take()
    s.run(4 * len(want) - 0.1)
    got = []
    for one, two in s.take():
        page = (one, two[:15] if two.startswith("On for") else two)
        if page not in got:
            got.append(page)
    assert got == want and s.state == state


def test_a_change_of_the_wifi_shows_at_once(screen):
    s = screen(chosen=60, net=CONNECTING, ssid="Example")
    s.run(9)
    s.net(CONNECTED, "Example", "192.0.2.7")
    s.run(0)
    assert s.lines == ("Open in browser:", "192.0.2.7")


def test_text_stays_until_boot_is_pressed(screen):
    s = screen(net=CONNECTED, ssid="Example", ip="192.0.2.7", chosen=60)
    s.run(3)
    s.ui.host_ui_text(b"Oven\n21.5 \xc2\xb0C")
    s.run(20)
    assert (s.lines, s.state) == (("Oven", "21.5 °C"), "showing text")
    s.press()
    assert s.lines == EXPLAIN[0]
    s.press()
    s.until("Oven", "21.5 °C", limit=9)


def test_commands(screen):
    s = screen(chosen=60)
    s.run(3)
    s.ui.host_ui_choose(33, s.now)
    s.run(0)
    assert (s.lines, s.level, s.saved) == (("Contrast saved", "at level 33%"), 33, [33])
    s.ui.host_ui_sweep(1, s.now)
    s.run(20)
    assert s.state == "trying contrast levels"
    s.ui.host_ui_sweep(0, s.now)
    s.run(0)
    assert (s.level, s.state) == (33, "WiFi not set up")


def test_the_time_since_power_on(screen):
    s = screen(chosen=60, start=(123 * 3600 + 45 * 60 + 6) * 1000 - 2500)
    s.run(2.5)
    assert s.lines == ("WiFi not set up", "On for 123:45:06")


@pytest.mark.parametrize("before", [1000, 5000, 9000, 12000, 30000])
def test_it_goes_on_when_the_clock_starts_over(screen, before):
    """millis() does after 49 days. ctypes cuts the time to 32 bits, like the chip."""
    runs = []
    for start in (1000, (1 << 32) - before):
        s = screen(start=start)
        s.run(160)
        runs.append([(t - start, level, *lines) for t, level, *lines in s.seen if "On for" not in lines[1]])
    assert runs[0] == runs[1] and len(runs[0]) > 50


def test_how_long_each_screen_stays(screen):
    s = screen()
    s.until("Trying contrast", "level 90%")
    times = [t - 1000 for t, *_ in s.seen]
    assert times == [0, 2500, 6500, 10500, 12500, 15500, 17500, 20500]


def test_a_press_as_trying_begins_keeps_what_was_there(screen):
    for chosen, kept in ((-1, 60), (72, 72)):
        s = screen(chosen=chosen)
        s.run(3)
        if chosen > 0:
            s.press()
        s.until("Trying contrast", "level 100%")
        s.run(0.2)
        s.press()
        assert s.saved == [kept]


def test_trying_again_after_a_press_on_the_way_back(screen):
    s = screen()
    s.until("Trying contrast", "level 40%")
    s.until("Trying contrast", "level 55%")
    s.run(1)
    s.press()
    s.run(9)
    s.press()
    s.until("Trying contrast", "level 100%")
    s.until("Trying contrast", "level 95%", limit=6)
    s.until("Trying contrast", "level 90%", limit=6)


def test_it_explains_where_it_can_be_read(screen):
    """Somebody has set a contrast at which there is nothing to be seen."""
    s = screen(chosen=0)
    s.run(3)
    assert s.level == 0
    s.press()
    assert (s.lines, s.level) == (EXPLAIN[0], 60)


def test_a_network_that_does_not_answer(screen):
    s = screen(chosen=60, net=CONNECTING, ssid="Example")
    s.run(59)
    assert ("Can't join WiFi:", "Example") not in s.take()
    s.run(14)
    seen = s.take()
    assert ("Can't join WiFi:", "Example") in seen and ("Is it in range?", "Password right?") in seen
    s.net(CONNECTED, "Example", "192.0.2.7")
    s.run(0)
    assert s.state == "WiFi connected"


def test_every_screen_fits_and_is_never_blank(screen):
    s = screen(net=SETUP, ssid="tasmota-0A1B2C-6956", ip="192.0.2.1")
    s.run(200)
    assert all(one and two for _, _, one, two in s.seen)
    assert s.b.lcd.faults == []


def test_a_slider_is_kept_once_it_stays(screen):
    s = screen(chosen=60)
    s.run(3)
    for level in range(61, 75):
        s.ui.host_ui_slide(level, s.now)
        s.run(0.3)
        assert (s.lines, s.level, s.saved) == (("Setting contrast", f"level {level}%"), level, [])
    assert s.state == "setting contrast"
    s.run(2)
    assert (s.lines, s.level, s.saved) == (("Contrast saved", "at level 74%"), 74, [74])
    s.run(20)
    assert (s.level, s.saved) == (74, [74])


def test_a_slider_stops_the_trying(screen):
    s = screen()
    s.until("Trying contrast", "level 80%")
    s.ui.host_ui_slide(50, s.now)
    s.run(9)
    assert s.saved == [50] and s.state == "contrast saved"


def test_two_lines_from_the_page(screen):
    s = screen(chosen=60, net=CONNECTED, ssid="Example", ip="192.0.2.7")
    s.run(3)
    s.ui.host_ui_lines(b"Oven", b"21.5 \xc2\xb0C")
    s.run(0)
    assert s.lines == ("Oven", "21.5 °C")
    s.ui.host_ui_lines(b"", b"only here")
    s.run(0)
    assert s.lines == ("", "only here")
    s.ui.host_ui_lines(b"0123456789abcdefXY", b"second")
    s.run(0)
    assert s.lines == ("0123456789abcdef", "XYcond")
    s.ui.host_ui_lines(b"", b"")
    s.run(0)
    assert s.state == "WiFi connected" and s.lines[0] in ("Open in browser:", "WiFi connected")


def test_the_lcd_is_lit_until_it_has_said_what_it_kept(screen):
    """Also with its power or backlight off."""
    s = screen(chosen=72)
    s.run(3)
    assert not s.ui.host_ui_in_use()
    s.press()
    assert s.ui.host_ui_in_use()
    s.press()
    assert s.lines[0] == "Contrast saved" and s.ui.host_ui_in_use()
    s.run(8.1)
    assert not s.ui.host_ui_in_use()
