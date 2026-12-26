"""The driver's core, compiled for the PC and wired to a simulated LCD.

SPDX-License-Identifier: Apache-2.0
"""
import ctypes
import pathlib
import subprocess

import pytest

from sim_lcd import Lcd

HERE = pathlib.Path(__file__).resolve().parent


@pytest.fixture(scope="session")
def library(tmp_path_factory):
    so = tmp_path_factory.mktemp("host") / "host_lcd.so"
    subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-shared", "-fPIC",
                    f"-I{HERE.parent / 'driver'}", str(HERE / "host_lcd.c"), "-o", str(so)], check=True)
    return ctypes.CDLL(str(so))


class Board:
    """An ESP32 with nothing on it but this driver. Its clock runs only while it waits."""

    PINS = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_int, ctypes.c_int)
    WAIT = ctypes.CFUNCTYPE(None, ctypes.c_uint32)

    def __init__(self, library, lcd):
        self.lib, self.lcd, self.now = library, lcd, 0.0
        self.garble = None            # changes what arrives, like a loose wire
        self.callbacks = self.PINS(self.pins), self.WAIT(self.wait)
        library.host_open(*self.callbacks)

    def pins(self, rs, four, e):
        if self.garble:
            rs, four, e = self.garble(rs, four, e)
        self.lcd.set(self.now, rs, four, e)

    def wait(self, us):
        self.now += us

    def start(self, wait_ms=100, clear=True):
        self.now += wait_ms * 1000
        self.lib.host_setup(int(clear))

    def text(self, *lines, on=True):
        self.lib.host_blank()
        for row, line in enumerate(lines):
            self.lib.host_print(row, 0, line if isinstance(line, bytes) else line.encode())
        return bool(self.lib.host_show(int(on)))


@pytest.fixture
def board(library):
    def make(**state):
        return Board(library, Lcd(**state))
    return make
