"""Automatic exam takers used in tests and demos.

``Expert`` reasons like an experienced technician: keep every fault that still
fits, take the reading that splits them best, repeat. A human engineer answers
through the same interface (see ``HumanDesk`` in miner.py).
"""

from __future__ import annotations

import random

from .circuit import Bench, Fault, Part
from .diagnosis import candidate_faults, separation, signature

MATCH = 0.035  # part tolerance plus meter noise, with a margin


def parts_from_public(task: dict) -> list[Part]:
    return [Part(p["id"], p["kind"], p["a"], p["b"], p.get("ohms", 0.0)) for p in task["parts"]]


def reading_tuple(reading: dict) -> tuple:
    if "volts" in reading:
        return (reading["volts"],)
    if "ohms" in reading:
        return (reading["ohms"],)
    return (reading["forward"], reading["reverse"])


class Expert:
    def next_action(self, task: dict, history: list[dict]) -> dict:
        parts = parts_from_public(task)
        live: list[tuple[Fault, dict]] = []
        for f in candidate_faults(parts):
            bench = Bench(parts, f)
            if bench.lit() == task["leds_lit"]:
                live.append((f, signature(bench)))
        for h in history:
            key, seen = (h["kind"], h["target"]), reading_tuple(h["reading"])
            fits = [c for c in live if separation(c[1][key], seen) <= MATCH]
            live = fits or live
        labels = {(f.part, f.type) for f, _ in live}
        taken = {(h["kind"], h["target"]) for h in history}
        if len(labels) > 1 and len(history) < task["budget"]:
            best, worst_group = None, len(live)
            for key in live[0][1]:
                if key in taken:
                    continue
                biggest = max(sum(separation(a[1][key], b[1][key]) <= 2 * MATCH for b in live) for a in live)
                if biggest < worst_group:
                    best, worst_group = key, biggest
            if best:
                return {"action": "measure", "kind": best[0], "target": best[1]}
        f = live[0][0]
        return {"action": "answer", "part": f.part, "fault": f.type}


class Novice:
    """Probes a few voltages, then blames a part next to the oddest one."""

    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)

    def next_action(self, task: dict, history: list[dict]) -> dict:
        parts = parts_from_public(task)
        healthy = Bench(parts)
        nodes = healthy.nodes
        if len(history) < 4:
            left = [n for n in nodes if n not in {h["target"] for h in history}]
            return {"action": "measure", "kind": "voltage", "target": self.rng.choice(left)}
        odd = max(history, key=lambda h: separation((healthy.voltage(h["target"]),), (h["reading"]["volts"],)))["target"]
        part = self.rng.choice([p for p in parts if odd in (p.a, p.b)])
        return {"action": "answer", "part": part.id, "fault": self.rng.choice(task["fault_types"][part.kind])}


class Guesser:
    """Answers at once without measuring: the laziest possible miner."""

    def __init__(self, seed: int = 0):
        self.rng = random.Random(seed)

    def next_action(self, task: dict, history: list[dict]) -> dict:
        part = self.rng.choice(task["parts"])
        return {"action": "answer", "part": part["id"], "fault": self.rng.choice(task["fault_types"][part["kind"]])}
