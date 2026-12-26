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
RS, E, DATA, V0, BOOT = 0, 1, (3, 5, 6, 7), 10, 9
GPIO, LEDC = 0x60004000, 0x60019000
CLOCK_HI, CLOCK_LO = 0x60023040, 0x60023044  # the chip's own clock, in 16ths of a microsecond
ACCESS = re.compile(r"memory_region_ops_(\w+) cpu \S+ mr \S+ addr 0x([0-9a-f]+) value 0x([0-9a-f]+)")
PWM_SIGNAL = 45                       # LEDC_LS_SIG_OUT0: channel 0
LOG = 8192                            # more than Tasmota keeps


class Board:
    def __init__(self, qemu: str, flash: pathlib.Path, port: int):
        self.lcd = Lcd()
        self.out = self.enabled = 0
        self.now, self.before, self.clock_hi, self.waiting = 0.0, 0.0, 0, []
        self.v0_signal, self.duty, self.hz = None, None, {}
        self.timer = None
        reading, writing = os.pipe()
        self.qemu = subprocess.Popen(
            [qemu, "-M", "esp32c3", "-display", "none", "-monitor", "none", "-serial", "null", "-S", "-gdb", f"tcp:127.0.0.1:{port}",
             "-drive", f"file={flash},if=mtd,format=raw", "-global", "driver=timer.esp32c3.timg,property=wdt_disable,value=true",
             # Time goes by the instructions. By the PC's clock, the emulator now and then loses a
             # timer interrupt, and the chip then sleeps for ever, whatever firmware is on it.
             "-icount", "shift=3,align=off,sleep=on",
             "-trace", "memory_region_ops_*"], stdout=subprocess.DEVNULL, stderr=writing)
        os.close(writing)
        threading.Thread(target=self.watch, args=(reading,), daemon=True).start()
        self.gdb = subprocess.Popen(["gdb-multiarch", "-q", "-nx", str(ELF)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        os.set_blocking(self.gdb.stdout.fileno(), False)
        time.sleep(0.5)
        for line in ("set confirm off", "set pagination off", "set width 0", "set architecture riscv:rv32", f"target remote 127.0.0.1:{port}"):
            self.ask(line)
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
            if register == 0x554 + 4 * V0:
                self.v0_signal = value & 0xFF
            return
        level = self.out & self.enabled
        self.lcd.set(self.now, level >> RS & 1, sum((level >> pin & 1) << i for i, pin in enumerate(DATA)), level >> E & 1)

    def ledc(self, register: int, value: int) -> None:
        # The emulator doesn't keep what is written here, so a register that is written bit by bit
        # shows only the bits of each step
        if register == 0x08:
            self.duty = value >> 4
        elif register == 0x00 and value & 3:
            self.timer = value & 3
        elif 0xA0 <= register < 0xC0 and value >> 4 & 0x3FFFF and value < 1 << 22:
            self.hz[(register - 0xA0) // 8] = 40e6 / 1024 / ((value >> 4) / 256)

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

    def command(self, text: str, seconds: float = 0.4) -> dict:
        """What the board answers to a command, from its own log."""
        self.ask("thbreak Xdrv74 if function == FUNC_EVERY_50_MSECOND")
        self.ask("continue")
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

        print("A new board looks for its contrast")
        b = Board(args.qemu, flash, args.port)
        b.press(down=False)                                    # nobody is pressing BOOT
        b.run(2.0)
        shown = int(lines(b)[0].split()[-1])
        check("the number goes down from 100", 80 < shown <= 95, True)
        check("line 2", lines(b)[1], "Press BOOT: keep")
        check("GPIO10 has the PWM's signal", b.v0_signal, PWM_SIGNAL)
        check("its duty fits the number", b.duty, (100 - shown) * 1023 // 200)
        check("its frequency in kHz", round(b.hz[b.timer] / 1000, 1), 20.0)
        b.press(down=True)
        kept = b.command("Lcd")["Lcd"]
        check("BOOT keeps it", (kept["Chosen"], kept["Sweep"], b.duty), (1, 0, (100 - kept["Contrast"]) * 1023 // 200))
        b.press(down=False)
        check("start-up screen", (lines(b)[0], lines(b)[1][:7]), ("ESP32 LCD  0.1.0", "No WiFi"))

        print("Commands")
        check("version", b.command("Status 2")["StatusFWR"]["Version"], "16.1.0(lcd-0.1.0)")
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
        check("Power 0", lines(b), ["", ""])
        b.command("Power 1")
        check("Power 1", lines(b), ["Lid", "21.5 °C °!"])
        check("LcdContrast", (b.command("LcdContrast 72"), b.duty), ({"LcdContrast": 72}, 143))
        check("LcdContrast out of range", b.command("LcdContrast 101"), {"LcdContrast": 72})
        b.command("DisplayClear")
        check("DisplayClear", lines(b), ["", ""])
        b.command("DisplayText [z]still here")
        b.command("LcdSweep 1", 1.5)
        check("LcdSweep 1", lines(b)[1], "Press BOOT: keep")
        b.command("LcdSweep 0")
        check("LcdSweep 0", (lines(b)[0], b.duty), ("still here", 143))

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
        b.run(1.5)
        check("start-up screen", (lines(b)[0], lines(b)[1][:7]), ("ESP32 LCD  0.1.0", "No WiFi"))
        check("the contrast was kept", b.duty, 143)
        check("the LCD's own complaints", b.lcd.faults, [])
        b.close()

        print("After a power cut")
        b = Board(args.qemu, flash, args.port + 1)
        b.press(down=False)
        b.run(1.5)
        check("the contrast was kept", b.duty, 143)
        check("start-up screen", (lines(b)[0], lines(b)[1][:7]), ("ESP32 LCD  0.1.0", "No WiFi"))
        b.press(down=True)
        check("BOOT looks for the contrast again", lines(b)[1], "Press BOOT: keep")
        b.press(down=False)
        b.ask("set var Lcd.sweeps = 1")
        b.ask("set var Lcd.contrast = 0")
        b.run(2.5)
        check("and that ends by itself", (lines(b)[0], b.duty), ("ESP32 LCD  0.1.0", 143))
        check("the LCD's own complaints", b.lcd.faults, [])

        print("Reset 4 forgets the contrast")
        b.command("Reset 4", 0.1)
        b.until_restart()
        b.press(down=False)
        b.run(1.0)
        check("it looks for one again", lines(b)[1], "Press BOOT: keep")
        b.close()
    if check.failed:
        raise SystemExit(f"{len(check.failed)} wrong: " + ", ".join(check.failed))
    print("All right")


if __name__ == "__main__":
    main()
