/* hd44780.h - a character LCD of 2 lines of 16 on four data wires
 * SPDX-License-Identifier: Apache-2.0
 *
 * Part of https://github.com/mithro/esp32-to-lcd. Free of Tasmota and Arduino, so that
 * firmware/tests can run it against a simulated LCD.
 *
 * RW is tied low, so the LCD can't be asked whether it is ready: every step waits for the
 * longest time it can take. That is Hitachi's figure for the HD44780U, stretched to the
 * slowest clock it allows (190 kHz instead of 270), and rounded up. */
#ifndef HD44780_H
#define HD44780_H

#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#define LCD_COLS          16
#define LCD_ROWS          2
#define LCD_POWER_MS      100       // from power-on to the first command: 40 ms after 2.7 V
#define LCD_EDGE_US       2         // around each edge of E: 0.45 us is enough, and long wires are slow
#define LCD_EXEC_US       60        // most commands, and each character: 37 us, 53 at the slowest clock
#define LCD_HOME_US       3000      // clear and home: 1.52 ms, 2.2 at the slowest clock
#define LCD_RESET_US      5000      // after the first of the three "8 bit" commands: 4.1 ms
#define LCD_AGAIN_US      200       // after the second: 100 us
#define LCD_DEGREE        '\xDF'    // in the character set that nearly all of these have
#define LCD_MICRO         '\xE4'

typedef char lcd_page_t[LCD_ROWS][LCD_COLS];

typedef struct {
  // Sets RS and D7 to D4 to these levels, and then E
  void (*pins)(void *ctx, int rs, uint8_t four, int e);
  void (*wait_us)(void *ctx, uint32_t us);
  void *ctx;
  bool on;                          // show the text, or nothing
  lcd_page_t page;                  // what the LCD has been told to show
} lcd_t;

static void lcd_nibble(lcd_t *l, int rs, uint8_t four) {
  l->pins(l->ctx, rs, four, 0);
  l->wait_us(l->ctx, LCD_EDGE_US);
  l->pins(l->ctx, rs, four, 1);
  l->wait_us(l->ctx, LCD_EDGE_US);
  l->pins(l->ctx, rs, four, 0);     // the LCD takes it here
  l->wait_us(l->ctx, LCD_EDGE_US);
}

static void lcd_byte(lcd_t *l, int rs, uint8_t value) {
  lcd_nibble(l, rs, value >> 4);
  lcd_nibble(l, rs, value & 15);
  l->wait_us(l->ctx, (!rs && value < 4) ? LCD_HOME_US : LCD_EXEC_US);
}

// Send the whole page. Takes about 3 ms.
static void lcd_write(lcd_t *l) {
  for (int row = 0; row < LCD_ROWS; row++) {
    lcd_byte(l, 0, 0x80 | (row * 0x40));
    for (int col = 0; col < LCD_COLS; col++) { lcd_byte(l, 1, (uint8_t)l->page[row][col]); }
  }
  lcd_byte(l, 0, l->on ? 0x0C : 0x08);
}

// Set the LCD up, whatever state it is in. It keeps its power when the ESP32 restarts, so it
// may be in 8-bit mode, in 4-bit mode, or half-way through a byte. Three times "8 bit" ends
// up in 8-bit mode from each of them. Done again now and then, without "clear" so that
// nothing flickers, this also puts right what a loose wire or a disturbance has done.
static void lcd_setup(lcd_t *l, bool clear) {
  lcd_nibble(l, 0, 3);
  l->wait_us(l->ctx, LCD_RESET_US);
  lcd_nibble(l, 0, 3);
  l->wait_us(l->ctx, LCD_AGAIN_US);
  lcd_nibble(l, 0, 3);
  l->wait_us(l->ctx, LCD_EXEC_US);
  lcd_nibble(l, 0, 2);              // 4 bit from here on
  l->wait_us(l->ctx, LCD_EXEC_US);
  lcd_byte(l, 0, 0x28);             // 4 bit, 2 lines, 5x8 dots
  if (clear) {
    lcd_byte(l, 0, 0x08);           // off, while it isn't filled
    lcd_byte(l, 0, 0x01);           // clear
  }
  lcd_byte(l, 0, 0x02);             // home: undoes a shifted display
  lcd_byte(l, 0, 0x06);             // left to right, without shifting
  lcd_write(l);
}

// Show a page, if it isn't what the LCD shows already.
static bool lcd_show(lcd_t *l, const lcd_page_t page, bool on) {
  if (l->on == on && !memcmp(l->page, page, sizeof(lcd_page_t))) { return false; }
  memcpy(l->page, page, sizeof(lcd_page_t));
  l->on = on;
  lcd_write(l);
  return true;
}

// Put text on a page, on to the next line where one ends. What doesn't fit is left out.
// The LCD has a character set of its own: of what lies outside ASCII, only the degree and the
// micro sign are looked up, anything else becomes one question mark. A byte that isn't UTF-8 goes
// through as it is, so that all of the LCD's characters can be used.
static void lcd_print(lcd_page_t page, int row, int col, const char *text) {
  const uint8_t *p = (const uint8_t*)text;
  if (row < 0 || col < 0) { return; }
  while (*p) {
    int more = (*p >= 0xF0 && *p < 0xF8) ? 3 : (*p >= 0xE0 && *p < 0xF0) ? 2 : (*p >= 0xC2 && *p < 0xE0) ? 1 : 0;
    char c = (char)*p;
    if ('\n' == c) {
      row++;
      col = 0;
      p++;
      continue;
    }
    for (int i = 1; i <= more; i++) {
      if ((p[i] & 0xC0) != 0x80) { more = 0; }  // Also at the end of the text
    }
    if (more) {
      c = (0xC2 == p[0] && 0xB0 == p[1]) ? LCD_DEGREE : (0xC2 == p[0] && 0xB5 == p[1]) ? LCD_MICRO : '?';
    }
    if (col >= LCD_COLS) {
      row += col / LCD_COLS;
      col %= LCD_COLS;
    }
    if (row >= LCD_ROWS) { return; }
    page[row][col++] = c;
    p += 1 + more;
  }
}

// Contrast 0 to 100, as a duty of 0 to 1023 for the pin that feeds V0. The LCD is darkest with
// V0 at its lowest, so 100 is no pulse at all. Half of the pin's 3.3 V is already blank.
static uint32_t lcd_duty(uint32_t contrast) {
  if (contrast > 100) { contrast = 100; }
  return (100 - contrast) * 1023 / 200;
}

// Brightness 0 to 100, as a duty of 0 to 1023 for the pin that the backlight's K goes to. The light is
// on while the pin is low, so 1023, always high, is off. Squared, so that the steps look even.
static uint32_t lcd_light(uint32_t brightness) {
  if (brightness > 100) { brightness = 100; }
  uint32_t on = brightness * brightness * 1023 / 10000;
  return 1023 - ((brightness && !on) ? 1 : on);
}

#endif  // HD44780_H
