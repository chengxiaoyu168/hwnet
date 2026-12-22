"""Recheck a validator's report without trusting the validator.

Regenerates every board from the revealed secret, replays every reading,
regrades every answer, and recomputes the averages and the weights.
"""

from __future__ import annotations

from .config import Params
from .diagnosis import Measurement, derive_seed, generate, grade
from .miner import transcript_body
from .receipts import Burn, Receipt, accept_receipts, signed_by
from .validator import commitment, weights_from


def audit(
    report: dict,
    previous: dict | None = None,
    *,
    chain_burns: dict[str, Burn] | None = None,
    chain_block_hash: str | None = None,
    chain_commitment: tuple[str, int] | None = None,
) -> list[str]:
    """Problems found; an empty list means the report checks out.

    ``previous``: the validator's prior report. It proves the secret was fixed
    before this round's block existed, and that the averages carry over.
    The ``chain_*`` values are what the auditor read from a node themselves:
    the burns the report names, the round's block hash, and the validator's
    on-chain commitment with the block it was made in.
    """
    problems: list[str] = []
    params = Params(**report["params"])
    unsigned = {k: v for k, v in report.items() if k != "signature"}
    if not signed_by(report["validator"], unsigned, report.get("signature")):
        problems.append("report signature does not verify")
    secret = bytes.fromhex(report["secret"])
    if commitment(secret) != report["commitment"]:
        problems.append("secret does not match its commitment")
    if previous:
        if previous["next_commitment"] != report["commitment"]:
            problems.append("secret was not the one committed in the previous report")
        if previous["block"]["number"] >= report["block"]["number"]:
            problems.append("round did not use a later block")
        carried = {r["hotkey"]: r["ema"] for r in previous["miners"]}
        for r in report["miners"]:
            if r["hotkey"] in carried and r["ema_before"] != carried[r["hotkey"]]:
                problems.append(f"uid {r['uid']}: average does not continue from the previous report")

    if chain_block_hash is not None and chain_block_hash != report["block"]["hash"]:
        problems.append("block hash is not the one on chain")
    if chain_commitment is not None:
        value, made_in = chain_commitment
        if value != report["commitment"] or made_in >= report["block"]["number"]:
            problems.append("secret was not committed on chain before the round's block")

    for r in report["miners"]:
        if len(r["exam"]) != params.tasks_per_round:
            problems.append(f"uid {r['uid']}: wrong number of tasks")
        for i, e in enumerate(r["exam"]):
            where = f"uid {r['uid']} task {i}"
            task = generate(derive_seed(secret, report["block"]["hash"], r["hotkey"], i))
            if task.task_id != e["task_id"]:
                problems.append(f"{where}: not the task the secret produces")
                continue
            if any(task.measure(Measurement(h["kind"], h["target"])) != h["reading"] for h in e["history"]):
                problems.append(f"{where}: a reading was altered")
            expected = 0.0
            if e["answer"] is not None:
                if not signed_by(r["hotkey"], transcript_body(task.task_id, e["history"], e["answer"]), e["answer"].get("signature")):
                    problems.append(f"{where}: miner did not sign this answer")
                expected = grade(task, e["answer"], len(e["history"]))
            if abs(expected - e["score"]) > 1e-9:
                problems.append(f"{where}: graded {e['score']}, should be {expected}")
        mean = sum(e["score"] for e in r["exam"]) / len(r["exam"])
        ema = mean if r["ema_before"] is None else (1 - params.ema_alpha) * r["ema_before"] + params.ema_alpha * mean
        if abs(ema - r["ema"]) > 1e-9:
            problems.append(f"uid {r['uid']}: average is wrong")
    receipts = [Receipt(**{k: v for k, v in o.items() if k != "burn"}) for o in report["orders"]]
    burns = {o["burn_ref"]: Burn(**o["burn"]) for o in report["orders"]}
    if chain_burns is not None and any(chain_burns.get(ref) != b for ref, b in burns.items()):
        problems.append("a burn does not match the chain")
    window = params.order_window_tempos * report["tempo"]
    _, rejected = accept_receipts(receipts, burns, report["netuid"], block=report["block"]["number"], window=window)
    problems += [f"order receipt should not count: {reason}" for reason in rejected.values()]
    recomputed = weights_from(report, params)
    published = {int(u): w for u, w in report["weights"].items()}
    if set(recomputed) != set(published) or any(abs(recomputed[u] - published[u]) > 1e-9 for u in recomputed):
        problems.append("weights do not follow from the evidence")
    return problems
