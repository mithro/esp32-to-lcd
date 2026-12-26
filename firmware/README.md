# Firmware

Tasmota for an ESP32-C3 SuperMini with a 1602A character LCD, wired as in
[docs/wiring.md](../docs/wiring.md).

> [!NOTE]
> 0.4.1 was tried on one SuperMini (ESP32-C3 v0.4) with a 1602A on 2026-12-27: the text is clear, it is on
> Wi-Fi, it shows text sent over MQTT, and it answers what the web page's two sliders send. Not confirmed on a board: the
> backlight on GPIO4, the web page in a browser, with its text boxes and switch, and going on for long with the Wi-Fi away.
> See *Test* for what has been checked without a board.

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
* **`lcd_ui.h`** decides what the LCD says about itself, and when: [docs/screens.md](../docs/screens.md).
* **`lcd_web.h`** is the box *LCD* on Tasmota's main page. It asks `/lcd` for the values every 2 seconds, and sends there what
  is moved: `c` contrast, `b` brightness, `l` backlight, `t1` and `t2` text. Flash is written once a slider has been still
  for 2 seconds, not while it moves.
* **`xdrv_74_lcd.ino`** joins it to Tasmota: the commands, the contrast on GPIO10 and the backlight on GPIO4. Contrast
  and backlight are kept in Tasmota's file system. `Reset 1` leaves them there, `Reset 4`, `5` and `6` clear them.

## Changes to Tasmota

* **USB connects at any time**, not only in the first 250 ms:
  [patches/usb-console.patch](patches/usb-console.patch).
* **Settings sent just before a restart are kept**:
  [patches/save-before-restart.patch](patches/save-before-restart.patch).
* **Passwords stay out of the log**:
  [patches/hide-passwords.patch](patches/hide-passwords.patch).

All three come from [esp32-to-uart](https://github.com/mithro/esp32-to-uart/blob/main/firmware/README.md),
where they are explained and tested.

`/cm` takes commands without a `Referer` (`SetOption128 1`), as gdoc2netcfg and similar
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

If the board isn't found, hold **BOOT** while you plug it in. That is only for a board that has something else on it, and never
needed once this firmware runs.

Later versions can go on over Wi-Fi, with `tasmota32c3-lcd.bin` on the web page's
*Firmware Upgrade*. That keeps the settings. `Status 2` shows the version:
`16.1.0(lcd-0.4.1)` is this firmware's 0.4.1 on Tasmota 16.1.0.

## Versions

| | |
|---|---|
| 0.4.1 | **no button is needed any more**: it starts with the contrast that was kept, or 60, and goes straight to its text. A web page with sliders for contrast and backlight brightness, a switch for the backlight, and the text. It says when it can't join the Wi-Fi, and goes on without: Tasmota would restart after about 20 minutes of trying, and its recovery image, which is part of the `.factory.bin`, still does. In the images on `firmware-0.4.1` that one goes on too |
| 0.4.0 | a first form of the web page. Replaced by 0.4.1 |
| 0.3.0 | the LCD says what it is doing. It asks for the BOOT button to keep a contrast. It shows how to set up the Wi-Fi, and turns `SetOption56` on. 0.4.1 leaves that off, as Tasmota does, but a board updated from 0.3.0 keeps it on: send `SetOption56 0` |
| 0.2.0 | the backlight on GPIO4. The contrast steps are the size they were meant to be: in 0.1.0 they were four times as big, so that everything below about 85 was blank. A contrast kept by 0.1.0 is converted |
| 0.1.0 | the first one |

## Test

On a PC, in a few seconds:

```
sudo apt install gcc g++ nodejs
uv run --no-project --with pytest pytest firmware/tests
```

The web page's script runs in Node, on a page and a board that are made up. The board's side of it, `/lcd`, has no test here:
that it answers has only been seen on a board.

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
writes to the chip's GPIO and PWM registers, and puts that on the simulated LCD. It checks the contrast, the
backlight, each command, a restart with the LCD left on, and a power cut.

What neither covers:

* a real LCD: its contrast, whether it takes 3.3 V signals, and how good the wires are
* the voltage at V0 and the current through the backlight. Only the pulses that make them are checked
* Wi-Fi with its screens on the image itself, MQTT, the web page and USB, which the emulator doesn't have. Commands went in through a debugger
