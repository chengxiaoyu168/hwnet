"""Sample people and orders, so a visitor lands in a working marketplace.

Everyone here is invented. The orders are not faked states: each one is played
through ``Market.act``, so the books, late fees and jury draws are what the rules give.
"""

from __future__ import annotations

import random
import time

from hwnet.jury import Juror
from hwnet.orders import DAY

from .market import CUSTOMER, SKILLS, Market, T
from .matching import Engineer, Record

HISTORY = 21  # days before now at which the sample story starts
CITIES = [  # name, latitude, longitude
    ("Shenzhen", 22.54, 114.06), ("Shanghai", 31.23, 121.47), ("Beijing", 39.90, 116.41), ("Hong Kong", 22.32, 114.17), ("Taipei", 25.03, 121.57),
    ("Tokyo", 35.68, 139.69), ("Seoul", 37.57, 126.98), ("Singapore", 1.35, 103.82), ("Bengaluru", 12.97, 77.59), ("Dubai", 25.20, 55.27),
    ("Nairobi", -1.29, 36.82), ("Lagos", 6.52, 3.38), ("Istanbul", 41.01, 28.98), ("Warsaw", 52.23, 21.01), ("Berlin", 52.52, 13.41),
    ("Eindhoven", 51.44, 5.47), ("Paris", 48.86, 2.35), ("London", 51.51, -0.13), ("Lisbon", 38.72, -9.14), ("New York", 40.71, -74.01),
    ("Austin", 30.27, -97.74), ("San Francisco", 37.77, -122.42), ("Mexico City", 19.43, -99.13), ("São Paulo", -23.55, -46.63), ("Sydney", -33.87, 151.21),
]
PLACE = {c[0]: c for c in CITIES}

# id, name, city, skills, $/h, usual days, languages, online, capacity, exam, build, orders, how good, bio
PEOPLE = [
    ("mei", "Mei Tanaka", "Tokyo", "smd tht firmware debug", 42, 3, "Japanese, English", 1, 3, .94, .96, 46, .97, T("Small sensor boards and displays. Fine-pitch rework under a microscope.")),
    ("jonas", "Jonas Weber", "Berlin", "smd debug wiring enclosure", 48, 4, "German, English", 1, 2, .91, .93, 38, .95, T("Bring-up and debugging. I send scope shots with every hand-in.")),
    ("lin", "Lin Haoran", "Shenzhen", "smd tht wiring enclosure", 26, 2, "Chinese, English", 1, 4, .88, .94, 52, .93, T("Ten minutes from the parts market, so missing parts rarely cost a day.")),
    ("amara", "Amara Obi", "Lagos", "tht wiring debug", 18, 4, "English", 1, 2, .86, .88, 19, .92, T("Repair background. Good at finding out why a board does nothing.")),
    ("sofia", "Sofia Duarte", "Lisbon", "smd firmware wiring", 34, 3, "Portuguese, English, Spanish", 1, 2, .83, .90, 24, .91, T("Battery-free USB gadgets, ESP32 firmware flashing and tests.")),
    ("arjun", "Arjun Nair", "Bengaluru", "smd tht firmware debug wiring", 21, 3, "English, Hindi", 1, 3, .90, .89, 33, .90, T("Student lab lead. Reflow oven, hot air and a tidy bench.")),
    ("chloe", "Chloe Martin", "Paris", "smd enclosure wiring", 39, 5, "French, English", 0, 2, .74, .87, 15, .89, T("Boards inside printed enclosures, with clean cable runs.")),
    ("diego", "Diego Rojas", "Mexico City", "tht wiring enclosure", 20, 4, "Spanish, English", 1, 2, .71, .84, 12, .87, T("Controllers and desk gadgets, through-hole and wiring harnesses.")),
    ("noor", "Noor Rahman", "Dubai", "smd debug firmware", 37, 3, "Arabic, English", 0, 1, .87, .91, 21, .93, T("Fault finding on boards other people gave up on.")),
    ("kim", "Kim Seo-yeon", "Seoul", "smd tht firmware enclosure", 36, 2, "Korean, English", 1, 2, .85, .92, 28, .94, T("Keyboards and small controllers. Usually ready in two days.")),
    ("tom", "Tom Fletcher", "Austin", "tht wiring debug enclosure", 45, 5, "English", 1, 1, .69, .81, 9, .84, T("Workshop with a laser cutter and printers.")),
    ("li", "Li Na", "Shanghai", "smd tht wiring", 24, 3, "Chinese", 1, 3, .79, .88, 17, .90, T("Sensor boards in small batches, one to twenty pieces.")),
    ("piotr", "Piotr Zieliński", "Warsaw", "smd firmware debug", 27, 4, "Polish, English", 1, 2, .82, .72, 2, .95, T("New here. Embedded engineer by day, building in the evenings.")),
    ("grace", "Grace Wanjiru", "Nairobi", "tht wiring smd", 16, 4, "English, Swahili", 1, 2, .77, .80, 1, .93, T("New here. I run a repair stall and passed the standard build last week.")),
]


class SampleBeacon:
    """The sample dispute draws its jury from a real block: the one that registered subnet 757."""

    def height(self) -> int:
        return 8_716_550

    def seed(self, number: int) -> tuple[str, str]:
        return "0x1894d16ec20b69967aad619c5fa7ce567eced8531bf36b3c288cd05efdf89ef8", "testnet"


def add_people(m: Market) -> None:
    now = m.now
    m.customers = {CUSTOMER: {"name": "Robin Vale"}, "customer:ines": {"name": "Ines Kaya"}, "customer:oskar": {"name": "Oskar Lind"}, "customer:wei": {"name": "Wei Zhang"}}
    for c in m.customers:
        m.ledger.move("world", c, 500_000, T("simulated top-up"))
    for i, name, city, skills, rate, days, langs, online, cap, exam, build, n, good, bio in PEOPLE:
        rnd = random.Random(i)
        records = []
        for k in range(n):
            lost = n > 5 and rnd.random() > good + 0.05
            records.append(Record(
                at=now + (HISTORY - rnd.uniform(2, 88)) * DAY, checks=1.0 if rnd.random() < good else rnd.choice((0.75, 0.8, 0.9)), on_time=rnd.random() < good,
                rating=2 if lost else rnd.choices((5, 4, 3), (good, (1 - good) * 3, (1 - good) * 1.2))[0], reworked=rnd.random() > good, lost=lost))
        records.sort(key=lambda r: r.at)
        _, lat, lon = PLACE[city]
        m.engineers[i] = Engineer(i, name, city, lat, lon, skills.split(), rate * 100, days, bio, langs.split(", "), bool(online), cap, 0, exam, build, f"{city}, workshop address on file", records)
        m.ledger.move("world", i, 100_000, T("simulated top-up"))
    rnd = random.Random("jurors")
    for k in range(1, 41):
        m.jurors.append(Juror(f"Juror {k:02d}", frozenset(rnd.sample(SKILLS, 4)) | {"smd"}, frozenset({rnd.choice(PEOPLE)[0]}) if k % 4 == 0 else frozenset()))


def rng(name, low, high, unit):
    return {"kind": "range", "name": name, "low": low, "high": high, "unit": unit}


def yes(name):
    return {"kind": "yes", "name": name}


def part(ref, name, qty=1):
    return {"ref": ref, "part": name, "qty": qty}


DISPLAY = dict(
    title=T("Desk weather display"), image="display", skills=["smd", "firmware"], budget=18_000, days=4, safe=True,
    brief=T("A 2.4 inch screen on a small stand that shows temperature, humidity and the day's forecast. The board, firmware and printed case are finished. I need one working unit."),
    checks=[rng(T("3.3 V rail with USB at 5 V"), 3.2, 3.4, "V"), rng(T("Current with the screen on"), 60, 180, "mA"), rng(T("Temperature against a reference"), -1, 1, "°C"), yes(T("Screen shows live data for 2 hours without a restart"))],
    bom=[part("U1", "ESP32-S3-WROOM-1-N8"), part("U2", "AP2112K-3.3TRG1"), part("U3", "SHT31-DIS-B"), part("DS1", "2.4 in SPI TFT, ILI9341"), part("J1", "USB-C receptacle, 16 pin"), part("R3, R4", "4.7 kΩ 0402", 2), part("C1-C6", "100 nF 0402 X7R", 6), part("C7, C8", "10 µF 0805", 2)])
PAD = dict(
    title=T("Four-key macro pad"), image="pad", skills=["smd", "enclosure"], budget=12_000, days=4, safe=True,
    brief=T("Four keys and a knob for video editing, powered and connected over USB-C. The case is two printed halves held by four screws."),
    checks=[rng(T("Supply current at idle"), 10, 60, "mA"), yes(T("All four keys and the knob register on a computer")), yes(T("All LEDs light in the right order")), rng(T("Gap between the case halves"), 0, 0.4, "mm")],
    bom=[part("U1", "RP2040"), part("U2", "W25Q16JV"), part("SW1-SW4", "Kailh hot-swap socket", 4), part("ENC1", "EC11 rotary encoder"), part("D1-D4", "SK6812-MINI-E", 4), part("J1", "USB-C receptacle, 16 pin"), part("Y1", "12 MHz crystal, 3225")])
AIR = dict(
    title=T("Room air sensor"), image="sensor", skills=["smd", "wiring"], budget=26_000, days=5, safe=True,
    brief=T("A small white box that measures CO2, temperature and humidity and reports over Wi-Fi. Runs from any USB charger."),
    checks=[rng(T("3.3 V rail with USB at 5 V"), 3.2, 3.4, "V"), rng(T("CO2 reading in fresh air"), 380, 480, "ppm"), yes(T("Joins Wi-Fi and reports every minute")), yes(T("Runs for 12 hours without a restart"))],
    bom=[part("U1", "ESP32-C3-MINI-1"), part("U2", "AP2112K-3.3TRG1"), part("U3", "SCD41-D-R2"), part("J1", "USB-C receptacle, 16 pin"), part("R1, R2", "4.7 kΩ 0402", 2), part("C1-C4", "100 nF 0402 X7R", 4)])
SOIL = dict(
    title=T("Plant moisture stick"), image="board", skills=["tht", "wiring"], budget=8_000, days=3, safe=True,
    brief=T("A stick for one plant pot with a three-colour light: dry, fine, too wet. USB-powered."),
    checks=[rng(T("Supply voltage at the board"), 4.75, 5.25, "V"), yes(T("Light changes between dry and wet soil"))],
    bom=[part("U1", "ATtiny85"), part("D1", "RGB LED, common cathode"), part("R1-R3", "330 Ω", 3), part("P1", "Capacitive soil probe v1.2")])
CLIMATE = dict(
    title=T("Greenhouse climate monitor"), image="board", skills=["smd", "firmware"], budget=16_000, days=4, safe=True,
    brief=T("Shows temperature and humidity on a small screen and sends them over Wi-Fi. Layout, firmware and the bare board are ready. I need one assembled unit."),
    checks=[rng(T("3.3 V rail with USB at 5 V"), 3.2, 3.4, "V"), rng(T("Temperature against a reference"), -1, 1, "°C"), yes(T("Joins Wi-Fi and reports every minute"))],
    bom=[part("U1", "ESP32-S3-WROOM-1-N8"), part("U2", "AP2112K-3.3TRG1"), part("U3", "SHT31-DIS-B"), part("DS1", "2.4 in SPI TFT, ILI9341"), part("J1", "USB-C receptacle, 16 pin"),
         part("R1, R2", "5.1 kΩ 0402", 2), part("R3, R4", "4.7 kΩ 0402", 2), part("C1-C4", "100 nF 0402 X7R", 4), part("C5, C6", "10 µF 0805", 2), part("H1-H4", "M2.5 brass standoff, 8 mm", 4)])
OPEN = [  # other people's jobs, on the engineers' board
    ("customer:ines", 0.4, "Istanbul", dict(title=T("Stage light remote"), image="pad", skills=["smd", "wiring"], budget=15_000, days=5, safe=True, brief=T("Six buttons and a slider that send DMX over USB."),
        checks=[yes(T("Every button and the slider send the right value"))], bom=[part("U1", "RP2040"), part("U2", "MAX3485"), part("RV1", "60 mm slide potentiometer")])),
    ("customer:oskar", 1.2, "Berlin", dict(title=T("Beehive scale logger"), image="sensor", skills=["tht", "wiring", "debug"], budget=21_000, days=6, safe=True, brief=T("Reads four load cells and logs the weight every ten minutes."),
        checks=[rng(T("Error with a 10 kg reference weight"), -50, 50, "g")], bom=[part("U1", "ESP32-C3-MINI-1"), part("U2", "HX711"), part("LC1-LC4", "50 kg load cell", 4)])),
    ("customer:wei", 2.1, "Shanghai", dict(title=T("Badge with a paper screen"), image="board", skills=["smd", "firmware"], budget=4_500, days=3, safe=True, brief=T("A name badge with a 1.54 inch e-paper screen. One prototype."),
        checks=[yes(T("Screen refreshes over USB"))], bom=[part("U1", "ESP32-S3-MINI-1"), part("DS1", "1.54 in e-paper, SSD1681")])),
]
SAMPLE_FILES = [  # name, size, sha256, url
    ("desk-display-wiring.txt", 397, "c437003b16a1e984a11018285cbb2a7b0e0b0611ebacbd22e761f844e6925896", "samples/desk-display-wiring.txt"),
    ("macro-pad-layout.txt", 311, "bdc2c1756a4e456f1463d5caf12c0be790d223fd2e69fe361d4bc621a69119cd", "samples/macro-pad-layout.txt"),
    ("air-sensor-notes.txt", 268, "53d99b052b11ec6201214db04481e07f82b425e15a8e2fbdfc5195c517d2cc8e", "samples/air-sensor-notes.txt"),
]
PHOTOS = [("proof-top.webp", "img/proof-top.webp"), ("proof-meter.webp", "img/proof-meter.webp")]


def post(m: Market, spec: dict, city: str, who: str = CUSTOMER, files=()) -> str:
    _, lat, lon = PLACE[city]
    job = m.do_post_job(who, city=city, lat=lat, lon=lon, files=list(files), **spec)
    m.jobs[job].sample = True
    return job


def fill(m: Market) -> Market:
    """Write three weeks of history, then let the clock run."""
    real = time.time()

    def at(days_ago: float) -> None:
        m.frozen = m.ledger.now = real - days_ago * DAY

    def play(who_role: str, who: str, action: str, **args) -> None:
        m.act(who_role, who, action, args)

    at(HISTORY)
    beacon, m.beacon = m.beacon, SampleBeacon()
    add_people(m)
    wiring, layout, notes = (m.add_file(n, "text/plain", size, sha, url) for n, size, sha, url in SAMPLE_FILES)
    photos = [m.add_file(n, "image/webp", 0, "", url) for n, url in PHOTOS]

    # finished: posted, built, rated, receipt signed
    at(20)
    j = post(m, SOIL, "London")
    play("customer", "", "open_design", job=j, engineer="amara")
    play("engineer", "amara", "quote", job=j, price=7_600, days=3, bom=[{"ok": True}] * 4)
    play("customer", "", "accept_quote", job=j, engineer="amara")
    play("customer", "", "fund", job=j)
    play("demo", "", "play_next", job=j)  # the parts
    for days_ago in (16, 14.5, 14, 13.5, 11, 10.5):
        at(days_ago)
        play("demo", "", "play_next", job=j)
    play("customer", "", "rate", job=j, stars=5, text=T("Works first time and the solder joints look great."))
    at(7)
    m.tick()

    # in dispute: delivered, then the customer's own test failed
    at(12)
    j = post(m, AIR, "London", files=[notes])
    play("customer", "", "open_design", job=j, engineer="lin", text=T("Hi! The vents on the case must stay clear, otherwise the CO2 value drifts."))
    play("engineer", "lin", "quote", job=j, price=24_000, days=5, bom=[{"ok": True}] * 5 + [{"ok": False, "note": T("Use 0603 for C1 to C4, the 0402 parts are out of stock.")}], text=T("Clear. I will leave a 4 mm gap above the sensor."))
    play("customer", "", "accept_quote", job=j, engineer="lin")
    play("customer", "", "fund", job=j)
    play("demo", "", "play_next", job=j)
    at(9)
    play("engineer", "lin", "parts_received", job=j)
    at(5)
    play("engineer", "lin", "submit", job=j, photos=photos, readings=[3.31, 422, True, True], note=T("Fresh-air value taken at an open window. Log attached to the video."))
    play("customer", "", "approve", job=j)
    play("engineer", "lin", "ship", job=j)
    at(1)
    play("demo", "", "deliver", job=j)
    at(0.2)
    play("customer", "", "open_dispute", job=j, reason=T("The box shows 900 to 1100 ppm next to an open window. Another meter in the same spot shows 430. The sensor sits right against the case."), remedy="rework", failed=[1], share_chat=True)
    play("engineer", "lin", "reply_case", job=j, text=T("It read 422 ppm here before I packed it. The sensor may have moved in transit."))

    # being built
    at(5)
    j = post(m, PAD, "London", files=[layout])
    play("customer", "", "auto_assign", job=j, sort_by=["rank", "speed"])
    eng = m.turn(m.jobs[j])["engineer"]
    play("engineer", eng, "quote", job=j, price=11_500, days=4, bom=[{"ok": True}] * 7, text=T("All parts are common. I have the switches here to test the fit."))
    play("customer", "", "accept_quote", job=j, engineer=eng)
    play("customer", "", "fund", job=j)
    at(4.6)
    play("demo", "", "play_next", job=j)
    at(1.4)
    play("engineer", eng, "parts_received", job=j)
    at(0.3)
    play("engineer", eng, "propose_milestone", job=j, bps=4_000)
    play("engineer", eng, "say", job=j, text=T("Board is soldered and enumerates over USB. The case halves come off the printer tonight."))

    # waiting for the customer's decision
    at(9)
    j = post(m, DISPLAY, "London", files=[wiring])
    play("customer", "", "open_design", job=j, engineer="mei", text=T("Could you keep the USB port aligned with the slot in the stand?"))
    play("engineer", "mei", "quote", job=j, price=17_500, days=4, bom=[{"ok": True}] * 8, text=T("Yes, I will fit the board into the stand before soldering the port."))
    play("customer", "", "accept_quote", job=j, engineer="mei")
    play("customer", "", "fund", job=j)
    play("demo", "", "play_next", job=j)
    at(4)
    play("engineer", "mei", "parts_received", job=j)
    at(0.15)
    play("engineer", "mei", "submit", job=j, photos=photos, readings=[3.29, 121, 0.3, True], note=T("Port lines up with the stand. Two-hour run is in the second half of the video."))
    play("engineer", "mei", "say", job=j, text=T("Handed in. Tell me if you want the screen a little darker at night, that is a one-line change."))

    # paid, and the parts agent has a cart ready
    at(1.1)
    j = post(m, CLIMATE, "London")
    play("customer", "", "open_design", job=j, engineer="sofia")
    play("engineer", "sofia", "quote", job=j, price=15_500, days=4, bom=[{"ok": i != 7, "note": T("Use 0603 here, the pads on the board are 0603.") if i == 7 else ""} for i in range(10)],
         text=T("Everything else is clear. I have flux and stencils for this size."))
    play("customer", "", "accept_quote", job=j, engineer="sofia")
    at(0.05)
    play("customer", "", "fund", job=j)

    for who, days_ago, city, spec in OPEN:
        at(days_ago)
        post(m, spec, city, who)
    m.frozen, m.beacon = None, beacon
    m.tick()
    m.version = 1
    return m
