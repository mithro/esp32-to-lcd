/*
  xdrv_74_lcd.ino - a 1602 character LCD on four data wires, its contrast and backlight set by PWM

  SPDX-License-Identifier: Apache-2.0

  Part of https://github.com/mithro/esp32-to-lcd. This file is Apache 2.0.
  Firmware built from it together with Tasmota is GPL-3.0, like Tasmota.

  Tasmota's own LCD driver only knows LCDs with an I2C board on them. This one takes its place as
  DisplayModel 1, so that Tasmota's DisplayText and Power commands work as they do there, and
  adds the contrast, the backlight, a screen of its own until the first text comes, and the BOOT button.
*/

#ifdef USE_LCD_PARALLEL
#ifdef USE_DISPLAY_LCD
#error "xdrv_74_lcd.ino takes the place of Tasmota's I2C LCD driver: turn USE_DISPLAY_LCD off"
#endif

#define XDRV_74                 74
#define XDRV_74_KEY             "drvset74"
#define XDSP_01                 1

#ifndef LCD_PIN_RS
#define LCD_PIN_RS              0
#define LCD_PIN_E               1
#define LCD_PIN_D4              3
#define LCD_PIN_D5              5
#define LCD_PIN_D6              6
#define LCD_PIN_D7              7
#define LCD_PIN_V0              10         // through 1k, with 10 uF to ground
#endif
#ifndef LCD_PIN_LIGHT
#define LCD_PIN_LIGHT           4          // the backlight's K. With K on ground this pin does nothing
#endif
#define LCD_PIN_BUTTON          9          // BOOT. Only decides how the chip starts while it starts

#define LCD_PWM_HZ              20000      // the 1k and 10 uF let through less than a 1000th of this
#define LCD_LIGHT_HZ            1000       // faster than the eye, and few enough edges to stay quiet
#define LCD_CONTRAST            90         // until one has been chosen: V0 at about 0.6 V
#define LCD_NOT_CHOSEN          255
#define LCD_REPAIR_MS           10000      // how often the LCD is set up again
#define LCD_SWEEP_MS            1000       // how long each contrast is shown
#define LCD_SWEEP_STEP          5
#define LCD_SWEEPS              6          // two minutes, then it goes on with LCD_CONTRAST

#include "hd44780.h"
#include <driver/gpio.h>

struct {
  uint32_t crc32;
  uint8_t  contrast;                       // 0 to 100, or LCD_NOT_CHOSEN
  uint8_t  light;                          // the backlight, 0 or 1
  uint8_t  brightness;                     // 1 to 100, while it is on
} LcdSettings;

struct {
  lcd_t      lcd;
  bool       ready = false;                // the pins are ours and the LCD has been set up
  bool       dimmable = false;             // the backlight's pin is ours
  bool       loaded = false;               // LcdSettings is filled in
  bool       user = false;                 // somebody has sent text: no more start-up screen
  bool       power = true;
  bool       pressed = true;               // BOOT, so that one held since the start doesn't count
  uint8_t    down = 0;                     // for how many ticks it has been down
  uint8_t    sweeps = 0;                   // left to do. 0: not looking for a contrast
  uint8_t    contrast = LCD_CONTRAST;      // on the pin now
  uint8_t    light = 0;                    // brightness on the pin now
  uint32_t   step_ms = 0;
  uint32_t   repair_ms = 0;
  lcd_page_t text;                         // what DisplayText has put there
  lcd_page_t next;                         // what to show now
} Lcd;

/*********************************************************************************************\
 * Settings
\*********************************************************************************************/

void LcdSettingsLoad(bool erase) {
  Lcd.loaded = true;
  memset(&LcdSettings, 0, sizeof(LcdSettings));
  LcdSettings.contrast = LCD_NOT_CHOSEN;
  LcdSettings.light = 1;
  LcdSettings.brightness = 100;

  char key[] = XDRV_74_KEY;
  if (erase) {
    UfsJsonSettingsDelete(key);
    return;
  }
  String json = UfsJsonSettingsRead(key);
  if (!json.length()) { return; }
  JsonParser parser((char*)json.c_str());
  JsonParserObject root = parser.getRootObject();
  if (!root) { return; }
  LcdSettings.crc32 = root.getUInt(PSTR("Crc"), 0);
  uint32_t contrast = root.getUInt(PSTR("Contrast"), LCD_NOT_CHOSEN);
  // Kept by 0.1.0, whose steps were four times this size: its 95 is 80 here
  if (contrast <= 100 && !root[PSTR("Light")]) { contrast = (contrast > 75) ? 4 * contrast - 300 : 0; }
  LcdSettings.contrast = (contrast <= 100) ? contrast : LCD_NOT_CHOSEN;
  LcdSettings.light = root.getUInt(PSTR("Light"), 1) ? 1 : 0;
  uint32_t brightness = root.getUInt(PSTR("Brightness"), 100);
  LcdSettings.brightness = (brightness >= 1 && brightness <= 100) ? brightness : 100;
}

void LcdSettingsSave(void) {
  if (!Lcd.loaded) { return; }
  uint32_t crc32 = GetCfgCrc32((uint8_t*)&LcdSettings +4, sizeof(LcdSettings) -4);
  if (crc32 == LcdSettings.crc32) { return; }
  LcdSettings.crc32 = crc32;
  Response_P(PSTR("{\"" XDRV_74_KEY "\":{\"Crc\":%u,\"Contrast\":%u,\"Light\":%u,\"Brightness\":%u}}"),
             LcdSettings.crc32, LcdSettings.contrast, LcdSettings.light, LcdSettings.brightness);
  if (!UfsJsonSettingsWrite(ResponseData())) {
    AddLog(LOG_LEVEL_ERROR, PSTR("LCD: Could not save the settings"));
  }
}

/*********************************************************************************************\
 * Pins
\*********************************************************************************************/

void LcdPins(void *ctx, int rs, uint8_t four, int e) {
  digitalWrite(LCD_PIN_RS, rs);
  digitalWrite(LCD_PIN_D4, four & 1);
  digitalWrite(LCD_PIN_D5, four & 2 ? 1 : 0);
  digitalWrite(LCD_PIN_D6, four & 4 ? 1 : 0);
  digitalWrite(LCD_PIN_D7, four & 8 ? 1 : 0);
  digitalWrite(LCD_PIN_E, e);              // last: RS and data don't change with E high
}

void LcdWait(void *ctx, uint32_t us) {
  if (us >= 2000) {
    delay(us / 1000 +1);                   // lets other tasks run. One more, as the first tick may be short
  } else {
    delayMicroseconds(us);
  }
}

// Not analogWrite(): from here that is Arduino's, which sets the pin up again with 8 bits and 1 kHz
// of its own. Tasmota means to replace it with this one when linking, but that doesn't happen here.
void LcdPwm(uint32_t pin, uint32_t duty) {
  analogWritePhase(pin, duty, 0);
}

void LcdContrast(uint32_t contrast) {
  Lcd.contrast = contrast;
  LcdPwm(LCD_PIN_V0, lcd_duty(contrast));
}

void LcdLight(void) {
  if (!Lcd.dimmable) { return; }
  // With "Power" off there is no text to light. While looking for the contrast, there always is
  uint32_t light = (Lcd.sweeps || (Lcd.power && LcdSettings.light)) ? LcdSettings.brightness : 0;
  if (light == Lcd.light) { return; }
  Lcd.light = light;
  LcdPwm(LCD_PIN_LIGHT, lcd_light(light));
}

void LcdLightBegin(void) {
  if (TasmotaGlobal.gpio_pin[LCD_PIN_LIGHT]) { return; }
  analogAttach(LCD_PIN_LIGHT);
  analogWriteFreqRange(LCD_LIGHT_HZ, 1023, LCD_PIN_LIGHT);
  LcdPwm(LCD_PIN_LIGHT, lcd_light(0));
  // This pin starts out set for 10 mA, and a backlight takes about 20. At its strongest it sinks 28 mA
  gpio_set_drive_capability((gpio_num_t)LCD_PIN_LIGHT, GPIO_DRIVE_CAP_3);
  Lcd.dimmable = true;
}

void LcdBegin(void) {
  if (Lcd.ready) {                         // DisplayReInit
    lcd_setup(&Lcd.lcd, true);
    return;
  }
  LcdSettingsLoad(false);
  const uint8_t pins[] = { LCD_PIN_RS, LCD_PIN_E, LCD_PIN_D4, LCD_PIN_D5, LCD_PIN_D6, LCD_PIN_D7, LCD_PIN_V0 };
  for (uint32_t i = 0; i < sizeof(pins); i++) {
    if (TasmotaGlobal.gpio_pin[pins[i]]) {
      AddLog(LOG_LEVEL_ERROR, PSTR("LCD: Off, as GPIO%d has another job. Set it to None"), pins[i]);
      return;
    }
  }
  for (uint32_t i = 0; i < sizeof(pins) -1; i++) {
    digitalWrite(pins[i], LOW);
    pinMode(pins[i], OUTPUT);
  }
  if (!TasmotaGlobal.gpio_pin[LCD_PIN_BUTTON]) { pinMode(LCD_PIN_BUTTON, INPUT_PULLUP); }
  analogAttach(LCD_PIN_V0);
  analogWriteFreqRange(LCD_PWM_HZ, 1023, LCD_PIN_V0);

  LcdLightBegin();

  memset(Lcd.text, ' ', sizeof(Lcd.text));
  memset(Lcd.lcd.page, ' ', sizeof(Lcd.lcd.page));
  Lcd.lcd.pins = LcdPins;
  Lcd.lcd.wait_us = LcdWait;
  Lcd.lcd.on = true;
  while (millis() < LCD_POWER_MS) { delay(1); }
  lcd_setup(&Lcd.lcd, true);
  Lcd.repair_ms = millis() + LCD_REPAIR_MS;
  Lcd.ready = true;
  if (LCD_NOT_CHOSEN == LcdSettings.contrast) {
    // On a new board, Tasmota would start with the LCD's "Power" off
    Settings->power |= (power_t)1 << TasmotaGlobal.devices_present;
    LcdSweep(true);
  } else {
    LcdContrast(LcdSettings.contrast);
  }
  LcdLight();
  AddLog(LOG_LEVEL_INFO, PSTR("LCD: Contrast %d%s"), Lcd.contrast, Lcd.sweeps ? PSTR(", not chosen yet: press BOOT when the text is clear") : "");
}

/*********************************************************************************************\
 * Finding the contrast
 *
 * What V0 has to be differs from LCD to LCD, and with a wrong one there is nothing to read. So until
 * one has been chosen, the contrast goes from the darkest to blank, over and over, with its number
 * on the LCD. BOOT keeps the one that is on when it is pressed, and starts this again later.
\*********************************************************************************************/

void LcdSweep(bool start) {
  Lcd.sweeps = start ? LCD_SWEEPS : 0;
  Lcd.step_ms = millis() + LCD_SWEEP_MS;
  LcdContrast(start ? 100 : (LCD_NOT_CHOSEN == LcdSettings.contrast) ? LCD_CONTRAST : LcdSettings.contrast);
}

void LcdKeep(uint32_t contrast) {
  LcdSettings.contrast = contrast;         // Tasmota saves it within a second or so
  LcdSweep(false);
  AddLog(LOG_LEVEL_INFO, PSTR("LCD: Contrast %d kept"), contrast);
}

void LcdSweepStep(void) {
  if (!Lcd.sweeps || !TimeReached(Lcd.step_ms)) { return; }
  Lcd.step_ms = millis() + LCD_SWEEP_MS;
  if (Lcd.contrast >= LCD_SWEEP_STEP) {
    LcdContrast(Lcd.contrast - LCD_SWEEP_STEP);
  } else if (--Lcd.sweeps) {
    LcdContrast(100);
  } else {
    LcdSweep(false);
  }
}

void LcdButton(void) {
  if (TasmotaGlobal.gpio_pin[LCD_PIN_BUTTON]) { return; }
  Lcd.down = digitalRead(LCD_PIN_BUTTON) ? 0 : min(Lcd.down +1, 2);
  if (!Lcd.down) { Lcd.pressed = false; }
  if (Lcd.down < 2 || Lcd.pressed) { return; }  // 50 ms apart, so it isn't a bounce
  Lcd.pressed = true;
  if (Lcd.sweeps) {
    LcdKeep(Lcd.contrast);
  } else {
    LcdSweep(true);
  }
}

/*********************************************************************************************\
 * What to show
\*********************************************************************************************/

void LcdStartScreen(void) {
  char line[LCD_COLS +1];
  snprintf_P(line, sizeof(line), PSTR("ESP32 LCD %6s"), LCD_VERSION);
  lcd_print(Lcd.next, 0, 0, line);
  if (WifiHasIP()) {
    lcd_print(Lcd.next, 1, 0, WiFi.localIP().toString().c_str());
    return;
  }
  // The seconds show that it is running
  uint32_t s = millis() / 1000;
  bool set = strlen(SettingsText(SET_STASSID1)) || strlen(SettingsText(SET_STASSID2));
  snprintf_P(line, sizeof(line), PSTR("%-8s%2d:%02d:%02d"), set ? PSTR("WiFi...") : PSTR("No WiFi"),
             (int)(s / 3600 % 100), (int)(s / 60 % 60), (int)(s % 60));
  lcd_print(Lcd.next, 1, 0, line);
}

void LcdTick(void) {                       // every 50 ms
  LcdButton();
  LcdSweepStep();
  memset(Lcd.next, ' ', sizeof(Lcd.next));
  if (Lcd.sweeps) {
    char line[LCD_COLS +1];
    snprintf_P(line, sizeof(line), PSTR("Contrast %7d"), Lcd.contrast);
    lcd_print(Lcd.next, 0, 0, line);
    lcd_print(Lcd.next, 1, 0, PSTR("Press BOOT: keep"));
  } else if (Lcd.user) {
    memcpy(Lcd.next, Lcd.text, sizeof(Lcd.next));
  } else {
    LcdStartScreen();
  }
  lcd_show(&Lcd.lcd, Lcd.next, Lcd.power || Lcd.sweeps);
  LcdLight();
  if (TimeReached(Lcd.repair_ms)) {
    Lcd.repair_ms = millis() + LCD_REPAIR_MS;
    lcd_setup(&Lcd.lcd, false);
  }
}

bool Xdsp01(uint32_t function) {
  if (FUNC_DISPLAY_INIT_DRIVER == function) {
    LcdBegin();
    if (Lcd.ready) {
      Settings->display_model = XDSP_01;
      Settings->display_width = LCD_COLS;
      Settings->display_height = LCD_ROWS;
    }
    return false;
  }
  if (!Lcd.ready || XDSP_01 != Settings->display_model) { return false; }
  switch (function) {
    case FUNC_DISPLAY_MODEL:
      return true;
    case FUNC_DISPLAY_POWER:
      Lcd.power = disp_power;
      break;
    case FUNC_DISPLAY_CLEAR:
      memset(Lcd.text, ' ', sizeof(Lcd.text));
      Lcd.user = true;
      break;
    case FUNC_DISPLAY_DRAW_STRING:         // [l1c1] counts from 1, [x0y0] from 0
      lcd_print(Lcd.text, dsp_y - (dsp_flag ? 1 : 0), dsp_x - (dsp_flag ? 1 : 0), dsp_str);
      Lcd.user = true;
      break;
  }
  return false;
}

/*********************************************************************************************\
 * Commands
\*********************************************************************************************/

const char kLcdCommands[] PROGMEM = "Lcd|"  // Prefix
  "|Contrast|Sweep|Backlight|Brightness";

void (* const LcdCommand[])(void) PROGMEM = {
  &CmndLcd, &CmndLcdContrast, &CmndLcdSweep, &CmndLcdBacklight, &CmndLcdBrightness };

String LcdLine(uint32_t row) {             // what is on the LCD, as UTF-8
  String line;
  for (uint32_t i = 0; i < LCD_COLS; i++) {
    char c = Lcd.lcd.page[row][i];
    if (LCD_DEGREE == c) { line += F("°"); }
    else if (LCD_MICRO == c) { line += F("µ"); }
    else { line += (c >= ' ' && c < 0x7F) ? c : '?'; }
  }
  line.trim();
  return line;
}

void CmndLcd(void) {
  if (!Lcd.ready) { return; }
  Response_P(PSTR("{\"%s\":{\"Line1\":\"%s\",\"Line2\":\"%s\",\"On\":%d,\"Contrast\":%d,\"Chosen\":%d,\"Sweep\":%d,"
                  "\"Backlight\":%d,\"Brightness\":%d}}"), XdrvMailbox.command,
             EscapeJSONString(LcdLine(0).c_str()).c_str(), EscapeJSONString(LcdLine(1).c_str()).c_str(),
             Lcd.lcd.on, Lcd.contrast, LCD_NOT_CHOSEN != LcdSettings.contrast, Lcd.sweeps > 0, LcdSettings.light, LcdSettings.brightness);
}

void CmndLcdContrast(void) {               // LcdContrast 0 to 100
  if (!Lcd.ready) { return; }
  if (XdrvMailbox.payload >= 0 && XdrvMailbox.payload <= 100) { LcdKeep(XdrvMailbox.payload); }
  ResponseCmndNumber(Lcd.contrast);
}

void CmndLcdSweep(void) {                  // LcdSweep 1 looks for the contrast, 0 stops
  if (!Lcd.ready) { return; }
  if (0 == XdrvMailbox.payload || 1 == XdrvMailbox.payload) { LcdSweep(XdrvMailbox.payload); }
  ResponseCmndNumber(Lcd.sweeps > 0);
}

void CmndLcdBacklight(void) {              // LcdBacklight 0 is off, 1 on, 2 the other way round
  if (!Lcd.dimmable) { return; }
  if (XdrvMailbox.payload >= 0 && XdrvMailbox.payload <= 2) {
    LcdSettings.light = (2 == XdrvMailbox.payload) ? !LcdSettings.light : XdrvMailbox.payload;
    LcdLight();
  }
  ResponseCmndStateText(LcdSettings.light);
}

void CmndLcdBrightness(void) {             // LcdBrightness 1 to 100
  if (!Lcd.dimmable) { return; }
  if (XdrvMailbox.payload >= 1 && XdrvMailbox.payload <= 100) {
    LcdSettings.brightness = XdrvMailbox.payload;
    LcdLight();
  }
  ResponseCmndNumber(LcdSettings.brightness);
}

/*********************************************************************************************\
 * Interface
\*********************************************************************************************/

#ifdef USE_WEBSERVER
const char HTTP_LCD_STATUS[] PROGMEM = "{s}LCD{m}%s{e}{s} {m}%s{e}{s}Contrast{m}%d{e}";
#endif  // USE_WEBSERVER

bool Xdrv74(uint32_t function) {
  bool result = false;

  switch (function) {
    case FUNC_RESET_SETTINGS:
      LcdSettingsLoad(true);
      break;
    case FUNC_SAVE_SETTINGS:
      LcdSettingsSave();
      break;
    case FUNC_ACTIVE:
      result = Lcd.ready;
      break;
    case FUNC_COMMAND:
      result = DecodeCommand(kLcdCommands, LcdCommand);
      break;
    case FUNC_EVERY_50_MSECOND:
      if (Lcd.ready) { LcdTick(); }
      break;
#ifdef USE_WEBSERVER
    case FUNC_WEB_SENSOR:
      if (Lcd.ready) {
        WSContentSend_P(HTTP_LCD_STATUS, HtmlEscape(LcdLine(0)).c_str(), HtmlEscape(LcdLine(1)).c_str(), Lcd.contrast);
      }
      break;
#endif  // USE_WEBSERVER
  }
  return result;
}

#endif  // USE_LCD_PARALLEL
