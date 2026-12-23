"""The exam as a person takes it on the trial page, and a reader for the replies people send back.

    python -m web.trial reply.txt [more.txt ...]

The boards, readings and grades come from hwnet/diagnosis.py, the code the validators run. A reply
carries seeds, readings taken and answers, never a score: the scores printed here are recomputed.
The seed is made in the visitor's browser, so a reply shows what they did, not that nobody helped.
"""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

from hwnet.diagnosis import BUDGET, Measurement, generate, grade

KINDS = {"v": "voltage", "r": "resistance", "d": "diode"}
CODE = re.compile(r"hwnet-trial-1:([\w-]+)")


def replay(seed: str, measured=(), answer=None) -> dict:
    """One board as far as the visitor has got. The fault is only told with an answer."""
    task = generate(bytes.fromhex(seed))
    if len(measured) > BUDGET:
        raise ValueError("too many readings")
    history = []
    for m in measured:
        kind, target = KINDS[m[0]], m[1:]
        history.append({"key": m, "kind": kind, "target": target, "reading": task.measure(Measurement(kind, target))})
    out = {**task.public(), "history": history}
    if answer:
        part, fault = answer
        out["result"] = {"score": grade(task, {"part": part, "fault": fault}, len(history)), "part": task.fault.part, "fault": task.fault.type,
                         "factor": task.fault.factor, "part_right": part == task.fault.part}
    return out


def read(text: str) -> dict:
    """The record inside a reply, with every score worked out again."""
    found = CODE.search(text)
    if not found:
        raise ValueError("no trial code in this text")
    code = found[1]
    record = json.loads(base64.urlsafe_b64decode(code + "=" * (-len(code) % 4)))
    for b in record["boards"]:
        b["result"] = replay(b["seed"], b["measured"], b["answer"])["result"]
    return record


def main(paths: list[str]) -> None:
    for path in paths:
        r = read(Path(path).read_text())
        done = r["boards"]
        print(f"{path}: {len(done)} boards" + (f", mean score {sum(b['result']['score'] for b in done) / len(done):.2f}" if done else ""))
        for b in done:
            x = b["result"]
            print(f"  {x['score']:.2f}  {len(b['measured'])} readings, {b['seconds']} s, said {' '.join(b['answer'])}, was {x['part']} {x['fault']}")
        print(f"  practice job: step {r['walk']} of 4")
        for k, v in r["answers"].items():
            print(f"  {k}: {v if isinstance(v, str) else ', '.join(map(str, v)) if isinstance(v, list) else v}")


if __name__ == "__main__":
    main(sys.argv[1:])
