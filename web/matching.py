"""Finding engineers: hard filters, ranking by the customer's criteria, and the leaderboard.

The leaderboard decides who is offered work first. It is separate from the
weights that validators set on chain (``hwnet/rewards.py``).
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field

DAY = 86_400
WINDOW_DAYS = 90
CONFIDENCE = 5  # orders at which a record counts for half
SHARES = {"work": 0.4, "on_time": 0.2, "rating": 0.2, "disputes": 0.1, "exam": 0.1}
CRITERIA = ("distance", "rating", "rank", "price", "speed")
INVITES = 5
SMALL_JOB_CENTS = 5_000
NEWCOMER_SHARE = 0.15
NEWCOMER_ORDERS = 3


@dataclass
class Record:
    """What one finished order leaves behind."""

    at: float
    checks: float  # share of acceptance checks passed
    on_time: bool
    rating: int | None
    reworked: bool = False
    lost: bool = False


@dataclass
class Engineer:
    id: str
    name: str
    city: str
    lat: float
    lon: float
    skills: list[str]
    rate: int  # cents per hour
    turnaround: int  # usual days for a small board
    bio: str = ""
    languages: list[str] = field(default_factory=list)
    online: bool = True
    capacity: int = 2  # orders they can take at once
    active: int = 0
    exam: float | None = None  # fault-finding exam, 0 to 1
    build: float | None = None  # standard build, 0 to 1
    ship_to: str = ""
    records: list[Record] = field(default_factory=list)


def km_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(min(1.0, math.sqrt(h)))


def bearing(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Compass direction from a to b, in degrees."""
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    y = math.sin(lo2 - lo1) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1)
    return math.degrees(math.atan2(y, x)) % 360


def standing(e: Engineer, now: float) -> dict:
    """Leaderboard score, 0 to 1, with its parts. Volume adds no points of its own:
    it decides how much the record is trusted, n / (n + 5)."""
    recent = [r for r in e.records if now - r.at <= WINDOW_DAYS * DAY]
    n = len(recent)
    rated = [r.rating for r in recent if r.rating is not None]
    stars = sum(rated) / len(rated) if rated else None
    parts = {
        "work": sum(0.0 if r.lost else r.checks for r in recent) / n if n else 0.0,
        "on_time": sum(r.on_time for r in recent) / n if n else 0.0,
        "rating": (stars - 1) / 4 if stars is not None else 0.0,
        "disputes": 1 - sum(r.lost for r in recent) / n if n else 0.0,
        "exam": e.exam or 0.0,
    }
    base = sum(SHARES[k] * v for k, v in parts.items())
    return {
        "orders": n, "stars": stars, "parts": parts, "base": base,
        "score": base * n / (n + CONFIDENCE), "lost": sum(r.lost for r in recent),
    }


def leaderboard(engineers: list[Engineer], now: float) -> list[tuple[Engineer, dict]]:
    return sorted(((e, standing(e, now)) for e in engineers), key=lambda x: (-x[1]["score"], x[0].id))


def eligible(e: Engineer, *, skills: list[str] = (), online: bool = False, max_km: float | None = None,
             min_stars: float | None = None, here: tuple[float, float] | None = None, now: float = 0.0) -> bool:
    if e.active >= e.capacity or not set(skills) <= set(e.skills) or (online and not e.online):
        return False
    if max_km is not None and here is not None and km_between(here, (e.lat, e.lon)) > max_km:
        return False
    return min_stars is None or (standing(e, now)["stars"] or 0) >= min_stars


def match(engineers: list[Engineer], here: tuple[float, float], now: float, *, sort_by: list[str] = (), **filters) -> list[dict]:
    """Hard filters first, then the average of the ticked criteria, each scaled from
    0 (worst candidate) to 1 (best). With nothing ticked the leaderboard decides."""
    pool = [e for e in engineers if eligible(e, here=here, now=now, **filters)]
    sort_by = [c for c in sort_by if c in CRITERIA] or ["rank"]
    raw = {}
    for e in pool:
        s = standing(e, now)
        raw[e.id] = {"distance": -math.log1p(km_between(here, (e.lat, e.lon))), "rating": s["stars"] or 0.0,
                     "rank": s["score"], "price": -e.rate, "speed": -e.turnaround}
    span = {c: (min(r[c] for r in raw.values()), max(r[c] for r in raw.values())) for c in sort_by} if raw else {}

    def scaled(r: dict, c: str) -> float:
        lo, hi = span[c]
        return 1.0 if hi == lo else (r[c] - lo) / (hi - lo)

    out = [{"id": e.id, "km": km_between(here, (e.lat, e.lon)), "bearing": bearing(here, (e.lat, e.lon)),
            "fit": sum(scaled(raw[e.id], c) for c in sort_by) / len(sort_by), "rank": raw[e.id]["rank"]} for e in pool]
    return sorted(out, key=lambda m: (-m["fit"], -m["rank"], m["id"]))


def invite_order(ranked: list[str], newcomers: set[str], job_id: str, budget: int) -> list[str]:
    """Who hears about an auto-assigned job first. Under $50, 15% of jobs go to newcomers
    first; the job id decides which, so nobody can steer it."""
    draw = int.from_bytes(hashlib.sha256(f"newcomer|{job_id}".encode()).digest()[:4]) / 2**32
    if budget < SMALL_JOB_CENTS and draw < NEWCOMER_SHARE:
        return [i for i in ranked if i in newcomers] + [i for i in ranked if i not in newcomers]
    return list(ranked)
