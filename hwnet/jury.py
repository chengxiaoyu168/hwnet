"""Expert jury: random draw, sealed votes, majority verdict."""

from __future__ import annotations

import hashlib
from collections import Counter
from dataclasses import dataclass, field

VERDICTS = ("pass", "partial", "fail", "shipping_damage")


@dataclass(frozen=True)
class Juror:
    id: str
    skills: frozenset[str]
    dealt_with: frozenset[str] = frozenset()  # customers and engineers they have traded with


def draw(jurors: list[Juror], size: int, *, order_id: str, block_hash: str, skill: str, parties: set[str], already: set[str] = frozenset()) -> list[str]:
    """Pick jurors by hash order. ``block_hash`` must come from a block after the filing,
    so neither party nor the platform can know the panel in advance. Anyone can redo the draw."""
    eligible = [
        j.id for j in jurors
        if skill in j.skills and j.id not in parties and j.id not in already and not (j.dealt_with & parties)
    ]
    if len(eligible) < size:
        raise ValueError(f"only {len(eligible)} eligible jurors for a panel of {size}")
    eligible.sort(key=lambda j: hashlib.sha256(f"{block_hash}|{order_id}|{j}".encode()).digest())
    return eligible[:size]


def seal(order_id: str, juror: str, verdict: str, salt: str) -> str:
    return hashlib.sha256(f"{order_id}|{juror}|{verdict}|{salt}".encode()).hexdigest()


@dataclass
class Trial:
    order_id: str
    panel: list[str]
    sealed: dict[str, str] = field(default_factory=dict)
    votes: dict[str, str] = field(default_factory=dict)
    extended: bool = False

    def commit(self, juror: str, sealed_vote: str) -> None:
        if juror not in self.panel:
            raise PermissionError("not on this panel")
        if juror in self.sealed:
            raise ValueError("already voted")
        self.sealed[juror] = sealed_vote

    def reveal(self, juror: str, verdict: str, salt: str) -> None:
        if len(self.sealed) < len(self.panel):
            raise ValueError("votes stay sealed until everyone has committed")
        if verdict not in VERDICTS:
            raise ValueError("unknown verdict")
        if seal(self.order_id, juror, verdict, salt) != self.sealed.get(juror):
            raise ValueError("vote does not match its seal")
        self.votes[juror] = verdict

    def extend(self, extra: list[str]) -> None:
        """Add two jurors once when no verdict has a majority."""
        if self.extended or self.outcome() is not None or len(self.votes) < len(self.panel):
            raise ValueError("cannot extend this trial")
        self.panel += extra
        self.extended = True

    def outcome(self) -> str | None:
        """A verdict backed by more than half the panel. After an extension with
        still no majority the case is called partial."""
        if self.votes:
            verdict, n = Counter(self.votes.values()).most_common(1)[0]
            if n * 2 > len(self.panel):
                return verdict
        return "partial" if self.extended and len(self.votes) == len(self.panel) else None
