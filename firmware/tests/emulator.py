#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Start the built image in Espressif's emulator, and read the LCD on its pins.

SPDX-License-Identifier: Apache-2.0

    uv run firmware/tests/emulator.py --qemu path/to/qemu-system-riscv32

It needs firmware/dist/ from build.py, gdb-multiarch, and qemu-system-riscv32 from
https://github.com/espressif/qemu/releases. The emulator writes down each access to the
chip's registers. Those of the GPIO pins go to the simulated LCD of sim_lcd.py, and
those of the PWM unit say what V0 gets. Commands and the button go in through gdb.

The emulator has no Wi-Fi and no USB, so the image is told that Wi-Fi is off. Everything else is
the image as it goes on a board.
"""
from __future__ import annotations

import argparse
import atexit
import json
import os
import pathlib
import re
import select
import signal
import subprocess
import tempfile
import threading
import time

from sim_lcd import Lcd

DIST = pathlib.Path(__file__).resolve().parent.parent / "dist"
IMAGE, ELF = DIST / "tasmota32c3-lcd.factory.bin", DIST / "tasmota32c3-lcd.elf"
RS, E, DATA, V0, LIGHT, BOOT = 0, 1, (3, 5, 6, 7), 10, 4, 9
GPIO, LEDC = 0x60004000, 0x60019000
LIGHT_PAD = 0x60009004 + 4 * LIGHT     # IO_MUX: how strong the pin is, among other things
CLOCK_HI, CLOCK_LO = 0x60023040, 0x60023044  # the chip's own clock, in 16ths of a microsecond
ACCESS = re.compile(r"memory_region_ops_(\w+) cpu \S+ mr \S+ addr 0x([0-9a-f]+) value 0x([0-9a-f]+)")
PWM_SIGNAL = 45                       # LEDC_LS_SIG_OUT0: channel 0. The others follow
LOG = 8192                            # more than Tasmota keeps


class Board:
    def __init__(self, qemu: str, flash: pathlib.Path, port: int):
        self.lcd = Lcd()
        self.out = self.enabled = 0
        self.now, self.before, self.clock_hi, self.waiting = 0.0, 0.0, 0, []
        self.signal, self.inverted = {}, {}                    # by pin
        self.duties, self.timer = {}, {}                       # by PWM channel
        self.bits, self.divider = {}, {}                       # by PWM timer
        self.pad = 0
        reading, writing = os.pipe()
        self.qemu = subprocess.Popen(
            [qemu, "-M", "esp32c3", "-display", "none", "-monitor", "none", "-serial", "null", "-S", "-gdb", f"tcp:127.0.0.1:{port}",
             "-drive", f"file={flash},if=mtd,format=raw", "-global", "driver=timer.esp32c3.timg,property=wdt_disable,value=true",
             # Time goes by the instructions. By the PC's clock, the emulator now and then loses a
             # timer interrupt, and the chip then sleeps for ever, whatever firmware is on it.
             "-icount", "shift=3,align=off,sleep=on",
             "-trace", "memory_region_ops_*"], stdout=subprocess.DEVNULL, stderr=writing)
        self.said = []                                         # by the emulator itself, such as why it doesn't start
        os.close(writing)
        threading.Thread(target=self.watch, args=(reading,), daemon=True).start()
        self.gdb = subprocess.Popen(["gdb-multiarch", "-q", "-nx", str(ELF)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        atexit.register(self.close)                            # also when a check goes wrong half way
        os.set_blocking(self.gdb.stdout.fileno(), False)
        time.sleep(0.5)
        for line in ("set confirm off", "set pagination off", "set width 0", "set architecture riscv:rv32", f"target remote 127.0.0.1:{port}"):
            self.ask(line)
        if self.qemu.poll() is not None:
            raise SystemExit("The emulator doesn't run:\n" + "".join(self.said))
        self.without_wifi()

    def without_wifi(self) -> None:
        self.ask("thbreak WifiConnect")
        self.ask("continue")
        self.ask("set var Settings->flag4.network_wifi = 0")

    def until_restart(self) -> None:
        self.ask("delete")
        self.ask("thbreak setup")
        self.ask("continue")
        self.without_wifi()

    def watch(self, fd: int) -> None:
        for line in os.fdopen(fd, errors="replace"):
            m = ACCESS.match(line)
            if not m:
                self.said.append(line)
                continue
            write, address, value = m[1] == "write", int(m[2], 16), int(m[3], 16)
            if not write:
                if address == CLOCK_HI:
                    self.clock_hi = value
                elif address == CLOCK_LO:
                    # After each change of the pins, the firmware reads the clock to wait by it. So
                    # that is when the change was made.
                    clock = (self.clock_hi << 32 | value) / 16
                    if self.before + clock < self.now - 1e6:   # it starts from 0 when the chip does
                        self.before = self.now
                    self.now = max(self.now, self.before + clock)
                    for change in self.waiting:
                        self.gpio(*change)
                    self.waiting = []
            elif GPIO <= address < GPIO + 0x1000:
                self.waiting.append((address - GPIO, value))
            elif address == LIGHT_PAD:
                self.pad = value
            elif LEDC <= address < LEDC + 0x100:
                self.ledc(address - LEDC, value)

    def gpio(self, register: int, value: int) -> None:
        if register == 0x04:
            self.out = value
        elif register == 0x08:
            self.out |= value
        elif register == 0x0C:
            self.out &= ~value
        elif register == 0x20:
            self.enabled = value
        elif register == 0x24:
            self.enabled |= value
        elif register == 0x28:
            self.enabled &= ~value
        else:
            if 0x554 <= register <= 0x554 + 4 * 21:
                self.signal[(register - 0x554) // 4] = value & 0xFF
                self.inverted[(register - 0x554) // 4] = value >> 8 & 1
            return
        level = self.out & self.enabled
        self.lcd.set(self.now, level >> RS & 1, sum((level >> pin & 1) << i for i, pin in enumerate(DATA)), level >> E & 1)

    def ledc(self, register: int, value: int) -> None:
        # The emulator doesn't keep what is written here, so a register that is written part by part
        # shows only that part each time
        channel, what = divmod(register, 0x14)
        if channel < 6 and what == 0x08:
            self.duties[channel] = value >> 4
        elif channel < 6 and what == 0x00 and value < 4:
            self.timer[channel] = value
        elif 0xA0 <= register < 0xC0 and 0 < value < 16:
            self.bits[(register - 0xA0) // 8] = value
        elif 0xA0 <= register < 0xC0 and 16 <= value < 1 << 22:
            self.divider[(register - 0xA0) // 8] = (value >> 4) / 256

    def high(self, pin: int) -> float:
        """For how many percent of the time a PWM pin is high, by all that decides it."""
        channel = self.signal[pin] - PWM_SIGNAL
        on = 100 * self.duties[channel] / (1 << self.bits[self.timer[channel]])
        return round(100 - on if self.inverted[pin] else on, 1)

    def khz(self, pin: int) -> float:
        timer = self.timer[self.signal[pin] - PWM_SIGNAL]
        return round(40e3 / (1 << self.bits[timer]) / self.divider[timer], 1)

    @property
    def light(self) -> float:
        """For how many percent of the time the backlight is on: while GPIO4 is low."""
        return round(100 - self.high(LIGHT), 1)

    def ask(self, line: str, wait: float = 40) -> str:
        """One line to gdb, and its answer."""
        self.gdb.stdin.write(f"{line}\necho <<end>>\\n\n".encode())
        self.gdb.stdin.flush()
        out, end = b"", time.monotonic() + wait
        while b"<<end>>\n" not in out:
            if time.monotonic() > end:
                raise SystemExit(f"gdb gave no answer to {line!r}: {out.decode(errors='replace')}")
            select.select([self.gdb.stdout], [], [], 1)
            out += self.gdb.stdout.read() or b""
        return out.decode(errors="replace").replace("(gdb) ", "").split("<<end>>")[0].strip()

    def run(self, seconds: float) -> None:
        self.gdb.stdin.write(b"continue\n")
        self.gdb.stdin.flush()
        time.sleep(seconds)
        self.gdb.stdin.write(b"echo <<stopped>>\\n\n")
        self.gdb.stdin.flush()
        out = b""
        for _ in range(20):                                    # one that comes at a breakpoint can get lost
            self.gdb.send_signal(signal.SIGINT)
            select.select([self.gdb.stdout], [], [], 2)
            time.sleep(0.1)
            out += self.gdb.stdout.read() or b""
            if b"<<stopped>>\n" in out:
                return
        raise SystemExit("The emulator doesn't stop")

    def until_first(self, line: str) -> bool:
        return self.until(line, None)

    def until(self, *want: str | None, tries: int = 30) -> bool:
        """Let it run until both lines are there, or the first for a second that is None. The emulator takes 2 s for each second of the chip's, so
        this makes the screens a second older each time."""
        for _ in range(tries):
            if all(w in (None, is_there) for w, is_there in zip(want, lines(self))):
                return True
            self.at_tick()
            for since in ("since", "level_since", "screens"):
                self.ask(f"set var Lcd.ui.{since} = Lcd.ui.{since} - 1000")
            self.run(0.2)
        return False

    def at_tick(self) -> None:
        """Stop where the driver isn't at work, and where a command can be given."""
        self.ask("thbreak Xdrv74 if function == FUNC_EVERY_50_MSECOND")
        for _ in range(5):                                     # a late SIGINT of run() can stop it elsewhere
            if "Xdrv74" in self.ask("continue"):
                return
        raise SystemExit("The firmware stands still:\n" + self.ask("bt"))

    def command(self, text: str, seconds: float = 0.4) -> dict:
        """What the board answers to a command, from its own log."""
        self.at_tick()
        before = self.log()
        quoted = text.replace("\\", "\\\\").replace('"', '\\"')
        self.ask(f'call (void)ExecuteCommand("{quoted}", 0)')
        self.run(seconds)
        new = [line for line in self.log() if line not in before]
        answers = [line.split(" = ", 1)[1] for line in new if " = {" in line]
        return json.loads(answers[-1]) if answers else {}

    def log(self) -> list[str]:
        with tempfile.NamedTemporaryFile() as f:
            self.ask(f"dump binary memory {f.name} TasmotaGlobal.log_buffer TasmotaGlobal.log_buffer+{LOG}")
            return [part.decode(errors="replace") for part in pathlib.Path(f.name).read_bytes().split(b"\0")[0].split(b"\1")]

    def press(self, down: bool) -> None:
        """The BOOT button. The emulator reads every input as low, so letting go is what has to be made up."""
        self.ask("delete")
        self.ask(f"hbreak gpio_get_level if $a0 == {BOOT}")
        self.ask(f"commands\nsilent\nset $a0 = {0 if down else 1}\nset $pc = $ra\ncontinue\nend")
        self.run(0.6)

    def close(self) -> None:
        self.gdb.kill()
        self.qemu.kill()
        self.gdb.wait()
        self.qemu.wait()


def check(name: str, got, want) -> None:
    print(f"  {'ok  ' if got == want else 'WRONG'} {name}: {got}" + ("" if got == want else f", not {want}"), flush=True)
    if got != want:
        check.failed.append(name)


check.failed = []


def of_v0(contrast: int) -> float:
    return round(100 * ((100 - contrast) * 1023 // 200) / 1024, 1)


def lines(board: Board) -> list[str]:
    return [line.rstrip() for line in board.lcd.glass()]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--qemu", default="qemu-system-riscv32")
    ap.add_argument("--port", type=int, default=3355)
    args = ap.parse_args()
    with tempfile.TemporaryDirectory() as d:
        flash = pathlib.Path(d) / "flash.bin"
        flash.write_bytes(IMAGE.read_bytes().ljust(4 << 20, b"\xff"))

        print("A new board")
        b = Board(args.qemu, flash, args.port)
        b.press(down=False)                                    # nobody is pressing BOOT
        check("it says what comes next", b.until("Next: I try each", "contrast level"), True)
        check("at a contrast that can be read", b.high(V0), of_v0(60))
        check("GPIO10 and GPIO4 have PWM signals of their own", (b.signal[V0], b.signal[LIGHT]), (PWM_SIGNAL, PWM_SIGNAL + 1))
        check("their frequencies in kHz", (b.khz(V0), b.khz(LIGHT)), (20.0, 1.0))
        check("the backlight is on, on a pin at its strongest", (b.light, b.pad >> 10 & 3), (100.0, 3))
        check("Lcd says so too", b.command("Lcd")["Lcd"]["State"], "about to try contrast levels")
        check("what to do", b.until("Press BOOT when", "text looks clear"), True)
        for level in (100, 95, 90):
            check(f"it tries {level}", (b.until("Trying contrast", f"level {level}%"), b.high(V0)), (True, of_v0(level)))
        check("it asks", (b.until("Is this clear?", "Then press BOOT"), b.high(V0)), (True, of_v0(90)))
        b.press(down=True)
        check("BOOT keeps it", lines(b), ["Contrast saved", "at level 90%"])
        kept = b.command("Lcd")["Lcd"]
        check("Lcd", (kept["State"], kept["Contrast"], kept["Chosen"], kept["Sweep"], b.high(V0)), ("contrast saved", 90, 1, 0, of_v0(90)))
        b.press(down=False)
        check("how to change it", b.until("To change it,", "press BOOT again"), True)
        check("then the WiFi", (b.until_first("WiFi is off"), b.command("Lcd")["Lcd"]["State"]), (True, "WiFi off"))

        print("Its network for setting up the WiFi is open")   # as far as this can be had without a WiFi
        b.at_tick()
        b.ask("set var Web.state = HTTP_MANAGER")
        b.ask("set var Wifi.config_counter = 5")
        check("it says how", b.until("WiFi not set up.", "To do it, join"), True)
        check("Tasmota's 3 minutes start over", "= 180" in b.ask("print (int)Wifi.config_counter"), True)
        b.at_tick()
        b.ask("set var Web.state = HTTP_ADMIN")
        b.ask("set var Wifi.config_counter = 0")

        print("Commands")
        check("version", b.command("Status 2")["StatusFWR"]["Version"], "16.1.0(lcd-0.4.1)")
        check("template", b.command("Template")["NAME"], "ESP32 to LCD")
        b.command("DisplayText Hello from MQTT, on two lines")
        check("long text", lines(b), ["Hello from MQTT,", " on two lines"])
        b.command("DisplayText [z]Oven[l2c1]21.5 °C ~DF")
        check("[z], [l2c1] and a degree sign", lines(b), ["Oven", "21.5 °C °"])
        b.command("DisplayText [l1c6]door[l2c10]!")
        check("the rest stays", lines(b), ["Oven door", "21.5 °C °!"])
        b.command("DisplayText [l1c1p16]Lid")
        check("[p16] clears the rest of the line", lines(b), ["Lid", "21.5 °C °!"])
        check("Lcd", {k: v for k, v in b.command("Lcd")["Lcd"].items() if k.startswith("Line")}, {"Line1": "Lid", "Line2": "21.5 °C °!"})
        b.command("Power 0")
        check("Power 0", (lines(b), b.light), (["", ""], 0.0))
        b.command("Power 1")
        check("Power 1", (lines(b), b.light), (["Lid", "21.5 °C °!"], 100.0))
        check("LcdBacklight 0", (b.command("LcdBacklight 0"), b.light, lines(b)[0]), ({"LcdBacklight": "OFF"}, 0.0, "Lid"))
        check("LcdBacklight 2", (b.command("LcdBacklight 2"), b.light), ({"LcdBacklight": "ON"}, 100.0))
        check("LcdBrightness 50", (b.command("LcdBrightness 50"), b.light), ({"LcdBrightness": 50}, 24.9))
        check("LcdBrightness out of range", (b.command("LcdBrightness 0"), b.light), ({"LcdBrightness": 50}, 24.9))
        check("LcdContrast", (b.command("LcdContrast 72"), b.high(V0)), ({"LcdContrast": 72}, 14.0))
        check("it says so", lines(b), ["Contrast saved", "at level 72%"])
        check("LcdContrast out of range", b.command("LcdContrast 101"), {"LcdContrast": 72})
        check("nor does it take words", (b.command("LcdContrast off"), b.command("LcdBrightness on")), ({"LcdContrast": 72}, {"LcdBrightness": 50}))
        check("then the text is back", b.until("Lid", "21.5 °C °!"), True)
        b.command("DisplayClear")
        check("DisplayClear", lines(b), ["", ""])
        b.command("DisplayText [z]still here")
        b.command("LcdBacklight off")
        b.command("LcdSweep 1", 1.5)
        check("LcdSweep 1 puts the light on", (lines(b), b.light), (["Next: I try each", "contrast level"], 24.9))
        b.command("LcdSweep 0")
        check("LcdSweep 0", (lines(b)[0], b.high(V0), b.light), ("still here", 14.0, 0.0))

        print("The sliders of the web page, but not the request that they send")
        b.at_tick()
        b.ask("set var Lcd.ui.phase = 3")                      # UI_HAND
        b.ask("set var Lcd.ui.level = 55")
        b.ask("set var LcdSettings.brightness = 70")
        b.ask("set var Lcd.unsettled = 200")
        saved = b.ask("print LcdSettings.crc32").split("= ")[1]
        b.run(0.4)
        check("contrast and brightness", (lines(b), b.high(V0), b.command("LcdBrightness")), (["Setting contrast", "level 55%"], of_v0(55), {"LcdBrightness": 70}))
        check("a contrast that stays is kept", (b.until("Contrast saved", "at level 55%"), b.command("Lcd")["Lcd"]["Chosen"]), (True, 1))
        b.run(2.5)
        check("nothing is written while a slider moves", b.ask("print LcdSettings.crc32").split("= ")[1] == saved, True)
        b.at_tick()
        b.ask("set var Lcd.unsettled = 0")
        b.run(4)
        check("and it is afterwards", b.ask("print LcdSettings.crc32").split("= ")[1] == saved, False)
        b.command("Backlog LcdContrast 72; LcdBrightness 50", 1)
        b.until("still here", "")

        print("Put right by itself")
        b.lcd.byte(b.lcd.ready_at + 1, 0, 0x01)                # cleared, by a disturbance
        b.lcd.nibble(b.lcd.ready_at + 1e4, 0, 4)               # and half a byte
        b.run(11)
        check("within 10 s", lines(b)[0], "still here")
        check("the LCD's own complaints", b.lcd.faults, [])

        print("The ESP32 restarts, and the LCD keeps its power")
        b.command("Restart 1", 0.1)
        b.until_restart()
        b.press(down=False)
        check("start-up screen", b.until("ESP32 LCD  0.4.1", "Starting"), True)
        check("contrast and backlight were kept", (b.high(V0), b.light, b.command("LcdBrightness")), (14.0, 0.0, {"LcdBrightness": 50}))
        check("the LCD's own complaints", b.lcd.faults, [])
        b.close()

        print("After a power cut")
        b = Board(args.qemu, flash, args.port + 1)
        b.press(down=False)
        check("start-up screen", b.until("ESP32 LCD  0.4.1", "Starting"), True)
        check("contrast and backlight were kept", (b.high(V0), b.light, b.command("LcdBrightness")), (14.0, 0.0, {"LcdBrightness": 50}))
        b.press(down=True)
        check("BOOT starts trying again", (lines(b), b.high(V0)), (["Next: I try each", "contrast level"], 14.0))
        b.press(down=False)
        check("from the darkest", (b.until("Trying contrast", "level 100%"), b.high(V0)), (True, 0.0))
        b.ask("set var Lcd.ui.up = 1")                         # the rest of the way takes two minutes
        b.ask("set var Lcd.ui.level = 100")
        check("and that ends by itself", (b.until_first("WiFi is off"), b.high(V0)), (True, 14.0))
        check("the LCD's own complaints", b.lcd.faults, [])

        print("Reset 4 forgets the contrast")
        b.command("Reset 4", 0.1)
        b.until_restart()
        b.press(down=False)
        check("it asks for one again", (b.until("Next: I try each", "contrast level"), b.high(V0), b.light), (True, of_v0(60), 100.0))
        b.close()
    if check.failed:
        raise SystemExit(f"{len(check.failed)} wrong: " + ", ".join(check.failed))
    print("All right")


if __name__ == "__main__":
    main()
