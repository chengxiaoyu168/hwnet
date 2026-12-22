import random

import pytest

from hwnet.jury import Juror, Trial, draw, seal
from hwnet.orders import DAY, IllegalMove, Ledger, Order, State

C, E = "customer", "engineer"
PANEL = ["j1", "j2", "j3", "j4", "j5"]


def new(price=10_000, days=3):
    led = Ledger()
    led.move("world", C, 100_000, "top up")
    led.move("world", E, 20_000, "top up")
    return Order("o1", C, E, price, days, "spec", led)


def upto(state, late=0.0, **kw):
    o, t = new(**kw), 0.0
    o.fund(C, t)
    if state is State.FUNDED:
        return o, t
    o.parts_received(E, t := t + 5 * DAY)
    if state is State.BUILDING:
        return o, t
    o.submit(E, t := t + (o.build_days + late) * DAY)
    if state is State.SUBMITTED:
        return o, t
    o.approve(C, t)
    o.ship(E, t)
    o.delivered(t := t + 2 * DAY)
    if state is State.DELIVERED:
        return o, t
    o.confirm(C, t)
    return o, t


def change(o):
    return o.ledger.of(C) - 100_000, o.ledger.of(E) - 20_000


def books_balance(o):
    assert sum(o.ledger.balance.values()) == 0
    assert all(v >= 0 for k, v in o.ledger.balance.items() if k != "world")


def test_happy_path_pays_95_dollars_on_a_100_dollar_order():
    o, t = upto(State.ACCEPTED)
    assert o.ledger.of(o.held) == 1_000  # 10% held back
    o.tick(t + 3 * DAY)
    assert o.state is State.CLOSED and change(o) == (-10_000, 9_500)
    assert o.ledger.of("platform") == 300 and o.ledger.of("burn") == 200
    assert o.burn_due == 200
    books_balance(o)


def test_two_orders_on_one_ledger_burn_only_their_own_fee():
    a, _ = upto(State.ACCEPTED)
    b = Order("o2", C, E, 4_000, 3, "spec", a.ledger)
    b.fund(C, 0)
    b.parts_received(E, 0)
    b.switch_engineer(C, 0)
    assert (a.burn_due, b.burn_due) == (180, 0)


def test_late_parts_are_not_the_engineers_fault():
    o, _ = upto(State.SUBMITTED)  # parts took 5 days, build used its 3
    assert o.late_fee == 0
    o, t = upto(State.BUILDING)
    o.pause(t + DAY)
    o.resume(t + 6 * DAY)
    o.submit(E, t + 8 * DAY)
    assert o.late_fee == 0


@pytest.mark.parametrize("late,fee", [(0.1, 500), (2, 1_000), (4, 2_000), (9, 2_000)])
def test_late_fee_is_5_percent_a_day_up_to_20(late, fee):
    assert upto(State.SUBMITTED, late=late)[0].late_fee == fee


def test_cancel_only_after_four_late_days():
    o, t = upto(State.BUILDING)
    with pytest.raises(IllegalMove):
        o.cancel_late(C, t + 7 * DAY)
    o.cancel_late(C, t + 7.5 * DAY)
    assert change(o) == (0, 0)


def test_switching_engineer():
    o, t = upto(State.FUNDED)
    o.switch_engineer(C, t)
    assert change(o) == (-1_000, 950)
    o, t = upto(State.BUILDING)
    o.record_milestone(8_000, {C, E})
    o.switch_engineer(C, t)
    assert change(o) == (-5_000, 4_750)  # capped at half
    o, t = upto(State.SUBMITTED)
    with pytest.raises(IllegalMove):
        o.switch_engineer(C, t)


def test_silence_accepts_the_work():
    o, t = upto(State.SUBMITTED)
    o.tick(t + 2.9 * DAY)
    assert o.state is State.SUBMITTED
    o.tick(t + 3 * DAY)
    assert o.state is State.APPROVED


def test_dispute_before_shipping_failed_then_rework():
    o, t = upto(State.SUBMITTED)
    assert o.open_dispute(C, t) == 5
    o.resolve("fail", PANEL, t + DAY)
    assert o.state is State.BUILDING and o.reworks == 1
    assert o.ledger.of(C) == 90_000  # the loser repaid the jury fee
    o.submit(E, t + 3 * DAY)
    o.open_dispute(C, t + 3 * DAY)
    o.resolve("fail", PANEL, t + 4 * DAY)  # a second failure refunds the customer
    assert o.state is State.CANCELLED and change(o)[0] == 0
    books_balance(o)


def test_dispute_on_receipt_engineer_wins():
    o, t = upto(State.DELIVERED)
    o.open_dispute(C, t, remedy="refund")
    o.resolve("pass", PANEL, t + DAY)
    o.tick(t + 4 * DAY)
    assert o.state is State.CLOSED and change(o) == (-11_000, 9_500)  # customer paid the jury
    books_balance(o)


def test_dispute_after_acceptance_recovers_at_most_20_percent():
    o, t = upto(State.ACCEPTED)
    o.open_dispute(C, t + DAY)
    o.resolve("fail", PANEL, t + 2 * DAY)
    assert o.state is State.CLOSED
    # 10.00 holdback back plus the jury fee; the bond covered the jury, so the engineer lost 20% in all
    assert change(o) == (-9_000, 8_550 - 1_000)
    books_balance(o)
    o, t = upto(State.ACCEPTED)
    with pytest.raises(IllegalMove):
        o.open_dispute(C, t + 3 * DAY)


def test_bond_on_a_small_order_still_covers_the_jury():
    o, t = upto(State.SUBMITTED, price=5_000)
    assert o.ledger.of(o.bond_account) == 1_000  # not 5.00
    o.open_dispute(C, t)
    o.resolve("fail", PANEL, t)
    assert o.ledger.of(C) == 95_000 and o.ledger.of(o.held) == 5_000
    books_balance(o)


def test_agreed_rework_free_and_paid():
    o, t = upto(State.SUBMITTED)
    with pytest.raises(IllegalMove):
        o.accept_rework(E, t)
    o.request_rework(C, t, days=2)
    o.accept_rework(E, t)
    o.submit(E, t + 2 * DAY)
    assert o.late_fee == 0 and o.total == 10_000
    o.request_rework(C, t + 2 * DAY, days=1, extra=3_000)
    o.accept_rework(E, t + 2 * DAY)
    assert o.total == 13_000 and o.ledger.of(o.held) == 13_000


def test_only_the_right_person_can_act():
    o, t = upto(State.SUBMITTED)
    for f in (lambda: o.approve(E, t), lambda: o.open_dispute(E, t)):
        with pytest.raises(PermissionError):
            f()


def test_random_play_never_loses_a_cent():
    """Throw thousands of random actions at orders; books must balance and closed orders must be empty."""
    rng = random.Random(3)
    ends = set()
    for _ in range(1500):
        o, t = new(price=rng.choice([1_999, 5_001, 33_333])), 0.0
        for _ in range(60):
            t += rng.random() * 3 * DAY
            moves = [
                lambda: o.fund(C, t), lambda: o.parts_received(E, t), lambda: o.submit(E, t), lambda: o.approve(C, t),
                lambda: o.ship(E, t), lambda: o.delivered(t), lambda: o.confirm(C, t), lambda: o.tick(t),
                lambda: o.pause(t), lambda: o.resume(t), lambda: o.add_extra(C, 777),
                lambda: o.record_milestone(rng.randint(0, 10_000), {C, E}),
                lambda: o.request_rework(C, t, 2, rng.choice([0, 9_000])), lambda: o.accept_rework(E, t),
                lambda: o.open_dispute(C, t, rng.choice(["rework", "refund"])),
                lambda: o.resolve(rng.choice(["pass", "partial", "fail", "shipping_damage"]), PANEL, t),
            ] + ([lambda: o.cancel_late(C, t), lambda: o.switch_engineer(C, t)] if rng.random() < 0.1 else [])
            try:
                rng.choice(moves)()
            except (IllegalMove, ValueError):
                pass
            books_balance(o)
        if o.state in (State.CLOSED, State.CANCELLED):
            ends.add(o.state)
            assert not any(o.ledger.of(a) for a in (o.held, o.bond_account, f"jury:{o.id}"))
    assert ends == {State.CLOSED, State.CANCELLED}


# -- jury ----------------------------------------------------------------------

POOL = [Juror(f"j{i}", frozenset({"soldering"} if i % 5 else {"rf"}), frozenset({C} if i == 1 else ())) for i in range(20)]


def pick(**kw):
    return draw(POOL, 5, **{**dict(order_id="o1", block_hash="0xabc", skill="soldering", parties={C, E}), **kw})


def test_draw_is_repeatable_and_excludes_conflicts():
    assert pick() == pick() != pick(block_hash="0xabd")
    for i in range(50):
        p = pick(block_hash=hex(i))
        assert len(set(p)) == 5 and "j1" not in p and not {"j0", "j5", "j10", "j15"} & set(p)


def vote(trial, votes):
    for j, v in votes.items():
        trial.commit(j, seal(trial.order_id, j, v, "salt" + j))
    for j, v in votes.items():
        trial.reveal(j, v, "salt" + j)


def test_majority_wins():
    t = Trial("o1", PANEL[:])
    vote(t, dict(zip(PANEL, ["pass", "pass", "pass", "fail", "fail"])))
    assert t.outcome() == "pass"


def test_votes_stay_sealed_and_cannot_change():
    t = Trial("o1", PANEL[:])
    t.commit("j1", seal("o1", "j1", "pass", "x"))
    with pytest.raises(ValueError):
        t.reveal("j1", "pass", "x")  # others have not committed
    for j in PANEL[1:]:
        t.commit(j, seal("o1", j, "fail", "x"))
    with pytest.raises(ValueError):
        t.reveal("j1", "fail", "x")  # changed their mind
    with pytest.raises(PermissionError):
        t.commit("stranger", "00")


def test_no_majority_adds_two_then_falls_back_to_partial():
    t = Trial("o1", PANEL[:])
    vote(t, dict(zip(PANEL, ["pass", "pass", "fail", "fail", "partial"])))
    assert t.outcome() is None
    t.extend(["j6", "j7"])
    assert t.outcome() is None
    vote(t, {"j6": "pass", "j7": "fail"})
    assert t.outcome() == "partial"
