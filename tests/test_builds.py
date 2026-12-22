from hwnet.builds import CHECKS, build_code, combine, score_log

GOOD = {"code": "ABC123", "rail_3v3_volts": 3.29, "input_volts": 4.95, "led_red_volts": 1.9, "led_yellow_volts": 2.0,
        "i2c_temp_c": 23.5, "i2c_errors_in_1000": 0, "button_presses": 3}


def test_a_good_board_passes_everything():
    assert abs(sum(w for *_, w in CHECKS.values()) - 1) < 1e-9
    assert score_log(GOOD, "ABC123") == (1.0, {n: True for n in CHECKS})


def test_an_old_log_or_a_bad_reading_loses_points():
    assert score_log(GOOD, "FFFFFF")[0] == 0
    score, passed = score_log({**GOOD, "rail_3v3_volts": 2.9, "i2c_temp_c": None}, "ABC123")
    assert score == 0.55 and not passed["rail_3v3_volts"] and not passed["i2c_temp_c"]
    assert score_log({**GOOD, "input_volts": float("nan")}, "ABC123")[0] == 0.85


def test_code_is_personal_and_fresh():
    assert len({build_code(b"s", h, m) for h in ("0x1", "0x2") for m in ("a", "b")}) == 4


def test_one_wild_reviewer_does_not_decide():
    assert combine(1.0, [0.9, 0.8, 0.0], True) == 0.95
    assert combine(1.0, [0.8], False) == 0.8
    assert combine(1.0, [], True) == 0 and combine(0.0, [1.0], True) == 0
