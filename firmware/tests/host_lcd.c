/* The driver's core as a library for the tests: it reports the pins and the waits.
 * SPDX-License-Identifier: Apache-2.0 */
#include "hd44780.h"
#include "lcd_ui.h"

typedef void (*pins_t)(int rs, int four, int e);
typedef void (*wait_t)(uint32_t us);
static pins_t to_pins;
static wait_t to_wait;
static lcd_t lcd;
static lcd_page_t page;

static void pins(void *ctx, int rs, uint8_t four, int e) { to_pins(rs, four, e); }
static void wait_us(void *ctx, uint32_t us) { to_wait(us); }

void host_open(pins_t p, wait_t w) {
  memset(&lcd, 0, sizeof(lcd));
  memset(page, ' ', sizeof(page));
  memset(lcd.page, ' ', sizeof(lcd.page));
  to_pins = p;
  to_wait = w;
  lcd.pins = pins;
  lcd.wait_us = wait_us;
  lcd.on = true;
}
void host_setup(int clear) { lcd_setup(&lcd, clear); }
void host_print(int row, int col, const char *text) { lcd_print(page, row, col, text); }
void host_blank(void) { memset(page, ' ', sizeof(page)); }
int host_show(int on) { return lcd_show(&lcd, page, on); }
uint32_t host_duty(uint32_t contrast) { return lcd_duty(contrast); }
uint32_t host_light(uint32_t brightness) { return lcd_light(brightness); }
void host_byte(int rs, int value) { lcd_byte(&lcd, rs, value); }

/* What it says. One ui_t, and the inputs as they were last set */
static ui_t ui;
static ui_in_t in;
static char ssid[40], ip[40], version[16];
void host_ui_open(int chosen, uint32_t now) { ui_init(&ui, chosen < 0 ? UI_NOT_CHOSEN : chosen, now); }
void host_ui_net(int net, const char *s, const char *i, const char *v) {
  snprintf(ssid, sizeof(ssid), "%s", s); snprintf(ip, sizeof(ip), "%s", i); snprintf(version, sizeof(version), "%s", v);
  in.net = net; in.ssid = ssid; in.ip = ip; in.version = version;
}
void host_ui_press(uint32_t now) { ui_press(&ui, now); }
void host_ui_choose(int level, uint32_t now) { ui_choose(&ui, level, now); }
void host_ui_slide(int level, uint32_t now) { ui_slide(&ui, level, now); }
void host_ui_lines(const char *one, const char *two) { ui_text(&ui, one, two); }
void host_ui_sweep(int on, uint32_t now) { ui_phase(&ui, on ? UI_EXPLAIN : UI_NORMAL, now); }
void host_ui_text(const char *t) { memset(ui.text, ' ', sizeof(ui.text)); lcd_print(ui.text, 0, 0, t); ui.user = true; }
int host_ui_tick(uint32_t now) {       /* returns the contrast. The page is then ready for host_show */
  in.now = now;
  in.uptime = now / 1000;
  ui_run(&ui, now);
  ui_page(&ui, &in, page);
  return ui.level;
}
int host_ui_saved(void) { int v = ui.save ? ui.chosen : -1; ui.save = false; return v; }
int host_ui_in_use(void) { return ui_in_use(&ui); }
const char *host_ui_state(void) { return ui_state(&ui, in.net); }
int host_from_010(int contrast) { return ui_from_010(contrast); }
