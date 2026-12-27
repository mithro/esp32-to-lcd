# esp32-to-lcd

> [!CAUTION]
> **AI in use, use at own risk.**

An **ESP32-C3 SuperMini** and a **1602A character LCD**, the common 16x2 one with 16 pins and no I2C
board. It runs Tasmota, and shows text that comes over MQTT, HTTP or USB:

```
DisplayText [z]Oven[l2c1]21.5 °C
```

The firmware also sets the LCD's contrast, so no potentiometer is needed: a resistor and a
capacitor do. And it switches and dims the backlight.

This is a sibling of [esp32-to-ir](https://github.com/mithro/esp32-to-ir) and
[esp32-to-uart](https://github.com/mithro/esp32-to-uart) and follows their layout.

## Status

| Step | State |
|---|---|
| 1. Wiring | the text is clear on a 1602A (2026-12-27), with the backlight's K still on G |
| 2. Driver | the right text, at the right speed, on a simulated LCD |
| 3. Firmware for the ESP32-C3 | the built image does the same in Espressif's emulator: text, contrast, backlight, restart, power cut. 0.4.1 runs on a SuperMini, on Wi-Fi. It shows text sent over MQTT, and answers what the web page's two sliders send (2026-12-27) |
| 4. Not confirmed on a board | the backlight on pin 4; the web page in a browser, with its text boxes and switch; going on for long with the Wi-Fi away |

## Wiring

![Wiring of the LCD to an ESP32-C3 SuperMini](docs/images/wiring.svg)

| Wire | LCD | SuperMini | What it carries |
|---|---|---|---|
| black | VSS, RW | G | ground. RW on ground: the LCD is only written to |
| black | K | 4 (GPIO4) | the backlight's other side. The pin switches it. On G instead, it is always on |
| red | VDD, A | 5V | power, and the backlight |
| brown | V0 | 10 (GPIO10), through **1k** | contrast. **10 µF** from V0 to G, its plus side on V0 |
| orange | RS | 0 (GPIO0) | command or text |
| yellow | E | 1 (GPIO1) | "take it now" |
| green | D4 | 3 (GPIO3) | data |
| blue | D5 | 5 (GPIO5) | data |
| grey | D6 | 6 (GPIO6) | data |
| white | D7 | 7 (GPIO7) | data |

* **RW must be on G.** On anything else the LCD could put 5 V on the ESP32's pins, which take
  3.3 V.
* **Look for a resistor at the backlight** (A and K) before you connect A to 5V: often R8, marked 101 or 1000 for
  100 ohm. With none on the LCD's board, put 100 ohm in that wire. Without it, too much current goes through pin 4.
* **Look whether K is joined to VSS on the LCD's own board** before you put K on pin 4. With the wires off, a meter must
  show no connection between the two. If there is one, leave K on G: pin 4 would be shorted to ground.
* D0 to D3 stay empty.
* Unplug USB before you move a wire.

[docs/wiring.md](docs/wiring.md) says why these pins, and what to look at if there is no text.

## Getting started

1. Wire it, with USB unplugged.
2. [Build the firmware and write it to the SuperMini](firmware/README.md).
3. The LCD shows its version, and then how it stands with the Wi-Fi. **Nothing needs to be pressed**, and it runs like this for
   as long as you like, also without any Wi-Fi:

   ```
   ESP32 LCD  0.4.1     WiFi not set up
   Starting             On for   0:00:42
   ```

   In between it names the network to join for setting up the Wi-Fi, and the address to open there.
4. If the text is hard to read, set the contrast with `LcdContrast` over USB, or on the web page once it is on the Wi-Fi. It starts out at 60, of 100.
   This opens the board's console over USB, and Ctrl+] leaves it:

   ```
   uvx --from pyserial pyserial-miniterm --echo --eol LF /dev/ttyACM0 115200
   ```

   Opening it can restart the board. It then shows its own text again, not what `DisplayText` sent.
5. Set the Wi-Fi, a password and MQTT: [config/example.txt](config/example.txt) has the
   commands with placeholders. Once it is connected, it says `Open in browser:` and its address.

[docs/screens.md](docs/screens.md) has every screen, and what it means.

## The web page

Open the address that the LCD shows, on a phone or a computer. Under Tasmota's own button there is a box *LCD*:

* **Contrast** and **Backlight brightness**, two sliders. They take effect as you move them, and are kept 2 seconds after you
  stop.
* **Backlight on**, a switch. It and the brightness need K on pin 4.
* **Text on the LCD**, two lines of 16. With both empty, the LCD goes back to its own screens.

Set a `WebPassword`, or everybody in your network can do the same.

## Showing text

Send Tasmota's `DisplayText` to the MQTT topic `cmnd/<Topic>/DisplayText`, to `/cm?cmnd=` over HTTP, or
type it on the web page's *Console* or over USB. The first text takes the place of its own screens.

| | |
|---|---|
| `DisplayText [z]Hello` | clear, then write. Without `[z]`, what isn't written over stays |
| `DisplayText [l2c1]Hello` | from line 2, column 1. `[l2c1p16]` clears the rest of the line |
| `DisplayText [z]A long text goes on in line 2` | what doesn't fit on two lines is left out |
| `DisplayText [z][tS][l2c1][T]` | the time and the date, once |
| `DisplayClear` | clear |
| `Power 0`, `Power 1` | text and backlight off and on. With K on G, the backlight stays on |

`°` and `µ` can be sent as they are. The LCD has no other accents or signs, and shows `?` for them. Its own
characters go in by number: `~7E` is an arrow to the right on most of them.

The LCD forgets its text when the power goes. To keep a clock on it, for example, Tasmota's rules can send
the text:

```
Rule1 ON Time#Minute DO DisplayText [l1c1][t] ENDON
Rule1 1
```

## Contrast

| | |
|---|---|
| `LcdContrast` | what it is now |
| `LcdContrast 85` | set and keep it: 0 is blank, 100 the darkest. 60 until one is chosen |
| `LcdSweep 1` | show the levels from 100 to 40 and back, 5 seconds each, to find the one you like. It ends by itself after two minutes, changes nothing, and `LcdSweep 0` stops it |
| `Lcd` | what it is doing, in words, what is on the LCD, and the settings |

## Backlight

With K on pin 4:

| | |
|---|---|
| `LcdBacklight 0`, `1`, `2` | off, on, the other way round. The text stays |
| `LcdBrightness 40` | 1 to 100 |

Both are kept over a restart and a power cut. It starts out on, at 100.

## What is in here

| | |
|---|---|
| [docs/wiring.md](docs/wiring.md) | the wiring, and why |
| [docs/screens.md](docs/screens.md) | every screen, and what it means |
| [firmware/](firmware/README.md) | the driver, settings and patches for Tasmota, build, flash and tests |
| [config/example.txt](config/example.txt) | settings with placeholders |
| [frame/](frame/README.md) | a 3D printable frame for the LCD and the SuperMini, not yet printed |
| [scripts/draw_wiring.py](scripts/draw_wiring.py) | draws the diagram: `uv run scripts/draw_wiring.py` |

## Licence

Everything in this repository is Apache 2.0, see [LICENSE](LICENSE), except
`firmware/patches/`, which changes Tasmota and is GPL-3.0 like Tasmota itself.

Tasmota is GPL-3.0 and is not included here: the build fetches it. **Firmware
built from the two together is GPL-3.0**, so whoever passes on a built image
has to offer its source: this repository and the Tasmota release that
[firmware/build.py](firmware/build.py) names.
