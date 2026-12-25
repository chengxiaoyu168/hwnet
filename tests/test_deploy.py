import argparse
import builtins
import json
import tarfile
import types

import bittensor as bt
import pytest

from hwnet import chain, deploy

HOTKEYS = {n: f"addr-{n}" for n in (deploy.OWNER, deploy.VALIDATOR, *deploy.MINERS)}
WALLET = types.SimpleNamespace(coldkey="secret", coldkeypub=types.SimpleNamespace(ss58_address="cold"))


class FakeChain:
    """Just enough state for `up`. An older subnet of the same coldkey is always present."""

    def __init__(self, cost=1.0):
        self.block, self.cost, self.started, self.sent = 10_000, cost, False, []
        self.owners, self.neurons = {712: "addr-old-project"}, {}
        self.subnets = types.SimpleNamespace(
            subnet_registration_cost=lambda: bt.Balance.from_tao(self.cost), burn=lambda n: bt.Balance.from_tao(0.5),
            metagraph=lambda n: list(self.neurons.values()))
        self.balances = types.SimpleNamespace(balance=lambda a: bt.Balance.from_tao(98))

    def query_map(self, item):
        return list(self.owners.items()) if item is deploy.S.SubnetOwnerHotkey else [(712, 5)]

    def query(self, item, params=None):
        return 720 if item is deploy.S.NetworkRateLimit else (1 if self.started else None)

    def add(self, hotkey):
        self.neurons[hotkey] = types.SimpleNamespace(uid=len(self.neurons), hotkey=hotkey, alpha_stake=bt.Balance.from_tao(0), validator_permit=False)

    def send(self, _s, intent, _wallet):
        self.sent.append(intent)
        kind = type(intent).__name__
        if kind == "RegisterSubnet":
            self.owners[760] = intent.hotkey_ss58
            self.add(intent.hotkey_ss58)
        elif kind == "StartCall":
            self.started = True
        elif kind == "BurnedRegister":
            self.add(intent.hotkey_ss58)
        elif kind == "AddStake":
            self.neurons[intent.hotkey_ss58].alpha_stake = bt.Balance.from_tao(9)


@pytest.fixture
def go(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    def run(fake, answer="y"):
        monkeypatch.setattr(chain, "connect", lambda n: fake)
        monkeypatch.setattr(chain, "send", fake.send)
        monkeypatch.setattr(builtins, "input", lambda q: answer)
        a = argparse.Namespace(network="test", wallet="w", hotkeys=HOTKEYS, max_cost=1.5, stake=10.0)
        return deploy.up(a, lambda n, h: WALLET)

    return run


def test_up_registers_a_new_subnet_and_never_pays_twice(go):
    fake = FakeChain()
    assert go(fake)["netuid"] == 760  # not the coldkey's older 712
    assert [type(i).__name__ for i in fake.sent] == ["RegisterSubnet", "StartCall", *["BurnedRegister"] * 4, "AddStake"]
    assert all(getattr(i, "netuid", 760) == 760 for i in fake.sent)
    go(fake)
    assert len(fake.sent) == 7


def test_nothing_is_sent_without_a_yes_or_above_the_limit(go):
    fake = FakeChain()
    with pytest.raises(SystemExit):
        go(fake, answer="")
    dear = FakeChain(cost=3.0)
    with pytest.raises(SystemExit, match="above --max-cost"):
        go(dear)
    assert not fake.sent and not dear.sent


def test_mainnet_is_refused():
    for name in ("finney", "wss://entrypoint-finney.opentensor.ai:443"):
        with pytest.raises(ValueError):
            chain.connect(name)


@pytest.mark.parametrize("cafile,folder,uses_certifi", [(None, None, True), (None, "empty", True), ("/etc/ssl/cert.pem", None, False), (None, "full", False)])
def test_certifi_steps_in_only_when_the_system_has_no_certificates(monkeypatch, tmp_path, cafile, folder, uses_certifi):
    if folder == "full":
        (tmp_path / "root.pem").touch()
    capath = str(tmp_path) if folder else None
    monkeypatch.setenv("SSL_CERT_FILE", "x")  # so monkeypatch restores it afterwards
    monkeypatch.delenv("SSL_CERT_FILE")
    monkeypatch.setattr(chain.ssl, "get_default_verify_paths", lambda: types.SimpleNamespace(cafile=cafile, capath=capath))
    chain.ensure_certificates()
    assert ("SSL_CERT_FILE" in chain.os.environ) is uses_certifi


def test_extra_miner_needs_its_own_coldkey_and_is_paid_for_once(go, monkeypatch):
    fake = FakeChain()
    go(fake)
    sent = len(fake.sent)
    fake.balances.balance = lambda a: bt.Balance.from_tao(0)
    miner = types.SimpleNamespace(coldkeypub=types.SimpleNamespace(ss58_address="other"), hotkey=types.SimpleNamespace(ss58_address="extra"))
    call = lambda name, w=miner: deploy.add_miner(argparse.Namespace(network="test", wallet="w", miner_wallet=name), lambda n, h: WALLET, lambda n: w)
    with pytest.raises(SystemExit):
        call("w")
    with pytest.raises(SystemExit):  # another name for the same coldkey
        call("alias", types.SimpleNamespace(coldkeypub=WALLET.coldkeypub, hotkey=miner.hotkey))
    assert len(fake.sent) == sent
    call("m")
    call("m")
    assert [type(i).__name__ for i in fake.sent[sent:]] == ["Transfer", "BurnedRegister"]
    assert deploy.load_record("test")["extra_miner"] == {"wallet": "m", "hotkey": "extra"}


@pytest.fixture
def packed(monkeypatch, tmp_path):
    """Two wallets with coldkeys on disk, a record and some round state, as on the user's computer."""
    monkeypatch.chdir(tmp_path)
    real = bt.Wallet
    wallet = lambda name, hotkey: real(name=name, hotkey=hotkey, path=str(tmp_path / "wallets"))
    addresses = {}
    for name, hotkeys in (("w", HOTKEYS), ("m", [deploy.EXTRA_MINER])):
        wallet(name, "any").create_new_coldkey(use_password=False, suppress=True)
        for h in hotkeys:
            addresses[h] = wallet(name, h).create_new_hotkey(use_password=False, suppress=True).hotkey.ss58_address
    wallet("w", "older-project").create_new_hotkey(use_password=False, suppress=True)
    extra = addresses.pop(deploy.EXTRA_MINER)
    deploy.save_record("test", {"netuid": 760, "coldkey": "cold", "hotkeys": addresses, "extra_miner": {"wallet": "m", "hotkey": extra}})
    for folder in ("test-760", "test-760-owner", "test-712"):
        (tmp_path / "state" / folder).mkdir(parents=True)
        (tmp_path / "state" / folder / "state.json").write_text("{}")
    monkeypatch.setattr(deploy.bt, "Wallet", lambda name, hotkey: wallet(name, hotkey))
    return tmp_path


def test_pack_takes_the_nodes_and_leaves_every_coldkey(packed):
    out = packed / "nodes.tar"
    deploy.pack(argparse.Namespace(network="test", wallet="w", out=str(out)))
    assert out.stat().st_mode & 0o777 == 0o600
    with tarfile.open(out) as tar:
        files = {m.name: tar.extractfile(m).read() for m in tar}
    keys = {n.split("wallets/")[1] for n in files if "wallets/" in n and not n.endswith("pub.txt")}
    assert keys == {f"w/hotkeys/{h}" for h in HOTKEYS} | {f"m/hotkeys/{deploy.EXTRA_MINER}"}
    assert {n for n in files if n.startswith("state/")} == {"state/test-760/state.json", "state/test-760-owner/state.json"}
    for name in ("w", "m"):
        secret = json.loads((packed / "wallets" / name / "coldkey").read_text())["secretPhrase"].encode()
        assert not any(secret in data for data in files.values())


def test_pack_refuses_a_key_that_is_not_the_registered_one(packed):
    rec = deploy.load_record("test")
    deploy.save_record("test", {"hotkeys": {**rec["hotkeys"], deploy.OWNER: "someone else"}})
    with pytest.raises(SystemExit, match=deploy.OWNER):
        deploy.pack(argparse.Namespace(network="test", wallet="w", out=str(packed / "nodes.tar")))


def test_run_refuses_while_a_server_has_the_nodes(packed):
    deploy.MOVED.write_text("203.0.113.7\n")
    with pytest.raises(SystemExit, match="203.0.113.7"):
        deploy.run(argparse.Namespace(network="test", wallet="w", once=False))
