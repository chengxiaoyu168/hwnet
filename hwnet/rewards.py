"""Turn three kinds of evidence into one weight vector.

diagnosis exam  15%   split by skill above the pass mark
standard build  25%   split by build score above the pass mark
real orders   <=60%   each order capped by the alpha it burned
whatever is left      goes to the owner UID, which the chain withholds as burn
"""

from __future__ import annotations

from .config import Params


def skill_split(scores: dict[int, float], pass_mark: float) -> dict[int, float]:
    """Shares that sum to 1 (or {} when nobody passed); better work earns more than linearly."""
    points = {u: (s - pass_mark) ** 2 for u, s in scores.items() if s > pass_mark}
    total = sum(points.values())
    return {u: p / total for u, p in points.items()} if total > 0 else {}


def order_shares(orders: list[tuple[int, float, int]], tempo_miner_alpha_rao: int, params: Params) -> dict[int, float]:
    """``orders``: (miner uid, quality, burned alpha rao) inside the trailing window.

    An order is paid evenly over the window, and in total never more than
    wash_factor x burned alpha x quality. Both sides are alpha, so no price
    feed is involved. Ordering from yourself therefore always loses money.
    """
    window_alpha = tempo_miner_alpha_rao * params.order_window_tempos
    if window_alpha <= 0:
        return {}
    out: dict[int, float] = {}
    for uid, quality, burned in orders:
        out[uid] = out.get(uid, 0.0) + params.wash_factor * burned * max(0.0, min(1.0, quality)) / window_alpha
    total = sum(out.values())
    if total > params.order_share_max:
        out = {u: s * params.order_share_max / total for u, s in out.items()}
    return out


def build_weights(
    *,
    owner_uid: int,
    diagnosis: dict[int, float],
    builds: dict[int, float],
    orders: list[tuple[int, float, int]],
    tempo_miner_alpha_rao: int,
    params: Params,
) -> dict[int, float]:
    """Weights over UIDs, summing to 1. ``builds`` holds only still-valid build scores."""
    if params.require_build_for_diagnosis:
        diagnosis = {u: s for u, s in diagnosis.items() if builds.get(u, 0.0) > params.pass_mark}
    weights: dict[int, float] = {}

    def add(shares: dict[int, float], pool: float) -> None:
        for uid, share in shares.items():
            if uid != owner_uid and share > 0:
                weights[uid] = weights.get(uid, 0.0) + pool * share

    add(skill_split(diagnosis, params.pass_mark), params.diagnosis_share)
    add(skill_split(builds, params.pass_mark), params.build_share)
    add(order_shares(orders, tempo_miner_alpha_rao, params), 1.0)
    weights[owner_uid] = max(0.0, 1.0 - sum(weights.values()))
    return weights
