# hwnet (working title)

A Bittensor subnet whose commodity is **verified ability to turn a design into a working board**.
Customers bring a finished design and parts list. Miners are hardware engineers who build it.
Validators keep testing whether each engineer can really do the work.

Entry for the 2026 Bittensor Global Hackathon, track *Build a Subnet*. [中文说明](README.zh.md)

**[Demo video](https://chengxiaoyu168.github.io/hwnet/)** (3 min 47 s, English narration and captions). Money, couriers, jurors and board
results in it are simulated.

**[Pitch deck](docs/pitch-deck.pdf)** (PDF, 15 slides). The pictures in it are renders, not photos of built boards.

**Status, 23 Dec 2026:** the whole loop runs on a private local chain. The subnet is registered
on Bittensor testnet as **NetUID 757** (block 8716551). Validators set
weights there, and the chain settles [matching incentives](evidence/README.md). A miner on its
own wallet received 11.26 alpha in the first epoch that counted it. All nodes are still run by us; no outside
engineer has joined yet.

## Run it

Needs Python 3.10 to 3.14 and Node 22. Tested on Linux with Python 3.11 to 3.13; macOS is untested.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
bash scripts/setup-local.sh   # local chain with the official Subtensor v501 runtime
python scripts/demo.py        # whole loop, about 80 seconds
python -m pytest -q           # unit tests, about 10 seconds
```

The demo registers a subnet, three miners and a validator, runs two hardware orders (one goes to the
jury), burns alpha for each, examines the miners over signed HTTP, sets weights, waits for Yuma
consensus, checks that incentives equal the weights, and has an auditor recheck everything.

## Marketplace page

```bash
python -m web                 # then open http://localhost:8000
```

Post a design, filter engineers or have one assigned, then follow one order through quote, escrow, parts,
hand-in, rework, jury, delivery and receipt. Switch between customer, engineer and juror at the top, and
between English and Chinese. It needs no wallet and no local chain. Details: [web/README.md](web/README.md).

Without installing: **[open the page](https://chengxiaoyu168.github.io/hwnet/app/)**. Hardware engineers can
**[take a 20-minute trial](https://chengxiaoyu168.github.io/hwnet/try/)** with the exam our miners take.

## Testnet

```bash
python -m hwnet.deploy status --wallet my-wallet   # read-only
python -m hwnet.deploy up     --wallet my-wallet   # register, start, stake; asks before every transaction
python -m hwnet.deploy run    --wallet my-wallet   # three miners and two validators
python -m hwnet.deploy proof                       # read weights and incentives back
python -m hwnet.deploy add-miner --wallet my-wallet --miner-wallet my-miner   # optional: a miner the chain pays
python scripts/rehearse_deploy.py                  # the same steps on the local chain
```

Step by step in Chinese: [docs/testnet.zh.md](docs/testnet.zh.md). To run the nodes on a small server, without
putting any coldkey there: `scripts/cloud.sh`, [docs/server.zh.md](docs/server.zh.md). Until the first standard build passes, the
validator runs with `--bootstrap`: the exam pays its 15% and everything else is withheld.

## Incentive mechanism

| Evidence | Share of miner emission | How it is scored |
|---|---|---|
| Fault-finding exam | 15% | A random faulty circuit per miner. Right part 50%, right fault 30%, few measurements 20% |
| Standard build | 25% | The same small board for everyone. Self-test 60%, workmanship 25%, on time 15% |
| Real orders | up to 60% | Quality of delivered orders, capped by the alpha each order burned |
| Unearned remainder | the rest | Goes to the owner UID, which the chain withholds |

**Wash trading loses money.** An order pays its miner at most `0.8 x alpha burned x quality`. Both sides
are alpha, so no price feed is needed. A burn is made in one miner's name, counts once, and earns only
during the 140 tempos after its block, so it cannot be claimed by others or re-dated.

**Validators can be checked.** A validator commits to a secret on chain, a later block hash is mixed in,
and that seeds the exams. Afterwards it publishes the secret with every reading and signed answer.
`python -m hwnet.cli audit report.json --previous earlier.json --network local` recomputes all of it.

## Real and simulated

| Real | Simulated or missing |
|---|---|
| Subtensor runtime, registration, burns, commitments, weights, Yuma | Block production is on demand, one validator |
| Signed miner and validator traffic, exams, grading, audit | The three demo miners are programs, not people |
| Order states, late fees, bond, jury draw, sealed votes, double-entry books | Money, couriers, jurors' opinions |
| Scoring code for the standard build | The boards themselves: no physical board has been built yet |

Local-only shortcuts: a 5-block tempo set with the development sudo key, commit-reveal off (it needs the
public drand beacon), and registration through polkadot.js because SDK 11 requires MEV Shield.

## Known limits

- **A program can ace the exam.** The included `Expert` solver scores about 0.96. The exam is a liveness
  and floor signal, and it pays nothing until the miner has passed a physical build.
- Device-signed self-tests can be emulated in software. The plan adds video with a fresh code and spot
  checks of returned boards.
- Missing receipts can only be noticed if customers or engineers send them to validators themselves.
- The parts agent fills a cart from the parts list, but it knows only 33 parts, its prices are a dated snapshot, and no order is
  placed for real.
- Not built yet: device firmware, jury appeals, damaged-parts claims.

## Layout

| Path | What it does |
|---|---|
| `hwnet/circuit.py`, `diagnosis.py`, `solvers.py` | Circuit simulator, exam and grading, reference solvers |
| `hwnet/miner.py`, `validator.py`, `audit.py` | Miner node, validator rounds, independent recheck |
| `hwnet/builds.py`, `receipts.py`, `rewards.py` | Standard-build score, order receipts, weights |
| `hwnet/orders.py`, `jury.py` | Order states and escrow books, random jury |
| `hwnet/chain.py`, `cli.py`, `config.py` | Bittensor SDK calls, commands, every tunable number |
| `hwnet/deploy.py` | Testnet deployment, one resumable step at a time |
| `web/` | Marketplace page: matching, leaderboard, order flow, parts agent, server |
| `localnet/`, `scripts/` | Local chain, demo |
| `docs/standard-build.zh.md` | Parts and wiring of the standard board (Chinese) |

## Prior work

All code here was written during the hackathon. The way `localnet/genesis.mjs` builds a genesis from the
runtime follows an approach the team used in an earlier project, EmbodiedArena.

## License

[MIT](LICENSE)
