"""The marketplace page: matching, the order flow, who sees what, translation, and the server."""

import ast
import base64
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from hwnet import diagnosis
from web import matching, parts, seed, trial
from web.api import Api
from web.market import DAY, LocalBeacon, Market, Refused
from web.matching import Engineer, Record
from web.server import create_app

ROOT = Path(__file__).parent.parent
STATIC = ROOT / "web" / "static"
LONDON = (51.51, -0.13)


class Ready(LocalBeacon):
    """The block that draws the jury exists at once."""

    def seed(self, number):
        return "0x" + "ab" * 32, "local"


@pytest.fixture
def m():
    return seed.fill(Market(Ready()))


def play(m, job, until, limit=20):
    for _ in range(limit):
        if m.jobs[job].deal and m.jobs[job].deal.order.state.value == until:
            return m.jobs[job].deal
        m.act("demo", "", "play_next", {"job": job})
    raise AssertionError(f"{job} never reached {until}")


def new_job(m, **over):
    _, lat, lon = seed.PLACE["London"]
    return m.act("customer", "", "post_job", {**seed.DISPLAY, "city": "London", "lat": lat, "lon": lon, **over})


def engineer(i, n=0, stars=5, **kw):
    kw = {"city": "London", "lat": LONDON[0], "lon": LONDON[1], "skills": ["smd"], "rate": 3_000, "turnaround": 3, **kw}
    return Engineer(i, i, records=[Record(0, 1.0, True, stars) for _ in range(n)], **kw)


# -- matching ----------------------------------------------------------------

def test_one_perfect_order_does_not_beat_fifty_good_ones():
    board = matching.leaderboard([engineer("one", 1), engineer("fifty", 50, stars=4), engineer("none")], now=0)
    assert [e.id for e, _ in board] == ["fifty", "one", "none"]
    assert board[-1][1]["score"] == 0


def test_old_orders_leave_the_leaderboard():
    e = engineer("a", 10)
    assert matching.standing(e, 91 * DAY)["orders"] == 0


def test_filters_are_hard_and_ticks_rank():
    near, far = engineer("near", 5, stars=3, rate=9_000), engineer("far", 5, lat=35.68, lon=139.69)
    busy, off, unskilled = engineer("busy", 5, active=2), engineer("off", 5, online=False), engineer("unskilled", 5, skills=["tht"])
    everyone = [near, far, busy, off, unskilled]

    def ids(**kw):
        return [x["id"] for x in matching.match(everyone, LONDON, 0, **{"skills": ["smd"], "online": True, **kw})]

    assert ids(sort_by=["distance"]) == ["near", "far"]
    assert ids(sort_by=["price"]) == ["far", "near"]
    assert ids(max_km=100) == ["near"]
    assert ids(min_stars=4) == ["far"]
    assert "off" in ids(online=False)


def test_small_jobs_keep_a_share_for_newcomers():
    first = [matching.invite_order(["old", "new"], {"new"}, f"job{i}", 4_000)[0] for i in range(2_000)]
    assert 0.12 < first.count("new") / 2_000 < 0.18
    assert matching.invite_order(["old", "new"], {"new"}, "job1", 6_000) == ["old", "new"]


# -- the flow ----------------------------------------------------------------

def test_samples_are_played_not_painted(m):
    states = {j.id: j.deal.order.state.value for j in m.jobs.values() if j.deal}
    assert states == {"HW-1042": "closed", "HW-1043": "disputed", "HW-1044": "building", "HW-1045": "submitted", "HW-1046": "funded"}
    assert sum(m.ledger.balance.values()) == 0


def test_from_posting_to_payout(m):
    job = new_job(m)
    d = play(m, job, "accepted")
    o = d.order
    assert o.released == o.price - o.price // 10
    m.act("customer", "", "rate", {"job": job, "stars": 4})
    m.act("demo", "", "skip_days", {"days": 3})
    assert o.state.value == "closed" and o.released == o.price
    assert abs(o.fee_paid - o.price * 0.05) <= 1  # each release rounds down to a cent
    assert m.ledger.of(o.held) == m.ledger.of(o.bond_account) == sum(m.ledger.balance.values()) == 0
    # no alpha is burned here, so the validators' code must refuse the receipt
    assert d.receipt["quality"] == pytest.approx(0.95) and d.receipt["rejected"]


def test_silence_counts_as_consent(m):
    m.act("demo", "", "skip_days", {"days": 3})
    assert m.jobs["HW-1045"].deal.order.state.value == "approved"


def test_a_failed_action_changes_nothing(m):
    before, entries = m.version, list(m.ledger.entries)
    for role, who, action, args in [
        ("engineer", "mei", "approve", {"job": "HW-1045"}),  # not this role's action
        ("engineer", "jonas", "say", {"job": "HW-1045", "text": "hi"}),  # not in this conversation
        ("customer", "", "confirm", {"job": "HW-1045"}),  # too early
        ("customer", "", "request_rework", {"job": "HW-1045", "days": 99, "note": "x"}),
        ("customer", "", "post_job", {"title": "x"}),
        ("customer", "", "fund", {"job": "HW-1045", "price": 1}),
    ]:
        with pytest.raises(Refused):
            m.act(role, who, action, args)
    assert m.version == before and m.ledger.entries == entries


def test_a_quote_needs_every_part_checked(m):
    job = new_job(m)
    m.act("customer", "", "open_design", {"job": job, "engineer": "mei"})
    ok = [{"ok": True}] * len(m.jobs[job].bom)
    for bom in (ok[1:], [{"ok": None}, *ok[1:]], [{"ok": False}, *ok[1:]]):
        with pytest.raises(Refused):
            m.act("engineer", "mei", "quote", {"job": job, "price": 15_000, "days": 3, "bom": bom})
    m.act("engineer", "mei", "quote", {"job": job, "price": 15_000, "days": 3, "bom": ok})


def test_switching_engineer_pays_signed_progress_and_reopens_the_job(m):
    m.act("customer", "", "sign_milestone", {"job": "HW-1044"})
    o = m.jobs["HW-1044"].deal.order
    keeps = next(j for j in m.view("customer")["jobs"] if j["id"] == "HW-1044")["deals"][-1]["switch_pays"]
    m.act("customer", "", "switch_engineer", {"job": "HW-1044"})
    assert o.released == keeps == o.price * 40 // 100
    assert m.jobs["HW-1044"].deal is None and m.turn(m.jobs["HW-1044"])["who"] == "customer"


def test_paid_rework_is_held_and_costs_the_quality_share(m):
    m.act("customer", "", "request_rework", {"job": "HW-1045", "days": 2, "cents": 2_000, "note": "darker"})
    o = m.jobs["HW-1045"].deal.order
    old = m.jobs["HW-1045"].deal.code
    m.act("engineer", "mei", "accept_rework", {"job": "HW-1045"})
    assert m.ledger.of(o.held) == o.price + 2_000 and m.jobs["HW-1045"].deal.code != old


def test_jury_verdict_moves_the_money(m):
    o = m.jobs["HW-1043"].deal.order
    assert o.state.value == "disputed" and len(m.jobs["HW-1043"].deal.cases[0].trial.panel) == 9
    m.act("juror", "", "vote", {"job": "HW-1043", "verdict": "fail"})
    assert m.jobs["HW-1043"].deal.cases[0].verdict == "fail" and o.lost_dispute and o.state.value == "building"
    with pytest.raises(Refused):
        m.act("juror", "", "vote", {"job": "HW-1043", "verdict": "pass"})


def test_the_jury_waits_for_a_block_made_after_the_complaint():
    class Slow(LocalBeacon):
        ready = False

        def height(self):
            return 100

        def seed(self, number):
            assert number == 101
            return ("0x" + "cd" * 32, "testnet") if self.ready else None

    m = seed.fill(Market(beacon := Slow()))
    m.act("customer", "", "open_dispute", {"job": "HW-1045", "reason": "too bright", "failed": [1]})
    case = m.jobs["HW-1045"].deal.cases[0]
    assert case.trial is None
    beacon.ready = True
    m.tick()
    assert len(case.trial.panel) == case.size == 5


# -- the parts agent ---------------------------------------------------------

def one(part, qty=1, ref="", note="", pick=None, spares=True):
    review = [{"ok": not note, "note": note}]
    return parts.plan([{"ref": ref, "part": part, "qty": qty}], review, {0: pick} if pick else {}, spares)["lines"][0]


@pytest.mark.parametrize("text, kind, value, size", [
    ("4.7 kΩ 0402", "R", 4_700, "0402"), ("4k7 0402", "R", 4_700, "0402"), ("330R", "R", 330, None), ("5.1 kohm 0402 1%", "R", 5_100, "0402"),
    ("100 nF 0402 X7R", "C", 100_000, "0402"), ("0.1uF/16V/0402", "C", 100_000, "0402"), ("2u2 0603", "C", 2_200_000, "0603"),
])
def test_resistors_and_capacitors_are_read_as_people_write_them(text, kind, value, size):
    got = parts.passive(text)
    assert (got["kind"], got["size"]) == (kind, size) and got["value"] == pytest.approx(value)


def test_other_parts_with_a_value_are_not_taken_for_resistors():
    assert parts.passive("10k slide potentiometer") is None and one("10k slide potentiometer 0402")["state"] == "missing"


def test_a_similar_part_number_is_another_part():
    assert one("ESP32-S3-WROOM-1-N8")["part"]["mpn"] == "ESP32-S3-WROOM-1-N8"
    assert one("ESP32-S3-WROOM-1-N16R8")["state"] == one("4960")["state"] == "missing"


def test_guesses_wait_for_a_person():
    x = one("USB-C receptacle, 16 pin")
    assert x["state"] == "check" and x["asks"]
    assert one("USB-C receptacle, 16 pin", pick={"sku": x["part"]["sku"]})["state"] == "ready"
    assert one("4.7 kΩ 0402", 3, "R1, R2")["state"] == "check"  # two places, three pieces
    assert one("100 nF 0402 C0G")["state"] == "check"  # only X7R on offer


def test_out_of_stock_and_too_little_stock_are_passed_over():
    x = one("2.4 in SPI TFT, ILI9341")
    assert parts.BY_SKU["1528-1471-ND"]["stock"] == 0 and "1528-1471-ND" not in [o["sku"] for o in x["options"]]
    assert x["state"] == "check" and x["notes"][0]["args"]["mpn"] == "2478"
    assert one("10 µF 0805", 2)["part"]["mpn"] == "CC0805KKX5R8BB106"  # two of the cheaper one left, no spares
    assert one("Capacitive soil probe", 3)["state"] == "missing"


def test_the_engineers_change_is_applied_or_raised():
    assert one("100 nF 0402 X7R", 4, note="Use 0603, the 0402 parts are out of stock.")["part"]["mpn"] == "CC0603KRX7R9BB104"
    assert one("AMS1117-3.3", note="改用 AP2112K-3.3TRG1")["part"]["mpn"] == "AP2112K-3.3TRG1"
    unread = one("4.7 kΩ 0402", 2, note="Take a better one")
    assert unread["state"] == "check" and unread["asks"]


def test_quantities_follow_packs_spares_and_price_steps():
    r = one("4.7 kΩ 0402", 2)["part"]
    assert (r["units"], r["cents"]) == (10, 23)  # seven would cost 70 cents
    assert one("4.7 kΩ 0402", 1, spares=False)["part"]["units"] == 1
    k = one("Kailh hot-swap socket", 21)["part"]
    assert (k["units"], k["pieces"], k["cents"]) == (2, 40, 990)


def test_cart_links_carry_every_part_and_stay_short():
    bom = [{"ref": f"R{i}", "part": "4.7 kΩ 0402", "qty": 1} for i in range(60)]
    links = parts.plan(bom)["links"]
    assert len(links) > 1 and all(len(x) <= parts.CART_LIMIT and x.startswith(parts.CART) for x in links)
    asked = [parse_qs(urlsplit(x).query) for x in links]
    assert [q[f"cref{i}"][0] for q in asked for i in range(1, len(q) // 3 + 1)] == [f"R{i}" for i in range(60)]
    assert parts.plan([{"ref": "X", "part": "nothing known", "qty": 1}])["links"] == []


def test_the_catalog_is_complete():
    for p in parts.CATALOG:
        assert p["url"].startswith("https://www.digikey.com/") and re.fullmatch(r"2026-\d\d-\d\d", p["read"]), p["sku"]
        assert p["price"][0][0] == 1 if p["price"] else p["stock"] == 0
        assert [a for a, _ in p["price"]] == sorted(a for a, _ in p["price"]) and len(parts.BY_SKU) == len(parts.CATALOG)


def test_ordering_parts_needs_every_line_settled_and_the_right_total(m):
    def cart():
        return next(j for j in m.view("customer")["jobs"] if j["id"] == "HW-1046")["deals"][-1]["cart"]

    def order(cents):
        m.act("customer", "", "order_parts", {"job": "HW-1046", "cents": cents})

    with pytest.raises(Refused):
        order(cart()["cents"])  # open lines
    open_lines = [x for x in cart()["lines"] if x["state"] in ("check", "missing")]
    assert [x["ref"] for x in open_lines] == ["DS1", "J1", "H1-H4"]
    with pytest.raises(Refused):
        m.act("customer", "", "choose_part", {"job": "HW-1046", "line": 3, "sku": "1528-1471-ND"})  # not in stock
    with pytest.raises(Refused):
        m.act("engineer", "mei", "choose_part", {"job": "HW-1046", "line": 3, "own": True})  # another engineer
    m.act("engineer", "sofia", "choose_part", {"job": "HW-1046", "line": 3, "sku": open_lines[0]["options"][1]["sku"]})
    m.act("customer", "", "choose_part", {"job": "HW-1046", "line": 4, "sku": open_lines[1]["part"]["sku"]})
    m.act("customer", "", "choose_part", {"job": "HW-1046", "line": 9, "sku": "36-0000-ND", "cents": 61})
    total, wallet = cart()["cents"], m.ledger.of("customer:you")
    assert cart()["open"] == 0 and cart()["lines"][9]["part"]["cents"] == 244
    with pytest.raises(Refused):
        order(total - 1)
    with pytest.raises(Refused):
        m.act("engineer", "sofia", "order_parts", {"job": "HW-1046", "cents": total})
    order(total)
    assert m.ledger.of("customer:you") == wallet - total and m.turn(m.jobs["HW-1046"])["who"] == "engineer"
    for late in ("choose_part", "set_spares", "parts_ordered"):
        with pytest.raises(Refused):
            m.act("customer", "", late, {"job": "HW-1046"})
    m.act("engineer", "sofia", "parts_received", {"job": "HW-1046"})
    assert cart()["cents"] == total and sum(m.ledger.balance.values()) == 0


# -- who sees what -----------------------------------------------------------

def test_strangers_see_the_checks_but_not_the_design(m):
    new_job(m, title="Secret lamp", brief="SECRET-BRIEF")
    seen = json.dumps(m.view("engineer", "mei"))
    assert "Secret lamp" in seen and "SECRET-BRIEF" not in seen
    job = next(j for j in m.view("engineer", "mei")["jobs"] if j["title"] == "Secret lamp")
    assert job["checks"] and "bom" not in job and "files" not in job


def test_nobody_else_sees_a_running_order(m):
    assert "HW-1045" in json.dumps(m.view("engineer", "mei"))
    assert "HW-1045" not in json.dumps(m.view("engineer", "jonas")["jobs"])
    with pytest.raises(Refused):
        m.act("engineer", "jonas", "ask", {"job": "HW-1045"})


def test_jurors_see_no_names_and_no_votes(m):
    view = json.dumps(m.view("juror")["jobs"])
    assert "Lin" not in view and "Robin" not in view and '"lin"' not in view
    panel = m.view("juror")["jobs"][0]["deals"][0]["cases"][0]["panel"]
    assert [p["vote"] for p in panel] == [None] * 9 and sum(bool(p["seal"]) for p in panel) == 8


def test_the_customer_never_gets_the_delivery_address(m):
    assert "workshop address" not in json.dumps(m.view("customer"))
    assert m.view("engineer", "mei")["ship_to"]


# -- files and words ---------------------------------------------------------

def test_sample_files_match_their_hashes(m):
    for name, size, sha, url in seed.SAMPLE_FILES:
        data = (STATIC / url).read_bytes()
        assert (len(data), hashlib.sha256(data).hexdigest()) == (size, sha), name
    for _, url in seed.PHOTOS:
        assert (STATIC / url).exists()


def words_in_python():
    for name in ("market", "seed", "api", "parts", "trial"):
        for n in ast.walk(ast.parse((ROOT / "web" / f"{name}.py").read_text())):
            if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "T" and isinstance(n.args[0], ast.Constant):
                yield n.args[0].value
    # refusals raised by the order rules reach the page as they are
    for n in ast.walk(ast.parse((ROOT / "hwnet" / "orders.py").read_text())):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") in ("IllegalMove", "PermissionError", "ValueError") and n.args and isinstance(n.args[0], ast.Constant):
            yield n.args[0].value


def words_in_scripts():
    for f in (STATIC / "js").glob("*.js"):
        if f.name != "zh.js":
            for a, b in re.findall(r"\bt\((?:'((?:[^'\\]|\\.)*)'|\"([^\"]*)\")", f.read_text()):
                yield (a or b).replace("\\'", "'")


def test_everything_is_translated(m):
    text = (STATIC / "js" / "zh.js").read_text()
    zh = json.loads(text[text.index("{"):text.rindex("}") + 1])
    shown = {*words_in_python(), *words_in_scripts(), *(c[0] for c in seed.CITIES), *(p["about"] for p in parts.CATALOG),
             *(f["ask"] for p in parts.CATALOG for f in p.get("fits", []) if "ask" in f), *(memo for *_, memo in m.ledger.entries)}
    assert sorted(w for w in shown if w and w not in zh) == []
    for en, cn in zh.items():
        assert set(re.findall(r"\{\w+\}", en)) == set(re.findall(r"\{\w+\}", cn)), en


# -- the server --------------------------------------------------------------

SID = {"x-session": "a" * 20}


@pytest.fixture
def web():
    return TestClient(create_app())


def test_visitors_do_not_share_a_sandbox(web):
    def state(sid):
        return web.post("/api/state", json={}, headers=sid).json()

    web.post("/api/act", json={"role": "demo", "action": "skip_days", "args": {"days": 5}}, headers=SID)
    assert state(SID)["skipped"] == 5 and state({"x-session": "b" * 20})["skipped"] == 0
    assert state(SID)["books"]["balanced"]
    assert web.post("/api/state", json={}).status_code == 400
    web.post("/api/reset", json={}, headers=SID)
    assert state(SID)["skipped"] == 0


def test_bad_requests_are_answered(web):
    def call(name, body):
        return web.post(f"/api/{name}", json=body, headers=SID)

    for name, body in [("nope", {}), ("act", {"role": "customer", "action": "__init__"}), ("act", {"role": "customer", "action": "fund", "args": {"job": []}}),
                       ("find", {"lat": "x", "lon": 1}), ("split", {}), ("state", {"role": "engineer", "who": "nobody"}), ("state", {"extra": 1})]:
        r = call(name, body)
        assert r.status_code == 200 and r.json()["error"], (name, body)
    assert call("file", {}).status_code == call("state", []).status_code == 400


def test_uploads_are_private_limited_and_never_run(web, monkeypatch):
    def put(name, kind, data=b"x"):
        return web.post(f"/api/upload?name={name}", content=data, headers=SID | {"content-type": kind})

    page = put("a.html", "text/html", b"<script>").json()["id"]
    r = web.get(f"/api/files/{SID['x-session']}/{page}")
    assert r.content == b"<script>" and r.headers["content-type"] == "application/octet-stream" and "attachment" in r.headers["content-disposition"]
    assert web.get(f"/api/files/{'c' * 20}/{page}").status_code == 404
    photo = put("p.png", "image/png").json()["id"]
    assert web.get(f"/api/files/{SID['x-session']}/{photo}").headers["content-type"] == "image/png"
    monkeypatch.setattr("web.server.MAX_FILE", 10)
    assert put("big", "image/png", b"x" * 11).status_code == 413
    monkeypatch.setattr("web.server.MAX_SESSION_BYTES", 20)
    assert put("one", "image/png", b"x" * 9).status_code == 200 and put("two", "image/png", b"x" * 9).status_code == 413
    web.post("/api/reset", json={}, headers=SID)
    assert put("again", "image/png", b"x" * 9).status_code == 200


def test_pages_only_load_their_own_files(web):
    r = web.get("/")
    assert r.status_code == 200 and "default-src 'self'" in r.headers["content-security-policy"]
    assert not re.search(r"(src|href)=\"https?:", r.text)


def test_the_saved_chain_reading_knows_every_node_and_who_is_paid():
    n = json.loads((STATIC / "network.json").read_text())
    assert all(x["name"] for x in n["neurons"])
    assert [x["name"] for x in n["neurons"] if x["role"] == "miner" and not x["burned"]] == ["hw-miner-4"]


# -- the trial for outside engineers -----------------------------------------

SEED = "5a" * 16


def test_the_trial_exam_is_the_validators_exam(web):
    def exam(**kw):
        return web.post("/api/exam", json={"seed": SEED, **kw}, headers=SID).json()

    task = diagnosis.generate(bytes.fromhex(SEED))
    first = exam(measured=["vV5"])
    assert first["parts"] == task.public()["parts"] and "result" not in first and "fault" not in first
    assert first["history"][0]["reading"] == task.measure(diagnosis.Measurement("voltage", "V5"))
    right = exam(measured=["vV5"], answer=[task.fault.part, task.fault.type])["result"]
    assert right["score"] == diagnosis.grade(task, {"part": task.fault.part, "fault": task.fault.type}, 1) == 0.98
    for bad in ({"measured": ["vV5"] * 11}, {"measured": ["x"]}, {"measured": ["vNOPE"]}, {"seed": "zz"}, {"answer": ["R1"]}):
        assert exam(**bad)["error"], bad


def test_a_reply_is_scored_again_from_what_was_done():
    task = diagnosis.generate(bytes.fromhex(SEED))
    record = {"boards": [{"seed": SEED, "measured": ["vV5", "vV3V3"], "answer": [task.fault.part, task.fault.type], "seconds": 61, "score": 7}], "walk": 4, "answers": {"work": "电源板"}}
    code = base64.urlsafe_b64encode(json.dumps(record).encode()).decode().rstrip("=")
    got = trial.read(f"hello\nhwnet-trial-1:{code}\nbye")
    assert got["boards"][0]["result"]["score"] == 0.96 and got["answers"]["work"] == "电源板"
    with pytest.raises(ValueError):
        trial.read("nothing here")
