"""Order lifecycle with money held until the work is accepted.

Every cent moves through a double-entry ledger, so the books always balance.
Payments are simulated: this module decides who is owed what, a licensed
payment provider would move the real money.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from .config import OrderParams

DAY = 86_400


class State(str, Enum):
    AGREED = "agreed"  # spec locked, waiting for payment
    FUNDED = "funded"  # money held, parts on order
    BUILDING = "building"
    SUBMITTED = "submitted"  # photos, video and test log uploaded
    APPROVED = "approved"  # cleared to ship
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    ACCEPTED = "accepted"  # 90% released, holdback pending
    DISPUTED = "disputed"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class Ledger:
    """Balances in integer cents. 'world' is money outside the platform."""

    def __init__(self):
        self.balance: dict[str, int] = {}
        self.entries: list[tuple[str, str, int, str]] = []

    def move(self, src: str, dst: str, cents: int, memo: str) -> None:
        if cents < 0:
            raise ValueError("negative transfer")
        if cents == 0:
            return
        if src != "world" and self.balance.get(src, 0) < cents:
            raise ValueError(f"{src} holds {self.balance.get(src, 0)}, needs {cents} for {memo}")
        self.balance[src] = self.balance.get(src, 0) - cents
        self.balance[dst] = self.balance.get(dst, 0) + cents
        self.entries.append((src, dst, cents, memo))

    def of(self, account: str) -> int:
        return self.balance.get(account, 0)


class IllegalMove(Exception):
    pass


def bps(cents: int, rate: int) -> int:
    return cents * rate // 10_000


@dataclass
class Order:
    id: str
    customer: str
    engineer: str
    price: int  # cents
    build_days: int
    spec_hash: str
    ledger: Ledger
    params: OrderParams = OrderParams()
    state: State = State.AGREED
    clock_start: float | None = None
    paused_at: float | None = None
    paused_for: float = 0.0
    submitted_at: float | None = None
    since: float = 0.0  # when the current state began
    late_fee: int = 0
    extras: int = 0
    milestone_bps: int = 0  # agreed progress, for a mid-build switch
    dispute: dict | None = None
    disputes: list[dict] = field(default_factory=list)
    reworks: int = 0
    rework_offer: tuple[int, int] | None = None  # days, extra cents
    lost_dispute: bool = False
    released: int = 0
    fee_paid: int = 0
    burn_due: int = 0  # part of the fee to buy back and burn on chain

    # -- helpers ---------------------------------------------------------------

    @property
    def held(self) -> str:
        return f"escrow:{self.id}"

    @property
    def bond_account(self) -> str:
        return f"bond:{self.id}"

    @property
    def total(self) -> int:
        return self.price + self.extras

    def _need(self, *states: State) -> None:
        if self.state not in states:
            raise IllegalMove(f"order is {self.state.value}, needs {' or '.join(s.value for s in states)}")

    def _by(self, actor: str, expected: str) -> None:
        if actor != expected:
            raise PermissionError(f"{actor} cannot do this")

    def _go(self, state: State, now: float) -> None:
        self.state, self.since = state, now

    def _pay_engineer(self, gross: int, memo: str) -> None:
        """Release held money; the platform fee comes out of the engineer's side."""
        fee = bps(gross, self.params.fee_bps)
        burn = bps(fee, self.params.burn_bps_of_fee)
        self.ledger.move(self.held, self.engineer, gross - fee, memo)
        self.ledger.move(self.held, "burn", burn, "fee: buy back and burn alpha")
        self.ledger.move(self.held, "platform", fee - burn, "fee: platform")
        self.released += gross
        self.fee_paid += fee
        self.burn_due += burn

    def _top_up_bond(self) -> None:
        """The bond always covers a lost jury case, so the customer never pays for one they won."""
        need = max(bps(self.total, self.params.bond_bps), self.panel_size * self.params.juror_fee_cents)
        self.ledger.move(self.engineer, self.bond_account, max(0, need - self.ledger.of(self.bond_account)), "engineer bond")

    def _return_bond(self) -> None:
        self.ledger.move(self.bond_account, self.engineer, self.ledger.of(self.bond_account), "bond returned")

    def _refund_rest(self, memo: str) -> None:
        self.ledger.move(self.held, self.customer, self.ledger.of(self.held), memo)

    # -- happy path ------------------------------------------------------------

    def fund(self, actor: str, now: float) -> None:
        self._need(State.AGREED)
        self._by(actor, self.customer)
        self._top_up_bond()
        self.ledger.move(self.customer, self.held, self.price, "order payment held")
        self._go(State.FUNDED, now)

    def parts_received(self, actor: str, now: float) -> None:
        """The build clock starts only when every part has arrived."""
        self._need(State.FUNDED)
        self._by(actor, self.engineer)
        self.clock_start = now
        self._go(State.BUILDING, now)

    def pause(self, now: float) -> None:
        """A part turned out missing or wrong: not the engineer's delay."""
        self._need(State.BUILDING)
        if self.paused_at is None:
            self.paused_at = now

    def resume(self, now: float) -> None:
        if self.paused_at is not None:
            self.paused_for += now - self.paused_at
            self.paused_at = None

    def days_late(self, now: float) -> int:
        """Whole or part days past the deadline, with pauses taken out."""
        if self.clock_start is None:
            return 0
        paused = self.paused_for + (now - self.paused_at if self.paused_at is not None else 0)
        over = now - self.clock_start - paused - self.build_days * DAY
        return max(0, -int(-over // DAY)) if over > 0 else 0

    def add_extra(self, actor: str, cents: int) -> None:
        """Work beyond the agreed list: paid extra, held like the rest."""
        self._need(State.BUILDING)
        self._by(actor, self.customer)
        self.ledger.move(self.customer, self.held, cents, "extra work held")
        self.extras += cents

    def request_rework(self, actor: str, now: float, days: int, extra: int = 0) -> None:
        """Customer rejects the photos and proposes a fix: free, or paid if the ask is new."""
        self._need(State.SUBMITTED)
        self._by(actor, self.customer)
        if days < 1 or extra < 0:
            raise ValueError("a rework needs at least a day and cannot cost less than nothing")
        self.rework_offer = (days, extra)

    def accept_rework(self, actor: str, now: float) -> None:
        """If the engineer refuses instead, the customer's way forward is the jury."""
        self._need(State.SUBMITTED)
        self._by(actor, self.engineer)
        if self.rework_offer is None:
            raise IllegalMove("no rework was requested")
        days, extra = self.rework_offer
        self.ledger.move(self.customer, self.held, extra, "paid rework held")
        self.extras += extra
        self._restart_build(days, now)

    def _restart_build(self, days: int, now: float) -> None:
        self.rework_offer = None
        self.reworks += 1
        self.build_days, self.clock_start, self.paused_for = days, now, 0.0
        self._go(State.BUILDING, now)

    def submit(self, actor: str, now: float) -> None:
        self._need(State.BUILDING)
        self._by(actor, self.engineer)
        self._top_up_bond()  # an earlier verdict or extra work may have left it short
        self.resume(now)
        due = bps(self.price, self.params.late_bps_per_day * self.days_late(now))
        due = min(due, bps(self.price, self.params.late_bps_max) - self.late_fee)  # the cap spans reworks
        self.ledger.move(self.held, self.customer, due, "late delivery")
        self.late_fee += due
        self.submitted_at = now
        self._go(State.SUBMITTED, now)

    def approve(self, actor: str, now: float) -> None:
        self._need(State.SUBMITTED)
        self._by(actor, self.customer)
        self._go(State.APPROVED, now)

    def ship(self, actor: str, now: float) -> None:
        self._need(State.APPROVED)
        self._by(actor, self.engineer)
        self._go(State.SHIPPED, now)

    def delivered(self, now: float) -> None:
        self._need(State.SHIPPED)
        self._go(State.DELIVERED, now)

    def confirm(self, actor: str, now: float) -> None:
        self._need(State.DELIVERED)
        self._by(actor, self.customer)
        self._accept(now)

    def _accept(self, now: float) -> None:
        keep = bps(self.total, self.params.holdback_bps)
        self._pay_engineer(max(0, self.ledger.of(self.held) - keep), "delivery accepted")
        self._go(State.ACCEPTED, now)

    def _close(self, now: float) -> None:
        self._pay_engineer(self.ledger.of(self.held), "holdback released")
        self._return_bond()
        self._go(State.CLOSED, now)

    def tick(self, now: float) -> None:
        """Silence counts as consent once a review window has passed."""
        window = self.params.review_days * DAY
        if now - self.since < window:
            return
        if self.state is State.SUBMITTED:
            self._go(State.APPROVED, self.since + window)
        elif self.state is State.DELIVERED:
            self._accept(self.since + window)
        elif self.state is State.ACCEPTED:
            self._close(self.since + window)

    # -- leaving early ---------------------------------------------------------

    def cancel_late(self, actor: str, now: float) -> None:
        """More than four days late: the customer can walk away with everything."""
        self._need(State.BUILDING)
        self._by(actor, self.customer)
        if self.days_late(now) * self.params.late_bps_per_day <= self.params.late_bps_max:
            raise IllegalMove("not late enough to cancel")
        self._refund_rest("cancelled: too late")
        self._return_bond()
        self._go(State.CANCELLED, now)

    def record_milestone(self, done_bps: int, agreed_by: set[str]) -> None:
        """Progress both sides signed off, used if the customer switches mid-build."""
        self._need(State.BUILDING)
        if agreed_by != {self.customer, self.engineer}:
            raise PermissionError("both sides must sign a milestone")
        if not self.milestone_bps <= done_bps <= 10_000:
            raise ValueError("milestones only move forward")
        self.milestone_bps = done_bps

    def switch_engineer(self, actor: str, now: float) -> None:
        """Finished work cannot be switched away from; it has to go to the jury."""
        self._need(State.FUNDED, State.BUILDING)
        self._by(actor, self.customer)
        rate = (
            self.params.switch_before_start_bps if self.state is State.FUNDED
            else min(self.params.switch_in_progress_max_bps, self.milestone_bps)
        )
        self._pay_engineer(min(self.ledger.of(self.held), bps(self.total, rate)), "customer switched engineer")
        self._refund_rest("customer switched engineer")
        self._return_bond()
        self._go(State.CANCELLED, now)

    # -- disputes --------------------------------------------------------------

    @property
    def panel_size(self) -> int:
        return self.params.jurors_small if self.total < self.params.small_order_cents else self.params.jurors_large

    def open_dispute(self, actor: str, now: float, remedy: str = "rework") -> int:
        """Before shipping, on receipt, or within the window after acceptance.
        Returns the panel size; the filer pays the jury up front."""
        self._need(State.SUBMITTED, State.DELIVERED, State.ACCEPTED)
        self._by(actor, self.customer)
        if now - self.since >= self.params.review_days * DAY:
            raise IllegalMove("the review window has passed")
        if remedy not in ("rework", "refund"):
            raise ValueError("remedy must be rework or refund")
        cost = self.panel_size * self.params.juror_fee_cents
        self.ledger.move(actor, f"jury:{self.id}", cost, "jury fee paid in advance")
        self.dispute = {"stage": self.state.value, "by": actor, "remedy": remedy, "cost": cost, "resume": self.since}
        self._go(State.DISPUTED, now)
        return self.panel_size

    def resolve(self, verdict: str, jurors: list[str], now: float) -> None:
        """Apply the jury's verdict. No one, the platform included, can override it."""
        self._need(State.DISPUTED)
        d, stage = self.dispute, State(self.dispute["stage"])
        pot = f"jury:{self.id}"
        each = self.ledger.of(pot) // len(jurors)
        for j in jurors:
            self.ledger.move(pot, f"juror:{j}", each, "jury duty")
        self.ledger.move(pot, self.customer, self.ledger.of(pot), "jury fee change")
        # the loser carries the jury fee; a partial verdict splits it
        owed = {"fail": d["cost"], "partial": d["cost"] // 2}.get(verdict, 0)
        self.disputes.append({**d, "verdict": verdict, "jurors": list(jurors)})
        self.dispute = None

        repeat = any(x["verdict"] == "fail" for x in self.disputes[:-1])  # one failed inspection earns one retry
        if verdict == "fail":
            self.lost_dispute = True
        self.ledger.move(self.bond_account, self.customer, owed, "jury fee repaid")

        if verdict in ("pass", "shipping_damage"):
            # damage in transit is the carrier's claim, not the engineer's loss
            if stage is State.SUBMITTED:
                self._go(State.APPROVED, now)
            elif stage is State.DELIVERED:
                self._accept(now)
            else:
                self._close(now)
        elif stage is State.ACCEPTED:
            # most money is already paid out: holdback first, then the bond
            part = 1 if verdict == "fail" else 2
            self.ledger.move(self.held, self.customer, self.ledger.of(self.held) // part, "defect after acceptance")
            self.ledger.move(self.bond_account, self.customer, self.ledger.of(self.bond_account) // part, "defect after acceptance")
            self._close(now)
        elif verdict == "fail" and (d["remedy"] == "refund" or repeat):
            self._refund_rest("jury: not as agreed")
            self._return_bond()
            self._go(State.CANCELLED, now)
        else:
            self._restart_build(self.build_days, now)
