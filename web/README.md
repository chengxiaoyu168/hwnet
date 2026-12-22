# Marketplace page

```bash
python -m web                       # http://localhost:8000
python -m web --offline             # never contact testnet
python -m web --host 0.0.0.0        # reachable from other machines
```

Every visitor gets a private sandbox with 14 sample engineers and a few orders at different stages. The bar at the
bottom skips days, so late fees and dispute windows can be shown in seconds. Reset restores the first state.

## What is real

- Order states, deadlines, late fees, refunds and the double-entry books are `hwnet/orders.py`.
- A jury is drawn by `hwnet/jury.py` from the first testnet block after the complaint. Without a connection a local
  random number is used and the page says so.
- Receipts are signed with throwaway sr25519 keys and checked by `hwnet/receipts.py`. The page burns no alpha, so the
  check answers "burn not found on chain".
- The parts agent is `parts.py`. Its part numbers, prices and stock were read from Digi-Key's product pages; each entry
  carries the date and the page. Its link fills a real cart there, without an account or a key.
- The Network page reads subnet 757 from testnet once a minute. `network.json` is the reading shown when it cannot.

Money, couriers, engineers, customers and the other jurors are simulated. So is the parts order: nothing is bought. There are no accounts: anyone can switch
roles, which is what a demo needs and a public service must not have. Sandboxes live in memory and end with the server.

## Rules of this layer

Matching filters first (skills, free capacity, distance, rating, online), then averages the criteria the customer
ticked, each scaled from the worst to the best candidate.

The leaderboard uses the last 90 days: checks passed 40%, on time 20%, rating 20%, no lost disputes 10%, exam 10%,
multiplied by `orders / (orders + 5)`. It decides who is offered work. The weights on chain are separate.

Auto-assign invites five engineers at a time from the top. Under $50, 15% of jobs are offered to newcomers first.

## The parts agent

It works by fixed rules, not a language model, so the same list always gives the same cart.

1. Read the line: a part number, a resistor or capacitor value with its size, or a description.
2. Apply the engineer's change, for example "use 0603".
3. Look for matches in `parts.json`. A similar number is another part: `-N16R8` never becomes `-N8`.
4. Drop what is out of stock and say so.
5. Choose a quantity: packs, 5 spares of tiny parts, and the next price step where more pieces cost less.
6. Ask when the list leaves something open. The customer or the engineer settles it, and nothing is ordered before that.

It knows the 33 parts in `parts.json`. For anything else a person enters the shop's number and price. Live prices for every
part need a Digi-Key API key; [placing real orders by API](https://www.digikey.com/en/resources/api-solutions-faqs) also
needs a Digi-Key credit account. The cart link follows
[Digi-Key's FastAdd format](https://forum.digikey.com/t/digikey-fastadd-bulk-add-parts-into-a-digikey-cart-via-third-party-tooling-and-urls/61356/1). On 23 December 2026 a link with three
parts filled a real cart with the right parts, quantities and references. Two of the three prices had gone up since the
snapshot, and the shop added an estimated tariff to two parts, so the page says its total leaves tariffs out.

## Files

| Path | What it does |
|---|---|
| `matching.py` | Filters, ranking, leaderboard |
| `market.py` | Jobs, conversations, orders and disputes, and what each role may see |
| `parts.py`, `parts.json` | The parts agent and the parts it knows |
| `seed.py` | Sample people and orders, played through the real rules |
| `network.py` | Testnet reader, jury block, receipt keys. `python -m web.network` refreshes `network.json` |
| `api.py`, `server.py` | The calls the page makes, sandboxes, uploads |
| `preview.py` | Builds a copy that runs without a server, for sharing as a static page |
| `static/` | The page. No build step. `js/zh.js` holds the Chinese text |

Tests: `python -m pytest -q tests/test_web.py`. Fonts are Red Hat Display, Text and Mono (SIL Open Font License).
`vendor/htm-preact.js` is htm 3.1.1 with Preact (Apache 2.0, MIT).
