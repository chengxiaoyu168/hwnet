"""One command, whole loop, on a private local chain: python scripts/demo.py

Real here: the Subtensor runtime, registrations, burns, commitment, weights and
Yuma consensus, the signed miner/validator traffic, the order ledger, the audit.
Simulated: money, couriers, the standard-build scores and the jurors' opinions.
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import bittensor as bt  # noqa: E402
import httpx  # noqa: E402
from websockets.sync.client import connect as ws_connect  # noqa: E402

from hwnet import chain  # noqa: E402
from hwnet.audit import audit  # noqa: E402
from hwnet.builds import build_code, combine, score_log  # noqa: E402
from hwnet.cli import audit_with_chain, dev_wallet, one_round  # noqa: E402
from hwnet.config import Params  # noqa: E402
from hwnet.diagnosis import canonical, digest  # noqa: E402
from hwnet.jury import Juror, Trial, draw, seal  # noqa: E402
from hwnet.orders import DAY, Ledger, Order  # noqa: E402
from hwnet.receipts import Receipt, order_quality  # noqa: E402
from hwnet.validator import Validator  # noqa: E402

PORT = int(os.environ.get("LOCALNET_PORT", 9955))
URL = f"ws://127.0.0.1:{PORT}"
LOCALNET = ROOT / "localnet"
OUT = ROOT / "out"
SIMULATED_USD_PER_TAO = 300
TEMPO = 5  # 360 on testnet
MINERS = {"expert": "//Miners//expert", "novice": "//Miners//novice", "guesser": "//Miners//guesser"}
procs: list[subprocess.Popen] = []


T0 = time.time()


def step(title: str) -> None:
    print(f"\n== {title}   [{time.time() - T0:.0f} s]", flush=True)


def node(*args: str) -> str:
    env = {**os.environ, "LOCALNET_PORT": str(PORT)}
    r = subprocess.run(["node", *args], cwd=LOCALNET, env=env, capture_output=True, text=True, timeout=120)
    if r.returncode:
        raise RuntimeError(f"node {' '.join(args)}: {r.stderr[-800:]}")
    return r.stdout


def wait_port(port: int, seconds: float = 40) -> None:
    end = time.time() + seconds
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.2)
    raise TimeoutError(f"nothing is listening on port {port}")


def mine(count: int) -> None:
    with ws_connect(URL, max_size=None) as ws:
        ws.send(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "dev_newBlock", "params": [{"count": count}]}))
        reply = json.loads(ws.recv(timeout=120))
    if "error" in reply:
        raise RuntimeError(reply["error"])


def start_chain() -> bt.Subtensor:
    if not (LOCALNET / "node_modules").exists() or not (LOCALNET / "subtensor.wasm").exists():
        subprocess.run(["bash", str(ROOT / "scripts" / "setup-local.sh")], check=True)
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            raise SystemExit(f"port {PORT} is in use; set LOCALNET_PORT to another one")
    if not (LOCALNET / "genesis.json").exists():
        node("genesis.mjs")
    log = open(OUT / "chain.log", "w")
    procs.append(subprocess.Popen(["node", "serve.mjs"], cwd=LOCALNET, env={**os.environ, "LOCALNET_PORT": str(PORT)}, stdout=log, stderr=log))
    wait_port(PORT)
    return chain.connect(URL)


def close_order(s, netuid: int, order: Order, customer, engineer, marketplace, *, checks: float, rating: int) -> Receipt:
    """Burn the fee's burn part on chain and have both sides sign the receipt."""
    burn = chain.burn_for_order(s, marketplace, netuid, order.burn_due / 100 / SIMULATED_USD_PER_TAO, engineer.ss58_address)
    r = Receipt(
        order_id=order.id, netuid=netuid, miner=engineer.ss58_address, customer=customer.ss58_address,
        spec_hash=order.spec_hash, burn_ref=burn.ref, closed_block=s.block,
        quality=order_quality(checks, order.late_fee == 0, rating, order.reworks > 0, order.lost_dispute),
        dispute_hash=digest(order.disputes) if order.disputes else None,
    ).sign("customer", customer).sign("miner", engineer)
    print(f"   {order.id} closed: engineer +${order.released / 100 - order.fee_paid / 100:.2f}, fee ${order.fee_paid / 100:.2f}, "
          f"burned {burn.alpha_rao / 1e9:.3f} alpha (block {burn.block}), quality {r.quality}")
    return r


def happy_order(order: Order, c: str, e: str) -> None:
    order.fund(c, 0)
    order.parts_received(e, 4 * DAY)
    order.submit(e, 8 * DAY)
    order.approve(c, 8.5 * DAY)
    order.ship(e, 9 * DAY)
    order.delivered(11 * DAY)
    order.confirm(c, 12 * DAY)
    order.tick(15 * DAY)


def disputed_order(s, order: Order, c: str, e: str) -> None:
    order.fund(c, 0)
    order.parts_received(e, 4 * DAY)
    order.submit(e, 8 * DAY)
    size = order.open_dispute(c, 9 * DAY)
    filed = s.block
    mine(1)  # the panel comes from a block nobody had seen when the dispute was filed
    pool = [Juror(f"expert-{i:02d}", frozenset({"smd"})) for i in range(24)]
    panel = draw(pool, size, order_id=order.id, block_hash=chain.block_at(s, filed + 1)["hash"], skill="smd", parties={c, e})
    trial = Trial(order.id, panel)
    votes = {j: "fail" if i < size - 2 else "partial" for i, j in enumerate(panel)}
    for j, v in votes.items():
        trial.commit(j, seal(order.id, j, v, f"salt-{j}"))
    for j, v in votes.items():
        trial.reveal(j, v, f"salt-{j}")
    verdict = trial.outcome()
    print(f"   {order.id} dispute: {size} jurors drawn from block {filed + 1}, verdict '{verdict}', sent back for rework")
    order.resolve(verdict, panel, 11 * DAY)
    order.submit(e, 13 * DAY)
    order.approve(c, 13 * DAY)
    order.ship(e, 14 * DAY)
    order.delivered(15 * DAY)
    order.confirm(c, 16 * DAY)
    order.tick(19 * DAY)


def main() -> None:
    OUT.mkdir(exist_ok=True)
    # a new chain starts from block 1 again, so nothing cached about the old one may survive
    shutil.rmtree(OUT / "validator", ignore_errors=True)

    step("1. Local chain with the official Subtensor runtime")
    s = start_chain()
    owner, val = dev_wallet("//Alice", "//Alice//hot"), dev_wallet("//Validator", "//Validator//hot")
    netuid = chain.send(s, bt.RegisterSubnet(), owner).data["netuid"]
    chain.send(s, bt.StartCall(netuid=netuid), owner)
    # local only: commit-reveal needs the public drand beacon; it stays on for testnet
    chain.send(s, bt.SetHyperparameter(netuid=netuid, name="commit_reveal_weights_enabled", value=False), owner)
    node("prepare.mjs", str(netuid), str(TEMPO), "//Validator=//Validator//hot", *(f"//Miners={uri}" for uri in MINERS.values()))
    chain.send(s, bt.AddStake(hotkey_ss58=val.hotkey.ss58_address, netuid=netuid, amount_tao=1000, slippage_protection=False), val)
    mine(TEMPO + 2)
    names = {n.uid: n.hotkey for n in s.subnets.metagraph(netuid)}
    print(f"   subnet {netuid} is live with {len(names)} UIDs")

    step("2. Three miner nodes, each its own process")
    keys = {name: bt.sp_core.Keypair.create_from_uri(uri) for name, uri in MINERS.items()}
    urls, port = {}, PORT + 100
    for name, uri in MINERS.items():
        log = open(OUT / f"miner-{name}.log", "w")
        procs.append(subprocess.Popen(
            [sys.executable, "-m", "hwnet.cli", "miner", "--netuid", str(netuid), "--dev", "//Miners", uri, "--solver", name,
             "--host", "127.0.0.1", "--port", str(port), "--validator", val.hotkey.ss58_address],
            cwd=ROOT, stdout=log, stderr=log))
        urls[keys[name].ss58_address] = f"http://127.0.0.1:{port}"
        port += 1
    for u in urls.values():
        wait_port(int(u.rsplit(":", 1)[1]))
        assert httpx.get(u + "/health", trust_env=False).json()["ok"]
    print("   " + ", ".join(MINERS))

    step("3. Two hardware orders (money and couriers simulated)")
    customer = bt.sp_core.Keypair.create_from_uri("//Customer")
    c, books = customer.ss58_address, Ledger()
    books.move("world", c, 500_000, "simulated top-up")
    for k in keys.values():
        books.move("world", k.ss58_address, 50_000, "simulated top-up")
    spec = digest({"design": "carrier board rev B", "acceptance": ["3V3 rail", "USB enumerates", "burn-in 2 h"]})
    a = Order("ORD-1", c, keys["expert"].ss58_address, 120_000, 5, spec, books)
    happy_order(a, c, a.engineer)
    b = Order("ORD-2", c, keys["novice"].ss58_address, 30_000, 5, spec, books)
    disputed_order(s, b, c, b.engineer)
    receipts = [
        close_order(s, netuid, a, customer, keys["expert"], val, checks=1.0, rating=5),
        close_order(s, netuid, b, customer, keys["novice"], val, checks=0.8, rating=3),
    ]
    assert sum(books.balance.values()) == 0 and books.of("burn") == a.burn_due + b.burn_due
    print("   the books balance to the cent")

    step("4. Standard build scores (simulated boards, real scoring code)")
    good = {"rail_3v3_volts": 3.29, "input_volts": 4.95, "led_red_volts": 1.9, "led_yellow_volts": 2.0, "i2c_temp_c": 23.5, "i2c_errors_in_1000": 0, "button_presses": 3}
    builds = {}
    for name, faults, reviews in (("expert", {}, [0.95, 0.9, 0.9]), ("novice", {"i2c_temp_c": None}, [0.7, 0.6, 0.8]), ("guesser", {"rail_3v3_volts": 0.0, "led_red_volts": 0.0, "i2c_temp_c": None}, [0.2, 0.3, 0.2])):
        hk = keys[name].ss58_address
        code = build_code(b"demo", chain.block_at(s)["hash"], hk)
        builds[hk] = combine(score_log({**good, **faults, "code": code}, code)[0], reviews, on_time=True)
        print(f"   {name:8} {builds[hk]:.3f}")

    step("5. Two validator rounds: commit on chain, examine, set weights")
    v = Validator(val.hotkey, OUT / "validator", Params())
    v_reports = []
    # each published transaction makes a local block; one more gives the seed block
    for _ in range(2):
        chain.publish_commitment(s, val, netuid, v.next_commitment)
        mine(1)
        v_reports.append(one_round(s, val, v, netuid, urls=urls, builds=builds, receipts=receipts))
    report = v_reports[-1]
    label = {keys[n].ss58_address: n for n in keys}
    for r in report["miners"]:
        print(f"   {label[r['hotkey']]:8} diagnosis {r['ema']:.3f}   weight {report['weights'].get(str(r['uid']), 0):.4f}")
    print(f"   {'burned':8} {'':15}   weight {report['weights']['0']:.4f}")

    step("6. What the chain made of it")
    mine(TEMPO + 2)
    got = {n.uid: n.incentive for n in s.subnets.metagraph(netuid)}
    for uid, w in report["weights"].items():
        print(f"   uid {uid}: weight {w:.4f} -> incentive {got[int(uid)]:.4f}")
        assert abs(got[int(uid)] - w) < 0.001, "the chain disagrees with our weights"
    expert = keys["expert"].ss58_address
    paid = next(n for n in s.subnets.metagraph(netuid) if n.hotkey == expert).alpha_stake.amount
    print(f"   the expert miner, on its own coldkey, now holds {paid:.4f} alpha")
    assert paid > 0, "the miner was not paid"

    step("7. Anyone can recheck the validator")
    for r, prev in zip(v_reports, [None, v_reports[0]]):
        problems = audit_with_chain(s, r, prev)
        assert not problems, problems
        print(f"   round {r['round']}: OK, matches the chain")
    forged = copy.deepcopy(report)
    guesser = next(r for r in forged["miners"] if label[r["hotkey"]] == "guesser")
    guesser["exam"][0]["score"] = 1.0
    forged.pop("signature")
    forged["signature"] = val.hotkey.sign(canonical(forged)).hex()
    found = audit(forged, v_reports[0])
    assert found
    print(f"   a forged score is caught: {found[0]}")

    (OUT / "summary.json").write_text(json.dumps({"netuid": netuid, "weights": report["weights"], "incentive": got, "receipts": [r.__dict__ for r in receipts], "ledger": books.entries}, indent=1))
    print(f"\nPASSED in {time.time() - T0:.0f} s. Reports are in {OUT / 'validator'}")


if __name__ == "__main__":
    try:
        main()
    finally:
        for p in procs:
            p.terminate()
