import random

import pytest
from bittensor.sp_core import Keypair

from hwnet.config import Params
from hwnet.receipts import Burn, Receipt, accept_receipts, order_quality
from hwnet.rewards import build_weights, order_shares

P = Params()
ALPHA = 10**9
TEMPO = 147_600_000_000  # 41% of 360 alpha
customer, miner = Keypair.create_from_uri("//Customer"), Keypair.create_from_uri("//Engineer")


def weights(**kw):
    base = dict(owner_uid=0, diagnosis={}, builds={}, orders=[], tempo_miner_alpha_rao=TEMPO, params=P)
    return build_weights(**{**base, **kw})


def test_no_evidence_burns_everything():
    assert weights() == {0: 1.0}


def test_diagnosis_needs_a_real_build_first():
    assert weights(diagnosis={1: 0.95}) == {0: 1.0}
    w = weights(diagnosis={1: 0.95}, builds={1: 0.9})
    assert w[1] == pytest.approx(0.40) and w[0] == pytest.approx(0.60)


def test_bootstrap_switch_opens_the_diagnosis_pool_only():
    w = weights(diagnosis={1: 0.95, 2: 0.2}, params=Params(require_build_for_diagnosis=False))
    assert w == {1: pytest.approx(0.15), 0: pytest.approx(0.85)}


def test_wash_trading_loses_for_any_order_book():
    """Over the full window no miner gets back more than 80% of the alpha it burned."""
    rng = random.Random(7)
    for _ in range(300):
        orders = [(rng.randint(1, 6), rng.random(), rng.randint(1, 10**14)) for _ in range(rng.randint(1, 40))]
        shares = order_shares(orders, TEMPO, P)
        assert sum(shares.values()) <= P.order_share_max + 1e-12
        for uid, share in shares.items():
            earned = share * TEMPO * P.order_window_tempos
            assert earned <= 0.8 * sum(b for u, _, b in orders if u == uid) * (1 + 1e-9)


def test_splitting_one_order_into_many_gains_nothing():
    whole = order_shares([(1, 0.9, 100 * ALPHA)], TEMPO, P)[1]
    split = order_shares([(1, 0.9, ALPHA)] * 100, TEMPO, P)[1]
    assert split == pytest.approx(whole)


def test_weights_always_sum_to_one():
    w = weights(diagnosis={1: 1, 2: 0.7}, builds={1: 0.8, 2: 0.9}, orders=[(3, 1.0, 10**18)])
    assert sum(w.values()) == pytest.approx(1.0) and w[3] == pytest.approx(0.6) and w[0] == pytest.approx(0, abs=1e-9)


def receipt(order="A1", burn="90-1", quality=0.9, signers=("customer", "miner"), netuid=5, who=customer):
    r = Receipt(order, netuid, miner.ss58_address, who.ss58_address, "ab" * 32, quality, burn, 100)
    keys = {"customer": who, "miner": miner}
    for s in signers:
        r.sign(s, keys[s])
    return r


M = miner.ss58_address
BURNS = {b.ref: b for b in (
    Burn("90-1", 5, 2 * ALPHA, M, 90), Burn("91-1", 5, 2 * ALPHA, M, 91), Burn("92-1", 6, ALPHA, M, 92),
    Burn("93-1", 5, ALPHA, customer.ss58_address, 93), Burn("7-1", 5, ALPHA, M, 7), Burn("500-1", 5, ALPHA, M, 500))}


def accept(receipts):
    return accept_receipts(receipts, BURNS, 5, block=110, window=100)


@pytest.mark.parametrize("bad,reason", [
    (receipt(signers=("miner",)), "customer signature"),
    (receipt(signers=("customer",)), "miner signature"),
    (receipt(burn="1-1"), "burn not found on chain"),
    (receipt(burn="92-1"), "burn not found on chain"),
    (receipt(burn="93-1"), "burn belongs to another miner"),
    (receipt(burn="7-1"), "outside the order window"),
    (receipt(burn="500-1"), "outside the order window"),
    (receipt(netuid=6), "wrong subnet"),
    (receipt(quality=1.7), "quality out of range"),
    (receipt(who=miner), "customer and miner are the same key"),
])
def test_bad_receipts_are_rejected(bad, reason):
    good, rejected = accept([bad])
    assert not good and list(rejected.values()) == [reason]


def test_editing_a_signed_receipt_breaks_it():
    r = receipt(quality=0.2)
    r.quality = 1.0
    assert accept([r])[0] == []


def test_order_and_burn_count_once():
    good, bad = accept([receipt(), receipt(burn="91-1"), receipt(order="A2")])
    assert len(good) == 1 and sorted(bad.values()) == ["burn already used", "duplicate order"]


def test_order_quality():
    assert order_quality(1, True, 5, False, False) == 1.0
    assert order_quality(1, True, 5, False, True) == 0.0
    assert order_quality(0.5, False, 1, True, False) == 0.25
