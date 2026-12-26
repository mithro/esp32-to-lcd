"""What the overlay makes of Tasmota's settings, by the C preprocessor.

SPDX-License-Identifier: Apache-2.0
"""
import pathlib
import subprocess

OVERLAY = pathlib.Path(__file__).resolve().parent.parent / "overlay" / "user_config_override.h"


def settings(*flags):
    run = subprocess.run(["gcc", "-E", "-dM", "-x", "c", "-DWIFI_MAX_RETRY_RESTART=100", *flags, str(OVERLAY)],
                         capture_output=True, text=True, check=True)
    return dict(line.split(maxsplit=2)[1:] for line in run.stdout.splitlines() if len(line.split(maxsplit=2)) == 3)


def test_the_text_stays_while_the_wifi_is_away():
    assert settings()["WIFI_MAX_RETRY_RESTART"] == "0"


def test_the_recovery_image_keeps_tasmota_s_own():
    assert settings("-DFIRMWARE_SAFEBOOT")["WIFI_MAX_RETRY_RESTART"] == "100"
