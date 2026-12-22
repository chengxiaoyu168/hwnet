"""Miner node: a small signed HTTP service in front of an engineer (or a solver).

The validator drives each exam one step at a time. Every reply is one action:
take a measurement, answer, or "wait" while a person is still thinking.
"""

from __future__ import annotations

import json
import threading

import bittensor as bt
from bittensor.sp_core import CRYPTO_SR25519
from fastapi import FastAPI, HTTPException, Request

from .diagnosis import canonical, digest

PATH = "/v1/diagnose"


def transcript_body(task_id: str, history: list[dict], answer: dict) -> dict:
    """What a miner signs with its answer: the readings it saw, bound to the answer."""
    return {"task_id": task_id, "history": digest(history), "part": answer.get("part"), "fault": answer.get("fault")}


class HumanDesk:
    """Holds open tasks for a person; a web page or terminal posts their next action."""

    def __init__(self):
        self._lock = threading.Lock()
        self._open: dict[str, dict] = {}
        self._next: dict[tuple[str, int], dict] = {}

    def next_action(self, task: dict, history: list[dict]) -> dict:
        with self._lock:
            self._open[task["task_id"]] = {"task": task, "history": history}
            return self._next.get((task["task_id"], len(history)), {"action": "wait"})

    def pending(self) -> list[dict]:
        with self._lock:
            return list(self._open.values())

    def act(self, task_id: str, action: dict) -> None:
        with self._lock:
            step = len(self._open[task_id]["history"])
            self._next[task_id, step] = action
            if action.get("action") == "answer":
                self._open.pop(task_id)


def create_app(keypair, solver, validators: set[str] | None = None) -> FastAPI:
    """``validators``: hotkeys allowed to examine this miner; None accepts any signed caller."""
    app = FastAPI(title="hwnet miner")
    asked: dict[str, list[dict]] = {}

    @app.get("/health")
    def health():
        return {"hotkey": keypair.ss58_address, "ok": True}

    @app.post(PATH)
    async def diagnose(request: Request):
        raw = await request.body()
        try:
            caller = bt.http_auth.verify(
                request.headers, raw, method="POST", path=PATH,
                self_hotkey_ss58=keypair.ss58_address, expected_crypto_type=CRYPTO_SR25519,
            )
        except bt.http_auth.AuthError as e:
            raise HTTPException(401, str(e))
        if validators is not None and caller.hotkey_ss58 not in validators:
            raise HTTPException(403, "not a permitted validator")
        msg = json.loads(raw)
        task, history = msg["task"], msg["history"]
        key = f"{caller.hotkey_ss58}:{task['task_id']}"
        mine = asked.setdefault(key, [])
        # refuse a history with measurements this miner never asked for
        if [{k: h[k] for k in ("kind", "target")} for h in history] != mine:
            raise HTTPException(409, "history does not match my measurements")
        action = solver.next_action(task, history)
        if action["action"] == "measure":
            mine.append({"kind": action["kind"], "target": action["target"]})
        elif action["action"] == "answer":
            asked.pop(key, None)
            body = transcript_body(task["task_id"], history, action)
            action = {**action, "signature": keypair.sign(canonical(body)).hex()}
        return action

    return app
