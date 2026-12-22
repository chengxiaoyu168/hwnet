"""Standard build: every engineer assembles the same small test board and proves it works.

The validator issues a fresh code. The board shows it (on camera and over serial)
and prints a self-test log. The log is scored here against fixed limits; the
photo and video are looked at by reviewers, whose marks go into ``combine``.
"""

from __future__ import annotations

import hashlib

# name: (low, high, weight). Limits come from the parts' tolerances, see docs/standard-build.md
CHECKS: dict[str, tuple[float, float, float]] = {
    "rail_3v3_volts": (3.15, 3.45, 0.25),
    "input_volts": (4.40, 5.30, 0.15),
    "led_red_volts": (1.6, 2.3, 0.10),
    "led_yellow_volts": (1.7, 2.4, 0.10),
    "i2c_temp_c": (5.0, 45.0, 0.20),
    "i2c_errors_in_1000": (0, 2, 0.10),
    "button_presses": (3, 3, 0.10),
}


def build_code(secret: bytes, block_hash: str, hotkey: str) -> str:
    """Six characters to show on camera: a video made before this block cannot contain them."""
    return hashlib.sha256(b"hwnet/build|" + secret + f"|{block_hash}|{hotkey}".encode()).hexdigest()[:6].upper()


def score_log(log: dict, code: str) -> tuple[float, dict[str, bool]]:
    """(0..1, pass or fail per check). A log for another code scores nothing."""
    if log.get("code") != code:
        return 0.0, {}
    passed = {}
    for name, (low, high, _) in CHECKS.items():
        v = log.get(name)
        passed[name] = isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high
    return round(sum(CHECKS[n][2] for n, ok in passed.items() if ok), 6), passed


def combine(log_score: float, reviews: list[float], on_time: bool) -> float:
    """Function 60%, median reviewer mark for workmanship 25%, on time 15%. No review, no score."""
    if not reviews or log_score == 0:
        return 0.0
    ranked = sorted(max(0.0, min(1.0, r)) for r in reviews)
    mid = len(ranked) // 2
    median = ranked[mid] if len(ranked) % 2 else (ranked[mid - 1] + ranked[mid]) / 2
    return round(0.6 * log_score + 0.25 * median + 0.15 * on_time, 6)
