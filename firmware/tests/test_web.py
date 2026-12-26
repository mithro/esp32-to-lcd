"""The LCD's part of the web page, with its script run by Node on a page and a board that are made up.

SPDX-License-Identifier: Apache-2.0
"""
import html.parser
import json
import os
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
class AbortController { constructor() { this.signal = {}; } abort() { this.signal.gone?.("aborted"); } }
let dead = 0;                                 // it never answers, as when the board loses its power
function fetch(url, {signal}) {
  const q = Object.fromEntries(new URLSearchParams(url.split("?")[1]));
  asked.push([clock, q]);
  if (dead) { return new Promise((_, no) => { signal.gone = no; }); }
  if (fail > 1) { return Promise.resolve({ok: false, status: fail, json: () => ({Lcd: {...board, Contrast: 1}})}); }
  if (fail) { return Promise.reject("down"); }
  if ("c" in q) board.Contrast = +q.c;
  if ("b" in q) board.Brightness = +q.b;
  if ("l" in q) board.Backlight = +q.l;
  const now = {...board};
  const answer = {ok: true, json: () => ({Lcd: now})};
  return slow ? new Promise(r => setTimeout(() => r(answer), slow)) : Promise.resolve(answer);
}
const at = i => document.getElementById("lcd-" + i);
const act = (id, event) => new Function(HANDLERS[id][event]).call(IDS.includes(id) ? document.getElementById(id) : null);
const move = (k, v) => { at(k).value = String(v); act("lcd-" + k, "oninput"); };
"""


def tags():
    found = []

    class Parser(html.parser.HTMLParser):
        def handle_starttag(self, tag, attrs):
            found.append((tag, dict(attrs)))
    Parser().feed(PAGE)
    return found


def ids():
    return [attrs["id"] for _, attrs in tags() if "id" in attrs]


def handlers():
    """What each control does, by its id, or by the tag for one that has none."""
    return {attrs.get("id", tag): {k: v for k, v in attrs.items() if k.startswith("on")} for tag, attrs in tags()}


def node(steps):
    """Run steps after the script, and return what they pass to out()."""
    program = f"const IDS = {json.dumps(ids())}, HANDLERS = {json.dumps(handlers())};{STUB}{SCRIPT};(async () => {{ const out = x => console.log(JSON.stringify(x)); {steps} }})();"
    run = subprocess.run(["node", "--input-type=commonjs", "-e", program], capture_output=True, text=True, timeout=20)
    assert run.returncode == 0, run.stderr
    return [json.loads(line) for line in run.stdout.splitlines()]


needs_node = pytest.mark.skipif(not shutil.which("node") and "CI" not in os.environ, reason="needs Node.js")


def test_the_page_itself():
    assert len(ids()) == len(set(ids())) and all(i.startswith("lcd-") for i in ids())
    for handler in re.findall(r"on\w+='(\w+)\(", PAGE):
        assert f"function {handler}(" in SCRIPT
    assert PAGE.count("maxlength='16'") == 2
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
    asked, shown, board = node("""const back = []; slow = 200; await pass(500); asked.length = 0;
        for (let v = 60; v <= 86; v++) { if (v > 60 && at("c").value != v - 1) back.push(at("c").value); move("c", v); await pass(20); }
        const end = clock; await pass(420); out([asked.map(x => x[0]), asked.at(-1)[1], asked.at(-1)[0] - end]); out(back); out(board.Contrast);""")
    times, last, after = asked
    assert all(b - a >= 200 for a, b in zip(times, times[1:])) and len(times) < 6
    assert last == {"c": "86"} and after <= 200 and board == 86
    assert shown == []


@needs_node
def test_nothing_is_lost_while_the_board_is_away():
    assert node("""await pass(10); fail = 1; move("b", 40); await pass(5000); out([at("now").textContent, board.Brightness]);
        move("b", 45); fail = 0; await pass(2100); out([at("now").textContent, board.Brightness]);""") == [
        ["No answer from the board. Trying again.", 100], ["The LCD now: WiFi connected", 45]]


@needs_node
def test_text_and_the_switch():
    assert node("""await pass(10); asked.length = 0; at("t1").value = "Oven & co"; at("t2").value = "21.5 °C"; act("form", "onsubmit"); await pass(10);
        at("l").checked = false; act("lcd-l", "onchange"); await pass(10); out(asked.map(x => x[1])); out(board.Backlight);""") == [
        [{"t1": "Oven & co", "t2": "21.5 °C"}, {"l": "0"}], 0]


@needs_node
def test_a_board_that_never_answers():
    """A request may stay open for minutes when the power went. It is given up, but not before
    the web server can be done with a connection that says nothing, and nothing is lost."""
    assert node("""await pass(10); dead = 1; await pass(2100); move("c", 80); await pass(9000);
        out(at("now").textContent); await pass(3000); out(at("now").textContent); dead = 0; await pass(2100); out([board.Contrast, at("now").textContent]);""") == [
        "The LCD now: WiFi connected", "No answer from the board. Trying again.", [80, "The LCD now: WiFi connected"]]


@needs_node
def test_a_late_answer_does_not_pull_the_slider_back():
    assert node("""await pass(10); slow = 4000; await pass(2000); move("c", 90); await pass(3900);
        out(at("c").value); await pass(8000); out([at("c").value, board.Contrast]);""") == ["90", [90, 90]]


@needs_node
def test_after_a_failure_the_newer_value_wins():
    assert node("""await pass(10); fail = 1; move("b", 40); at("b").value = "45"; act("lcd-b", "oninput"); await pass(10);
        fail = 0; await pass(2100); out(board.Brightness);""") == [45]


@needs_node
def test_it_asks_every_two_seconds_and_no_more():
    assert node("""await pass(10); for (let v = 1; v < 9; v++) { move("b", v); await pass(10); }
        asked.length = 0; await pass(20000); out(asked.length);""") == [10]


@needs_node
def test_an_error_from_the_board_is_no_answer():
    """Such as 401, when the password is wanted."""
    assert node("""await pass(10); fail = 401; await pass(2100); out([at("c").value, at("now").textContent]);""") == [
        [60, "No answer from the board. Trying again."]]
