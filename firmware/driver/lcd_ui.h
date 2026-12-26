/* lcd_ui.h - what the LCD says about itself
 * SPDX-License-Identifier: Apache-2.0
 *
 * Part of https://github.com/mithro/esp32-to-lcd. Free of Tasmota and Arduino, so that
 * firmware/tests can look at every screen.
 *
 * Whoever stands in front of the LCD has nothing but its two lines of 16. So each screen says what
 * is going on in words. Where that takes more than one screen, they take turns, slowly enough to be
 * read. Nothing here waits for anybody: no button, no question. */
#ifndef LCD_UI_H
#define LCD_UI_H

#include <stdio.h>
#include "hd44780.h"

#define UI_CONTRAST       60        // until another is set. V0 at about 1 V: clear on the first LCD tried
#define UI_PAGE_MS        4000      // how long a screen stays when it takes turns with another
#define UI_START_MS       2500      // the version, after power-on
#define UI_SAVED_MS       4000
#define UI_LEVEL_MS       5000      // LcdSweep: how long each contrast is shown
#define UI_DARKEST        100       // where that starts. From there to the palest and back, step by step, as
#define UI_PALEST         40        // the glass needs a moment to follow, more so after a jump
#define UI_STEP           5
#define UI_HAND_MS        2000      // a slider that has been still for this long: that is the one to keep
#define UI_GIVE_UP_MS     60000     // connecting for this long: something is wrong

enum { UI_START, UI_TRY, UI_HAND, UI_SAVED, UI_NORMAL };               // what the contrast is up to
enum { NET_OFF, NET_NONE, NET_SETUP, NET_CONNECTING, NET_CONNECTED };  // what the Wi-Fi is up to

typedef struct {                    // what it is told
  uint32_t now;                     // in ms
  uint32_t uptime;                  // in s
  int net;
  const char *ssid;                 // the network it wants or has. With NET_SETUP, its own
  const char *ip;                   // its address there
  const char *version;
} ui_in_t;

typedef struct {
  int phase;
  uint32_t since;                   // when the phase began
  uint32_t level_since;             // when this contrast began
  uint8_t kept;                     // the contrast to go back to
  uint8_t level;                    // the contrast now
  bool up;                          // on the way back to the darkest
  bool save;                        // "kept" is new: the caller clears this
  bool user;                        // "text" is what somebody has sent
  lcd_page_t text;
  uint32_t screens;                 // counts up from here when screens take turns
  int net;
  uint32_t net_since;               // when that began
} ui_t;

// A contrast kept by 0.1.0, whose steps were four times this size: its 95 is 80 here. Below 85, there
// was nothing to be read
static uint32_t ui_from_010(uint32_t contrast) {
  return (contrast >= 85 && contrast <= 100) ? 4 * contrast - 300 : UI_CONTRAST;
}

static void ui_phase(ui_t *u, int phase, uint32_t now) {
  u->phase = phase;
  u->since = u->screens = now;
  if (UI_TRY == phase) {
    u->level = UI_DARKEST;
    u->level_since = now;
    u->up = false;
  } else if (UI_HAND != phase) {
    u->level = u->kept;
  }
}

static void ui_init(ui_t *u, uint8_t contrast, uint32_t now) {
  memset(u, 0, sizeof(*u));
  memset(u->text, ' ', sizeof(u->text));
  u->kept = contrast;
  u->net_since = now;
  ui_phase(u, UI_START, now);
}

static void ui_choose(ui_t *u, uint8_t level, uint32_t now) {
  u->kept = level;
  u->save = true;
  ui_phase(u, UI_SAVED, now);
}

static void ui_slide(ui_t *u, uint8_t level, uint32_t now) {  // tried by hand, and kept once it stays
  u->level = level;
  ui_phase(u, UI_HAND, now);
}

// Somebody's text, line by line. None at all brings its own screens back
static void ui_text(ui_t *u, const char *one, const char *two) {
  memset(u->text, ' ', sizeof(u->text));
  lcd_print(u->text, 1, 0, two);    // first, as a first line that is too long goes on over it
  lcd_print(u->text, 0, 0, one);
  u->user = *one || *two;
}

// What the time that has passed changes
static void ui_run(ui_t *u, uint32_t now) {
  uint32_t t = now - u->since;
  switch (u->phase) {
    case UI_START:
      if (t >= UI_START_MS) { ui_phase(u, UI_NORMAL, now); }
      break;
    case UI_TRY:
      if (now - u->level_since < UI_LEVEL_MS) { break; }
      if (u->up && u->level >= UI_DARKEST) {
        ui_phase(u, UI_NORMAL, now);
        break;
      }
      if (u->level <= UI_PALEST) { u->up = true; }
      u->level = u->up ? u->level + UI_STEP : u->level - UI_STEP;
      u->level_since = now;
      break;
    case UI_HAND:
      if (t >= UI_HAND_MS) { ui_choose(u, u->level, now); }
      break;
    case UI_SAVED:
      if (t >= UI_SAVED_MS) { ui_phase(u, UI_NORMAL, now); }
      break;
  }
}

static void ui_lines(lcd_page_t page, const char *one, const char *two) {
  lcd_print(page, 0, 0, one);
  lcd_print(page, 1, 0, two);
}

static void ui_uptime(char *line, uint32_t s) {  // "On for   0:01:23"
  snprintf(line, LCD_COLS + 1, "On for%4u:%02u:%02u", (unsigned)(s / 3600 % 1000), (unsigned)(s / 60 % 60), (unsigned)(s % 60));
}

static void ui_network(lcd_page_t page, const ui_in_t *in, uint32_t turn, bool give_up) {
  char line[LCD_COLS + 1];
  ui_uptime(line, in->uptime);
  switch (in->net) {
    case NET_SETUP:                 // its own network for setting it up is open
      switch (turn % 4) {
        case 0: ui_lines(page, "WiFi not set up", line); break;
        case 1: ui_lines(page, "To set it up,", "join its WiFi:"); break;
        case 2: lcd_print(page, 0, 0, in->ssid); break;     // up to 32 characters: it has both lines
        case 3: ui_lines(page, "and then open", in->ip); break;
      }
      break;
    case NET_CONNECTING:
      if (give_up) {
        switch (turn % 3) {
          case 0: ui_lines(page, "Can't join WiFi:", in->ssid); break;
          case 1: ui_lines(page, "Is it in range?", "Password right?"); break;
          case 2: ui_lines(page, "Still trying", line); break;
        }
      } else if (turn % 2) {
        ui_lines(page, "Trying to join", in->ssid);
      } else {
        ui_lines(page, "WiFi connecting", line);
      }
      break;
    case NET_CONNECTED:
      if (turn % 2) {
        ui_lines(page, "WiFi connected", in->ssid);
      } else {
        ui_lines(page, "Open in browser:", in->ip);
      }
      break;
    default:
      ui_lines(page, NET_OFF == in->net ? "WiFi is off" : "WiFi not set up", line);
  }
}

// Fill a page with what is to be shown now
static void ui_page(ui_t *u, const ui_in_t *in, lcd_page_t page) {
  char line[LCD_COLS + 1];
  memset(page, ' ', sizeof(lcd_page_t));
  if (in->net != u->net) {          // start with its first screen
    u->net = in->net;
    u->net_since = in->now;
    if (UI_NORMAL == u->phase) { u->screens = in->now; }
  }
  snprintf(line, sizeof(line), "%slevel %d%%", UI_SAVED == u->phase ? "at " : "", u->level);
  switch (u->phase) {
    case UI_START:
      snprintf(line, sizeof(line), "ESP32 LCD %6s", in->version);
      ui_lines(page, line, "Starting");
      return;
    case UI_TRY: ui_lines(page, "Contrast test", line); return;
    case UI_HAND: ui_lines(page, "Setting contrast", line); return;
    case UI_SAVED: ui_lines(page, "Contrast saved", line); return;
  }
  if (u->user) {
    memcpy(page, u->text, sizeof(lcd_page_t));
    return;
  }
  ui_network(page, in, (in->now - u->screens) / UI_PAGE_MS, in->now - u->net_since >= UI_GIVE_UP_MS);
}

// The same in a few words, for "Lcd"
static const char *ui_state(const ui_t *u, int net) {
  switch (u->phase) {
    case UI_START: return "starting";
    case UI_TRY: return "contrast test";
    case UI_HAND: return "setting contrast";
    case UI_SAVED: return "contrast saved";
  }
  if (u->user) { return "showing text"; }
  switch (net) {
    case NET_OFF: return "WiFi off";
    case NET_SETUP: return "WiFi not set up, set-up network open";
    case NET_CONNECTING: return "WiFi connecting";
    case NET_CONNECTED: return "WiFi connected";
  }
  return "WiFi not set up";
}

#endif  // LCD_UI_H
