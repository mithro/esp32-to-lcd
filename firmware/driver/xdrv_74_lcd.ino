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
#define LCD_NOT_CHOSEN          UI_NOT_CHOSEN
#define LCD_REPAIR_MS           10000      // how often the LCD is set up again

#include "hd44780.h"
#include "lcd_ui.h"
#include "lcd_web.h"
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
  bool       power = true;
  bool       pressed = true;               // BOOT, so that one held since the start doesn't count
  uint8_t    down = 0;                     // for how many ticks it has been down
  uint8_t    contrast = 0;                 // on the pin now
  uint8_t    unsettled = 0;                // a slider is being moved: ticks to wait before saving
  uint8_t    light = 0;                    // brightness on the pin now
  uint32_t   repair_ms = 0;
  ui_t       ui;                           // what it says, and the contrast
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
  if (contrast <= 100 && !root[PSTR("Light")]) { contrast = ui_from_010(contrast); }  // it had no "Light"
  LcdSettings.contrast = (contrast <= 100) ? contrast : LCD_NOT_CHOSEN;
  LcdSettings.light = root.getUInt(PSTR("Light"), 1) ? 1 : 0;
  uint32_t brightness = root.getUInt(PSTR("Brightness"), 100);
  LcdSettings.brightness = (brightness >= 1 && brightness <= 100) ? brightness : 100;
}

void LcdSettingsSave(void) {
  if (!Lcd.loaded) { return; }
  if (TasmotaGlobal.restart_flag) {
    if (UI_HAND == Lcd.ui.phase) { LcdSettings.contrast = Lcd.ui.level; }  // no time to see whether it stays
  } else if (Lcd.unsettled) {
    return;                                // Tasmota asks again a second later
  }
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
  if (contrast == Lcd.contrast) { return; }
  Lcd.contrast = contrast;
  LcdPwm(LCD_PIN_V0, lcd_duty(contrast));
}

void LcdLight(void) {
  if (!Lcd.dimmable) { return; }
  // With "Power" off there is no text to light. While looking for the contrast, there always is
  uint32_t light = (ui_in_use(&Lcd.ui) || (Lcd.power && LcdSettings.light)) ? LcdSettings.brightness : 0;
  if (light == Lcd.light) { return; }
  Lcd.light = light;
  LcdPwm(LCD_PIN_LIGHT, lcd_light(light));
}

void LcdLightBegin(void) {
  if (TasmotaGlobal.gpio_pin[LCD_PIN_LIGHT]) {
    AddLog(LOG_LEVEL_INFO, PSTR("LCD: No backlight control, as GPIO%d has another job"), LCD_PIN_LIGHT);
    return;
  }
  analogAttach(LCD_PIN_LIGHT, true);       // the other way up: low is on. So it starts out off
  analogWriteFreqRange(LCD_LIGHT_HZ, 1023, LCD_PIN_LIGHT);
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

  ui_init(&Lcd.ui, LcdSettings.contrast, millis());
  LcdPwm(LCD_PIN_V0, lcd_duty(Lcd.contrast));
  LcdContrast(Lcd.ui.level);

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
  }
  LcdLight();
  AddLog(LOG_LEVEL_INFO, PSTR("LCD: Contrast %d%s"), Lcd.contrast,
         LCD_NOT_CHOSEN == LcdSettings.contrast ? PSTR(", not chosen yet: press BOOT when the text is clear") : "");
}

/*********************************************************************************************\
 * What to show. lcd_ui.h decides
\*********************************************************************************************/

bool LcdPressed(void) {                    // BOOT, once for each press
  if (TasmotaGlobal.gpio_pin[LCD_PIN_BUTTON]) { return false; }
  Lcd.down = digitalRead(LCD_PIN_BUTTON) ? 0 : min(Lcd.down +1, 2);
  if (!Lcd.down) { Lcd.pressed = false; }
  if (Lcd.down < 2 || Lcd.pressed) { return false; }  // 50 ms apart, so it isn't a bounce
  return Lcd.pressed = true;
}

int LcdNetwork(void) {
  bool known = strlen(SettingsText(SET_STASSID1)) || strlen(SettingsText(SET_STASSID2));
  if (WifiIsInManagerMode()) {
    // After 3 minutes Tasmota restarts, and does so for ever. That would cut off whatever the LCD shows, so
    // the time starts over here for as long as there is no network to go to
    if (!known) { WifiConfigCounter(); }
    return NET_SETUP;
  }
  if (!Settings->flag4.network_wifi) { return NET_OFF; }
  if (!known) { return NET_NONE; }
  return WifiHasIPv4() ? NET_CONNECTED : NET_CONNECTING;
}

void LcdShow(void) {
  ui_run(&Lcd.ui, millis());
  LcdContrast(Lcd.ui.level);
  if (Lcd.ui.save) {
    Lcd.ui.save = false;
    LcdSettings.contrast = Lcd.ui.chosen;  // Tasmota saves it within a second or so
    AddLog(LOG_LEVEL_INFO, PSTR("LCD: Contrast %d saved"), LcdSettings.contrast);
  }

  ui_in_t in = { .now = millis(), .uptime = TasmotaGlobal.uptime, .net = LcdNetwork(), .ssid = "", .ip = "", .version = LCD_VERSION };
  String ip;
  if (NET_SETUP == in.net) {
    in.ssid = TasmotaGlobal.hostname;
    ip = WiFi.softAPIP().toString();
  } else {
    in.ssid = SettingsText(SET_STASSID1 + Settings->sta_active);
    ip = WifiGetIPv4Str();
  }
  in.ip = ip.c_str();
  ui_page(&Lcd.ui, &in, Lcd.next);
  lcd_show(&Lcd.lcd, Lcd.next, Lcd.power || ui_in_use(&Lcd.ui));
  LcdLight();
  if (TimeReached(Lcd.repair_ms)) {
    Lcd.repair_ms = millis() + LCD_REPAIR_MS;
    lcd_setup(&Lcd.lcd, false);
  }
}

void LcdTick(void) {                       // every 50 ms
  if (Lcd.unsettled) { Lcd.unsettled--; }
  if (LcdPressed()) { ui_press(&Lcd.ui, millis()); }
  LcdShow();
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
      memset(Lcd.ui.text, ' ', sizeof(Lcd.ui.text));
      Lcd.ui.user = true;
      break;
    case FUNC_DISPLAY_DRAW_STRING:         // [l1c1] counts from 1, [x0y0] from 0
      lcd_print(Lcd.ui.text, dsp_y - (dsp_flag ? 1 : 0), dsp_x - (dsp_flag ? 1 : 0), dsp_str);
      Lcd.ui.user = true;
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

void LcdStatus(const char *name) {
  Response_P(PSTR("{\"%s\":{\"State\":\"%s\",\"Line1\":\"%s\",\"Line2\":\"%s\",\"On\":%d,\"Contrast\":%d,\"Chosen\":%d,\"Sweep\":%d,"
                  "\"Backlight\":%d,\"Brightness\":%d}}"), name,
             ui_state(&Lcd.ui, LcdNetwork()), EscapeJSONString(LcdLine(0).c_str()).c_str(), EscapeJSONString(LcdLine(1).c_str()).c_str(),
             Lcd.lcd.on, Lcd.contrast, LCD_NOT_CHOSEN != LcdSettings.contrast, ui_searching(&Lcd.ui), LcdSettings.light, LcdSettings.brightness);
}

void CmndLcd(void) {
  if (Lcd.ready) { LcdStatus(XdrvMailbox.command); }
}

bool LcdNumber(int32_t least) {             // Tasmota also takes words as numbers: "off" is 0, "on" is 1
  return isdigit(XdrvMailbox.data[0]) && XdrvMailbox.payload >= least && XdrvMailbox.payload <= 100;
}

void CmndLcdContrast(void) {               // LcdContrast 0 to 100
  if (!Lcd.ready) { return; }
  if (LcdNumber(0)) {
    ui_choose(&Lcd.ui, XdrvMailbox.payload, millis());
    LcdContrast(Lcd.ui.level);
  }
  ResponseCmndNumber(Lcd.contrast);
}

void CmndLcdSweep(void) {                  // LcdSweep 1 tries the contrast levels, 0 stops
  if (!Lcd.ready) { return; }
  if (0 == XdrvMailbox.payload || 1 == XdrvMailbox.payload) { ui_phase(&Lcd.ui, XdrvMailbox.payload ? UI_EXPLAIN : UI_NORMAL, millis()); }
  ResponseCmndNumber(ui_searching(&Lcd.ui));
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
  if (LcdNumber(1)) {
    LcdSettings.brightness = XdrvMailbox.payload;
    LcdLight();
  }
  ResponseCmndNumber(LcdSettings.brightness);
}

/*********************************************************************************************\
 * Interface
\*********************************************************************************************/

#ifdef USE_WEBSERVER
const char HTTP_LCD_STATUS[] PROGMEM = "{s}LCD{m}%s{e}{s} {m}%s{e}";

int LcdArg(const char *name, int least, int most) {    // a number from the page, or -1
  String value = Webserver->arg(name);
  if (!value.length() || !isdigit(value[0])) { return -1; }
  int number = value.toInt();
  return (number >= least && number <= most) ? number : -1;
}

void LcdWeb(void) {                        // what lcd_web.h sends, and the answer to it
  if (!HttpCheckPriviledgedAccess()) { return; }
  int value = LcdArg("c", 0, 100);
  if (value >= 0) { ui_slide(&Lcd.ui, value, millis()); }
  value = LcdArg("b", 1, 100);
  if (value >= 0) {
    LcdSettings.brightness = value;
    Lcd.unsettled = 40;                    // 2 s
  }
  value = LcdArg("l", 0, 1);
  if (value >= 0) { LcdSettings.light = value; }
  if (Webserver->hasArg("t1") || Webserver->hasArg("t2")) {
    String one = Webserver->arg("t1");
    String two = Webserver->arg("t2");
    ui_text(&Lcd.ui, one.c_str(), two.c_str());
  }
  LcdShow();                               // so that the answer has it
  LcdStatus("Lcd");
  WSContentBegin(200, CT_APP_JSON);
  WSContentSendRaw_P(ResponseData());
  WSContentEnd();
}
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
        WSContentSend_P(HTTP_LCD_STATUS, HtmlEscape(LcdLine(0)).c_str(), HtmlEscape(LcdLine(1)).c_str());
      }
      break;
    case FUNC_WEB_ADD_MAIN_BUTTON:
      if (Lcd.ready && HTTP_ADMIN == Web.state) { WSContentSendRaw_P(HTTP_LCD_PAGE); }  // not with WebServer 1
      break;
    case FUNC_WEB_ADD_HANDLER:
      if (Lcd.ready) { WebServer_on("/lcd", LcdWeb); }
      break;
#endif  // USE_WEBSERVER
  }
  return result;
}

#endif  // USE_LCD_PARALLEL
