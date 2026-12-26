# Firmware

Tasmota for an ESP32-C3 SuperMini with a 1602A character LCD, wired as in
[docs/wiring.md](../docs/wiring.md).

> [!NOTE]
> 0.3.0 was written to one SuperMini (ESP32-C3 v0.4) on 2026-12-26: it starts, answers over USB, and the text of 0.2.0 could
> be read on the LCD. 0.3.1 and 0.4.1 haven't been on a board. See *Test* for what has been checked without one.

| Folder | |
|---|---|
| `driver/` | the LCD driver, Apache 2.0 |
| `overlay/` | build settings |
| `patches/` | the changes to Tasmota itself, GPL-3.0 |
| `tests/` | the driver on a simulated LCD, on a PC and in the emulator |

Tasmota has a driver for these LCDs, but only for those with an I2C board on the back. This one drives the
LCD's own pins, takes that driver's place as `DisplayModel 1`, and leaves the rest to Tasmota's
display commands.

## How it works

* **`hd44780.h`** speaks to the LCD's chip, over four data wires. It can't ask the LCD whether it is ready, as RW is
  on ground, so it waits as long as the slowest chip in the data sheet takes. A full screen takes 3 ms.
* **The LCD may be in any state.** It keeps its power when the ESP32 restarts, and may be half-way through a
  byte. The set-up works from there, too. It is done again every 10 seconds, without a flicker, so that a
  disturbance doesn't stay.
* **`lcd_ui.h`** decides what the LCD says about itself, and what BOOT does: [docs/screens.md](../docs/screens.md).
* **`lcd_web.h`** is the box *LCD* on Tasmota's main page. It asks `/lcd` for the values every 2 seconds, and sends there what
  is moved: `c` contrast, `b` brightness, `l` backlight, `t1` and `t2` text. Flash is written once a slider has been still
  for 2 seconds, not while it moves.
* **`xdrv_74_lcd.ino`** joins it to Tasmota: the commands, the contrast on GPIO10, the backlight on GPIO4 and the BOOT button. Contrast and backlight are kept in Tasmota's file system. `Reset 1` leaves them
  there, `Reset 4`, `5` and `6` clear them.

## Changes to Tasmota

* **USB connects at any time**, not only in the first 250 ms:
  [patches/usb-console.patch](patches/usb-console.patch).
* **Settings sent just before a restart are kept**:
  [patches/save-before-restart.patch](patches/save-before-restart.patch).
* **Passwords stay out of the log**:
  [patches/hide-passwords.patch](patches/hide-passwords.patch).

All three come from [esp32-to-uart](https://github.com/mithro/esp32-to-uart/blob/main/firmware/README.md),
where they are explained and tested.

It looks for the strongest access point at each start: `SetOption56 1`, which is set on a new board. One that was updated keeps
what it had, so send it there. `/cm` takes commands without a `Referer` (`SetOption128 1`), as gdoc2netcfg and similar
tools send them. Set a `WebPassword`: it is what keeps others out.

## Build

```
uv run firmware/build.py
```

This fetches Tasmota at the release pinned in `build.py`, adds the driver, applies the patches and
settings, builds with pioarduino (the PlatformIO fork that Tasmota uses) and puts the
images in `firmware/dist/`. The branch `firmware-0.4.1` holds built ones.

## Write it to a SuperMini

This replaces everything on the board:

```
uvx esptool --chip esp32c3 --port /dev/ttyACM0 write-flash --erase-all 0 firmware/dist/tasmota32c3-lcd.factory.bin
```

If the board isn't found, hold **BOOT** while you plug it in.

Later versions can go on over Wi-Fi, with `tasmota32c3-lcd.bin` on the web page's
*Firmware Upgrade*. That keeps the settings. `Status 2` shows the version:
`16.1.0(lcd-0.4.1)` is this firmware's 0.4.1 on Tasmota 16.1.0.

## Versions

| | |
|---|---|
| 0.4.1 | 0.3.1, and a web page with sliders for contrast and backlight brightness, a switch for the backlight, and the text. (0.4.0 was the same page without 0.3.1) |
| 0.3.1 | it no longer restarts every 3 minutes while no Wi-Fi is set: Tasmota does that, and it cut off the contrast levels and any text. The LCD says when it can't join the Wi-Fi. What BOOT kept can be read with the power or backlight off, too |
| 0.3.0 | the LCD says what it is doing and what to press. Each contrast level stays for 5 seconds, and there is no jump from the palest to the darkest. It shows how to set up the Wi-Fi, and takes the strongest access point at each start (`SetOption56 1`, on a new board) |
| 0.2.0 | the backlight on GPIO4. The contrast steps are the size they were meant to be: in 0.1.0 they were four times as big, so that everything below about 85 was blank. A contrast kept by 0.1.0 is converted |
| 0.1.0 | the first one |

## Test

On a PC, in a few seconds:

```
sudo apt install gcc g++ nodejs
uv run --no-project --with pytest pytest firmware/tests
```

The web page's script runs in Node, on a page and a board that are made up. No browser has
shown it yet, and the board's side of it, `/lcd`, has only been compiled.

This wires the driver to [a simulated LCD](tests/sim_lcd.py), written from Hitachi's data sheet for the
HD44780U. It works out the text from the changes on the pins, and reports each pulse that is too short
and each command that comes too soon, for a chip that is as slow as the data sheet allows.

The built image, in Espressif's emulator, in about two minutes:

```
sudo apt install gdb-multiarch libslirp0 libsdl2-2.0-0 libpixman-1-0
uv run firmware/tests/emulator.py --qemu path/to/qemu-system-riscv32
```

The emulator is `qemu-riscv32-softmmu` from
[Espressif's releases](https://github.com/espressif/qemu/releases); 9.2.2 was used. The test reads what the image
writes to the chip's GPIO and PWM registers, and puts that on the simulated LCD. It checks the contrast levels, the
backlight, the BOOT button, each command, a restart with the LCD left on, and a power cut.

What neither covers:

* a real LCD: its contrast, whether it takes 3.3 V signals, and how good the wires are
* the voltage at V0 and the current through the backlight. Only the pulses that make them are checked
* Wi-Fi with its screens on the image itself, MQTT, the web page and USB, which the emulator doesn't have. Commands went in through a debugger
