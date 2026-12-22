import asyncio
import copy
import socket
import threading
import time

import httpx
import pytest
import uvicorn
from bittensor.sp_core import Keypair

from hwnet.audit import audit
from hwnet.config import Params
from hwnet.diagnosis import canonical
from hwnet.miner import PATH, HumanDesk, create_app
from hwnet.solvers import Expert, Guesser, Novice
from hwnet.validator import Validator, commitment

P = Params(tasks_per_round=6, task_deadline=10, request_timeout=2)
VALIDATOR = Keypair.create_from_uri("//Validator//hot")


class Broken:
    def next_action(self, task, history):
        raise RuntimeError("bench on fire")


class Greedy:
    """Measures forever."""

    def next_action(self, task, history):
        return {"action": "measure", "kind": "voltage", "target": "VIN"}


def serve(app):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="critical"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.01)
    return f"http://127.0.0.1:{port}"


@pytest.fixture(scope="module")
def miners():
    out = []
    for i, solver in enumerate([Expert(), Novice(1), Guesser(1), Broken(), Greedy()], start=1):
        k = Keypair.create_from_uri(f"//M{i}")
        out.append({"uid": i, "hotkey": k.ss58_address, "url": serve(create_app(k, solver, {VALIDATOR.ss58_address}))})
    out.append({"uid": 6, "hotkey": Keypair.create_from_uri("//Offline").ss58_address, "url": "http://127.0.0.1:1"})
    return out


@pytest.fixture(scope="module")
def reports(miners, tmp_path_factory):
    v = Validator(VALIDATOR, tmp_path_factory.mktemp("v"), P)
    run = lambda n: asyncio.run(v.run_round(
        netuid=1, owner_uid=0, block={"number": n, "hash": f"0x{n:064x}"}, miners=miners, builds={miners[0]["hotkey"]: 0.9}))
    return run(10), run(20)


def test_round_ranks_miners_and_survives_bad_ones(reports):
    ema = {r["uid"]: r["ema"] for r in reports[0]["miners"]}
    assert ema[1] > 0.9 and ema[1] > ema[2] and ema[3] < 0.6
    assert ema[4] == ema[5] == ema[6] == 0
    errors = {r["uid"]: r["exam"][0]["error"] for r in reports[0]["miners"]}
    assert "budget" in errors[5] and "500" in errors[4] and "Connect" in errors[6]
    assert reports[0]["weights"] == {"1": pytest.approx(0.4), "0": pytest.approx(0.6)}


def test_honest_reports_pass_the_audit(reports):
    first, second = reports
    assert audit(first) == [] and audit(second, previous=first) == []


def forge(report, change):
    """The validator rewrites its own report and signs it again."""
    r = copy.deepcopy(report)
    change(r)
    r.pop("signature")
    r["signature"] = VALIDATOR.sign(canonical(r)).hex()
    return r


def raise_score(r):
    r["miners"][2]["exam"][0]["score"] = 1.0


def give_answer(r):
    r["miners"][5]["exam"][0].update(answer={"part": "R1", "fault": "open", "signature": "00"}, score=1.0)


def bend_reading(r):
    next(e for e in r["miners"][0]["exam"] if e["history"])["history"][0]["reading"] = 9.9


def swap_secret(r):
    r["secret"] = "11" * 32
    r["commitment"] = commitment(bytes.fromhex(r["secret"]))


@pytest.mark.parametrize("change,expect", [
    (raise_score, "should be"), (give_answer, "did not sign"), (bend_reading, "reading was altered"),
    (swap_secret, "not the one committed"), (lambda r: r["weights"].update({"3": 0.5}), "weights do not follow"),
    (lambda r: r["miners"][1].update(ema_before=1.0), "average does not continue"),
])
def test_audit_catches_a_dishonest_validator(reports, change, expect):
    problems = audit(forge(reports[1], change), previous=reports[0])
    assert any(expect in p for p in problems), problems


def test_strangers_and_unsigned_calls_are_refused(miners):
    import bittensor as bt

    url, body = miners[0]["url"], canonical({"task": {"task_id": "x"}, "history": []})
    assert httpx.post(url + PATH, content=body, trust_env=False).status_code == 401
    h = bt.http_auth.sign(Keypair.create_from_uri("//Stranger"), method="POST", path=PATH, body=body, receiver_ss58=miners[0]["hotkey"])
    assert httpx.post(url + PATH, content=body, headers=h, trust_env=False).status_code == 403


def test_state_survives_a_restart(tmp_path):
    a = Validator(VALIDATOR, tmp_path, P)
    assert Validator(VALIDATOR, tmp_path, P).next_commitment == a.next_commitment
    assert (tmp_path / "state.json").stat().st_mode & 0o777 == 0o600


def test_a_person_can_answer_at_their_own_pace():
    desk = HumanDesk()
    task = {"task_id": "t"}
    assert desk.next_action(task, []) == {"action": "wait"}
    assert [p["task"] for p in desk.pending()] == [task]
    desk.act("t", {"action": "measure", "kind": "voltage", "target": "V5"})
    assert desk.next_action(task, [])["action"] == "measure"
    assert desk.next_action(task, [{"kind": "voltage", "target": "V5", "reading": 5}]) == {"action": "wait"}
