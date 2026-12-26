/* The driver's core as a library for the tests: it reports the pins and the waits.
 * SPDX-License-Identifier: Apache-2.0 */
#include "hd44780.h"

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
