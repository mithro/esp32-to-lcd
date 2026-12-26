# What the LCD says

Everything it says about itself. Nothing needs to be pressed at any of them. Screens of the same state take turns, 4 seconds each.
[lcd_ui.h](../firmware/driver/lcd_ui.h) holds them, and [test_ui.py](../firmware/tests/test_ui.py) checks them.

| When | Line 1 | Line 2 |
|---|---|---|
| Power on, for 2.5 seconds | `ESP32 LCD  0.4.1` | `Starting` |
| **Wi-Fi connected** | `Open in browser:` | `192.0.2.7` |
| | `WiFi connected` | the name of your network |
| **Wi-Fi not set up** | `WiFi not set up` | `On for   0:12:34` |
| | `To set it up,` | `join its WiFi:` |
| | the name of that network, | over both lines |
| | `and then open` | the address there |
| **Wi-Fi connecting** | `WiFi connecting` | `On for   0:00:12` |
| | `Trying to join` | the name of your network |
| **Wi-Fi still connecting after a minute** | `Can't join WiFi:` | the name of your network |
| | `Is it in range?` | `Password right?` |
| | `Still trying` | `On for   0:01:12` |
| **Wi-Fi turned off** with `Wifi 0` | `WiFi is off` | `On for   0:12:34` |
| **The contrast slider** of the web page is being moved | `Setting contrast` | `level 63%` |
| **A contrast was set**, by command, or by the slider once it has been still for 2 seconds | `Contrast saved` | `at level 63%` |
| **`LcdSweep 1`**, 5 seconds for each level | `Contrast test` | `level 75%` |

* **The level** is how dark the text is, not a time: 100% is the darkest. What it says is the level that is there.
* `DisplayText` and the web page's text take the place of the Wi-Fi screens, until the board restarts or two empty lines are
  sent from the page.
* The board keeps running without Wi-Fi. Its own network for setting that up stays open until one is set.

`Lcd` in Tasmota's console has the same as `State`: `starting`, `WiFi connected`, `WiFi not set up, set-up network open`,
`WiFi not set up`, `WiFi connecting`, `WiFi off`, `showing text`, `setting contrast`, `contrast saved` or `contrast test`.
