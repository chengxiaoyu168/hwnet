"""Everything that touches the Bittensor chain, through the official SDK."""

from __future__ import annotations

import os
import ssl

import bittensor as bt
import certifi

from .receipts import Burn

MINER_SHARE = 0.41  # of a subnet's alpha emission, by protocol default


def ensure_certificates() -> None:
    """Python from python.org on macOS ships without root certificates, so every
    secure connection fails. Fall back to certifi's when the system has none."""
    paths = ssl.get_default_verify_paths()
    # the certificate folder can exist and still be empty
    if not paths.cafile and not (paths.capath and os.listdir(paths.capath)):
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())


def connect(network: str) -> bt.Subtensor:
    """'local', 'test' or a websocket URL. Mainnet is refused on purpose: this is a prototype."""
    if network in ("finney", "main", "mainnet") or "entrypoint-finney" in network:
        raise ValueError("this prototype does not run on mainnet")
    ensure_certificates()
    return bt.Subtensor(network)


def send(s: bt.Subtensor, intent, wallet) -> object:
    result = s.execute(intent, wallet)
    if not result.success:
        raise RuntimeError(f"{type(intent).__name__} failed: {result.message}")
    return result


def block_at(s: bt.Subtensor, number: int | None = None) -> dict:
    info = s.block_info(number)
    return {"number": info.number, "hash": info.hash}


def wait_finalized(s: bt.Subtensor, number: int) -> None:
    """A block that can still be replaced must not seed a round."""
    while s.finalized_block < number:
        s.wait_for_block(s.block + 1)


def read_miners(s: bt.Subtensor, netuid: int, validator_hotkey: str, owner_uid: int = 0, urls: dict[str, str] | None = None) -> list[dict]:
    """Registered miners that published an endpoint. ``urls`` overrides it (local demo only)."""
    out = []
    for n in s.subnets.metagraph(netuid):
        if n.uid == owner_uid or n.hotkey == validator_hotkey:
            continue
        url = (urls or {}).get(n.hotkey)
        if url is None and n.axon is not None:
            url = f"http://{n.axon.ip}:{n.axon.port}"
        if url:
            out.append({"uid": n.uid, "hotkey": n.hotkey, "url": url})
    return out


def has_permit(s: bt.Subtensor, netuid: int, hotkey: str) -> bool:
    return any(n.hotkey == hotkey and n.validator_permit for n in s.subnets.metagraph(netuid))


def burn_for_order(s: bt.Subtensor, wallet, netuid: int, amount_tao: float, miner_hotkey: str) -> Burn:
    """Buy back and burn alpha with the burn part of an order's fee, in the miner's name."""
    before = s.block
    send(s, bt.StakeBurn(netuid=netuid, amount_tao=amount_tao, hotkey_ss58=miner_hotkey), wallet)
    for number in range(before, s.block + 1):
        for burn in burns_in_block(s, number):
            if burn.netuid == netuid and burn.miner == miner_hotkey:
                return burn
    raise RuntimeError("the burn went through but its event was not found")


def burns_in_block(s: bt.Subtensor, number: int) -> list[Burn]:
    out = []
    for e in s.query(bt.storage.System.Events, block=number):
        if e["module_id"] == "SubtensorModule" and e["event_id"] == "AlphaBurned":
            _coldkey, hotkey, alpha, netuid = e["attributes"]
            out.append(Burn(f"{number}-{e['extrinsic_idx']}", int(netuid), int(alpha), hotkey, number))
    return out


def find_burns(s: bt.Subtensor, refs: set[str], known: dict[str, Burn] | None = None) -> dict[str, Burn]:
    """Look up the burns that receipts point to. Public nodes forget old blocks, so
    pass what was already seen in ``known`` and keep the result."""
    out = {ref: b for ref, b in (known or {}).items() if ref in refs}
    final = s.finalized_block
    for number in {int(ref.split("-")[0]) for ref in refs - set(out) if ref.split("-")[0].isdigit()}:
        if number > final:
            continue
        try:
            out.update({b.ref: b for b in burns_in_block(s, number) if b.ref in refs})
        except bt.BittensorError:
            continue  # unknown or pruned block: the receipt is rejected, not the round
    return out


def tempo_info(s: bt.Subtensor, netuid: int) -> tuple[int, int]:
    """(tempo in blocks, alpha rao paid to miners per tempo)."""
    tempo = int(s.query(bt.storage.SubtensorModule.Tempo, [netuid]))
    per_block = int(s.query(bt.storage.SubtensorModule.SubnetAlphaOutEmission, [netuid]))
    return tempo, int(per_block * tempo * MINER_SHARE)


def publish_commitment(s: bt.Subtensor, wallet, netuid: int, value: str) -> None:
    """Signed by the hotkey: the SDK's channel commitment would need the coldkey, so an
    unattended validator would stop at a password prompt every time."""
    data = value.encode()
    call = bt.calls.Commitments.set_commitment(netuid=netuid, info={"fields": [[{f"Raw{len(data)}": data}]]})
    result = s.submit_call(call, wallet, signer="hotkey")
    if not result.success:
        raise RuntimeError(f"publishing the commitment failed: {result.message}")


def read_commitment(s: bt.Subtensor, netuid: int, hotkey: str, block: int | None = None) -> tuple[str, int] | None:
    """(value, block it was made in), as of ``block``."""
    c = s.at(block).identity.commitment(netuid, hotkey)
    return (c.data, c.block) if c else None


def set_weights(s: bt.Subtensor, wallet, netuid: int, weights: dict[int, float]) -> None:
    """Commit-reveal is picked by the SDK when the subnet has it switched on."""
    items = sorted((u, w) for u, w in weights.items() if w > 0)
    send(s, bt.SetWeights(netuid=netuid, uids=[u for u, _ in items], weights=[w for _, w in items]), wallet)
