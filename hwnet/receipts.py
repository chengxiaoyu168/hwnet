"""Order receipts: what validators check instead of trusting the marketplace.

A closed order becomes one receipt signed by the customer and the engineer
(and by the jury when there was a dispute). It carries hashes and scores only,
never the design or the chat. Validators check the signatures, find the matching
alpha burn on chain, and refuse to count a receipt or a burn twice.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from bittensor.sp_core import CRYPTO_SR25519, verify

from .diagnosis import canonical, digest


@dataclass(frozen=True)
class Burn:
    """An AlphaBurned event read from the chain."""

    ref: str  # "<block number>-<extrinsic index>"
    netuid: int
    alpha_rao: int
    miner: str  # the hotkey named in the burn, so nobody can claim someone else's
    block: int


@dataclass
class Receipt:
    order_id: str
    netuid: int
    miner: str
    customer: str
    spec_hash: str
    quality: float
    burn_ref: str
    closed_block: int
    dispute_hash: str | None = None
    signatures: dict[str, str] = field(default_factory=dict)

    def body(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if k != "signatures"}

    @property
    def id(self) -> str:
        return digest(self.body())

    def sign(self, role: str, keypair) -> "Receipt":
        self.signatures[role] = keypair.sign(canonical(self.body())).hex()
        return self


def signed_by(address: str, body: dict, signature_hex: str | None) -> bool:
    if not signature_hex:
        return False
    try:
        return bool(verify(canonical(body), bytes.fromhex(signature_hex.removeprefix("0x")), address, CRYPTO_SR25519))
    except (ValueError, TypeError):  # not hex, wrong length, or not an address
        return False


def order_quality(checks_passed: float, on_time: bool, rating: int, reworked: bool, lost_dispute: bool) -> float:
    """0 to 1: acceptance checks 50%, on time 20%, customer rating 20%, no rework 10%."""
    if lost_dispute:
        return 0.0
    return round(0.5 * checks_passed + 0.2 * on_time + 0.2 * (rating - 1) / 4 + 0.1 * (not reworked), 6)


def accept_receipts(receipts: list[Receipt], burns: dict[str, Burn], netuid: int, *, block: int, window: int) -> tuple[list[tuple[Receipt, Burn]], dict[str, str]]:
    """Split receipts into (valid with their burn, rejected with the reason).

    An order earns during the ``window`` blocks after its burn. Age is taken from
    the burn on chain, never from the receipt: the two signers could re-date a
    receipt every week and be paid for one burn forever.
    """
    good, bad = [], {}
    seen_orders, seen_burns = set(), set()
    for r in receipts:
        burn = burns.get(r.burn_ref)
        reason = (
            "wrong subnet" if r.netuid != netuid
            else "customer and miner are the same key" if r.customer == r.miner
            else "customer signature" if not signed_by(r.customer, r.body(), r.signatures.get("customer"))
            else "miner signature" if not signed_by(r.miner, r.body(), r.signatures.get("miner"))
            else "quality out of range" if not 0 <= r.quality <= 1
            else "burn not found on chain" if burn is None or burn.netuid != netuid or burn.alpha_rao <= 0
            else "burn belongs to another miner" if burn.miner != r.miner
            else "outside the order window" if not 0 <= block - burn.block < window
            else "duplicate order" if r.order_id in seen_orders
            else "burn already used" if r.burn_ref in seen_burns
            else None
        )
        if reason:
            bad[r.id] = reason
            continue
        seen_orders.add(r.order_id)
        seen_burns.add(r.burn_ref)
        good.append((r, burn))
    return good, bad
