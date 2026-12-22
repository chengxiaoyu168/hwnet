"""Fault-diagnosis exam: generate a faulty board, answer measurements, grade.

Everything about a task follows from its 32-byte seed. The validator keeps the
seed secret while the exam runs and publishes it afterwards, so anyone can
regenerate the board, replay each reading and recompute the grade.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field

from .circuit import FAULT_TYPES, GND, OVERLOAD_OHM, VIN, Bench, Fault, Part, nodes_of, with_tolerance

BUDGET = 10  # measurements per task
W_PART, W_TYPE, W_EFFICIENCY = 0.5, 0.3, 0.2
METER_NOISE = 0.005
PART_TOLERANCE = 0.01
# A generated fault must differ from every other possible fault by this much on
# at least one reading, otherwise the task has no single right answer.
MIN_SEPARATION = 0.08
E24 = (330, 470, 680, 1000, 1500, 2200, 3300, 4700, 6800, 10000, 15000, 22000)


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def derive_seed(secret: bytes, block_hash: str, miner_hotkey: str, index: int) -> bytes:
    """Per-miner, per-task seed.

    ``secret`` was committed before ``block_hash`` existed, so the validator
    cannot pick convenient boards, and each miner sees different ones.
    """
    return hashlib.sha256(b"|".join([b"hwnet/1", secret, block_hash.encode(), miner_hotkey.encode(), str(index).encode()])).digest()


@dataclass(frozen=True)
class Measurement:
    kind: str  # voltage | resistance | diode
    target: str  # node name, or part id


@dataclass
class Task:
    seed: bytes
    parts: list[Part]
    fault: Fault
    _bench: Bench = field(repr=False, default=None)

    @property
    def task_id(self) -> str:
        return hashlib.sha256(b"task|" + self.seed).hexdigest()[:24]

    def public(self) -> dict:
        """What the miner sees: the schematic and the visible symptom, never the fault."""
        return {
            "task_id": self.task_id,
            "supply_volts": 5.0,
            "parts": [p.public() for p in self.parts],
            "fault_types": {k: list(v) for k, v in FAULT_TYPES.items()},
            "leds_lit": self._bench.lit(),
            "budget": BUDGET,
        }

    def measure(self, m: Measurement) -> dict:
        """One meter reading, with repeatable noise."""
        noise = 1.0 + _uniform(self.seed, f"{m.kind}:{m.target}") * METER_NOISE
        parts = {p.id: p for p in self._bench.parts}
        if m.kind == "voltage" and m.target in nodes_of(self.parts):
            return {"volts": round(self._bench.voltage(m.target) * noise, 3)}
        if m.kind == "resistance" and m.target in parts and parts[m.target].kind in ("resistor", "fuse"):
            return {"ohms": _meter_ohms(self._bench.resistance(parts[m.target]) * noise)}
        if m.kind == "diode" and m.target in parts and parts[m.target].kind == "led":
            fwd, rev = self._bench.diode_test(parts[m.target])
            return {"forward": fwd and round(fwd * noise, 3), "reverse": rev and round(rev * noise, 3)}
        raise ValueError(f"cannot take {m.kind!r} at {m.target!r}")


def _meter_ohms(r: float) -> float | None:
    return None if r > OVERLOAD_OHM else round(r, 2) if r < 1000 else round(r, 0)


def _uniform(seed: bytes, label: str) -> float:
    h = hashlib.sha256(seed + label.encode()).digest()
    return int.from_bytes(h[:8], "big") / 2**63 - 1.0


def candidate_faults(parts: list[Part]) -> list[Fault]:
    out = []
    for p in parts:
        for t in FAULT_TYPES[p.kind]:
            out += [Fault(p.id, t, 10.0), Fault(p.id, t, 0.1)] if t == "wrong_value" else [Fault(p.id, t)]
    return out


def signature(bench: Bench) -> dict[tuple[str, str], tuple]:
    """Every noiseless reading this board can give, keyed by measurement."""
    out: dict[tuple[str, str], tuple] = {}
    for n in bench.nodes:
        out["voltage", n] = (bench.voltage(n),)
    for p in bench.parts:
        if p.kind in ("resistor", "fuse"):
            out["resistance", p.id] = (_meter_ohms(bench.resistance(p)),)
        elif p.kind == "led":
            out["diode", p.id] = bench.diode_test(p)
    return out


def separation(a: tuple, b: tuple) -> float:
    """How different two readings look: 0 = identical, about 1 = unmistakable."""
    worst = 0.0
    for x, y in zip(a, b):
        if x is None and y is None:
            continue
        if x is None or y is None:
            return 1.0
        worst = max(worst, abs(x - y) / max(abs(x), abs(y), 0.25))
    return worst


def _board(rng: random.Random) -> list[Part]:
    parts = [Part("F1", "fuse", VIN, "V5"), Part("U1", "regulator", "V5", "V3V3")]
    count = {"R": 0, "LED": 0, "N": 0}

    def new(prefix: str) -> str:
        count[prefix] += 1
        return f"{prefix}{count[prefix]}"

    def resistor(a: str, b: str) -> None:
        parts.append(Part(new("R"), "resistor", a, b, float(rng.choice(E24))))

    taps = []
    blocks = ["led", "divider"] + [rng.choice(["led", "divider", "ladder"]) for _ in range(rng.randint(1, 3))]
    for block in blocks:
        rail = rng.choice(["V5", "V3V3"])
        if block == "led":
            n = new("N")
            parts.append(Part(new("R"), "resistor", rail, n, float(rng.choice(E24[:4]))))
            parts.append(Part(new("LED"), "led", n, GND))
        elif block == "divider":
            n = new("N")
            resistor(rail, n)
            resistor(n, GND)
            taps.append(n)
        else:
            n1, n2 = new("N"), new("N")
            resistor(rail, n1)
            resistor(n1, n2)
            resistor(n2, GND)
            taps += [n1, n2]
    if len(taps) > 1 and rng.random() < 0.6:
        a, b = rng.sample(taps, 2)
        resistor(a, b)
    return parts


def generate(seed: bytes) -> Task:
    """Build the board and pick a fault that has exactly one right answer."""
    rng = random.Random(int.from_bytes(seed, "big"))
    while True:
        parts = _board(rng)
        faults = candidate_faults(parts)
        by_kind: dict[str, list[Fault]] = {}
        for f in faults:
            by_kind.setdefault(f.type, []).append(f)
        fault = rng.choice(by_kind[rng.choice(sorted(by_kind))])
        mine = signature(Bench(parts, fault))
        rivals = [None] + [f for f in faults if (f.part, f.type) != (fault.part, fault.type)]
        if all(
            max(separation(mine[k], other[k]) for k in mine) >= MIN_SEPARATION
            for other in (signature(Bench(parts, f)) for f in rivals)
        ):
            break
    actual = with_tolerance(parts, {p.id: 1.0 + rng.uniform(-PART_TOLERANCE, PART_TOLERANCE) for p in parts})
    return Task(seed, parts, fault, Bench(actual, fault))


def grade(task: Task, answer: dict | None, measurements_used: int) -> float:
    """0 to 1. The fault type only counts on the right part; speed only on a full answer."""
    if not isinstance(answer, dict) or answer.get("part") != task.fault.part:
        return 0.0
    if answer.get("fault") != task.fault.type:
        return W_PART
    return round(W_PART + W_TYPE + W_EFFICIENCY * (1 - min(measurements_used, BUDGET) / BUDGET), 6)
