"""The LCD's part of the web page, with its script run by Node on a page and a board that are made up.

SPDX-License-Identifier: Apache-2.0
"""
import html.parser
import json
import pathlib
import re
import shutil
import subprocess

import pytest

SOURCE = (pathlib.Path(__file__).resolve().parent.parent / "driver" / "lcd_web.h").read_text()
PAGE = re.search(r'R"html\((.*)\)html"', SOURCE, re.S)[1]
SCRIPT = re.search(r"<script>(.*)</script>", PAGE, re.S)[1]

STUB = """
const els = {}, asked = [];
let clock = 1e6, timers = [], fail = 0, slow = 0;
const board = {State: "WiFi connected", On: 1, Contrast: 60, Brightness: 100, Backlight: 1};
const document = {getElementById: i => { if (!IDS.includes(i)) throw Error("no " + i); return els[i] ??= {value: "", textContent: "", checked: false}; }};
Date.now = () => clock;
const setTimeout = (f, ms) => { timers.push([clock + ms, f]); return timers.at(-1); };
const clearTimeout = t => { timers = timers.filter(x => x !== t); };
const settle = async () => { for (let i = 0; i < 30; i++) await null; };
async function pass(ms) {                     // time goes by
  for (const end = clock + ms; ; ) {
    await settle();
    timers.sort((a, b) => a[0] - b[0]);
    if (!timers.length || timers[0][0] > end) { clock = end; return; }
    const [at, f] = timers.shift();
    clock = Math.max(clock, at);
    f();
  }
}
function fetch(url) {
  const q = Object.fromEntries(new URLSearchParams(url.split("?")[1]));
  asked.push([clock, q]);
  if (fail) { return Promise.reject("down"); }
  if ("c" in q) board.Contrast = +q.c;
  if ("b" in q) board.Brightness = +q.b;
  if ("l" in q) board.Backlight = +q.l;
  const answer = {ok: true, json: () => ({Lcd: {...board}})};
  return slow ? new Promise(r => setTimeout(() => r(answer), slow)) : Promise.resolve(answer);
}
const at = i => document.getElementById("lcd-" + i);
const move = (k, v) => { at(k).value = String(v); lcdSet(k, String(v)); };
"""


def ids():
    found = []

    class Parser(html.parser.HTMLParser):
        def handle_starttag(self, tag, attrs):
            found.extend(v for k, v in attrs if k == "id")
    Parser().feed(PAGE)
    return found


def node(steps):
    """Run steps after the script, and return what they pass to out()."""
    program = f"const IDS = {json.dumps(ids())};{STUB}{SCRIPT};(async () => {{ const out = x => console.log(JSON.stringify(x)); {steps} }})();"
    run = subprocess.run(["node", "--input-type=commonjs", "-e", program], capture_output=True, text=True, timeout=20)
    assert run.returncode == 0, run.stderr
    return [json.loads(line) for line in run.stdout.splitlines()]


needs_node = pytest.mark.skipif(not shutil.which("node"), reason="needs Node.js")


def test_the_page_itself():
    assert len(ids()) == len(set(ids())) and all(i.startswith("lcd-") for i in ids())
    for handler in re.findall(r"on\w+='(\w+)\(", PAGE):
        assert f"function {handler}(" in SCRIPT
    for target in re.findall(r"for='([^']+)'", PAGE):
        assert target in ids()


@needs_node
def test_it_shows_what_the_board_has():
    assert node("""await pass(10); out([at("c").value, at("cv").textContent, at("b").value, at("l").checked, at("now").textContent]);
        board.Contrast = 85; board.Backlight = 0; board.On = 0; await pass(2100);
        out([at("cv").textContent, at("l").checked, at("now").textContent]);""") == [
        [60, "60%", 100, True, "The LCD now: WiFi connected"],
        ["85%", False, "The LCD is off. The button above turns it on."]]


@needs_node
def test_a_slider_that_is_moved_fast():
    """One request at a time, the last value gets there, and answers don't pull the slider back."""
    asked, shown, board = node("""slow = 200; await pass(500); asked.length = 0;
        for (let v = 60; v <= 90; v++) { move("c", v); await pass(20); }
        await pass(1000); out(asked.filter(x => x[1].c)); out(at("c").value); out(board.Contrast);""")
    assert all(b[0] - a[0] >= 200 for a, b in zip(asked, asked[1:])) and len(asked) < 6
    assert asked[-1][1] == {"c": "90"} and shown == "90" and board == 90


@needs_node
def test_nothing_is_lost_while_the_board_is_away():
    assert node("""await pass(10); fail = 1; move("b", 40); await pass(5000); out([at("now").textContent, board.Brightness]);
        move("b", 45); fail = 0; await pass(2100); out([at("now").textContent, board.Brightness]);""") == [
        ["No answer from the board. Trying again.", 100], ["The LCD now: WiFi connected", 45]]


@needs_node
def test_text_and_the_switch():
    assert node("""await pass(10); asked.length = 0; at("t1").value = "Oven & co"; at("t2").value = "21.5 °C"; lcdText(); await pass(10);
        lcdSet("l", 0); await pass(10); out(asked.map(x => x[1])); out(board.Backlight);""") == [
        [{"t1": "Oven & co", "t2": "21.5 °C"}, {"l": "0"}], 0]
