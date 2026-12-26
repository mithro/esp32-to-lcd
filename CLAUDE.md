# esp32-to-lcd

An ESP32-C3 SuperMini running Tasmota with one extra driver, which shows text on a 1602
character LCD and sets its contrast and backlight by PWM. A sibling of
[mithro/esp32-to-ir](https://github.com/mithro/esp32-to-ir) and
[mithro/esp32-to-uart](https://github.com/mithro/esp32-to-uart); follow their layout and
conventions unless there is a reason not to.

## Rules

- **This repository is public.** No Wi-Fi names, passwords, host names, addresses,
  MAC addresses, serial numbers or photo location data, in files or in history.
  Examples use the documentation ranges (192.0.2.0/24, 198.51.100.0/24).
  Your own settings go in `config/<name>.txt`, which git ignores.
- It must also work with the backlight's K on ground: that can't be found out, so no error for it.
- `analogWrite()` in the driver is Arduino's and not Tasmota's. Use `LcdPwm()`.
- USB must connect at any time, whether or not a computer was there at the start.
- **Nothing may need a button**, and nothing waits for an answer. The LCD says what it is doing, in words, for somebody who
  has read nothing. Each new screen goes into
  `docs/screens.md` and `firmware/tests/test_ui.py`.
- `hd44780.h`, `lcd_ui.h` and `lcd_web.h` stay free of Tasmota and Arduino, so the tests can run it.
- `usb-console.patch`, `save-before-restart.patch` and `hide-passwords.patch` are
  esp32-to-uart's. Change them there first.
- Say what has been tested on hardware and what hasn't.
- Own files are Apache 2.0. Don't copy Tasmota code (GPL-3.0) into them.
- No product photos of boards: `scripts/` draws them. Drawings must regenerate
  byte-identically; CI checks.
- Drawings hold no explanations. Those go in the docs.

## Git

- Small, logical commits, with messages in the "Area: what changed" style.

## Tooling

- Python via `uv` only. Scratch files go in `tmp/` (ignored).
- Dates in file names are ISO 8601 (YYYY-MM-DD).
