# What the LCD says

Everything it says about itself. Screens of the same state take turns, 4 seconds each.
[lcd_ui.h](../firmware/driver/lcd_ui.h) holds them, and [test_ui.py](../firmware/tests/test_ui.py) checks them.

| When | Line 1 | Line 2 |
|---|---|---|
| Power on | `ESP32 LCD  0.4.1` | `Starting` |
| **No contrast chosen yet**, or BOOT was pressed | `Next: I try each` | `contrast level` |
| | `Press BOOT when` | `text looks clear` |
| Trying, 5 seconds for each level: first 2 seconds | `Trying contrast` | `level 75%` |
| then 3 seconds | `Is this clear?` | `Then press BOOT` |
| **BOOT was pressed** at a level | `Contrast saved` | `at level 75%` |
| | `To change it,` | `press BOOT again` |
| **The contrast slider** of the web page is being moved | `Setting contrast` | `level 63%` |
| 2 seconds after it stopped | `Contrast saved` | `at level 63%` |
| **Nobody pressed**, in turns with the Wi-Fi screens | `Contrast not set` | `BOOT: try levels` |
| **Wi-Fi not set up**. Its own network for setting it up is open | `WiFi not set up.` | `To do it, join` |
| | the name of that network, | over both lines |
| | `and then open` | the address there |
| **Wi-Fi not set up**, for the first seconds, until that network is open | `WiFi not set up` | `On for   0:00:04` |
| **Wi-Fi turned off** with `Wifi 0` | `WiFi is off` | `On for   0:12:34` |
| **Wi-Fi connecting** | `WiFi connecting` | `On for   0:00:12` |
| | `Trying to join` | the name of your network |
| **Wi-Fi still connecting after a minute** | `Can't join WiFi:` | the name of your network |
| | `Is it in range?` | `Password right?` |
| | `Still trying` | `On for   0:01:12` |
| **Wi-Fi connected** | `Open in browser:` | `192.0.2.7` |
| | `WiFi connected` | the name of your network |

* **The level** is how dark the text is, not a time: 100% is the darkest. It goes from 100 down to 40 in steps of 5 and back
  up. What it says is the level that is there.
* A press within half a second after a change keeps the level before it: that was the one you saw.
* While BOOT is in use, the text and the backlight are on, also after `Power 0` or `LcdBacklight 0`.
* If nobody presses, it goes back to 60%, or to the level that was kept before. A level that can't be read, below 40%, is
  left for 60% while it explains.
* `DisplayText` and the web page's text take the place of the Wi-Fi screens, until the board restarts or two empty lines are
  sent from the page. BOOT still starts the contrast.

`Lcd` in Tasmota's console has the same as `State`: `starting`, `about to try contrast levels`, `trying contrast levels`,
`setting contrast`, `contrast saved`, `showing text`, `WiFi not set up, set-up network open`, `WiFi not set up`, `WiFi off`, `WiFi connecting` or `WiFi connected`.
