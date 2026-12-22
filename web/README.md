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
- The Network page reads subnet 757 from testnet once a minute. `network.json` is the reading shown when it cannot.

Money, couriers, engineers, customers and the other jurors are simulated. There are no accounts: anyone can switch
roles, which is what a demo needs and a public service must not have. Sandboxes live in memory and end with the server.

## Rules of this layer

Matching filters first (skills, free capacity, distance, rating, online), then averages the criteria the customer
ticked, each scaled from the worst to the best candidate.

The leaderboard uses the last 90 days: checks passed 40%, on time 20%, rating 20%, no lost disputes 10%, exam 10%,
multiplied by `orders / (orders + 5)`. It decides who is offered work. The weights on chain are separate.

Auto-assign invites five engineers at a time from the top. Under $50, 15% of jobs are offered to newcomers first.

## Files

| Path | What it does |
|---|---|
| `matching.py` | Filters, ranking, leaderboard |
| `market.py` | Jobs, conversations, orders and disputes, and what each role may see |
| `seed.py` | Sample people and orders, played through the real rules |
| `network.py` | Testnet reader, jury block, receipt keys. `python -m web.network` refreshes `network.json` |
| `api.py`, `server.py` | The calls the page makes, sandboxes, uploads |
| `preview.py` | Builds a copy that runs without a server, for sharing as a static page |
| `static/` | The page. No build step. `js/zh.js` holds the Chinese text |

Tests: `python -m pytest -q tests/test_web.py`. Fonts are Red Hat Display, Text and Mono (SIL Open Font License).
`vendor/htm-preact.js` is htm 3.1.1 with Preact (Apache 2.0, MIT).
