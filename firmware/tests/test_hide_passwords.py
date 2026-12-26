"""What patches/hide-passwords.patch leaves out of a log line. The function is taken from the patch itself.

SPDX-License-Identifier: Apache-2.0
"""
import pathlib
import subprocess

import pytest

PATCH = pathlib.Path(__file__).resolve().parent.parent / "patches" / "hide-passwords.patch"
MAIN = """
#include <cstdio>
int main(int argc, char **argv) {
  const char *at = argc > 1 ? LogSecret(argv[1]) : nullptr;
  printf("%d", at ? (int)(at - argv[1]) : -1);
}
"""


@pytest.fixture(scope="session")
def shown(tmp_path_factory):
    added = [line[1:] for line in PATCH.read_text().splitlines() if line.startswith("+")]
    start = added.index("const char* LogSecret(const char* text) {")
    function = added[start:added.index("}", start) + 1]
    d = tmp_path_factory.mktemp("secret")
    (d / "t.cpp").write_text("#include <cctype>\n#include <cstdint>\n#include <cstring>\n" + "\n".join(function) + MAIN)
    subprocess.run(["g++", "-Wall", "-Werror", "-fsanitize=address,undefined", str(d / "t.cpp"), "-o", str(d / "t")], check=True)

    def run(text):
        at = int(subprocess.run([str(d / "t"), text], check=True, capture_output=True, text=True).stdout)
        return text if at < 0 else text[:at]

    return run


@pytest.mark.parametrize("line", [
    "CMD: Password1 hush",
    "CMD: webpassword hush; it goes on",
    "CMD: Backlog SSID1 home; Password1 hush; ConName examplepi",
    "CMD: Password1 ****; Password2 hush",
    "CMD: Grp 0, Cmd 'MQTTPASSWORD', Idx 1, Len 4, Pld -99, Data 'hush'",
    "MQT: Topic \"cmnd/board/Password1\", Data \"hush\"",
    "CMD: WifiTest home+hush",
    '{"WebPassword":"hush"}',
    '{"Command":"Error","Input":"PASSWORD7 hush"}',
])
def test_the_value_is_left_out(shown, line):
    assert "hush" not in shown(line)
    assert len(shown(line)) > 10                          # and what the line was about is still there


@pytest.mark.parametrize("line", [
    "CMD: ConName examplepi",
    '{"WebPassword":"****"}',
    "CMD: Password1 ****",
    "WIF: Connect failed with AP incorrect password",
    "",
])
def test_other_lines_are_not_touched(shown, line):
    assert shown(line) == line
