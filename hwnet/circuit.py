"""A small DC circuit simulator: enough physics for bench fault-finding.

Pure Python and deterministic, so any third party can recompute every reading
a validator ever gave a miner. Supported parts: resistors, LEDs, a fuse and a
3.3 V regulator, powered from a 5 V input.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

GND = "GND"
VIN = "VIN"
SUPPLY_V = 5.0
SUPPLY_R = 0.05
FUSE_R = 0.1
LED_VF = 1.9
LED_RD = 15.0
LDO_V = 3.3
LDO_ROUT = 0.2
LDO_DROPOUT = 0.2  # needs this much headroom to regulate
LDO_PASS_R = 1.0  # without headroom it is just a resistor from input to output
OPEN_R = 1e8
SHORT_R = 0.02
OVERLOAD_OHM = 2e7  # a bench meter shows "OL" above 20 megohm

FAULT_TYPES = {
    "resistor": ("open", "short", "wrong_value"),
    "led": ("open", "short", "reversed"),
    "fuse": ("open",),
    "regulator": ("dead",),
}


@dataclass(frozen=True)
class Part:
    id: str
    kind: str
    a: str  # resistor/fuse end, LED anode, regulator input
    b: str  # resistor/fuse end, LED cathode, regulator output
    value: float = 0.0  # ohms, resistors only

    def public(self) -> dict:
        d = {"id": self.id, "kind": self.kind, "a": self.a, "b": self.b}
        if self.kind == "resistor":
            d["ohms"] = self.value
        return d


@dataclass(frozen=True)
class Fault:
    part: str
    type: str
    factor: float = 1.0  # wrong_value only: actual / marked resistance


def nodes_of(parts: list[Part]) -> list[str]:
    seen: dict[str, None] = {VIN: None}
    for p in parts:
        for n in (p.a, p.b):
            if n != GND:
                seen.setdefault(n, None)
    return list(seen)


def _solve(matrix: list[list[float]], rhs: list[list[float]]) -> list[list[float]]:
    """Gauss-Jordan with partial pivoting; ``rhs`` holds one row per equation."""
    n = len(matrix)
    m = [row[:] + r[:] for row, r in zip(matrix, rhs)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[pivot] = m[pivot], m[col]
        p = m[col][col]
        if p == 0:
            raise ValueError("singular circuit")
        m[col] = [x / p for x in m[col]]
        for r in range(n):
            if r != col and m[r][col] != 0.0:
                f = m[r][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col])]
    return [row[n:] for row in m]


class Bench:
    """One board on the bench, optionally with a fault, that can be measured."""

    def __init__(self, parts: list[Part], fault: Fault | None = None):
        self.parts = parts
        self.fault = fault
        self.nodes = nodes_of(parts)
        self._idx = {n: i for i, n in enumerate(self.nodes)}
        self._volts: dict[str, float] | None = None
        self._led_on: dict[str, bool] = {}
        self._inverse: list[list[float]] | None = None

    def _fault_of(self, part: Part) -> str | None:
        return self.fault.type if self.fault and self.fault.part == part.id else None

    def _ohms(self, part: Part) -> float:
        fault = self._fault_of(part)
        if fault == "open":
            return OPEN_R
        if fault == "short":
            return SHORT_R
        base = FUSE_R if part.kind == "fuse" else part.value
        return base * self.fault.factor if fault == "wrong_value" else base

    def _empty(self) -> tuple[list[list[float]], list[list[float]]]:
        n = len(self.nodes)
        # a tiny leak to ground keeps floating nodes solvable
        return [[1e-9 if i == j else 0.0 for j in range(n)] for i in range(n)], [[0.0] for _ in range(n)]

    def _stamp(self, g, i_src, a: str, b: str, ohms: float, emf: float = 0.0) -> None:
        """Conductance between a and b; ``emf`` is the drop from a to b at zero current."""
        y = 1.0 / ohms
        ia, ib = self._idx.get(a), self._idx.get(b)
        if ia is not None:
            g[ia][ia] += y
            i_src[ia][0] += y * emf
        if ib is not None:
            g[ib][ib] += y
            i_src[ib][0] -= y * emf
        if ia is not None and ib is not None:
            g[ia][ib] -= y
            g[ib][ia] -= y

    def _led_ends(self, part: Part) -> tuple[str, str]:
        return (part.b, part.a) if self._fault_of(part) == "reversed" else (part.a, part.b)

    def _power_up(self) -> dict[str, float]:
        if self._volts is not None:
            return self._volts
        leds = [p for p in self.parts if p.kind == "led" and self._fault_of(p) not in ("open", "short")]
        regs = [p for p in self.parts if p.kind == "regulator" and self._fault_of(p) != "dead"]
        on = {p.id: True for p in leds}
        regulating = {p.id: True for p in regs}
        v: dict[str, float] = {}
        # LEDs and the regulator are piecewise linear: solve, check each part is in
        # the state we assumed, flip the ones that are not, repeat
        for _ in range(30):
            g, src = self._empty()
            self._stamp(g, src, VIN, GND, SUPPLY_R, SUPPLY_V)
            for p in self.parts:
                if p.kind in ("resistor", "fuse"):
                    self._stamp(g, src, p.a, p.b, self._ohms(p))
                elif p.kind == "led":
                    fault = self._fault_of(p)
                    if fault in ("open", "short"):
                        self._stamp(g, src, p.a, p.b, OPEN_R if fault == "open" else SHORT_R)
                    else:
                        a, k = self._led_ends(p)
                        self._stamp(g, src, a, k, LED_RD, LED_VF) if on[p.id] else self._stamp(g, src, a, k, OPEN_R)
                elif regulating.get(p.id):
                    self._stamp(g, src, p.b, GND, LDO_ROUT, LDO_V)
                    # whatever flows out of the output is drawn from the input
                    ia, ib = self._idx[p.a], self._idx[p.b]
                    g[ia][ib] -= 1.0 / LDO_ROUT
                    src[ia][0] -= LDO_V / LDO_ROUT
                elif p.id in regulating:
                    self._stamp(g, src, p.a, p.b, LDO_PASS_R)
                else:
                    self._stamp(g, src, p.b, GND, OPEN_R)
            x = _solve(g, src)
            v = {n: x[i][0] for n, i in self._idx.items()}
            v[GND] = 0.0
            settled = True
            for p in leds:
                a, k = self._led_ends(p)
                want = v[a] - v[k] > LED_VF
                if want != on[p.id]:
                    on[p.id], settled = want, False
            for p in regs:
                want = v[p.a] > LDO_V + LDO_DROPOUT if regulating[p.id] else v[p.b] > LDO_V
                if want != regulating[p.id]:
                    regulating[p.id], settled = want, False
            if settled:
                break
        else:
            raise ValueError("circuit did not settle")
        self._led_on = {p.id: on.get(p.id, False) for p in self.parts if p.kind == "led"}
        self._volts = v
        return v

    def voltage(self, node: str) -> float:
        return self._power_up()[node]

    def lit(self) -> dict[str, bool]:
        """Which LEDs a person can see glowing (above about 0.5 mA)."""
        v = self._power_up()
        out = {}
        for p in self.parts:
            if p.kind == "led":
                a, k = self._led_ends(p)
                out[p.id] = bool(self._led_on[p.id] and (v[a] - v[k] - LED_VF) / LED_RD > 5e-4)
        return out

    def resistance(self, part: Part) -> float:
        """In-circuit resistance across a part, board unpowered."""
        if self._inverse is None:
            g, src = self._empty()
            for p in self.parts:
                if p.kind in ("resistor", "fuse"):
                    self._stamp(g, src, p.a, p.b, self._ohms(p))
                elif p.kind == "led":
                    # the ohms range does not turn a healthy LED on
                    self._stamp(g, src, p.a, p.b, SHORT_R if self._fault_of(p) == "short" else OPEN_R)
                else:
                    self._stamp(g, src, p.b, GND, OPEN_R)
            n = len(self.nodes)
            self._inverse = _solve(g, [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)])
        z = self._inverse
        ia, ib = self._idx.get(part.a), self._idx.get(part.b)
        if ia is None:
            return z[ib][ib]
        if ib is None:
            return z[ia][ia]
        return z[ia][ia] + z[ib][ib] - z[ia][ib] - z[ib][ia]

    def diode_test(self, part: Part) -> tuple[float | None, float | None]:
        """Meter diode range across an LED: (forward, reverse) volts, None = OL."""
        return {
            None: (LED_VF, None),
            "open": (None, None),
            "short": (0.0, 0.0),
            "reversed": (None, LED_VF),
        }[self._fault_of(part)]


def with_tolerance(parts: list[Part], factors: dict[str, float]) -> list[Part]:
    return [replace(p, value=p.value * factors[p.id]) if p.kind == "resistor" else p for p in parts]
