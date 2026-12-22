"""The parts agent: turns a parts list into a shop cart that a person can check.

It works by rules, not by a language model: read the line, apply the engineer's
change, look the part up in ``parts.json``, check stock, choose a quantity. Where the
list leaves something open it says what to check and waits for the customer.

``parts.json`` holds Digi-Key part numbers, prices and stock as read from the
product pages on the date in ``read``. Nothing here contacts the shop.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlencode

CATALOG = json.loads((Path(__file__).parent / "parts.json").read_text(encoding="utf-8"))
BY_SKU = {p["sku"]: p for p in CATALOG}
SPARES = 5  # extra pieces of each tiny resistor and capacitor
OPTIONS = 4
CART = "https://www.digikey.com/classic/ordering/fastadd.aspx"
CART_LIMIT = 1_700  # characters the shop accepts in one link

SIZE = re.compile(r"(?<!\d)(0201|0402|0603|0805|1206|1210)(?!\d)")
OHMS = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*([kKM])?\s*(?:Ω|\u2126|(?i:ohms?)\b)|(?<![\w.])(\d+)([RrkKM])(\d*)(?!\w)|(?<![\w.])(\d+\.\d+)([kKM])(?!\w)")
FARADS = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*([pnuµμ])F?(?!\w)|(?<![\w.])(\d+)([pnuµμ])(\d+)(?!\w)", re.I)
VOLTS = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*V(?!\w)", re.I)
DIELECTRICS = ["X5R", "X7R", "C0G"]  # each can stand in for those before it
PLAIN = {"resistor", "res", "capacitor", "cap", "ceramic", "mlcc", "smd", "thick", "film", "carbon", "metal", "tht", "through", "hole", "axial", "leaded", "w"}


def T(text: str) -> str:
    """Marks text for translation; ``static/js/zh.js`` must have an entry for it."""
    return text


def say(text: str, **args) -> dict:
    return {"text": text, "args": args}


def compact(text: str) -> str:
    return re.sub(r"[^a-z0-9+]", "", text.lower())


def words(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:\.\d+)?|[a-z]+", text.lower()))


def passive(text: str) -> dict | None:
    """Reads "4k7 0402" or "100 nF 0402 X7R". None if the line says anything else, such as "10k slide potentiometer"."""
    size, volts = SIZE.search(text), VOLTS.search(text)
    dielectric = next((d for d in DIELECTRICS if d in text.upper().replace("NP0", "C0G").replace("COG", "C0G")), None)
    rest = VOLTS.sub(" ", SIZE.sub(" ", re.sub(r"X5R|X7R|C0G|COG|NP0", " ", text, flags=re.I)))
    if m := FARADS.search(rest):
        a, unit, whole, unit2, part = m.groups()
        kind, value = "C", float(a or f"{whole}.{part}") * {"p": 1, "n": 1e3}.get((unit or unit2).lower(), 1e6)
    elif m := OHMS.search(rest):
        a, unit, whole, unit2, part, b, unit3 = m.groups()
        kind, value = "R", float(a or b or f"{whole}.{part or 0}") * {"k": 1e3, "m": 1e6}.get((unit or unit2 or unit3 or "").lower(), 1)
    else:
        return None
    left = rest[: m.start()] + " " + rest[m.end():]
    if not set(re.findall(r"[^\W\d_]+", left.lower())) <= PLAIN:
        return None
    return {"kind": kind, "value": value, "size": size and size[1], "volts": float(volts[1]) if volts else 0, "dielectric": dielectric}


def count_refs(ref: str) -> int | None:
    """"C1-C4, C7" names five places on the board. None if the text is not a list of references."""
    n = 0
    for piece in filter(None, re.split(r"[,;\s]+", re.sub(r"\s*(?:-|–|\.\.+)\s*", "-", ref.strip()))):
        m = re.fullmatch(r"([A-Za-z]+)(\d+)(?:-([A-Za-z]*)(\d+))?", piece)
        if not m or (m[3] and m[3] != m[1]) or (m[4] and int(m[4]) < int(m[2])):
            return None
        n += int(m[4]) - int(m[2]) + 1 if m[4] else 1
    return n or None


# -- finding parts -------------------------------------------------------------

def by_number(text: str) -> list[tuple[int, dict, list]]:
    """Parts named by their number. Extra letters mean another part, so only whole numbers count."""
    tokens, found = {compact(x) for x in re.split(r"[\s,;]+", text)} - {""}, []
    for p in CATALOG:
        # a bare number such as 4960 could be anything unless the maker is named too
        if compact(p["sku"]) in tokens or (compact(p["mpn"]) in tokens and (not p["mpn"].isdigit() or p["maker"].lower() in text.lower())):
            found.append((0, p, []))
        elif fit := next((f for f in p.get("fits", []) if "code" in f and compact(f["code"]) in tokens), None):
            found.append((0, p, [say(fit["ask"])] if "ask" in fit else []))
    return found


def by_words(text: str) -> list[tuple[int, dict, list]]:
    have, found = words(text), []
    for p in CATALOG:
        if fit := next((f for f in p.get("fits", []) if "words" in f and words(f["words"]) <= have), None):
            found.append((fit.get("rank", 0), p, [say(fit["ask"])] if "ask" in fit else []))
    return found


def by_value(want: dict) -> list[tuple[int, dict, list]]:
    found = []
    for p in CATALOG:
        if p.get("kind") != want["kind"] or abs(p["value"] - want["value"]) > want["value"] * 1e-6 or p.get("volts", 1e9) < want["volts"]:
            continue
        asks = []
        if want["size"] is None:
            asks.append(say(T("The list gives no size. This part has legs, for a through-hole board.")) if p["size"] == "leaded" else say(T("The list gives no size. This one is {size}."), size=p["size"]))
        elif p["size"] != want["size"]:
            continue
        if want["dielectric"] and DIELECTRICS.index(p["dielectric"]) < DIELECTRICS.index(want["dielectric"]):
            asks.append(say(T("The list asks for {a}, this is {b}."), a=want["dielectric"], b=p["dielectric"]))
        found.append((len(asks), p, asks))
    return found


def search(text: str, change: str = "") -> tuple[list[tuple[int, dict, list]], dict | None]:
    """Candidates for one line, and what became of the engineer's change to it."""
    want = passive(text)
    if change:
        if named := by_number(change):
            return named, say(T("Engineer's change applied: {x}"), x=label(named[0][1]))
        sizes = set(SIZE.findall(change)) - {want and want["size"]}
        if want and len(sizes) == 1:
            want["size"] = sizes.pop()
            return by_value(want), say(T("Engineer's change applied: {x}"), x=want["size"])
    return by_number(text) or (by_value(want) if want else by_words(text)), None


# -- quantities and prices -----------------------------------------------------

def label(p: dict) -> str:
    """Some makers use bare numbers, which say nothing without the name."""
    return f"{p['maker']} {p['mpn']}" if p["mpn"].isdigit() else p["mpn"]


def cost(p: dict, units: int) -> int:
    """Cents for this many shop units. Shop prices have five decimals."""
    each = next(price for at, price in reversed(p["price"]) if at <= units)
    return (units * round(each * 100_000) + 500) // 1_000


def offer(p: dict, need: int, spares: bool) -> dict | None:
    """How many to buy: what is needed plus spares, or a price step up where more pieces cost less."""
    base = -(-need // p["pack"])
    if not p["price"] or p["stock"] < base:
        return None
    small = p.get("size", "leaded") != "leaded"
    want = -(-(need + SPARES * (spares and small)) // p["pack"])
    units = min(p["stock"], want)
    best = min([units, *(at for at, _ in p["price"] if units < at <= p["stock"])], key=lambda n: (cost(p, n), n))
    notes = []
    if p["pack"] > 1:
        notes.append(say(T("Sold in packs of {n}"), n=p["pack"]))
    if best > units:
        notes.append(say(T("Buying {a} costs less than buying {b}"), a=best, b=units))
    elif units > base and small:
        notes.append(say(T("{n} spares included"), n=units - need))
    if p["status"] == "last_stock":
        notes.append(say(T("No longer made, last stock. Fine for one device, not for a series.")))
    if p["status"] == "not_new":
        notes.append(say(T("The maker advises against it for new designs. Still sold.")))
    return {**{k: p[k] for k in ("sku", "maker", "about", "url", "stock", "read")}, "mpn": label(p), "units": best, "pieces": best * p["pack"], "cents": cost(p, best), "short": units < want, "notes": notes}


# -- the cart ------------------------------------------------------------------

def line(i: int, b: dict, change: str, pick: dict, spares: bool) -> dict:
    need = pick.get("need", b["qty"])
    out = {"i": i, "ref": b["ref"], "asked": b["part"], "need": need, "change": change, "state": "missing", "part": None, "options": [], "asks": [], "notes": []}
    if pick.get("own"):
        return {**out, "state": "own"}
    found, applied = search(b["part"], change)
    ranked = []
    for rank, p, asks in found:
        if o := offer(p, need, spares):
            ranked.append((rank, o["short"], o["cents"], {**o, "asks": asks}))
    ranked.sort(key=lambda x: x[:3])
    out["options"] = [o for *_, o in ranked[:OPTIONS]]
    if applied:
        out["notes"].append(applied)
    # say so when a better or cheaper match was passed over because the shop has too few
    top = ranked[0] if ranked else (9, False, 0)
    for rank, p, _ in found:
        if p["stock"] < need + SPARES and (rank < top[0] or (rank == top[0] and not top[1] and p["price"] and cost(p, need) < top[2])):
            out["notes"].append(say(T("Skipped {maker} {mpn}: {n} in stock"), maker=p["maker"], mpn=p["mpn"], n=p["stock"]))
    if typed := pick.get("typed"):
        return {**out, "state": "ready", "part": {"sku": typed["sku"], "mpn": typed["sku"], "maker": "", "about": T("Entered by hand, not checked by the agent"), "url": "", "stock": None, "read": None,
                                                  "units": need, "pieces": need, "cents": need * typed["cents"], "notes": [], "asks": []}}
    if not out["options"]:
        return out
    chosen = next((o for o in out["options"] if o["sku"] == pick.get("sku")), None)
    out["part"] = chosen or out["options"][0]
    out["asks"] = list(out["part"]["asks"])
    if change and not applied:
        out["asks"].insert(0, say(T("The agent could not read the engineer's change. Choose the part yourself.")))
    places = count_refs(b["ref"])
    if places and places != need:
        out["asks"].append(say(T("The list names {a} places on the board but asks for {b} pieces."), a=places, b=need))
    out["state"] = "ready" if chosen or not out["asks"] else "check"
    return out


def cart_links(lines: list[dict]) -> list[str]:
    """Links that fill a cart at Digi-Key, no account or key needed. A long list takes more than one."""
    links, fields, n = [], [], 0
    for x in lines:
        if not x["part"] or x["state"] != "ready":
            continue
        for start in (n + 1, 1):
            new = [(f"part{start}", x["part"]["sku"]), (f"qty{start}", x["part"]["units"]), (f"cref{start}", x["ref"][:40])]
            if start == 1 or len(f"{CART}?{urlencode(fields + new)}") <= CART_LIMIT:
                break
        if start == 1 and fields:
            links.append(f"{CART}?{urlencode(fields)}")
            fields = []
        fields, n = fields + new, start
    return [*links, f"{CART}?{urlencode(fields)}"] if fields else links


def plan(bom: list[dict], review: list[dict] | None = None, picks: dict[int, dict] | None = None, spares: bool = True) -> dict:
    """The whole cart. ``review`` is the engineer's verdict on each line, ``picks`` what the customer has settled."""
    review, picks = review or [{"ok": True}] * len(bom), picks or {}
    lines = [line(i, b, "" if r["ok"] else r.get("note", ""), picks.get(i, {}), spares) for i, (b, r) in enumerate(zip(bom, review))]
    bought = [x for x in lines if x["part"]]
    return {"lines": lines, "cents": sum(x["part"]["cents"] for x in bought), "open": sum(x["state"] in ("check", "missing") for x in lines),
            "spares": spares, "read": min((x["part"]["read"] for x in bought if x["part"]["read"]), default=None), "links": cart_links(lines)}
