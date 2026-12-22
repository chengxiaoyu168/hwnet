"""One marketplace: jobs, conversations, orders, disputes.

Every rule about money, deadlines and verdicts is in ``hwnet``; this module holds
who is talking to whom, calls those rules, and builds what each role may see.
It has no web or chain code, so the same file runs behind the server and in the
in-browser preview.

Text that people read is wrapped in ``T`` and translated in the browser.
"""

from __future__ import annotations

import copy
import hashlib
import pickle
import secrets
import time
from dataclasses import dataclass, field

from hwnet.builds import build_code
from hwnet.config import OrderParams, Params
from hwnet.diagnosis import digest
from hwnet.jury import VERDICTS, Juror, Trial, draw, seal
from hwnet.orders import DAY, IllegalMove, Ledger, Order, State, bps
from hwnet.receipts import Receipt, accept_receipts, order_quality

from . import matching, parts
from .matching import Engineer, Record

CUSTOMER = "customer:you"
NETUID = 757
SKILLS = ("smd", "tht", "wiring", "firmware", "debug", "enclosure")
LIVE = (State.AGREED, State.FUNDED, State.BUILDING, State.SUBMITTED, State.APPROVED, State.SHIPPED, State.DELIVERED, State.DISPUTED)
MAX_TEXT = 2_000


def T(text: str) -> str:
    """Marks text for translation; ``static/zh.js`` must have an entry for it."""
    return text


class Refused(Exception):
    """An action that the current state or the rules do not allow. The text is shown to the person."""


class TimedLedger(Ledger):
    """The same books, with the time of each entry kept beside it."""

    def __init__(self):
        super().__init__()
        self.now = 0.0
        self.times: list[float] = []

    def move(self, src: str, dst: str, cents: int, memo: str) -> None:
        before = len(self.entries)
        super().move(src, dst, cents, memo)
        self.times += [self.now] * (len(self.entries) - before)


class LocalBeacon:
    """Jury seeds when no chain is reachable. Labelled as such on the page."""

    def height(self) -> int:
        return int(time.time() // 12)

    def seed(self, number: int) -> tuple[str, str] | None:
        """(block hash, where it came from), or None while that block does not exist."""
        return ("0x" + secrets.token_hex(32), "local") if number <= self.height() else None


class NoSigner:
    """Receipts stay unsigned where no key library is available."""

    def address(self, who: str) -> str:
        return who

    def sign(self, receipt: Receipt, role: str, who: str) -> None:
        return None


@dataclass
class Case:
    """A dispute as people filed it. Votes and seals are in the ``Trial``."""

    by: str
    reason: str
    remedy: str
    failed: list[int]  # acceptance checks the customer says failed
    files: list[str]
    share_chat: bool
    at: float
    draw_block: int
    reply: str = ""
    size: int = 5
    block_hash: str | None = None
    source: str = ""
    trial: Trial | None = None
    salts: dict[str, str] = field(default_factory=dict)
    seat: str | None = None  # the juror the visitor sits in for
    note: str = ""
    verdict: str | None = None
    decided_at: float | None = None


@dataclass
class Deal:
    order: Order
    code: str = ""  # shown on camera in the hand-in video
    submissions: list[dict] = field(default_factory=list)
    cases: list[Case] = field(default_factory=list)
    milestone_ask: int | None = None
    picks: dict[int, dict] = field(default_factory=dict)  # what was settled per line of the parts list
    spares: bool = True
    parts: dict | None = None  # the cart as it was ordered
    parts_ordered: float | None = None
    pause_note: str = ""
    rework_note: str = ""
    rating: int | None = None
    review: str = ""
    receipt: dict | None = None
    recorded: bool = False


@dataclass
class Talk:
    """A private conversation between the customer and one engineer about one job."""

    state: str  # asked, open, quoted, hired, closed
    chat: list[dict] = field(default_factory=list)
    quote: dict | None = None


@dataclass
class Job:
    id: str
    customer: str
    title: str
    brief: str
    skills: list[str]
    city: str
    lat: float
    lon: float
    budget: int
    days: int
    checks: list[dict]
    bom: list[dict]
    files: list[str]
    image: str
    at: float
    talks: dict[str, Talk] = field(default_factory=dict)
    deals: list[Deal] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)
    invited: list[str] = field(default_factory=list)
    sample: bool = False

    @property
    def deal(self) -> Deal | None:
        """The order now running, or the last one that ran to the end."""
        return self.deals[-1] if self.deals and self.deals[-1].order.state is not State.CANCELLED else None


def clean(text, limit: int = MAX_TEXT) -> str:
    return str(text or "").strip()[:limit]


def whole(value, low: int, high: int, what: str) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise Refused(what) from None
    if not low <= n <= high:
        raise Refused(what)
    return n


def number(value) -> float | None:
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if abs(n) < 1e12 else None  # also drops nan


def meets(check: dict, reading) -> bool:
    if check["kind"] == "yes":
        return reading is True
    v = number(reading)
    return v is not None and check["low"] <= v <= check["high"]


class Market:
    def __init__(self, beacon=None, signer=None):
        self.beacon, self.signer = beacon or LocalBeacon(), signer or NoSigner()
        self.secret = secrets.token_bytes(32)
        self.skip = 0.0  # days the visitor has skipped, in seconds
        self.frozen: float | None = None  # used while sample history is written
        self.version = 0
        self.ledger = TimedLedger()
        self.customers: dict[str, dict] = {}
        self.engineers: dict[str, Engineer] = {}
        self.jurors: list[Juror] = []
        self.jobs: dict[str, Job] = {}
        self.files: dict[str, dict] = {}
        self.terms = OrderParams()

    # -- clock and plumbing ----------------------------------------------------

    @property
    def now(self) -> float:
        return self.frozen if self.frozen is not None else time.time() + self.skip

    ACTIONS = {
        "customer": {"post_job", "open_design", "auto_assign", "say", "accept_quote", "fund", "choose_part", "set_spares", "order_parts", "parts_ordered", "add_extra",
                     "sign_milestone", "approve", "request_rework", "open_dispute", "confirm", "rate", "switch_engineer", "cancel_late"},
        "engineer": {"ask", "say", "decline", "quote", "choose_part", "parts_received", "pause", "resume", "propose_milestone", "submit",
                     "accept_rework", "ship", "reply_case", "set_online", "set_address"},
        "juror": {"vote"},
        "demo": {"skip_days", "deliver", "play_next", "join"},
    }

    def act(self, role: str, who: str, action: str, args: dict | None = None):
        """Run one action. Either all of it happens or none of it."""
        if action not in self.ACTIONS.get(role, ()):
            raise Refused(T("This role cannot do that."))
        if role == "engineer" and who not in self.engineers:
            raise Refused(T("Unknown engineer."))
        saved = pickle.dumps({k: v for k, v in self.__dict__.items() if k not in ("beacon", "signer")})
        try:
            self.tick()
            result = getattr(self, "do_" + action)(CUSTOMER if role == "customer" else who, **(args or {}))
            self.tick()
        except Exception as e:
            self.__dict__.update(pickle.loads(saved))
            if isinstance(e, (IllegalMove, PermissionError, ValueError, TypeError, KeyError)):
                raise Refused(str(e) if isinstance(e, (IllegalMove, PermissionError, ValueError)) else T("Something in that request is missing or wrong.")) from e
            raise
        self.version += 1
        return result

    def tick(self) -> None:
        """Let time pass: silence counts as consent, juries are drawn, finished orders are recorded."""
        self.ledger.now = now = self.now
        for job in self.jobs.values():
            if not (deal := job.deal):
                continue
            before = deal.order.state
            while True:
                state = deal.order.state
                deal.order.tick(now)
                if deal.order.state is state:
                    break
                self.version += 1
                note = {State.APPROVED: T("Three days passed without an answer, so the hand-in counts as accepted."),
                        State.ACCEPTED: T("Three days passed without an answer, so delivery counts as confirmed."),
                        State.CLOSED: T("The dispute window closed. The last 10% and the bond were released.")}[deal.order.state]
                self.log(job, note, at=deal.order.since)
            if deal.cases and deal.order.state is State.DISPUTED and deal.cases[-1].trial is None:
                self._seat_jury(job, deal, deal.cases[-1])
            self._finish(job, deal)
            if before is not deal.order.state:
                self._count_active()

    def _count_active(self) -> None:
        for e in self.engineers.values():
            e.active = sum(1 for j in self.jobs.values() if j.deal and j.deal.order.engineer == e.id and j.deal.order.state in LIVE)

    def log(self, job: Job, text: str, at: float | None = None, **args) -> None:
        job.events.append({"at": self.now if at is None else at, "text": text, "args": args})

    def note(self, job: Job, eng: str, text: str, **args) -> None:
        """A line from the platform inside a conversation."""
        job.talks[eng].chat.append({"at": self.now, "from": "platform", "text": text, "args": args})

    def _job(self, job_id, customer: str | None = None) -> Job:
        job = self.jobs.get(str(job_id))
        if job is None or (customer and job.customer != customer):
            raise Refused(T("This job does not exist."))
        return job

    def _deal(self, job_id, who: str) -> tuple[Job, Deal]:
        job = self._job(job_id)
        if job.deal is None or who not in (job.deal.order.customer, job.deal.order.engineer):
            raise Refused(T("There is no running order here."))
        return job, job.deal

    def _talk(self, job: Job, eng: str, *states: str) -> Talk:
        talk = job.talks.get(eng)
        if talk is None or talk.state not in states:
            raise Refused(T("This conversation is not open."))
        return talk

    def _files(self, ids) -> list[str]:
        ids = [str(i) for i in (ids or [])][:12]
        if any(i not in self.files for i in ids):
            raise Refused(T("A file is missing. Please add it again."))
        return ids

    def add_file(self, name: str, kind: str, size: int, sha256: str, url: str = "") -> str:
        fid = f"f{len(self.files) + 1}-{secrets.token_hex(4)}"
        self.files[fid] = {"id": fid, "name": clean(name, 120) or "file", "type": clean(kind, 80), "size": int(size), "sha256": sha256, "url": url}
        return fid

    def _name(self, eng: str) -> str:
        return self.engineers[eng].name

    # -- posting and matching --------------------------------------------------

    def do_post_job(self, who, title="", brief="", skills=(), city="", lat=None, lon=None, budget=0, days=0, checks=(), bom=(), files=(), image="", safe=False) -> str:
        title, brief = clean(title, 90), clean(brief)
        if not title or not brief:
            raise Refused(T("Give the job a title and describe the finished device."))
        if safe is not True:
            raise Refused(T("Only 5 V or USB-powered devices can be posted for now."))
        skills = [s for s in SKILLS if s in skills]
        if not skills:
            raise Refused(T("Choose at least one skill the job needs."))
        lat, lon = number(lat), number(lon)
        if not city or lat is None or lon is None:
            raise Refused(T("Choose the city the device ships to."))
        good = []
        for c in list(checks)[:20]:
            name, low, high = clean(c.get("name"), 120), number(c.get("low")), number(c.get("high"))
            if not name:
                continue
            if c.get("kind") == "yes":
                good.append({"name": name, "kind": "yes"})
            elif low is None or high is None or low > high:
                raise Refused(T("Every measured check needs a lowest and a highest value."))
            else:
                good.append({"name": name, "kind": "range", "low": low, "high": high, "unit": clean(c.get("unit"), 12)})
        if not good:
            raise Refused(T("Add at least one check that can be measured. It is what the work is judged by."))
        lines = [{"ref": clean(b.get("ref"), 60), "part": clean(b.get("part"), 120), "qty": whole(b.get("qty", 1), 1, 100_000, T("Part quantities must be whole numbers."))}
                 for b in list(bom)[:200] if clean(b.get("part"))]
        if not lines:
            raise Refused(T("Add the parts list. The engineer checks it before you pay."))
        job = Job(
            id=f"HW-{1042 + len(self.jobs)}", customer=who, title=title, brief=brief, skills=skills, city=clean(city, 60), lat=lat, lon=lon,
            budget=whole(budget, 2_000, 1_000_000, T("The budget must be between $20 and $10,000.")),
            days=whole(days, 1, 60, T("The build time must be between 1 and 60 days.")),
            checks=good, bom=lines, files=self._files(files), image=clean(image, 40), at=self.now,
        )
        self.jobs[job.id] = job
        self.log(job, T("Job posted"))
        return job.id

    def find(self, *, lat: float, lon: float, sort_by=(), skills=(), online=False, max_km=None, min_stars=None) -> list[dict]:
        return matching.match(list(self.engineers.values()), (float(lat), float(lon)), self.now, sort_by=list(sort_by),
                              skills=[s for s in SKILLS if s in skills], online=bool(online), max_km=number(max_km), min_stars=number(min_stars))

    def _must_be_free(self, job: Job) -> None:
        if job.deal:
            raise Refused(T("This job already has an engineer."))

    def do_open_design(self, who, job, engineer, text="") -> None:
        """The customer picks someone: only now can they read the design."""
        job = self._job(job, who)
        self._must_be_free(job)
        e = self.engineers.get(engineer)
        if e is None or not set(job.skills) <= set(e.skills):
            raise Refused(T("This engineer does not have every skill the job needs."))
        if e.active >= e.capacity:
            raise Refused(T("This engineer has no free capacity right now."))
        talk = job.talks.get(engineer)
        if talk is None or talk.state == "closed":
            talk = job.talks[engineer] = Talk("open", talk.chat if talk else [])
        elif talk.state == "asked":
            talk.state = "open"
        self.note(job, engineer, T("The design is now open to {name}."), name=e.name)
        if clean(text):
            talk.chat.append({"at": self.now, "from": who, "text": clean(text)})

    def do_auto_assign(self, who, job, sort_by=(), max_km=None, min_stars=None) -> dict:
        """Five engineers hear about it first; the first to accept gets it, then the next five."""
        job = self._job(job, who)
        self._must_be_free(job)
        if any(t.state in ("open", "quoted") for t in job.talks.values()):
            raise Refused(T("You are already talking to an engineer. Close that conversation first."))
        found = self.find(lat=job.lat, lon=job.lon, sort_by=sort_by, skills=job.skills, online=True, max_km=max_km, min_stars=min_stars)
        ids = [m["id"] for m in found if m["id"] not in job.invited]
        newcomers = {e.id for e in self.engineers.values() if len(e.records) < matching.NEWCOMER_ORDERS}
        wave = matching.invite_order(ids, newcomers, job.id, job.budget)[: matching.INVITES]
        if not wave:
            raise Refused(T("Nobody who fits is online. Loosen the filters or contact someone directly."))
        job.invited += wave
        # nobody real is on the other end yet: which of the five answers first is simulated
        winner = min(wave, key=lambda i: hashlib.sha256(f"{job.id}|{i}".encode()).digest())
        job.talks[winner] = Talk("open")
        self.note(job, winner, T("Matched automatically. The design is now open to {name}."), name=self._name(winner))
        self.log(job, T("{n} engineers were invited. {name} accepted first."), n=len(wave), name=self._name(winner))
        return {"invited": wave, "accepted": winner}

    def do_ask(self, who, job, text="") -> None:
        """An engineer who found the job asks for it. The design stays closed until the customer agrees."""
        job = self._job(job)
        self._must_be_free(job)
        e = self.engineers[who]
        if not set(job.skills) <= set(e.skills):
            raise Refused(T("This job needs a skill that is not on your profile."))
        if e.active >= e.capacity:
            raise Refused(T("You are at full capacity. Finish an order first."))
        if who in job.talks and job.talks[who].state != "closed":
            raise Refused(T("You have already asked for this job."))
        job.talks[who] = Talk("asked", [{"at": self.now, "from": who, "text": clean(text) or T("I would like to build this.")}])

    def do_say(self, who, job, text="", files=(), engineer=None) -> None:
        job = self._job(job, who if who == CUSTOMER else None)
        talk = self._talk(job, engineer if who == CUSTOMER else who, "asked", "open", "quoted", "hired")
        text, files = clean(text), self._files(files)
        if text or files:
            talk.chat.append({"at": self.now, "from": who, "text": text, "files": files})

    def do_decline(self, who, job) -> None:
        job = self._job(job)
        self._talk(job, who, "asked", "open", "quoted").state = "closed"
        self.note(job, who, T("{name} passed on this job."), name=self._name(who))

    def do_quote(self, who, job, price=0, days=0, bom=(), text="") -> None:
        """A quote is only possible once every line of the parts list has been looked at."""
        job = self._job(job)
        talk = self._talk(job, who, "open", "quoted")
        if len(bom) != len(job.bom) or any(b.get("ok") not in (True, False) for b in bom):
            raise Refused(T("Check every line of the parts list before you quote."))
        review = [{"ok": b["ok"], "note": clean(b.get("note"), 160)} for b in bom]
        if any(not b["ok"] and not b["note"] for b in review):
            raise Refused(T("Say what should change on each part you flagged."))
        talk.quote = {"price": whole(price, 2_000, 1_000_000, T("The price must be between $20 and $10,000.")),
                      "days": whole(days, 1, 60, T("The build time must be between 1 and 60 days.")), "bom": review, "at": self.now}
        talk.state = "quoted"
        self.note(job, who, T("{name} checked the parts list and sent a quote."), name=self._name(who))
        if clean(text):
            talk.chat.append({"at": self.now, "from": who, "text": clean(text)})

    def spec(self, job: Job, quote: dict) -> dict:
        """What both sides lock. Only its hash ever leaves the platform."""
        return {"title": job.title, "brief": job.brief, "checks": job.checks, "bom": [{**b, **r} for b, r in zip(job.bom, quote["bom"])],
                "files": [self.files[f]["sha256"] for f in job.files]}

    def do_accept_quote(self, who, job, engineer) -> None:
        job = self._job(job, who)
        self._must_be_free(job)
        talk = self._talk(job, engineer, "quoted")
        e = self.engineers[engineer]
        if e.active >= e.capacity:
            raise Refused(T("This engineer has no free capacity right now."))
        q = talk.quote
        order = Order(f"{job.id}-{len(job.deals) + 1}", who, engineer, q["price"], q["days"], digest(self.spec(job, q)), self.ledger, self.terms, since=self.now)
        job.deals.append(Deal(order))
        for i, t in job.talks.items():
            t.state = "hired" if i == engineer else "closed"
        self._count_active()
        self.log(job, T("Design locked and quote accepted: {name}, {cents}, {days} days"), name=e.name, cents=q["price"], days=q["days"])

    # -- the order -------------------------------------------------------------

    def do_fund(self, who, job) -> None:
        job, d = self._deal(job, who)
        d.order.fund(who, self.now)
        self.log(job, T("Payment held in escrow, engineer's bond taken"))

    def cart(self, job: Job, d: Deal) -> dict:
        """What the parts agent would buy now, or what it bought."""
        return d.parts or parts.plan(job.bom, job.talks[d.order.engineer].quote["bom"], d.picks, d.spares)

    def _buying(self, job_id, who: str) -> tuple[Job, Deal]:
        job, d = self._deal(job_id, who)
        if d.order.state is not State.FUNDED:
            raise Refused(T("Parts are ordered after the payment is held."))
        if d.parts_ordered is not None:
            raise Refused(T("The parts are already ordered."))
        return job, d

    def do_choose_part(self, who, job, line=0, sku="", cents=None, own=False, need=None) -> None:
        """Settle one line: take a suggestion, type a shop number with its price, or bring the part yourself.
        With none of these the line goes back to the agent. Either side may do it. The customer pays, the engineer knows what fits."""
        job, d = self._buying(job, who)
        line = whole(line, 0, len(job.bom) - 1, T("This line is not on the parts list."))
        pick = {"by": self.customers[who]["name"] if who == job.customer else self._name(who)}
        if need is not None:
            pick["need"] = whole(need, 1, 100_000, T("Part quantities must be whole numbers."))
        sku = clean(sku, 60)
        if own is True:
            pick["own"] = True
        elif cents is not None:
            if not sku:
                raise Refused(T("Enter the shop's part number."))
            pick["typed"] = {"sku": sku, "cents": whole(cents, 1, 1_000_000, T("The price per piece must be between $0.01 and $10,000."))}
        elif sku:
            if sku not in {o["sku"] for o in self.cart(job, d)["lines"][line]["options"]}:
                raise Refused(T("This part is not among the suggestions."))
            pick["sku"] = sku
        if len(pick) > 1:
            d.picks[line] = pick
        else:
            d.picks.pop(line, None)  # back to what the agent suggests

    def do_set_spares(self, who, job, on=True) -> None:
        _, d = self._buying(job, who)
        d.spares = on is True

    def do_order_parts(self, who, job, cents=0) -> None:
        """Pay for the cart the customer has just seen. The shop is simulated: nothing is bought."""
        job, d = self._buying(job, who)
        cart = self.cart(job, d)
        if cart["open"]:
            raise Refused(T("Some parts still need a decision."))
        if not cart["cents"]:
            raise Refused(T("There is nothing to order in this cart."))
        if cents != cart["cents"]:
            raise Refused(T("The cart has changed. Check the total again."))
        self.ledger.move(who, f"parts:{d.order.id}", cents, T("parts bought for the customer"))
        d.parts, d.parts_ordered = cart, self.now
        bought = [x for x in cart["lines"] if x["part"]]
        self.log(job, T("Parts agent ordered {n} kinds of parts for {cents} (simulated)"), n=len(bought), cents=cents)
        if settled := [f"{x['ref']} {x['part']['mpn']}".strip() for x in bought if x["asks"] or x["change"] or x["i"] in d.picks]:
            self.note(job, d.order.engineer, T("Parts are ordered. Settled by hand: {list}."), list=", ".join(settled))

    def do_parts_ordered(self, who, job) -> None:
        """The customer bought them without the agent."""
        job, d = self._buying(job, who)
        d.parts_ordered = self.now
        self.log(job, T("Customer ordered the parts to the engineer's address"))

    def _new_code(self, d: Deal) -> None:
        d.code = build_code(self.secret, f"{d.order.id}|{d.order.reworks}", self.signer.address(d.order.engineer))

    def do_parts_received(self, who, job) -> None:
        job, d = self._deal(job, who)
        d.order.parts_received(who, self.now)
        self._new_code(d)
        self.log(job, T("All parts arrived. The build clock is running."))

    def do_pause(self, who, job, note="") -> None:
        job, d = self._deal(job, who)
        if who != d.order.engineer or d.order.paused_at is not None:
            raise Refused(T("The clock is already paused."))
        d.pause_note = clean(note, 200)
        if not d.pause_note:
            raise Refused(T("Name the part that is missing or wrong."))
        d.order.pause(self.now)
        self.log(job, T("Clock paused. Missing or wrong part: {note}"), note=d.pause_note)

    def do_resume(self, who, job) -> None:
        job, d = self._deal(job, who)
        d.order.resume(self.now)
        self.log(job, T("Clock running again"))

    def do_add_extra(self, who, job, cents=0, note="") -> None:
        job, d = self._deal(job, who)
        cents = whole(cents, 100, 1_000_000, T("The extra payment must be between $1 and $10,000."))
        d.order.add_extra(who, cents)
        self.log(job, T("Extra work agreed and held: {cents}. {note}"), cents=cents, note=clean(note, 200))

    def do_propose_milestone(self, who, job, bps=0) -> None:
        job, d = self._deal(job, who)
        d.order._need(State.BUILDING)
        d.milestone_ask = whole(bps, max(1, d.order.milestone_bps), 10_000, T("Progress can only move forward."))
        self.log(job, T("Engineer reports {pct}% done and asks the customer to sign it"), pct=d.milestone_ask // 100)

    def do_sign_milestone(self, who, job) -> None:
        job, d = self._deal(job, who)
        if d.milestone_ask is None:
            raise Refused(T("There is no milestone to sign."))
        d.order.record_milestone(d.milestone_ask, {d.order.engineer, who})
        self.log(job, T("Both sides signed {pct}% done"), pct=d.milestone_ask // 100)
        d.milestone_ask = None

    def do_submit(self, who, job, photos=(), readings=(), note="") -> None:
        job, d = self._deal(job, who)
        photos = self._files(photos)
        if not photos:
            raise Refused(T("Add at least one photo or video of the finished device."))
        readings = [r if isinstance(r, bool) else number(r) for r in readings]
        if len(readings) != len(job.checks) or any(r is None for r in readings):
            raise Refused(T("Fill in a result for every acceptance check."))
        late = d.order.days_late(self.now)
        d.order.submit(who, self.now)
        d.milestone_ask = None
        d.submissions.append({"at": self.now, "photos": photos, "readings": readings, "ok": [meets(c, r) for c, r in zip(job.checks, readings)],
                              "note": clean(note), "code": d.code, "days_late": late})
        self.log(job, T("Engineer handed in photos, video and test results"))
        if late:
            self.log(job, T("{days} days late: {cents} returned to the customer so far"), days=late, cents=d.order.late_fee)

    def do_approve(self, who, job) -> None:
        job, d = self._deal(job, who)
        d.order.approve(who, self.now)
        self.log(job, T("Customer accepted the hand-in"))

    def do_request_rework(self, who, job, days=1, cents=0, note="") -> None:
        job, d = self._deal(job, who)
        days, cents = whole(days, 1, 30, T("The rework needs 1 to 30 days.")), whole(cents, 0, 1_000_000, T("The extra payment must be a positive amount."))
        d.rework_note = clean(note, 600)
        if not d.rework_note:
            raise Refused(T("Describe what should be fixed."))
        d.order.request_rework(who, self.now, days, cents)
        self.log(job, T("Customer asked for a paid rework: {cents}, {days} days") if cents else T("Customer asked for a free rework, {days} days"), cents=cents, days=days)

    def do_accept_rework(self, who, job) -> None:
        job, d = self._deal(job, who)
        d.order.accept_rework(who, self.now)
        self._new_code(d)
        self.log(job, T("Engineer agreed to the rework"))

    def do_ship(self, who, job) -> None:
        job, d = self._deal(job, who)
        d.order.ship(who, self.now)
        self.log(job, T("Courier collected the parcel (simulated)"))

    def do_deliver(self, who, job) -> None:
        """Couriers are simulated, so someone has to say that the parcel arrived."""
        job = self._job(job)
        if not job.deal:
            raise Refused(T("There is no running order here."))
        job.deal.order.delivered(self.now)
        self.log(job, T("Parcel delivered (simulated)"))

    def do_confirm(self, who, job) -> None:
        job, d = self._deal(job, who)
        d.order.confirm(who, self.now)
        self.log(job, T("Customer confirmed delivery. 90% released to the engineer."))

    def do_rate(self, who, job, stars=0, text="") -> None:
        job, d = self._deal(job, who)
        if d.order.state not in (State.ACCEPTED, State.CLOSED) or d.rating is not None:
            raise Refused(T("You can rate an order once, after confirming delivery."))
        d.rating, d.review = whole(stars, 1, 5, T("Choose one to five stars.")), clean(text, 400)
        self.log(job, T("Customer rated the work {n} of 5"), n=d.rating)

    def _leave(self, job: Job, text: str) -> None:
        eng = job.deals[-1].order.engineer
        self.note(job, eng, T("This order ended. Parts belong to the customer: send them on within 2 days."))
        job.talks[eng].state = "closed"
        job.invited = []
        self._record(job, job.deals[-1])
        self._count_active()
        self.log(job, text)

    def do_switch_engineer(self, who, job) -> None:
        job, d = self._deal(job, who)
        d.order.switch_engineer(who, self.now)
        self._leave(job, T("Customer switched engineer. The rest of the money was returned and the job is open again."))

    def do_cancel_late(self, who, job) -> None:
        job, d = self._deal(job, who)
        d.order.cancel_late(who, self.now)
        self._leave(job, T("Cancelled for lateness. All held money was returned and the job is open again."))

    # -- disputes --------------------------------------------------------------

    def do_open_dispute(self, who, job, reason="", remedy="rework", failed=(), files=(), share_chat=False) -> None:
        job, d = self._deal(job, who)
        reason = clean(reason)
        if not reason:
            raise Refused(T("Tell the jury what is wrong."))
        size = d.order.open_dispute(who, self.now, remedy)
        d.cases.append(Case(by=who, reason=reason, remedy=remedy, failed=sorted({int(i) for i in failed if 0 <= int(i) < len(job.checks)}),
                            files=self._files(files), share_chat=share_chat is True, at=self.now, draw_block=self.beacon.height() + 1, size=size))
        self.log(job, T("Customer called a jury of {n}"), n=size)

    def do_reply_case(self, who, job, text="") -> None:
        job, d = self._deal(job, who)
        if d.order.state is not State.DISPUTED:
            raise Refused(T("There is no open dispute."))
        d.cases[-1].reply = clean(text)
        self.log(job, T("Engineer answered the complaint"))

    def _seat_jury(self, job: Job, d: Deal, case: Case) -> None:
        if (found := self.beacon.seed(case.draw_block)) is None:
            return  # that block does not exist yet
        block_hash, source = found
        o = d.order
        panel = draw(self.jurors, case.size, order_id=o.id, block_hash=block_hash, skill=job.skills[0], parties={o.customer, o.engineer})
        case.block_hash, case.source, case.trial, case.seat = block_hash, source, Trial(o.id, panel), panel[0]
        for j in panel[1:]:
            self._seal(case, j, self._simulated_vote(case, j))
        self.version += 1
        self.log(job, T("{n} jurors drawn by block {block}"), n=len(panel), block=case.draw_block)

    def _seal(self, case: Case, juror: str, verdict: str) -> None:
        case.salts[juror] = secrets.token_hex(8) + ":" + verdict
        case.trial.commit(juror, seal(case.trial.order_id, juror, verdict, case.salts[juror].split(":")[0]))

    def _simulated_vote(self, case: Case, juror: str) -> str:
        """Stand-in for a real expert: leans on whether the complaint names failed checks."""
        x = int.from_bytes(hashlib.sha256(f"{case.block_hash}|{juror}".encode()).digest()[:4]) / 2**32
        lean = ("fail", "partial", "pass") if case.failed else ("pass", "partial", "fail")
        return lean[0] if x < 0.7 else lean[1] if x < 0.88 else lean[2]

    def do_vote(self, who, job, verdict="", note="") -> None:
        job = self._job(job)
        d = job.deal
        if d is None or d.order.state is not State.DISPUTED or d.cases[-1].trial is None:
            raise Refused(T("There is no case to vote on."))
        if verdict not in VERDICTS:
            raise Refused(T("Choose a verdict."))
        case = d.cases[-1]
        case.note = clean(note, 600)
        self._seal(case, case.seat, verdict)
        self._open_votes(case)
        if case.trial.outcome() is None:
            o = d.order
            extra = draw(self.jurors, 2, order_id=o.id, block_hash=case.block_hash, skill=job.skills[0], parties={o.customer, o.engineer}, already=set(case.trial.panel))
            case.trial.extend(extra)
            for j in extra:
                self._seal(case, j, self._simulated_vote(case, j))
            self._open_votes(case)
            self.log(job, T("No verdict had a majority, so 2 more jurors voted"))
        case.verdict, case.decided_at = case.trial.outcome(), self.now
        d.order.resolve(case.verdict, case.trial.panel, self.now)
        self.log(job, {"pass": T("Jury verdict: built as agreed"), "partial": T("Jury verdict: partly as agreed"),
                       "fail": T("Jury verdict: not as agreed"), "shipping_damage": T("Jury verdict: damaged in transit")}[case.verdict])
        if d.order.state is State.CANCELLED:
            self._leave(job, T("The customer was refunded and the job is open again."))
        elif d.order.state is State.BUILDING:
            self._new_code(d)

    def _open_votes(self, case: Case) -> None:
        for j in case.trial.panel:
            if j not in case.trial.votes:
                salt, verdict = case.salts[j].split(":")
                case.trial.reveal(j, verdict, salt)

    # -- after the order -------------------------------------------------------

    def _checks_passed(self, d: Deal) -> float:
        ok = d.submissions[-1]["ok"] if d.submissions else []
        return sum(ok) / len(ok) if ok else 0.0

    def _record(self, job: Job, d: Deal) -> None:
        """Only finished work and lost cases reach the leaderboard."""
        o = d.order
        if d.recorded or not (o.state is State.CLOSED or o.lost_dispute):
            return
        d.recorded = True
        self.engineers[o.engineer].records.append(Record(self.now, self._checks_passed(d), o.late_fee == 0, d.rating, o.reworks > 0, o.lost_dispute))

    def _finish(self, job: Job, d: Deal) -> None:
        """The customer's rating is part of the receipt, so an unrated order has none."""
        o = d.order
        if o.state is not State.CLOSED or d.rating is None or d.receipt:
            return
        self._record(job, d)
        self._count_active()
        checks = self._checks_passed(d)
        r = Receipt(order_id=o.id, netuid=NETUID, miner=self.signer.address(o.engineer), customer=self.signer.address(o.customer), spec_hash=o.spec_hash,
                    quality=order_quality(checks, o.late_fee == 0, d.rating, o.reworks > 0, o.lost_dispute), burn_ref="not burned", closed_block=self.beacon.height(),
                    dispute_hash=digest(o.disputes) if o.disputes else None)
        self.signer.sign(r, "customer", o.customer)
        self.signer.sign(r, "miner", o.engineer)
        # ask the validators' own code whether it would count
        _, rejected = accept_receipts([r], {}, NETUID, block=r.closed_block, window=1)
        d.receipt = {**r.body(), "id": r.id, "signatures": r.signatures, "rejected": rejected.get(r.id), "parts": {
            "checks": checks, "on_time": o.late_fee == 0, "rating": d.rating, "reworked": o.reworks > 0, "lost": o.lost_dispute},
            "most_reward": round(o.burn_due * Params().wash_factor * r.quality)}
        self.log(job, T("Both sides signed the receipt. Quality {q}."), q=f"{r.quality:.2f}")

    # -- demo controls ---------------------------------------------------------

    def do_skip_days(self, who, days=1) -> None:
        self.skip += whole(days, 1, 30, T("Skip 1 to 30 days.")) * DAY

    def do_join(self, who, name="", city="", lat=None, lon=None, skills=(), rate=0, turnaround=3, ship_to="") -> str:
        name, skills = clean(name, 40), [s for s in SKILLS if s in skills]
        lat, lon = number(lat), number(lon)
        if not name or not skills or lat is None or lon is None:
            raise Refused(T("Fill in your name, your city and at least one skill."))
        eid = f"eng-{len(self.engineers) + 1}"
        self.engineers[eid] = Engineer(eid, name, clean(city, 60), lat, lon, skills, whole(rate, 500, 50_000, T("The hourly rate must be between $5 and $500.")),
                                       whole(turnaround, 1, 60, T("The build time must be between 1 and 60 days.")), ship_to=clean(ship_to, 200))
        self.ledger.now = self.now
        self.ledger.move("world", eid, 50_000, T("simulated top-up"))
        return eid

    def do_set_online(self, who, online=True) -> None:
        self.engineers[who].online = online is True

    def do_set_address(self, who, text="") -> None:
        self.engineers[who].ship_to = clean(text, 200)

    def turn(self, job: Job) -> dict:
        """Who has to act next, and on what."""
        d = job.deal
        if d is None:
            talk = next(((i, t) for i, t in job.talks.items() if t.state in ("quoted", "open", "asked")), None)
            if talk is None:
                return {"who": "customer", "text": T("Choose an engineer")}
            eng, t = talk
            if t.state == "open":
                return {"who": "engineer", "engineer": eng, "text": T("Check the parts list and quote")}
            return {"who": "customer", "engineer": eng, "text": T("Accept the quote") if t.state == "quoted" else T("Answer the engineer who asked for this job")}
        o, eng = d.order, d.order.engineer
        if o.state is State.DISPUTED:
            return {"who": "juror", "text": T("Vote on the dispute") if d.cases[-1].trial else T("Waiting for the block that draws the jury")}
        if o.state is State.SUBMITTED and o.rework_offer:
            return {"who": "engineer", "engineer": eng, "text": T("Answer the rework request")}
        if o.state in (State.ACCEPTED, State.CLOSED):
            if d.rating is None:
                return {"who": "customer", "text": T("Rate the work")}
            return {"who": "time" if o.state is State.ACCEPTED else "nobody", "text": T("The last 10% is released when the dispute window closes") if o.state is State.ACCEPTED else T("Finished")}
        if o.state is State.FUNDED and d.parts_ordered is None:
            return {"who": "customer", "engineer": eng, "text": T("Order the parts")}
        who, text = {
            State.AGREED: ("customer", T("Pay into escrow")),
            State.FUNDED: ("engineer", T("Confirm that all parts arrived")),
            State.BUILDING: ("engineer", T("Build it and hand in the proof")),
            State.SUBMITTED: ("customer", T("Review the hand-in")),
            State.APPROVED: ("engineer", T("Hand the parcel to the courier")),
            State.SHIPPED: ("courier", T("Parcel on its way")),
            State.DELIVERED: ("customer", T("Test it and confirm delivery")),
        }[o.state]
        return {"who": who, "engineer": eng, "text": text}

    def do_play_next(self, who, job) -> None:
        """Take the next step for whoever's turn it is, with plausible sample input."""
        job = self._job(job)
        turn, d = self.turn(job), job.deal
        eng, c = turn.get("engineer"), job.customer
        if d is None:
            if eng is None:
                self.do_auto_assign(c, job.id)
            elif job.talks[eng].state == "open":
                self.do_quote(eng, job.id, round(job.budget * 0.95 / 100) * 100, job.days, [{"ok": True}] * len(job.bom), T("Parts list looks complete. I can start as soon as everything arrives."))
            elif job.talks[eng].state == "asked":
                self.do_open_design(c, job.id, eng)
            else:
                self.do_accept_quote(c, job.id, eng)
            return
        o = d.order
        if o.state is State.FUNDED and d.parts_ordered is None:
            for x in self.cart(job, d)["lines"]:
                if x["state"] in ("check", "missing"):
                    self.do_choose_part(c, job.id, x["i"], x["part"]["sku"] if x["part"] else "", own=not x["part"])
            if total := self.cart(job, d)["cents"]:
                self.do_order_parts(c, job.id, total)
            else:
                self.do_parts_ordered(c, job.id)
        elif o.state is State.DISPUTED:
            if d.cases[-1].trial is None:
                raise Refused(T("Waiting for the block that draws the jury"))
            self.do_vote(who, job.id, self._simulated_vote(d.cases[-1], d.cases[-1].seat))
        elif o.state is State.SUBMITTED:
            self.do_accept_rework(eng, job.id) if o.rework_offer else self.do_approve(c, job.id)
        elif o.state is State.BUILDING:
            if o.paused_at is not None:
                self.do_resume(eng, job.id)
            self.do_submit(eng, job.id, self.sample_photos(), [True if k["kind"] == "yes" else round((k["low"] + k["high"]) / 2, 3) for k in job.checks], T("Everything on the list passes. The code is in the first seconds of the video."))
        elif o.state in (State.ACCEPTED, State.CLOSED):
            if d.rating is not None:
                raise Refused(T("Nothing to do here. Skip 3 days to close the dispute window."))
            self.do_rate(c, job.id, 5)
        else:
            {State.AGREED: lambda: self.do_fund(c, job.id), State.FUNDED: lambda: self.do_parts_received(eng, job.id),
             State.APPROVED: lambda: self.do_ship(eng, job.id), State.SHIPPED: lambda: self.do_deliver(who, job.id),
             State.DELIVERED: lambda: self.do_confirm(c, job.id)}[o.state]()

    def sample_photos(self) -> list[str]:
        return [f for f, r in self.files.items() if r["url"].startswith("img/proof")][:2]

    # -- what each role may see ------------------------------------------------

    def split(self, price: int) -> dict:
        """Where the money of an order goes, by the order rules themselves."""
        p = self.terms
        fee = bps(price, p.fee_bps)
        burn = bps(fee, p.burn_bps_of_fee)
        jurors = p.jurors_small if price < p.small_order_cents else p.jurors_large
        return {"price": price, "engineer": price - fee, "platform": fee - burn, "burn": burn, "holdback": bps(price, p.holdback_bps),
                "bond": max(bps(price, p.bond_bps), jurors * p.juror_fee_cents), "jurors": jurors, "jury_cost": jurors * p.juror_fee_cents}

    def _switch_preview(self, o: Order) -> int | None:
        """What the engineer would keep if the customer left now, found by trying it on a copy."""
        if o.state not in (State.FUNDED, State.BUILDING):
            return None
        trial = copy.deepcopy(o)
        trial.switch_engineer(o.customer, self.now)
        return trial.released

    def _case_view(self, job: Job, d: Deal, case: Case, role: str) -> dict:
        t = case.trial
        done = case.verdict is not None
        return {
            "at": case.at, "reason": case.reason, "remedy": case.remedy, "failed": case.failed, "reply": case.reply, "size": case.size,
            "files": [self.files[f] for f in case.files], "share_chat": case.share_chat, "draw_block": case.draw_block, "block_hash": case.block_hash,
            "source": case.source, "seat": case.seat if role == "juror" else None, "note": case.note, "verdict": case.verdict, "decided_at": case.decided_at,
            "panel": [{"id": j, "seal": t.sealed.get(j), "vote": t.votes.get(j) if done else None} for j in t.panel] if t else [],
            # jurors never learn names, and the platform's own lines carry them
            "chat": [m for m in self._chat(job, d.order.engineer) if m["from"] != "platform"] if case.share_chat and role == "juror" else None,
        }

    def _chat(self, job: Job, eng: str) -> list[dict]:
        side = {job.customer: "customer", eng: "engineer"}
        return [{**m, "from": side.get(m["from"], "platform"), "files": [self.files[f] for f in m.get("files", [])]} for m in job.talks[eng].chat]

    def _deal_view(self, job: Job, d: Deal, role: str) -> dict:
        o = d.order
        window = self.terms.review_days * DAY
        out = {
            "id": o.id, "state": o.state.value, "price": o.price, "extras": o.extras, "days": o.build_days, "since": o.since,
            "deadline": o.since + window if o.state in (State.SUBMITTED, State.DELIVERED, State.ACCEPTED) else
            o.clock_start + o.paused_for + o.build_days * DAY + (self.now - o.paused_at if o.paused_at is not None else 0) if o.state is State.BUILDING else None,
            "paused": o.paused_at is not None, "pause_note": d.pause_note, "days_late": o.days_late(self.now) if o.state is State.BUILDING else 0,
            "can_cancel_late": o.state is State.BUILDING and o.days_late(self.now) * self.terms.late_bps_per_day > self.terms.late_bps_max,
            "late_fee": o.late_fee, "reworks": o.reworks, "rework_offer": o.rework_offer, "rework_note": d.rework_note, "code": d.code,
            "milestone": o.milestone_bps, "milestone_ask": d.milestone_ask, "parts_ordered": d.parts_ordered, "panel_size": o.panel_size,
            "submissions": [{**s, "photos": [self.files[f] for f in s["photos"]]} for s in d.submissions],
            "cases": [self._case_view(job, d, c, role) for c in d.cases],
        }
        if role != "juror":
            keys = {o.held, o.bond_account, f"jury:{o.id}", f"parts:{o.id}"}
            entries = [{"at": at, "from": s, "to": t, "cents": c, "memo": m} for at, (s, t, c, m) in zip(self.ledger.times, self.ledger.entries) if s in keys or t in keys]
            out.update({
                "engineer": o.engineer, "split": self.split(o.total), "held": self.ledger.of(o.held), "bond": self.ledger.of(o.bond_account), "released": o.released,
                "fee_paid": o.fee_paid, "burn_due": o.burn_due, "switch_pays": self._switch_preview(o), "entries": entries,
                "cart": self.cart(job, d) if d.parts or (o.state is State.FUNDED and d.parts_ordered is None) else None,
                "settled": {i: p["by"] for i, p in d.picks.items()}, "spec_hash": o.spec_hash, "rating": d.rating, "review": d.review, "receipt": d.receipt,
            })
        return out

    def _job_view(self, job: Job, role: str, who: str) -> dict | None:
        d, own = job.deal, role == "customer" and job.customer == who
        base = {"id": job.id, "title": job.title, "skills": job.skills, "checks": job.checks, "image": job.image, "at": job.at, "sample": job.sample, "days": job.days}
        if role == "juror":
            past = [x for x in job.deals if x.cases]
            if not past:
                return None
            x = past[-1]
            return {**base, "brief": job.brief, "deals": [self._deal_view(job, x, role)], "turn": self.turn(job)}
        talk = job.talks.get(who)
        inside = own or (talk is not None and talk.state in ("open", "quoted", "hired"))
        if not own and not inside and (role == "customer" or d is not None) and not any(x.order.engineer == who for x in job.deals):
            return None
        base.update({"city": job.city, "lat": job.lat, "lon": job.lon, "budget": job.budget, "customer": self.customers[job.customer]["name"], "parts": len(job.bom),
                     "inside": inside, "open": d is None, "own": own, "talk": talk.state if talk else None})
        if not inside:
            # the design is closed; strangers see what the job needs, not how it works
            return {**base, "talks": {who: self._talk_view(job, who)} if talk else {}}
        mine = [x for x in job.deals if own or x.order.engineer == who]
        base.update({
            "brief": job.brief, "bom": job.bom, "estimate": parts.plan(job.bom) if d is None else None, "files": [self.files[f] for f in job.files], "turn": self.turn(job), "events": job.events if own or d else [],
            "talks": {i: self._talk_view(job, i) for i in job.talks if own or i == who}, "deals": [self._deal_view(job, x, role) for x in mine],
        })
        return base

    def _talk_view(self, job: Job, eng: str) -> dict:
        t = job.talks[eng]
        return {"state": t.state, "chat": self._chat(job, eng), "quote": {**t.quote, "split": self.split(t.quote["price"])} if t.quote else None}

    def view(self, role: str, who: str = "") -> dict:
        self.tick()
        now, who = self.now, CUSTOMER if role == "customer" else who
        board = matching.leaderboard(list(self.engineers.values()), now)
        jobs = [v for j in self.jobs.values() if (v := self._job_view(j, role, who))]
        me = self.engineers.get(who)
        accounts = {"escrow": 0, "bond": 0, "platform": self.ledger.of("platform"), "burn": self.ledger.of("burn")}
        for k, v in self.ledger.balance.items():
            if k.split(":")[0] in ("escrow", "bond"):
                accounts[k.split(":")[0]] += v
        return {
            "version": self.version, "now": now, "skipped": round(self.skip / DAY), "role": role, "who": who,
            "name": self.customers[who]["name"] if role == "customer" else me.name if me else None,
            "wallet": self.ledger.of(who) if who else None, "ship_to": me.ship_to if me else None,
            "engineers": [{"id": e.id, "name": e.name, "city": e.city, "lat": e.lat, "lon": e.lon, "skills": e.skills, "rate": e.rate, "turnaround": e.turnaround, "bio": e.bio,
                           "languages": e.languages, "online": e.online, "free": max(0, e.capacity - e.active), "exam": e.exam, "build": e.build, "place": n + 1,
                           "standing": s, "has_address": bool(e.ship_to),
                           "history": [{"at": r.at, "stars": r.rating, "on_time": r.on_time, "lost": r.lost} for r in e.records[-60:]]} for n, (e, s) in enumerate(board)],
            "jobs": sorted(jobs, key=lambda j: -j["at"]), "books": {"accounts": accounts, "balanced": sum(self.ledger.balance.values()) == 0},
            "terms": {**self.terms.__dict__, "shares": matching.SHARES, "confidence": matching.CONFIDENCE, "window_days": matching.WINDOW_DAYS}, "skills": SKILLS,
        }
