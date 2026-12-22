"""Validator: run exams, combine the evidence, publish a report anyone can recheck."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import secrets
import time
from dataclasses import asdict
from pathlib import Path

import bittensor as bt
import httpx

from .config import Params
from .diagnosis import BUDGET, Measurement, Task, canonical, derive_seed, generate, grade
from .miner import PATH, transcript_body
from .receipts import Burn, Receipt, accept_receipts, signed_by
from .rewards import build_weights


def commitment(secret: bytes) -> str:
    return hashlib.sha256(b"hwnet/commit|" + secret).hexdigest()


async def examine(client: httpx.AsyncClient, keypair, miner: dict, task: Task, params: Params) -> dict:
    """Walk one miner through one task. Any protocol failure scores zero, with the reason kept."""
    public, history = task.public(), []
    deadline = time.monotonic() + params.task_deadline
    record = {"task_id": task.task_id, "history": history, "answer": None, "score": 0.0, "error": None}
    try:
        while True:
            if time.monotonic() > deadline:
                raise TimeoutError("task deadline passed")
            body = canonical({"task": public, "history": history})
            headers = bt.http_auth.sign(keypair, method="POST", path=PATH, body=body, receiver_ss58=miner["hotkey"])
            reply = await client.post(miner["url"] + PATH, content=body, headers=headers, timeout=params.request_timeout)
            reply.raise_for_status()
            action = reply.json()
            if action["action"] == "wait":
                await asyncio.sleep(1.0)
            elif action["action"] == "measure":
                if len(history) >= BUDGET:
                    raise ValueError("measurement budget exceeded")
                m = Measurement(str(action["kind"]), str(action["target"]))
                history.append({"kind": m.kind, "target": m.target, "reading": task.measure(m)})
            elif action["action"] == "answer":
                answer = {k: action.get(k) for k in ("part", "fault", "signature")}
                if not signed_by(miner["hotkey"], transcript_body(task.task_id, history, answer), answer["signature"]):
                    raise ValueError("answer signature does not verify")
                record["answer"] = answer
                record["score"] = grade(task, answer, len(history))
                return record
            else:
                raise ValueError(f"unknown action {action['action']!r}")
    except Exception as e:  # a miner must never be able to stop the round
        record["error"] = f"{type(e).__name__}: {e}"[:200]
        return record


class Validator:
    """Holds the state that outlives a round: skill averages and the next secret."""

    def __init__(self, keypair, state_dir: str | Path, params: Params = Params()):
        self.keypair, self.params = keypair, params
        self.dir = Path(state_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self._file = self.dir / "state.json"
        if self._file.exists():
            self.state = json.loads(self._file.read_text())
        else:
            self.state = {"round": 0, "secret": secrets.token_hex(32), "ema": {}}
            self._save()

    def _save(self) -> None:
        tmp = self._file.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # holds the unrevealed secret
        with os.fdopen(fd, "w") as f:
            json.dump(self.state, f)
        tmp.replace(self._file)

    @property
    def next_commitment(self) -> str:
        """Publish this before the block whose hash seeds the round."""
        return commitment(bytes.fromhex(self.state["secret"]))

    async def run_round(
        self,
        *,
        netuid: int,
        owner_uid: int,
        block: dict,
        miners: list[dict],
        builds: dict[str, float] | None = None,
        receipts: list[Receipt] = (),
        burns: dict[str, Burn] | None = None,
        tempo: int = 360,
        tempo_miner_alpha_rao: int = 0,
    ) -> dict:
        """``miners``: [{uid, hotkey, url}]. ``builds``: hotkey -> still-valid standard-build score."""
        p, secret = self.params, bytes.fromhex(self.state["secret"])
        async with httpx.AsyncClient(trust_env=False) as client:

            async def one(miner: dict) -> list[dict]:
                tasks = [generate(derive_seed(secret, block["hash"], miner["hotkey"], i)) for i in range(p.tasks_per_round)]
                return list(await asyncio.gather(*(examine(client, self.keypair, miner, t, p) for t in tasks)))

            exams = await asyncio.gather(*(one(m) for m in miners))

        ema_before = {m["hotkey"]: self.state["ema"].get(m["hotkey"]) for m in miners}
        rows = []
        for m, exam in zip(miners, exams):
            mean = sum(e["score"] for e in exam) / len(exam)
            before = ema_before[m["hotkey"]]
            ema = mean if before is None else (1 - p.ema_alpha) * before + p.ema_alpha * mean
            self.state["ema"][m["hotkey"]] = ema
            rows.append({"uid": m["uid"], "hotkey": m["hotkey"], "exam": exam, "round_score": mean, "ema_before": before, "ema": ema})

        good, rejected = accept_receipts(list(receipts), burns or {}, netuid, block=block["number"], window=p.order_window_tempos * tempo)
        report = {
            "version": 1,
            "round": self.state["round"],
            "netuid": netuid,
            "owner_uid": owner_uid,
            "block": block,
            "validator": self.keypair.ss58_address,
            "params": asdict(p),
            "commitment": commitment(secret),
            "secret": secret.hex(),
            "miners": rows,
            "builds": builds or {},
            "orders": [{**r.body(), "signatures": r.signatures, "burn": asdict(b)} for r, b in good],
            "rejected_receipts": rejected,
            "tempo": tempo,
            "tempo_miner_alpha_rao": tempo_miner_alpha_rao,
        }
        report["weights"] = {str(u): w for u, w in weights_from(report, p).items()}
        self.state["round"] += 1
        self.state["secret"] = secrets.token_hex(32)
        report["next_commitment"] = self.next_commitment
        report["signature"] = self.keypair.sign(canonical(report)).hex()
        self._save()
        (self.dir / f"report-{report['round']:05d}.json").write_text(json.dumps(report, indent=1, ensure_ascii=False))
        return report


def weights_from(report: dict, params: Params) -> dict[int, float]:
    uid = {r["hotkey"]: r["uid"] for r in report["miners"]}
    return build_weights(
        owner_uid=report["owner_uid"],
        diagnosis={r["uid"]: r["ema"] for r in report["miners"]},
        builds={uid[h]: s for h, s in report["builds"].items() if h in uid},
        orders=[(uid[o["miner"]], o["quality"], o["burn"]["alpha_rao"]) for o in report["orders"] if o["miner"] in uid],
        tempo_miner_alpha_rao=report["tempo_miner_alpha_rao"],
        params=params,
    )
