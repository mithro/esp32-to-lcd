# What the LCD says

Everything it says about itself. Screens of the same state take turns, 4 seconds each.
[lcd_ui.h](../firmware/driver/lcd_ui.h) holds them, and [test_ui.py](../firmware/tests/test_ui.py) checks them.

| When | Line 1 | Line 2 |
|---|---|---|
| Power on | `ESP32 LCD  0.4.0` | `Starting` |
| **No contrast chosen yet**, or BOOT was pressed | `Next: I try each` | `contrast level` |
| | `Press BOOT when` | `text looks clear` |
| Trying, 5 seconds for each level: first 2 seconds | `Trying contrast` | `level 75%` |
| then 3 seconds | `Is this clear?` | `Then press BOOT` |
| **BOOT was pressed** at a level | `Contrast saved` | `at level 75%` |
| | `To change it,` | `press BOOT again` |
| **The contrast slider** of the web page is being moved | `Setting contrast` | `level 63%` |
| 2 seconds after it stopped | `Contrast saved` | `at level 63%` |
| **Nobody pressed**, in turns with the Wi-Fi screens | `Contrast not set` | `BOOT: try levels` |
| **Wi-Fi not set up**, and its own network for that is open, for 3 minutes after the start | `WiFi not set up.` | `To do it, join` |
| | the name of that network, | over both lines |
| | `and then open` | the address there |
| **Wi-Fi not set up**, and that network is closed | `WiFi not set up` | `On for   0:12:34` |
| | `To set up WiFi,` | `restart me` |
| **Wi-Fi connecting** | `WiFi connecting` | `On for   0:00:12` |
| | `Trying to join` | the name of your network |
| **Wi-Fi connected** | `Open in browser:` | `192.0.2.7` |
| | `WiFi connected` | the name of your network |

* **The level** is how dark the text is, not a time: 100% is the darkest. It goes from 100 down to 40 in steps of 5 and back
  up. What it says is the level that is there.
* A press within half a second after a change keeps the level before it: that was the one you saw.
* If nobody presses, it goes back to 60%, or to the level that was kept before.
* `DisplayText` and the web page's text take the place of the Wi-Fi screens, until the board restarts or an empty text is
  sent from the page. BOOT still starts the contrast.

`Lcd` in Tasmota's console has the same as `State`: `starting`, `about to try contrast levels`, `trying contrast levels`,
`setting contrast`,
`contrast saved`, `showing text`, `WiFi not set up, set-up network open`, `WiFi not set up`, `WiFi connecting` or `WiFi connected`.
