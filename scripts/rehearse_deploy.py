"""Run the testnet deployment commands against the private local chain.

Uses the same `deploy up / run / proof` code as testnet. Three things differ and
are replaced here: wallets are public development keys, registration goes through
polkadot.js (no MEV Shield locally), and commit-reveal is off (no drand locally).
"""

from __future__ import annotations

import argparse
import builtins
import os
import shutil
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import demo  # noqa: E402  (also puts the project root on the path)

import bittensor as bt  # noqa: E402

from hwnet import chain, deploy  # noqa: E402
from hwnet.cli import dev_wallet  # noqa: E402

URIS = {deploy.OWNER: "//Alice//hot", deploy.VALIDATOR: "//Alice//hw-validator", **{n: f"//Alice//{n}" for n in (*deploy.MINERS, deploy.EXTRA_MINER)}}


def main() -> None:
    demo.OUT.mkdir(exist_ok=True)
    s = demo.start_chain()
    os.chdir(tempfile.mkdtemp(prefix="hwnet-rehearsal-"))
    os.environ["PYTHONPATH"] = str(demo.ROOT)
    asked = []
    builtins.input = lambda q="": (asked.append(q), print(q + "y"), "y")[-1]
    hotkeys = {n: dev_wallet("//Alice", u).hotkey.ss58_address for n, u in URIS.items() if n != deploy.EXTRA_MINER}
    a = argparse.Namespace(network=demo.URL, wallet="alice", hotkeys=hotkeys, max_cost=1e9, stake=100.0, once=True)
    wallet_of = lambda _name, hotkey: dev_wallet("//Alice", URIS[hotkey])

    def register(s, wallet, netuid, hotkey, price):
        name = next(n for n, h in hotkeys.items() if h == hotkey)
        demo.node("prepare.mjs", str(netuid), "0", f"//Alice={URIS[name]}")

    f = deploy.up(a, wallet_of, register)
    first = len(asked)
    chain.send(s, bt.SetHyperparameter(netuid=f["netuid"], name="commit_reveal_weights_enabled", value=False), dev_wallet("//Alice", "//Alice//hot"))
    demo.node("prepare.mjs", str(f["netuid"]), str(demo.TEMPO))
    demo.mine(demo.TEMPO + 2)
    deploy.up(a, wallet_of, register)
    assert len(asked) == first, "running `up` again must not send anything"

    # a miner on its own coldkey, funded by the owner's
    extra = dev_wallet("//PaidMiner", URIS[deploy.EXTRA_MINER])
    b = argparse.Namespace(**vars(a), miner_wallet="paid")
    register_extra = lambda *_: demo.node("prepare.mjs", str(f["netuid"]), "0", f"//PaidMiner={URIS[deploy.EXTRA_MINER]}")
    for sent in (2, 2):  # the second call finds everything done and sends nothing
        deploy.add_miner(b, wallet_of, lambda _: extra, register_extra)
        assert len(asked) == first + sent
    print(f"left in the miner's wallet: {s.balances.balance(extra.coldkeypub.ss58_address)}")

    # as on testnet: the owner's hotkey holds most of the stake, so it has to vote as well
    chain.send(s, bt.AddStake(hotkey_ss58=hotkeys[deploy.OWNER], netuid=f["netuid"], amount_tao=1000, slippage_protection=False), wallet_of("", deploy.OWNER))

    # a server gets no coldkey at all: with only the hotkey and the public address, these two still have to work
    hot = dev_wallet("//Alice", URIS[deploy.VALIDATOR]).hotkey
    keyless = bt.Wallet(name="locked", hotkey="hot", path=os.getcwd())
    keyless.create_new_coldkey(coldkey_password="a password nobody types", suppress=True)
    keyless.hotkey_file.set_keypair(hot, encrypt=False, overwrite=True)
    Path(keyless.coldkey_file.path).unlink()
    keyless = bt.Wallet(name="locked", hotkey="hot", path=os.getcwd())  # forget the unlocked key
    assert not keyless.coldkey_file.exists_on_device() and keyless.coldkeypub.ss58_address
    chain.publish_commitment(s, keyless, f["netuid"], "ab" * 32)
    assert chain.read_commitment(s, f["netuid"], hot.ss58_address)[0] == "ab" * 32
    chain.set_weights(s, keyless, f["netuid"], {0: 0.85, 2: 0.15})
    demo.mine(demo.TEMPO + 2)
    before = {n.uid: n.incentive for n in s.subnets.metagraph(f["netuid"])}
    print(f"only the smaller validator votes: incentives {before}")
    assert max(before.values()) == 0, "expected no consensus here"

    stop = threading.Event()

    def blocks():  # a real network makes blocks by itself
        while not stop.wait(4):
            demo.mine(1)

    t = threading.Thread(target=blocks, daemon=True)
    t.start()
    code = deploy.run(a, keys=lambda name: ["--dev", "//PaidMiner" if name == deploy.EXTRA_MINER else "//Alice", URIS[name]])
    stop.set()
    t.join()
    assert code == 0, "the validator stopped with an error"
    demo.mine(demo.TEMPO + 2)
    out = deploy.proof(a)
    by_role = {r["role"]: r["incentive"] for r in out["neurons"]}
    held = {r["role"]: r["alpha_stake"] for r in out["neurons"]}
    assert out["weights"] and by_role["hw-miner-1"] > 0.05 and by_role["hw-miner-3"] == 0
    assert held[deploy.EXTRA_MINER] > 0 and held["hw-miner-1"] == 0, "only the miner on its own coldkey is paid"
    print(f"REHEARSAL PASSED, {len(asked)} confirmations asked, evidence in {os.getcwd()}")


if __name__ == "__main__":
    try:
        main()
    finally:
        for p in demo.procs:
            p.terminate()
