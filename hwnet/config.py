"""Every tunable number in one place. Shares are of the miner emission slot."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Params:
    # emission pools
    diagnosis_share: float = 0.15
    build_share: float = 0.25
    order_share_max: float = 0.60
    # an order may never earn back more than this part of the alpha it burned
    wash_factor: float = 0.8
    order_window_tempos: int = 140  # about 7 days at the default tempo
    pass_mark: float = 0.6  # below this a skill score earns nothing
    build_valid_days: int = 90
    require_build_for_diagnosis: bool = True
    ema_alpha: float = 0.3
    tasks_per_round: int = 8
    request_timeout: float = 5.0
    task_deadline: float = 30.0  # seconds; hours when people answer


@dataclass(frozen=True)
class OrderParams:
    """Marketplace terms. Money is integer cents, rates are basis points."""

    fee_bps: int = 500
    burn_bps_of_fee: int = 4000
    holdback_bps: int = 1000
    bond_bps: int = 1000
    late_bps_per_day: int = 500
    late_bps_max: int = 2000
    switch_before_start_bps: int = 1000
    switch_in_progress_max_bps: int = 5000
    review_days: int = 3
    small_order_cents: int = 20_000
    jurors_small: int = 5
    jurors_large: int = 9
    juror_fee_cents: int = 200
