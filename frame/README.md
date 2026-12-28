# Printable frame for the LCD

A small two-part 3D printed frame for the 1602A LCD, with the ESP32-C3 SuperMini behind the screen and USB-C out of the side. It is
made for **wires soldered to both boards**: plugs on the pins don't fit. Designed 2026-12-28. All sizes are in millimetres.

> [!WARNING]
> **Not yet printed or test fitted.** The sizes come from published drawings and photos. Measure the parts listed
> below before you print, and have someone check the first print before you rely on it, above all on a wall.

| Assembled | Exploded |
|---|---|
| ![The frame, assembled](images/lcd-frame-assembled.png) | ![The frame, taken apart](images/lcd-frame-exploded.png) |
| ![The frame from behind](images/lcd-frame-back.png) | ![The ESP32 on the back cover](images/lcd-frame-inside.png) |

| | |
|---|---|
| Outside size | 85.0 wide, 41.0 high, 22.9 deep |
| What sets the depth | the ESP32, lying behind the parts on the LCD's back |
| What sets the height and width | the LCD's own board, with 0.5 around it and a 2.0 wall |
| Around the metal bezel | 8.6 at the top, 7.2 at the bottom, 6.9 at the sides |
| USB-C | on the right, seen from the front |
| Screws | 2 countersunk M3 x 8, one in the top edge and one in the bottom edge. Hooks hold the USB side |
| On a wall | 2 keyholes, 36 apart. Their middle is 9 left of the frame's, seen from the front |

For single plugs on the pins, the version before this one is 66.9 high and 31.7 deep. It is in this folder at commit `6f3e0ce`.

## Measure these first

Most important first. The names are the sizes in `source/`.

1. **Front of the metal bezel to the front of the LCD's board:** 7.1 assumed. `bezel_out` in `lcd.part.txt`.
2. **How far the bezel sits below the middle of the board:** 0.7 assumed, from a photo of the back. The datasheet of a similar
   LCD has it centred. The window leaves only 0.4 around the bezel. `bezel_down` in `lcd.part.txt`.
3. **The LCD's four holes:** 3.0 across assumed, from the same photo. The pins are 2.55. `hole_d` in `lcd.part.txt`.
4. **ESP32 board thickness, and how far the USB socket sticks out:** 1.0 and 1.5 assumed. `pcb_t` and `usb_out` in
   `esp32.part.txt`.
5. **The tallest part on the LCD's back, without its pins:** 4.5 assumed. Each 1 less makes the frame 1 thinner, down to 2 with pins of 6, or 4 with pins of 8.
   `back_parts` in `lcd.part.txt`.
6. **The LCD's pins:** 2.5 of plastic strip and 6 of pin assumed, with 1.5 behind them for the wires. Up to 8 of pin fits as it is. `pin_len` in
   `lcd.part.txt`.

This repository has nothing that rebuilds the parts from `source/`. The text is made for Claude's 3D Builds, so give it to Claude
with your measured sizes, or change the STEP files in another CAD program.

## Assumptions

- The wires are soldered to the pins, or straight into the holes. The ESP32 can keep its right angle pin headers, on the side of its
  USB socket and pointing out over both long edges, or go without. There is 2.8 of room under its board, so the pins' tails need no
  trimming.
- The LCD's own header is straight, and points to the back.

## Printing

PLA, 0.2 layers, 3 walls, 20 % infill, no supports. The STL and 3MF files are turned the right way: the front frame lies
face down, the back cover outside down.

| | |
|---|---|
| `lcd-frame.3mf` | both parts, laid out |
| `lcd-front-frame.stl`, `lcd-back-cover.stl` | one part each |
| `*.step` | the same parts, for other CAD programs |
| `source/` | the design as text, in the Partdown CAD language |

## Putting it together

1. Unplug USB. Solder the wires, about 120 long, so that the cover can lie beside the frame. [The wiring](../docs/wiring.md) says which goes
   where. Put heat-shrink or tape over each joint and over the 1k resistor and the 10 µF capacitor.
2. Try it all once before closing it.
3. Set the LCD on the four pins in the front frame.
4. Tuck the antenna end of the ESP32 under the two catches on the back cover, then lower the USB end behind its small tongue.
5. Tuck the wires, the resistor and the capacitor into the space between the two wall pockets.
6. Hold the cover about 1 mm to the side, away from the USB opening, lower it, and slide it towards the USB side, so that
   its hooks go into the grooves. Don't force it.
7. Fit the two screws gently: they cut into plastic.

The BOOT and RST buttons can't be reached with the cover on.

## Checked in the model

- No parts collide, including the pins of both headers, a wire along each one in use, and a 12.35 x 6.5 USB-C plug. The cover presses on the
  LCD's board by 0.2 on purpose.
- The cover goes on without a collision when it is held 0.6 to 1.1 to the side.
- The STL and 3MF meshes are watertight, and need no supports in the direction above.
- Not modelled: the loose wires between the two boards, the 1k resistor and the 10 µF capacitor, strength and heat.

## Where the sizes come from

| Size | Value | Source |
|---|---|---|
| LCD board, holes, bezel | 80 x 36; 75 x 31; 71.2 x 25.2 | [Vishay LCD-016N001A](https://www.vishay.com/docs/37408/lcd016n001ayyhet.pdf) |
| LCD hole diameter, bezel 0.7 low | 3.0 | scaled from an own photo of the back |
| LCD board thickness | 1.6 | Elecrow LCD1602 drawing |
| LCD bezel height | 7.1 | assumed. Vishay's version with a LED backlight has 8.6 |
| ESP32 board, pin rows | 22.5 x 18; 15.24 | SuperMini drawing on mischianti.org. espboards.dev gives 22.52 x 18 |
| ESP32 USB overhang | 1.5 | scaled from the same drawing |
| ESP32 board thickness, USB height | 1.0; 3.25 | assumed |
| Right angle header | 1.5 to the body, 2.54 body, 6.0 pin | Würth 61301011021 data sheet |
| Parts on the LCD's back, its pins | 4.5; 2.5 and 6.0 | assumed |
| USB-C plug, wires | 12.35 x 6.5; 1.2 | typical values, no source |
