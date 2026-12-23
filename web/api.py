"""The calls the page makes. The server and the in-browser preview both use this."""

from __future__ import annotations

from .market import Market, Refused
from .matching import CRITERIA
from .seed import CITIES, DISPLAY, fill
from .trial import replay


class Api:
    def __init__(self, beacon=None, signer=None):
        self.beacon, self.signer = beacon, signer
        self.market = fill(Market(beacon, signer))

    def call(self, name: str, args: dict) -> dict:
        try:
            if name == "state":
                return self._state(**args)
            if name == "act":
                result = self.market.act(str(args.get("role")), str(args.get("who") or ""), str(args.get("action")), args.get("args") or {})
                return {"ok": True, "result": result}
            if name == "find":
                return {"found": self.market.find(**args)}
            if name == "split":
                return self.market.split(int(args["price"]))
            if name == "exam":
                return replay(**args)
            if name == "file":
                return {"id": self.market.add_file(**args)}
            if name == "setup":
                return {"cities": CITIES, "criteria": CRITERIA, "sample": DISPLAY}
            if name == "reset":
                version = self.market.version
                self.market = fill(Market(self.beacon, self.signer))
                self.market.version = version + 1
                return {"ok": True}
        except Refused as e:
            return {"error": str(e)}
        except (TypeError, ValueError, KeyError, AttributeError):
            return {"error": "Something in that request is missing or wrong."}
        return {"error": "Unknown call."}

    def _state(self, role: str = "customer", who: str = "", version: int = -1) -> dict:
        if role not in ("customer", "engineer", "juror") or (role == "engineer" and who not in self.market.engineers):
            raise Refused("Unknown engineer.")
        self.market.tick()
        if version == self.market.version:
            return {"same": True, "now": self.market.now}
        return self.market.view(role, who)
