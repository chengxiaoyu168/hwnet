import hashlib

import pytest

from hwnet.circuit import Bench, Fault, Part
from hwnet.diagnosis import BUDGET, Measurement, candidate_faults, derive_seed, generate, grade, separation, signature
from hwnet.solvers import Expert, Guesser, Novice

SEEDS = [hashlib.sha256(b"test%d" % i).digest() for i in range(80)]
DIVIDER = [
    Part("F1", "fuse", "VIN", "V5"), Part("U1", "regulator", "V5", "V3V3"),
    Part("R1", "resistor", "V3V3", "N1", 1000.0), Part("R2", "resistor", "N1", "GND", 1000.0),
    Part("R3", "resistor", "V5", "N2", 330.0), Part("LED1", "led", "N2", "GND"),
]


def sit(task, solver):
    history = []
    while True:
        a = solver.next_action(task.public(), history)
        if a["action"] == "answer":
            return grade(task, a, len(history)), len(history)
        history.append({"kind": a["kind"], "target": a["target"], "reading": task.measure(Measurement(a["kind"], a["target"]))})


def test_healthy_board_matches_hand_calculation():
    b = Bench(DIVIDER)
    assert b.voltage("N1") == pytest.approx(1.65, abs=0.01)
    assert b.lit() == {"LED1": True}
    # (4.98 - 1.9) / (330 + 15) through the LED
    assert b.voltage("N2") == pytest.approx(1.9 + 15 * (b.voltage("V5") - 1.9) / 345, abs=1e-3)
    assert b.resistance(DIVIDER[2]) == pytest.approx(1000, rel=1e-3)


@pytest.mark.parametrize("fault,node,volts", [
    (Fault("R1", "open"), "N1", 0.0), (Fault("R2", "open"), "N1", 3.3), (Fault("R2", "short"), "N1", 0.0),
    (Fault("U1", "dead"), "V3V3", 0.0), (Fault("F1", "open"), "V5", 0.0), (Fault("R2", "wrong_value", 10), "N1", 3.0),
])
def test_faults_show_up_as_expected(fault, node, volts):
    assert Bench(DIVIDER, fault).voltage(node) == pytest.approx(volts, abs=0.02)


def test_reversed_led_is_dark_and_reads_backwards():
    b = Bench(DIVIDER, Fault("LED1", "reversed"))
    assert b.lit() == {"LED1": False}
    assert b.diode_test(DIVIDER[5]) == (None, 1.9)


def test_same_seed_same_board_and_readings():
    for s in SEEDS[:10]:
        a, b = generate(s), generate(s)
        assert a.public() == b.public() and a.fault == b.fault
        m = Measurement("voltage", "V5")
        assert a.measure(m) == b.measure(m)


def test_every_task_has_exactly_one_right_answer():
    for s in SEEDS:
        t = generate(s)
        mine = signature(Bench(t.parts, t.fault))
        for f in candidate_faults(t.parts):
            if (f.part, f.type) != (t.fault.part, t.fault.type):
                other = signature(Bench(t.parts, f))
                assert max(separation(mine[k], other[k]) for k in mine) >= 0.08


def test_public_task_never_leaks_the_fault():
    t = generate(SEEDS[0])
    assert set(t.public()) == {"task_id", "supply_volts", "parts", "fault_types", "leds_lit", "budget"}
    assert t.seed.hex() not in str(t.public())


def test_skill_separates_miners():
    tasks = [generate(s) for s in SEEDS]
    mean = {type(s).__name__: sum(sit(t, s)[0] for t in tasks) / len(tasks) for s in (Expert(), Novice(1), Guesser(1))}
    assert mean["Expert"] > 0.9
    assert mean["Expert"] > 3 * mean["Novice"] > 3 * mean["Guesser"]
    assert mean["Novice"] < 0.6  # below the pass mark


def test_grading_rules():
    t = generate(SEEDS[1])
    right = {"part": t.fault.part, "fault": t.fault.type}
    assert grade(t, right, 0) == 1.0
    assert grade(t, right, BUDGET) == pytest.approx(0.8)
    assert grade(t, {**right, "fault": "nonsense"}, 0) == 0.5
    assert grade(t, {"part": "R99", "fault": t.fault.type}, 0) == 0.0
    assert grade(t, None, 0) == 0.0


def test_seed_depends_on_secret_block_miner_and_index():
    base = (b"s", "0xaa", "miner", 0)
    seeds = {derive_seed(*base)} | {derive_seed(*v) for v in [(b"t", "0xaa", "miner", 0), (b"s", "0xab", "miner", 0), (b"s", "0xaa", "other", 0), (b"s", "0xaa", "miner", 1)]}
    assert len(seeds) == 5


def test_unknown_measurements_are_refused():
    t = generate(SEEDS[2])
    for m in (Measurement("voltage", "NOPE"), Measurement("diode", "R1"), Measurement("xray", "R1")):
        with pytest.raises(ValueError):
            t.measure(m)


def test_every_generated_board_settles_with_sane_voltages():
    """No fault may push a node outside the supply rails."""
    for s in SEEDS:
        t = generate(s)
        for f in [None, *candidate_faults(t.parts)]:
            b = Bench(t.parts, f)
            assert all(-0.01 <= b.voltage(n) <= 5.01 for n in b.nodes), (f, t.parts)
