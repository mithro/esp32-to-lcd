"""What the LCD says about itself, screen by screen, as somebody in front of it sees it.

SPDX-License-Identifier: Apache-2.0
"""
import ctypes

import pytest

OFF, NONE, SETUP, CONNECTING, CONNECTED = range(5)
TICK = 50


class Screen:
    """The LCD with time running. `seen` holds each new screen: when, how, and its two lines."""

    def __init__(self, board, contrast=60, net=NONE, ssid="", ip="", start=1000):
        self.b, self.ui, self.now = board, board.lib, start
        self.ui.host_ui_state.restype = ctypes.c_char_p
        self.b.start()
        self.net(net, ssid, ip)
        self.ui.host_ui_open(contrast, self.now)
        self.seen, self.level, self.saved = [], None, []
        self.run(0)

    def net(self, net, ssid="", ip=""):
        self.ui.host_ui_net(net, ssid.encode(), ip.encode(), b"1.2.3")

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

    def sweep(self, on=1):
        self.ui.host_ui_sweep(on, self.now)
        self.run(0)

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


@pytest.fixture
def screen(board):
    return lambda **how: Screen(board(), **how)


def test_it_starts_by_itself(screen):
    """The version, then right away how it stands. The contrast stays as it is, for as long as one likes."""
    s = screen(contrast=72, net=CONNECTED, ssid="Example", ip="192.0.2.7")
    assert (s.lines, s.level, s.state) == (("ESP32 LCD  1.2.3", "Starting"), 72, "starting")
    s.run(2.4)
    assert len(s.seen) == 1
    s.run(0.1)
    assert (s.lines, s.state) == (("Open in browser:", "192.0.2.7"), "WiFi connected")
    s.run(600)
    assert {level for _, level, *_ in s.seen} == {72} and s.saved == []


@pytest.mark.parametrize("net", range(5))
def test_nothing_asks_for_a_press(screen, net):
    s = screen(net=net, ssid="Example", ip="192.0.2.7")
    s.run(200)
    s.sweep()
    s.run(200)
    s.ui.host_ui_slide(50, s.now)
    s.run(20)
    said = " ".join(one + " " + two for *_, one, two in s.seen).lower()
    assert not any(word in said for word in ("press", "boot", "button", "restart"))
    assert all(one for *_, one, two in s.seen) and s.b.lcd.faults == []


def test_the_contrast_test_goes_there_and_back_and_ends(screen):
    s = screen(contrast=72)
    s.run(3)
    s.take()
    s.sweep()
    assert s.state == "contrast test"
    s.run(140)
    shown = [x for x in s.seen if x[2] == "Contrast test"]
    assert [x[1] for x in shown] == [100, *range(95, 39, -5), *range(45, 101, 5)]
    assert all(x[3] == f"level {x[1]}%" for x in shown)              # what it says is what it is
    assert {b[0] - a[0] for a, b in zip(shown, shown[1:])} == {5000}
    assert (s.level, s.saved, s.state) == (72, [], "WiFi not set up")


def test_the_contrast_test_can_be_stopped_and_started_again(screen):
    s = screen(contrast=72)
    s.run(3)
    s.sweep()
    s.run(80)
    assert s.level == 60                             # on the way back
    s.sweep(0)
    assert (s.level, s.state) == (72, "WiFi not set up")
    s.take()
    s.sweep()
    s.run(11)
    assert s.take()[1:] == [("Contrast test", f"level {n}%") for n in (100, 95, 90)]


def test_a_command_sets_the_contrast(screen):
    s = screen()
    s.run(3)
    s.ui.host_ui_choose(33, s.now)
    s.run(0)
    assert (s.lines, s.level, s.saved, s.state) == (("Contrast saved", "at level 33%"), 33, [33], "contrast saved")
    s.run(3.9)
    assert s.lines[0] == "Contrast saved"
    s.run(0.1)
    assert (s.lines[0], s.level) == ("WiFi not set up", 33)


def test_a_slider_is_kept_once_it_stays(screen):
    s = screen()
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


def test_a_slider_stops_the_contrast_test(screen):
    s = screen()
    s.sweep()
    s.run(12)
    s.ui.host_ui_slide(50, s.now)
    s.run(20)
    assert (s.saved, s.level) == ([50], 50) and s.state == "WiFi not set up"


@pytest.mark.parametrize("net, ssid, ip, state, want", [
    (OFF, "Example", "", "WiFi off", [("WiFi is off", "On for   0:00:0")]),
    (NONE, "", "", "WiFi not set up", [("WiFi not set up", "On for   0:00:0")]),
    (SETUP, "tasmota-0A1B2C-6956", "192.0.2.1", "WiFi not set up, set-up network open",
     [("WiFi not set up", "On for   0:00:0"), ("To set it up,", "join its WiFi:"), ("tasmota-0A1B2C-6", "956"), ("and then open", "192.0.2.1")]),
    (CONNECTING, "Example", "", "WiFi connecting", [("WiFi connecting", "On for   0:00:0"), ("Trying to join", "Example")]),
    (CONNECTED, "Example", "192.0.2.7", "WiFi connected", [("Open in browser:", "192.0.2.7"), ("WiFi connected", "Example")]),
])
def test_the_wifi(screen, net, ssid, ip, state, want):
    s = screen(net=net, ssid=ssid, ip=ip, start=0)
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
    s = screen(net=CONNECTING, ssid="Example")
    s.run(9)
    s.net(CONNECTED, "Example", "192.0.2.7")
    s.run(0)
    assert s.lines == ("Open in browser:", "192.0.2.7")


@pytest.mark.parametrize("connected_before", [0, 3600])
def test_a_network_that_does_not_answer(screen, connected_before):
    s = screen(net=CONNECTED if connected_before else CONNECTING, ssid="Example", ip="192.0.2.7")
    s.run(connected_before)
    s.net(CONNECTING, "Example")
    s.run(0)
    s.run(59)
    assert ("Can't join WiFi:", "Example") not in s.take()
    s.run(14)
    seen = s.take()
    assert ("Can't join WiFi:", "Example") in seen and ("Is it in range?", "Password right?") in seen
    assert any(one == "Still trying" and two.startswith("On for") for one, two in seen)
    s.net(CONNECTED, "Example", "192.0.2.7")
    s.run(0)
    assert s.state == "WiFi connected"


@pytest.mark.parametrize("net", range(5))
def test_text_stays(screen, net):
    """Whatever the WiFi does, and after the contrast has been set."""
    s = screen(net=net, ssid="Example", ip="192.0.2.7")
    s.run(3)
    s.ui.host_ui_text(b"Oven\n21.5 \xc2\xb0C")
    s.run(0)
    s.take()
    s.run(600)
    assert (s.take(), s.state) == ([("Oven", "21.5 °C")], "showing text")
    s.ui.host_ui_choose(70, s.now)
    s.run(4)
    assert s.lines == ("Oven", "21.5 °C")


def test_two_lines_from_the_page(screen):
    s = screen(net=CONNECTED, ssid="Example", ip="192.0.2.7")
    s.run(3)
    for sent, lines in (((b"Oven", b"21.5 \xc2\xb0C"), ("Oven", "21.5 °C")), ((b"", b"only here"), ("", "only here")),
                        ((b"0123456789abcdefXY", b"second"), ("0123456789abcdef", "XYcond"))):
        s.ui.host_ui_lines(*sent)
        s.run(0)
        assert s.lines == lines
    s.ui.host_ui_lines(b"", b"")
    s.run(0)
    assert s.state == "WiFi connected" and s.lines[0] in ("Open in browser:", "WiFi connected")


def test_the_time_since_power_on(screen):
    s = screen(start=(123 * 3600 + 45 * 60 + 6) * 1000 - 2500)
    s.run(2.5)
    assert s.lines == ("WiFi not set up", "On for 123:45:06")


@pytest.mark.parametrize("before", [1000, 4000, 7000, 30000, 134000, 150000])
def test_it_goes_on_when_the_clock_starts_over(screen, before):
    """millis() does after 49 days. ctypes cuts the time to 32 bits, like the chip."""
    runs = []
    for start in (1000, (1 << 32) - before):
        s = screen(net=CONNECTED, ssid="Example", ip="192.0.2.7", start=start)
        s.run(3)
        s.sweep()
        s.run(130)
        s.ui.host_ui_slide(50, s.now)
        s.run(20)
        runs.append([(t - start, *rest) for t, *rest in s.seen])
    assert runs[0] == runs[1] and len(runs[0]) > 30
