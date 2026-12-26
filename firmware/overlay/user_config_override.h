/* user_config_override.h - ESP32-C3 SuperMini with a 1602 character LCD
 * SPDX-License-Identifier: Apache-2.0
 * Copied into tasmota/ of the Tasmota checkout by firmware/build.py.
 *
 * Only settings that suit everyone belong here. Wi-Fi names, passwords and
 * addresses are set on the board: see config/example.txt. */
#ifndef _USER_CONFIG_OVERRIDE_H_
#define _USER_CONFIG_OVERRIDE_H_

#ifndef FIRMWARE_SAFEBOOT               // Tasmota's recovery image stays as it is
#define USE_LCD_PARALLEL                // xdrv_74_lcd.ino
#ifndef USE_DISPLAY
#define USE_DISPLAY                     // DisplayText and the rest, which it uses
#endif
#undef  USE_DISPLAY_LCD                 // Tasmota's own LCD driver, for LCDs on I2C
#undef  USE_DISPLAY_MATRIX              // other displays, which this board doesn't have
#undef  USE_DISPLAY_SEVENSEG
#undef  USE_DISPLAY_MODES1TO5           // shows what is sent. A rule can show the time or a sensor
#ifndef USE_UFILESYS
#define USE_UFILESYS                    // where contrast and backlight are kept
#endif
#endif
#define LCD_VERSION         (&CODE_IMAGE_STR[4])  // "lcd-0.4.1" without its name

#undef  PROJECT
#define PROJECT             "lcd"
#undef  FRIENDLY_NAME
#define FRIENDLY_NAME       "LCD"
#undef  OTA_URL
#define OTA_URL             ""          // a stock tasmota32c3 image would not have the driver
#undef  APP_TIMEZONE
#define APP_TIMEZONE        0           // UTC until it is set; 99 would be Tasmota's Amsterdam rules

#undef  WIFI_SCAN_AT_RESTART
#define WIFI_SCAN_AT_RESTART true       // SetOption56: look for the strongest access point at each start

// The LCD goes on showing its text when the network is away: no restart after 100 tries to join it
#undef  WIFI_MAX_RETRY_RESTART
#define WIFI_MAX_RETRY_RESTART 0

#ifndef DISABLE_REFERER_CHK
#define DISABLE_REFERER_CHK             // SetOption128: commands over HTTP, as gdoc2netcfg sends them, without a Referer.
#endif                                  // Set a WebPassword: without one, anyone on the network can send them.

#undef  APP_DISABLE_POWERCYCLE
#define APP_DISABLE_POWERCYCLE true     // SetOption65: seven quick power cycles would forget all settings

// "Power" blanks the LCD. It is on again after each power cut.
#undef  APP_POWERON_STATE
#define APP_POWERON_STATE   POWER_ALL_ON

// The LCD's pins, GPIO0, 1, 3, 4, 5, 6, 7 and 10, are None, so that nothing else can be put on
// them. xdrv_74_lcd.ino uses them. The others are "User".
#undef  USER_TEMPLATE
#define USER_TEMPLATE "{\"NAME\":\"ESP32 to LCD\",\"GPIO\":[0,0,1,0,0,0,0,0,1,0,0,0,0,0,0,0,0,0,1,1,1,1],\"FLAG\":0,\"BASE\":1}"
#undef  MODULE
#define MODULE              USER_MODULE

/* ---------- guardrails, as in esp32-to-433mhz and esp32-to-gps ----------
 * Changes that would remove the USB recovery path become build errors. */
#if defined(ESP32C3) && !defined(USE_USB_CDC_CONSOLE)
#error "esp32-to-lcd: the USB console must stay enabled (board esp32c3, never esp32c3ser)."
#endif
#if defined(CONFIG_SECURE_BOOT) || defined(CONFIG_SECURE_FLASH_ENC_ENABLED) || defined(CONFIG_FLASH_ENCRYPTION_ENABLED)
#error "esp32-to-lcd: secure boot and flash encryption must not be enabled."
#endif
#if defined(CONFIG_SECURE_DISABLE_ROM_DL_MODE) || defined(CONFIG_SECURE_UART_ROM_DL_MODE)
#error "esp32-to-lcd: ROM download mode must stay reachable."
#endif

#endif  // _USER_CONFIG_OVERRIDE_H_
