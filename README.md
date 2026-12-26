# Firmware images, 0.4.1

Built on 26 Dec 2026, for an ESP32-C3 SuperMini with 4 MB of flash. Checked in Espressif's
emulator, and tried on one SuperMini with a 1602A on 27 Dec 2026.

| File | Written at | |
|---|---|---|
| `tasmota32c3-lcd.factory.bin` | 0 | the whole flash. **Clears the settings** |
| `tasmota32c3-lcd.bin` | 0xe0000 | the firmware alone, or for the *Firmware Upgrade* page. Keeps the settings |

These images are GPL-3.0, because they contain Tasmota. Their source is this
repository at commit 3b0b8eb and the Tasmota release that its
`firmware/build.py` names (v16.1.0).
