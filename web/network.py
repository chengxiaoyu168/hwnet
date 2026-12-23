"""Read-only view of the subnet on Bittensor testnet, and block hashes for drawing juries."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import bittensor as bt

from hwnet import chain
from hwnet.receipts import Receipt

from .market import NETUID, LocalBeacon

HERE = Path(__file__).parent
SNAPSHOT = HERE / "static" / "network.json"  # last reading, shown when the chain cannot be reached
NAMES = {  # public hotkeys of the project's own nodes
    "5GBMJ5sHd9uiviRXHi8ekV1Uonhgh1rYAXqAQx4cPwSZUjmB": "hw-owner",
    "5EkF8DVNszDJ23ncQzr8tTxCwA9SGnkhbDvZgK5sLTmEAyMX": "hw-validator",
    "5EUH3MnjW4zemgAum4cDPZ784Gs2yLEo9rLqNYirNBMXuuyY": "hw-miner-1",
    "5F6vAnhCDySeUpmt2fjvN2tanZrcU1tcRunJpPj22mDrdrUF": "hw-miner-2",
    "5DDMFEMjnM6k5KfiT7MtpWq878xLGHtaTLukUg7GNuaL61Ds": "hw-miner-3",
    "5DCtUxUy6P9ejmeg7eAvdDRe9iDdWFvvC3efyfA24Xi1ZJ27": "hw-miner-4",
}
S = bt.storage.SubtensorModule


def read(s) -> dict:
    """Everything the network page shows, from the chain."""
    tempo, miner_alpha = chain.tempo_info(s, NETUID)
    owner_hotkey, owner_coldkey = str(s.query(S.SubnetOwnerHotkey, [NETUID])), str(s.query(S.SubnetOwner, [NETUID]))
    neurons = []
    for n in s.subnets.metagraph(NETUID):
        role = "owner" if n.hotkey == owner_hotkey else "validator" if n.validator_permit else "miner"
        # the chain burns the miner share of every hotkey on the subnet owner's coldkey
        neurons.append({
            "uid": n.uid, "hotkey": n.hotkey, "name": NAMES.get(n.hotkey), "role": role, "permit": bool(n.validator_permit), "stake": float(n.alpha_stake.amount),
            "incentive": float(n.incentive), "dividends": float(n.dividends), "last_update": int(n.last_update), "registered": int(n.block_at_registration), "burned": n.coldkey == owner_coldkey})
    weights = s.weights.weights(NETUID)
    rows = [{"from": int(v), "to": int(u), "weight": float(w)} for v, row in weights.items() for u, w in row.items()] if isinstance(weights, dict) else []
    total = {r["from"]: 0.0 for r in rows}
    for r in rows:
        total[r["from"]] += r["weight"]
    for r in rows:
        r["weight"] = r["weight"] / total[r["from"]] if total[r["from"]] else 0.0
    return {"netuid": NETUID, "block": int(s.block), "tempo": tempo, "miner_alpha_per_tempo": miner_alpha / 1e9,
            "miner_burned": (s.query(S.MinerBurned, [NETUID]) or {}).get("bits", 0) / 2**32, "neurons": neurons, "weights": rows, "read_at": time.time()}


class Reader:
    """Keeps one testnet connection. Pages never wait for it: they get the last reading."""

    def __init__(self, network: str = "test", every: float = 60.0):
        self.network, self.every = network, every
        self.lock = threading.Lock()
        self._s = None
        self._final = (0.0, 0)
        self.live = False
        self.last = json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else None

    def _with(self, fn):
        """Run one read; drop the connection when it fails, so the next read starts clean."""
        with self.lock:
            try:
                if self._s is None:
                    self._s = chain.connect(self.network)
                return fn(self._s)
            except Exception:
                self._s = None
                raise

    def refresh(self) -> dict:
        self.last = self._with(read)
        self.live = True
        return self.last

    def start(self) -> None:
        def loop():
            while True:
                try:
                    self.refresh()
                except Exception:
                    self.live = False
                time.sleep(self.every)

        threading.Thread(target=loop, daemon=True).start()

    def status(self) -> dict:
        return {"live": self.live, **(self.last or {})}

    def final_block(self) -> int:
        at, number = self._final
        if time.time() - at > 4:
            number = int(self._with(lambda s: s.finalized_block))
            self._final = (time.time(), number)
        return number


class ChainBeacon(LocalBeacon):
    """Draws juries from testnet blocks. Without a connection it falls back to local
    numbers, which are far above any testnet block, so the two never mix."""

    def __init__(self, reader: Reader):
        self.reader = reader

    def height(self) -> int:
        try:
            return int(self.reader._with(lambda s: s.block)) if self.reader.live else super().height()
        except Exception:
            return super().height()

    def seed(self, number: int) -> tuple[str, str] | None:
        if number > 100_000_000:
            return super().seed(number)
        try:
            # a block that can still be replaced must not pick a jury
            if self.reader.final_block() < number:
                return None
            return self.reader._with(lambda s: chain.block_at(s, number)["hash"]), "testnet"
        except Exception:
            return None  # try again on the next tick


class DemoSigner:
    """Real sr25519 signatures with throwaway keys made from the demo names."""

    def _key(self, who: str):
        return bt.sp_core.Keypair.create_from_uri(f"//hwnet-web-demo//{who}")

    def address(self, who: str) -> str:
        return self._key(who).ss58_address

    def sign(self, receipt: Receipt, role: str, who: str) -> None:
        receipt.sign(role, self._key(who))


if __name__ == "__main__":  # python -m web.network: save a fresh reading for offline use
    data = read(chain.connect("test"))
    SNAPSHOT.write_text(json.dumps(data, indent=1))
    print(json.dumps(data, indent=1))
