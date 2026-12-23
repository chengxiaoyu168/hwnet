"""Put the subnet on Bittensor testnet, one resumable step at a time.

    python -m hwnet.deploy status --wallet my-wallet    read-only, no password
    python -m hwnet.deploy up     --wallet my-wallet    create hotkeys, register, stake
    python -m hwnet.deploy run    --wallet my-wallet    three miners and the validator on this machine
    python -m hwnet.deploy proof                      read the weights back from the chain
    python -m hwnet.deploy add-miner --wallet my-wallet --miner-wallet my-miner
                                                      a miner on its own coldkey, which the chain really pays
    python -m hwnet.deploy pack   --wallet my-wallet --out nodes.tar
                                                      what a server needs to run the nodes, without any coldkey

Every transaction shows its cost and asks first. ``up`` looks at the chain before
each step, so running it again after a failure never pays twice. Secrets stay in
the wallet folder; only public addresses are written to ``deploy/<network>.json``.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timezone
from pathlib import Path

import bittensor as bt

from . import chain

OWNER, VALIDATOR = "hw-owner", "hw-validator"
MINERS = {"hw-miner-1": "expert", "hw-miner-2": "novice", "hw-miner-3": "guesser"}
EXTRA_MINER, EXTRA_SOLVER = "hw-miner-4", "expert"
FIRST_PORT = 8101
# written by scripts/cloud.sh; while it exists, `run` refuses to start a second copy here
MOVED = Path("deploy/running-on-server")
S = bt.storage.SubtensorModule


def ask(question: str) -> None:
    if input(f"{question} [y/N] ").strip().lower() != "y":
        raise SystemExit("Stopped. Nothing was sent for this step.")


def record_path(network: str) -> Path:
    return Path("deploy") / f"{'local' if '127.0.0.1' in network else network}.json"


def load_record(network: str) -> dict:
    p = record_path(network)
    return json.loads(p.read_text()) if p.exists() else {}


def save_record(network: str, values: dict) -> dict:
    p = record_path(network)
    p.parent.mkdir(exist_ok=True)
    data = {**load_record(network), **values}
    p.write_text(json.dumps(data, indent=1))
    return data


def hotkey_address(wallet_name: str, hotkey: str) -> str | None:
    w = bt.Wallet(name=wallet_name, hotkey=hotkey)
    if w.hotkeypub_file.exists_on_device():
        return w.hotkeypub.ss58_address
    return w.hotkey.ss58_address if w.hotkey_file.exists_on_device() else None


# -- reading the chain ---------------------------------------------------------


def next_slot(s) -> int:
    """First block at which the network accepts another subnet registration."""
    newest = max((int(b) for _, b in s.query_map(S.NetworkRegisteredAt)), default=-10**9)
    return newest + int(s.query(S.NetworkRateLimit))


def subnet_of(s, owner_hotkey: str | None) -> int | None:
    """The subnet that this exact owner hotkey runs, so an older project is never touched."""
    if owner_hotkey is None:
        return None
    return next((int(k[0] if isinstance(k, (list, tuple)) else k) for k, hk in s.query_map(S.SubnetOwnerHotkey) if hk == owner_hotkey), None)


def facts(s, coldkey: str, hotkeys: dict[str, str | None]) -> dict:
    netuid = subnet_of(s, hotkeys[OWNER])
    f = {
        "block": s.block,
        "balance": s.balances.balance(coldkey),
        "netuid": netuid,
        "cost": s.subnets.subnet_registration_cost(),
        "slot_in_blocks": max(0, next_slot(s) - s.block),
        "started": False, "uids": {}, "validator_stake": 0.0, "permit": False,
    }
    if netuid is not None:
        neurons = {n.hotkey: n for n in s.subnets.metagraph(netuid)}
        f["started"] = s.query(S.FirstEmissionBlockNumber, [netuid]) is not None
        f["uids"] = {name: neurons[a].uid for name, a in hotkeys.items() if a in neurons}
        v = neurons.get(hotkeys[VALIDATOR])
        if v:
            f["validator_stake"], f["permit"] = v.alpha_stake.amount, bool(v.validator_permit)
    return f


def show(f: dict, network: str) -> None:
    wait = f["slot_in_blocks"]
    print(f"network {network}, block {f['block']}")
    print(f"balance            {f['balance']}")
    if f["netuid"] is None:
        print(f"subnet             not registered; costs {f['cost']} now, " + (f"next slot in about {wait * 12 // 60} min" if wait else "a slot is open"))
        return
    print(f"subnet             NetUID {f['netuid']}, emissions {'started' if f['started'] else 'not started'}")
    print("registered         " + (", ".join(f"{n} = UID {u}" for n, u in f["uids"].items()) or "none"))
    print(f"validator stake    {f['validator_stake']:.4f} alpha, permit {'yes' if f['permit'] else 'not yet (decided at the next epoch)'}")


# -- steps ---------------------------------------------------------------------


def make_hotkeys(wallet_name: str) -> dict[str, str]:
    out = {}
    for name in (OWNER, VALIDATOR, *MINERS):
        address = hotkey_address(wallet_name, name)
        if address is None:
            # throwaway testnet keys for unattended nodes; the coldkey holds the money
            w = bt.Wallet(name=wallet_name, hotkey=name).create_new_hotkey(use_password=False, overwrite=False, suppress=True)
            address = w.hotkey.ss58_address
            print(f"created hotkey {name}: {address}")
        out[name] = address
    return out


def register_neuron(s, wallet, netuid: int, hotkey: str, price: float) -> None:
    chain.send(s, bt.BurnedRegister(netuid=netuid, hotkey_ss58=hotkey, max_burn_tao=round(price * 1.1, 9)), wallet)


def up(a, wallet_of=lambda name, hotkey: bt.Wallet(name=name, hotkey=hotkey), register=register_neuron) -> dict:
    s = chain.connect(a.network)
    hotkeys = make_hotkeys(a.wallet) if not a.hotkeys else a.hotkeys
    owner = wallet_of(a.wallet, OWNER)
    coldkey = owner.coldkeypub.ss58_address
    see = lambda: facts(s, coldkey, hotkeys)
    f = see()
    show(f, a.network)

    if f["netuid"] is None:
        limit = a.max_cost
        if f["cost"].tao > limit:
            raise SystemExit(f"Registration costs {f['cost']}, above --max-cost {limit}.")
        ask(f"Register a NEW subnet for up to {limit} test TAO, as soon as a slot opens?")
        owner.coldkey  # ask for the password now, so the slot is not lost while typing
        while (wait := next_slot(s) - s.block) > 0:
            print(f"  waiting for the slot: {wait} blocks, about {wait * 12 // 60 + 1} min", flush=True)
            time.sleep(min(60, max(6, wait * 6)))
        cost = s.subnets.subnet_registration_cost()
        if cost.tao > limit:
            raise SystemExit(f"The cost rose to {cost}, above --max-cost {limit}. Nothing was sent.")
        try:
            chain.send(s, bt.RegisterSubnet(hotkey_ss58=hotkeys[OWNER]), owner)
        except Exception as e:
            raise SystemExit(f"Not registered: {e}\nSomeone may have taken the slot. Run `status`, then `up` again.") from e
        f = see()
        if f["netuid"] is None:
            raise SystemExit("Sent, but the subnet is not visible yet. Wait a minute, then run `up` again.")
        print(f"registered NetUID {f['netuid']}")
    netuid = f["netuid"]
    save_record(a.network, {"network": a.network, "netuid": netuid, "coldkey": coldkey, "hotkeys": hotkeys})

    if not f["started"]:
        ask(f"Start emissions on NetUID {netuid}? (only a transaction fee)")
        chain.send(s, bt.StartCall(netuid=netuid), owner)

    for name in (VALIDATOR, *MINERS):
        if name in f["uids"]:
            continue
        price = s.subnets.burn(netuid)
        ask(f"Register {name} on NetUID {netuid} for about {price}?")
        register(s, owner, netuid, hotkeys[name], price.tao)

    if f["validator_stake"] == 0:
        ask(f"Stake {a.stake} test TAO on the validator? A new pool is shallow, so the price will move a lot.")
        chain.send(s, bt.AddStake(hotkey_ss58=hotkeys[VALIDATOR], netuid=netuid, amount_tao=a.stake, slippage_protection=False), owner)

    f = see()
    show(f, a.network)
    missing = {VALIDATOR, *MINERS} - set(f["uids"])
    if missing:
        raise SystemExit(f"Still missing on chain: {', '.join(sorted(missing))}. Wait a minute, then run `up` again.")
    print("Ready. Next: python -m hwnet.deploy run --wallet " + a.wallet)
    return f


def make_miner_wallet(name: str):
    """A throwaway testnet wallet. It gets no password, and its mnemonic is not printed,
    because terminal output is easily pasted into a chat. The wallet file is the only copy."""
    w = bt.Wallet(name=name, hotkey=EXTRA_MINER)
    if not w.coldkeypub_file.exists_on_device():
        w.create_new_coldkey(use_password=False, overwrite=False, suppress=True)
        print(f"created wallet {name}: {w.coldkeypub.ss58_address} (testnet only, no password)")
    if hotkey_address(name, EXTRA_MINER) is None:
        w.create_new_hotkey(use_password=False, overwrite=False, suppress=True)
    return bt.Wallet(name=name, hotkey=EXTRA_MINER)


def add_miner(a, wallet_of=lambda name, hotkey: bt.Wallet(name=name, hotkey=hotkey), make=make_miner_wallet, register=register_neuron) -> None:
    """Register one more miner on a coldkey of its own.

    The chain burns the miner share of every hotkey on the subnet owner's coldkey,
    so the miners made by `up` never receive alpha. This one does.
    """
    rec = load_record(a.network)
    if not rec:
        raise SystemExit("Run `up` first.")
    if a.miner_wallet == a.wallet:
        raise SystemExit("--miner-wallet must be a different wallet: the chain does not pay miners on the subnet owner's coldkey.")
    known = rec.get("extra_miner")
    if known and known["wallet"] != a.miner_wallet:
        raise SystemExit(f"{EXTRA_MINER} already exists in wallet {known['wallet']}.")
    s, netuid = chain.connect(a.network), rec["netuid"]
    miner = make(a.miner_wallet)
    cold, hot = miner.coldkeypub.ss58_address, miner.hotkey.ss58_address
    if cold == rec["coldkey"]:
        raise SystemExit("This wallet has the subnet owner's coldkey; the chain would not pay it.")
    uid_of = lambda: next((n.uid for n in s.subnets.metagraph(netuid) if n.hotkey == hot), None)
    if uid_of() is None:
        price = s.subnets.burn(netuid).tao
        need, budget = price * 1.1 + 0.05, round(price * 1.1 + 0.1, 4)  # the rest covers transaction fees
        if s.balances.balance(cold).tao < need:
            ask(f"Send {budget} test TAO from {a.wallet} to {a.miner_wallet} ({cold})?")
            chain.send(s, bt.Transfer(dest_ss58=cold, amount_tao=budget), wallet_of(a.wallet, OWNER))
        ask(f"Register {EXTRA_MINER} on NetUID {netuid} for about {price} test TAO, paid by {a.miner_wallet}?")
        register(s, miner, netuid, hot, price)
        if uid_of() is None:
            raise SystemExit("Sent, but the miner is not visible yet. Wait a minute, then run the same command again.")
    save_record(a.network, {"extra_miner": {"wallet": a.miner_wallet, "hotkey": hot}})
    print(f"{EXTRA_MINER} is UID {uid_of()}. Now restart `run`: press Ctrl+C in its window, then start it again.")


def status(a) -> None:
    hotkeys = {n: hotkey_address(a.wallet, n) for n in (OWNER, VALIDATOR, *MINERS)}
    if extra := load_record(a.network).get("extra_miner"):
        hotkeys[EXTRA_MINER] = extra["hotkey"]
    cold = a.coldkey or bt.Wallet(name=a.wallet).coldkeypub.ss58_address
    show(facts(chain.connect(a.network), cold, hotkeys), a.network)


def run(a, keys=None) -> int:
    """Miners listen on 127.0.0.1 only; the validators are told where they are.

    The owner's hotkey validates too. The chain settles rewards by stake majority,
    and an owner hotkey that holds most of the stake but never sets weights blocks
    consensus: every incentive stays zero. Each validator keeps its own secret and
    its own exams.
    """
    rec = load_record(a.network)
    if not rec:
        raise SystemExit("Run `up` first.")
    if MOVED.exists():
        raise SystemExit(f"The nodes already run on the server {MOVED.read_text().strip()}. Two copies would spoil each other's rounds.\n"
                         "To bring them back here: bash scripts/cloud.sh back <server IP>")
    base = [sys.executable, "-m", "hwnet.cli"]
    common = ["--network", a.network, "--netuid", str(rec["netuid"])]
    solvers, addresses, wallets = dict(MINERS), dict(rec["hotkeys"]), {}
    if extra := rec.get("extra_miner"):
        solvers[EXTRA_MINER], addresses[EXTRA_MINER], wallets[EXTRA_MINER] = EXTRA_SOLVER, extra["hotkey"], extra["wallet"]
    keys = keys or (lambda name: ["--wallet", wallets.get(name, a.wallet), "--hotkey", name])
    logs = Path("logs")
    logs.mkdir(exist_ok=True)
    miners, validators, urls = [], [], []
    try:
        for i, (name, solver) in enumerate(solvers.items()):
            port = FIRST_PORT + i
            log = open(logs / f"{name}.log", "a")
            miners.append(subprocess.Popen(
                [*base, "miner", *common, *keys(name), "--solver", solver, "--host", "127.0.0.1", "--port", str(port),
                 "--validator", rec["hotkeys"][VALIDATOR], "--validator", rec["hotkeys"][OWNER]], stdout=log, stderr=log))
            urls += ["--miner-url", f"{addresses[name]}=http://127.0.0.1:{port}"]
        time.sleep(3)
        if any(m.poll() is not None for m in miners):
            raise SystemExit("A miner did not start; see logs/.")
        state = f"state/{record_path(a.network).stem}-{rec['netuid']}"
        for name, folder in ((VALIDATOR, state), (OWNER, f"{state}-owner")):
            validators.append(subprocess.Popen(
                [*base, "validator", *common, *keys(name), "--label", name, "--state", folder, "--bootstrap", *urls, *(["--once"] if a.once else [])]))
        if a.once:
            return max(v.wait() for v in validators)
        # none of these should ever end; stop everything if one does, so a supervisor can restart the set
        while all(p.poll() is None for p in (*validators, *miners)):
            time.sleep(2)
        print("A node stopped; see logs/. Stopping the others.", flush=True)
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for p in (*validators, *miners):
            p.terminate()


def pack(a) -> list[str]:
    """Bundle what `run` needs on another machine: the node hotkeys, public addresses and round state.

    Files are picked by name, never by folder, so a coldkey cannot slip in. The
    nodes sign with hotkeys only; moving money still takes the coldkey, which stays here.
    """
    rec = load_record(a.network)
    if not rec:
        raise SystemExit("Run `up` first.")
    nodes = [(a.wallet, name, address) for name, address in rec["hotkeys"].items()]
    if extra := rec.get("extra_miner"):
        nodes.append((extra["wallet"], EXTRA_MINER, extra["hotkey"]))
    files = {f"deploy/{record_path(a.network).name}": record_path(a.network)}
    for wallet_name, name, address in nodes:
        w = bt.Wallet(name=wallet_name, hotkey=name)
        if not w.hotkey_file.exists_on_device() or w.hotkey.ss58_address != address:
            raise SystemExit(f"The key file of {name} in wallet {wallet_name} is missing or is not the registered one.")
        for f in (w.coldkeypub_file, w.hotkey_file, w.hotkeypub_file):
            if f.exists_on_device():
                path = Path(f.path)
                inner = path.name if f is w.coldkeypub_file else f"hotkeys/{path.name}"
                files[f".bittensor/wallets/{wallet_name}/{inner}"] = path
    state = f"{record_path(a.network).stem}-{rec['netuid']}"
    for folder in (state, f"{state}-owner"):
        for path in sorted(Path("state", folder).glob("*.json")):
            files[f"state/{folder}/{path.name}"] = path
    out = Path(a.out)
    out.touch(mode=0o600)
    out.chmod(0o600)
    with tarfile.open(out, "w") as tar:
        for name, path in files.items():
            info = tarfile.TarInfo(name)  # name, size, mode and time only: no user name from this computer
            info.size, info.mode, info.mtime = path.stat().st_size, 0o600, int(path.stat().st_mtime)
            with path.open("rb") as f:
                tar.addfile(info, f)
    print(f"For the server: hotkeys {', '.join(name for _, name, _ in nodes)}; public addresses; "
          f"round state ({sum(n.startswith('state/') for n in files)} files).")
    print("Not included: any coldkey, its password or its recovery phrase.")
    return list(files)


def proof(a) -> dict:
    """Weights and incentives as the chain has them, saved as public evidence."""
    rec = load_record(a.network)
    if not rec:
        raise SystemExit("Run `up` first.")
    s, n = chain.connect(a.network), rec["netuid"]
    names = {v: k for k, v in rec["hotkeys"].items()}
    if extra := rec.get("extra_miner"):
        names[extra["hotkey"]] = EXTRA_MINER
    neurons = list(s.subnets.metagraph(n))
    rows = [{"uid": x.uid, "hotkey": x.hotkey, "role": names.get(x.hotkey, "other"), "permit": bool(x.validator_permit), "incentive": float(x.incentive), "dividends": float(x.dividends), "alpha_stake": float(x.alpha_stake.amount)} for x in neurons]
    weights = [w if isinstance(w, dict) else getattr(w, "__dict__", str(w)) for w in _weight_rows(s, n)]
    # the chain burns the miner share of every hotkey that belongs to the subnet owner's coldkey
    burned = (s.query(S.MinerBurned, [n]) or {}).get("bits", 0) / 2**32
    out = {"network": a.network, "netuid": n, "block": s.block, "miner_emission_burned": burned, "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "weights": weights, "neurons": rows}
    Path("deploy").mkdir(exist_ok=True)
    path = Path("deploy") / f"proof-{n}-{out['block']}.json"
    path.write_text(json.dumps(out, indent=1, default=str))
    for r in rows:
        print(f"UID {r['uid']} {r['role']:13} incentive {r['incentive']:.4f}  alpha {r['alpha_stake']:.2f}  permit {r['permit']}")
    print(f"miner emission burned by the chain: {burned:.0%}")
    print(f"weights on chain: {weights or 'none yet; with commit-reveal they appear about one tempo (72 min) after the commit'}")
    print(f"saved {path}")
    return out


def _weight_rows(s, netuid: int) -> list:
    got = s.weights.weights(netuid)
    return [{"validator_uid": k, "weights": v} for k, v in got.items() if v] if isinstance(got, dict) else list(got)


def main() -> None:
    p = argparse.ArgumentParser(prog="hwnet.deploy")
    sub = p.add_subparsers(required=True)
    for name, fn in (("status", status), ("up", up), ("run", run), ("proof", proof), ("add-miner", add_miner), ("pack", pack)):
        c = sub.add_parser(name)
        c.set_defaults(fn=fn, hotkeys=None)
        c.add_argument("--network", default="test")
        if name != "proof":
            c.add_argument("--wallet", required=True, help="coldkey wallet name, for example my-wallet")
        if name == "status":
            c.add_argument("--coldkey", help="public address, if the wallet is on another computer")
        if name == "up":
            c.add_argument("--max-cost", type=float, default=1.5, help="most test TAO to pay for the subnet")
            c.add_argument("--stake", type=float, default=10.0, help="test TAO to stake on the validator")
        if name == "add-miner":
            c.add_argument("--miner-wallet", required=True, help="another wallet name; created if it does not exist")
        if name == "pack":
            c.add_argument("--out", required=True, help="tar file to write; delete it after use, it holds hotkeys")
        if name == "run":
            c.add_argument("--once", action="store_true", help="one round, then stop")
    a = p.parse_args()
    if a.network not in ("test", "local") and "127.0.0.1" not in a.network:
        raise SystemExit("Only testnet and local chains are supported.")
    a.fn(a)


if __name__ == "__main__":
    main()
