# Wiring the LCD to an ESP32-C3 SuperMini

![Wiring of the LCD to an ESP32-C3 SuperMini](images/wiring.svg)

Text can be read on a 1602A wired like this, with K still on G (2026-12-26). The backlight on pin 4 hasn't been tried
yet. The colours are only the ones in the drawing. Any wires do.

| Wire | LCD | SuperMini |
|---|---|---|
| black | VSS, RW | G |
| black | K | 4. On G instead, the backlight is always on |
| red | VDD, A | 5V |
| brown | V0 | 10, through 1k, with 10 µF from V0 (plus) to G |
| orange | RS | 0 |
| yellow | E | 1 |
| green | D4 | 3 |
| blue | D5 | 5 |
| grey | D6 | 6 |
| white | D7 | 7 |

## If there is no text

A new board tries its contrast levels by itself, 5 seconds each, so wait a minute before you
judge it. Later on, the BOOT button starts that again.

| What you see | What to look at |
|---|---|
| No backlight | A and K, and 5V. The text may still be there, very dim. With K on pin 4: `LcdBacklight 1`, `LcdBrightness 100`, and firmware 0.2.0 or later |
| Backlight, and nothing else at any contrast | brown: V0, the 1k and pin 10, and that the capacitor is the right way round |
| Line 1 is full of blocks at some contrasts, line 2 stays empty | the LCD has power and contrast, but has not been set up: E, RS, RW and D4 to D7. If they are all right, see *3.3 V signals* |
| Wrong characters | one of D4 to D7 is loose or swapped. A `C` that comes out as something else says which bits |
| Text comes and goes, or is right only for a while | a loose wire, or *3.3 V signals* |
| The same level looks clear at one time and dark at another | the firmware gives the same signal for a level each time. So look at the brown wire with its 1k and 10 µF, and at the 5 V: V0 counts from there, and 0.1 V less on VDD looks like another level. The angle you look from and the temperature change it, too |
| Faint even at `LcdContrast 100` | V0 doesn't get low enough: use 470 ohm in place of the 1k |

The firmware sets the LCD up again every 10 seconds, so a wire that is put back shows its effect without
a restart. Still, unplug USB before you move one.

`Lcd` in Tasmota's console says what the firmware believes is on the LCD.

## 3.3 V signals

The LCD runs on 5 V and the ESP32-C3's pins give 3.3 V. Whether that is enough depends on the
chip under the black blob on the LCD's back, which has no marking:

| Chip | Takes as high, on 5 V | |
|---|---|---|
| [HD44780U](https://hamblen.ece.gatech.edu/UP3/HD44780u.pdf) | from 2.2 V | fine |
| [SPLC780D](https://www.electro-tech-online.com/custompdfs/2011/10/SPLC780D.pdf) | from 2.2 V | fine |
| [ST7066U](https://southampton.ac.uk/~bim/notes/chip/reference/pdf/ST7066U.pdf) | from 0.7 x VCC, so 3.5 V | not promised. It often works all the same |

**How to tell:** with every wire checked, line 1 stays full of blocks, or the text is now and then
wrong or missing. With a meter, the LCD's VDD shows how close it is: 0.7 times that is what an ST7066U wants.

**What fixes it:** a 74HCT245 on 5 V, which takes
[anything above 2 V as high](https://ti.com/document-viewer/SN74HCT245/datasheet/GUID-FE902C0F-FC33-4460-984B-8593640F7299)
and gives 5 V out. Put RS, E and D4 to D7 through six of its eight channels, with DIR on 5V (A to B), OE on G,
and the two inputs left over on G. It has to be HCT: a 74HC245 wants 3.5 V as well. The small level shifters with
a transistor per channel also do, as the signals here are slow.

Nothing comes back from the LCD, with RW on G, so 5 V never reaches the ESP32.

## Contrast without a potentiometer

V0 sets the contrast: the lower it is, the darker the dots. Most of these LCDs want it below 1 V.

* GPIO10 is on for a part of the time, 20000 times a second. The 1k and 10 µF make a steady voltage of
  that: they let through what changes slower than 16 times a second (1 / (2π x 1k x 10 µF)), which leaves
  less than 5 mV of ripple.
* Some current also comes out of V0, from the resistors on the LCD's board. With the usual 10 to 11k in
  all, that lifts V0 by about 0.4 V. This is an estimate: measure V0 against G to know yours.

| `LcdContrast` | GPIO10 is on | V0, about |
|---|---|---|
| 100 | never | 0.4 V |
| 90 | 5 % | 0.6 V |
| 80 | 10 % | 0.7 V |
| 60 | 20 % | 1.0 V |
| 0 | 50 % | 1.9 V, blank |

If you do have a 10k potentiometer, it works too: its ends on 5V and G, its middle on V0, and pin 10 left
empty.

## Backlight on pin 4

The backlight is an LED between A and K. A is on 5V, so K is what gets switched: with GPIO4 low the current has
somewhere to go, with GPIO4 high it hasn't. These are figures from data sheets, not measured:

| | |
|---|---|
| **On** | about 17 mA through 100 ohm, for a white or blue LED at 3 V: (5 - 3 - 0.3) / 100. The ESP32-C3's pin takes [28 mA](https://documentation.espressif.com/esp32-c3_datasheet_en.pdf), typically, at its strongest setting. GPIO4 starts out at the 10 mA one, and the firmware changes that |
| **Off** | GPIO4 is at 3.3 V, which leaves 1.7 V for the LED. A white or blue one needs about 2.5 V before it shows anything |
| **While the board starts** | nothing drives GPIO4. The LED's own drop keeps it at about 2.6 V, and up to 3.6 V is allowed |

* **K must not be joined to VSS on the LCD's board.** On some it is, and pin 4 would then be shorted to ground when it is
  high. Check with a meter, with the wires off: there must be no connection.
* **The resistor is what limits the current.** Check that the LCD's board has one, of 100 ohm or more.
* **A yellow-green backlight** with a drop of about 4 V is fine too, and takes less. One with a drop of 2 V, as a single
  red or green LED has, isn't: it takes 27 mA and may glow when it is off. Leave K on G for those.
* It is dimmed by switching it 1000 times a second. The steps of `LcdBrightness` are squared, so that they look even: 50
  is on for a quarter of the time.

With K on G everything else works the same, and pin 4 does nothing.

## Why these pins

* **GPIO2, GPIO8 and GPIO9** decide how the chip starts, and an LCD on them could keep it from starting. GPIO9 is
  the BOOT button, which the firmware reads once it is running.
* **GPIO18 and GPIO19** are USB, and **GPIO20 and GPIO21** the serial port.
* That leaves GPIO0, 1, 3, 4, 5, 6, 7 and 10. The LCD needs all eight, with its backlight.

They are set in [firmware/driver/xdrv_74_lcd.ino](../firmware/driver/xdrv_74_lcd.ino). On Tasmota's *Configure
Module* page they read *None*, so that nothing else is put on them.
