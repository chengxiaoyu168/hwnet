"""Command line: python -m hwnet.cli miner | validator | audit"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
import types
from pathlib import Path

import bittensor as bt
import uvicorn

from . import chain
from .audit import audit
from .config import Params
from .miner import create_app
from .receipts import Burn, Receipt
from .solvers import Expert, Guesser, Novice
from .validator import Validator

SOLVERS = {"expert": Expert, "novice": lambda: Novice(1), "guesser": lambda: Guesser(1)}


def dev_wallet(cold_uri: str, hot_uri: str):
    """Public development keys. For the local chain only."""
    make = bt.sp_core.Keypair.create_from_uri
    cold = make(cold_uri)
    return types.SimpleNamespace(coldkey=cold, coldkeypub=cold, hotkey=make(hot_uri))


def wallet_of(a):
    if a.dev:
        if a.network != "local" and "127.0.0.1" not in a.network:
            raise SystemExit("--dev keys are public; they only work with the local chain")
        return dev_wallet(*a.dev)
    return bt.Wallet(name=a.wallet, hotkey=a.hotkey)


def run_miner(a) -> None:
    w = wallet_of(a)
    if a.announce_ip:
        chain.send(chain.connect(a.network), bt.ServeAxon(netuid=a.netuid, ip=a.announce_ip, port=a.port), w)
    allowed = set(a.validator) or None
    uvicorn.run(create_app(w.hotkey, SOLVERS[a.solver](), allowed), host=a.host, port=a.port, log_level="warning")


def one_round(s, wallet, validator: Validator, netuid: int, *, urls=None, builds=None, receipts=()) -> dict:
    """Commit, wait for a later block, examine everyone, set weights."""
    hotkey = wallet.hotkey.ss58_address
    if (chain.read_commitment(s, netuid, hotkey) or ("",))[0] != validator.next_commitment:
        chain.publish_commitment(s, wallet, netuid, validator.next_commitment)
    _, made_in = chain.read_commitment(s, netuid, hotkey)
    chain.wait_finalized(s, made_in + 1)
    block = chain.block_at(s, made_in + 1)
    seen_file = validator.dir / "burns.json"
    known = {k: Burn(**v) for k, v in json.loads(seen_file.read_text()).items()} if seen_file.exists() else {}
    burns = chain.find_burns(s, {r.burn_ref for r in receipts}, known)
    seen_file.write_text(json.dumps({k: b.__dict__ for k, b in burns.items()}))
    tempo, alpha = chain.tempo_info(s, netuid)
    report = asyncio.run(validator.run_round(
        netuid=netuid, owner_uid=0, block=block, miners=chain.read_miners(s, netuid, hotkey, urls=urls),
        builds=builds, receipts=list(receipts), burns=burns, tempo=tempo, tempo_miner_alpha_rao=alpha,
    ))
    chain.set_weights(s, wallet, netuid, {int(u): w for u, w in report["weights"].items()})
    return report


def run_validator(a) -> None:
    s, w = chain.connect(a.network), wallet_of(a)
    v = Validator(w.hotkey, a.state or f"state/{a.network.replace('/', '_')}-{a.netuid}", Params(require_build_for_diagnosis=not a.bootstrap))
    builds = json.loads(Path(a.builds).read_text()) if a.builds else {}
    receipts = [Receipt(**r) for r in json.loads(Path(a.receipts).read_text())] if a.receipts else []
    urls = dict(u.split("=", 1) for u in a.miner_url)
    permitted = a.once
    while True:
        try:
            if not permitted and not (permitted := chain.has_permit(s, a.netuid, w.hotkey.ss58_address)):
                print(f"{a.label}: waiting for the validator permit; the chain grants it at the next epoch (up to 72 min)", flush=True)
                time.sleep(120)
                continue
            print(f"{a.label}: round started: committing, examining the miners, setting weights", flush=True)
            report = one_round(s, w, v, a.netuid, urls=urls, builds=builds, receipts=receipts)
        except Exception as e:  # a dropped connection must not end an unattended validator
            if a.once:
                raise
            print(f"{a.label}: round failed, trying again in 2 minutes: {type(e).__name__}: {e}", flush=True)
            time.sleep(120)
            s = chain.connect(a.network)
            continue
        print(json.dumps({"validator": a.label, "round": report["round"], "weights": report["weights"], "rejected": report["rejected_receipts"]}), flush=True)
        if a.once:
            return
        time.sleep(report["tempo"] * 12)


def audit_with_chain(s, report: dict, previous: dict | None = None) -> list[str]:
    n = report["block"]["number"]
    return audit(
        report, previous,
        chain_burns=chain.find_burns(s, {o["burn_ref"] for o in report["orders"]}),
        chain_block_hash=chain.block_at(s, n)["hash"],
        chain_commitment=chain.read_commitment(s, report["netuid"], report["validator"], n) or ("", n),
    )


def run_audit(a) -> None:
    load = lambda p: json.loads(Path(p).read_text())
    report, previous = load(a.report), load(a.previous) if a.previous else None
    problems = audit_with_chain(chain.connect(a.network), report, previous) if a.network else audit(report, previous)
    print("\n".join(problems) or "OK: the report checks out")
    raise SystemExit(bool(problems))


def main() -> None:
    p = argparse.ArgumentParser(prog="hwnet")
    sub = p.add_subparsers(required=True)

    def add(name, run):
        c = sub.add_parser(name)
        c.set_defaults(run=run)
        return c

    def keys(c):
        c.add_argument("--network", default="local", help="local, test or a ws:// URL")
        c.add_argument("--netuid", type=int, required=True)
        c.add_argument("--wallet", default="default")
        c.add_argument("--hotkey", default="default")
        c.add_argument("--dev", nargs=2, metavar=("COLD_URI", "HOT_URI"), help="public dev keys, local chain only")

    m = add("miner", run_miner)
    keys(m)
    m.add_argument("--solver", choices=SOLVERS, default="expert")
    m.add_argument("--host", default="0.0.0.0")
    m.add_argument("--port", type=int, default=8091)
    m.add_argument("--announce-ip", help="publish this public IP on chain")
    m.add_argument("--validator", action="append", default=[], help="only answer this hotkey (repeatable)")

    v = add("validator", run_validator)
    keys(v)
    v.add_argument("--state", help="folder for this validator's state; never share one between chains")
    v.add_argument("--label", default="validator", help="name shown in the output")
    v.add_argument("--builds", help="JSON file: hotkey -> standard-build score")
    v.add_argument("--receipts", help="JSON file: list of signed order receipts")
    v.add_argument("--miner-url", action="append", default=[], metavar="HOTKEY=URL", help="reach this miner here instead of its on-chain address (repeatable)")
    v.add_argument("--bootstrap", action="store_true", help="pay for diagnosis before anyone has passed a build")
    v.add_argument("--once", action="store_true")

    c = add("audit", run_audit)
    c.add_argument("report")
    c.add_argument("--previous")
    c.add_argument("--network", help="also check burns, block hash and commitment on this chain")

    a = p.parse_args()
    a.run(a)


if __name__ == "__main__":
    main()
