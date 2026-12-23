# Testnet evidence, NetUID 757

Read from the public Bittensor testnet, public information only.

- `testnet-757-round-0.json`: the first validator round. The validator committed to its secret, examined three
  miners, and set weights with commit-reveal. The chain later revealed 0.85 to UID 0 (the owner, withheld as burn)
  and 0.15 to UID 2. `incentive` was still 0 when this was read, because the reveal came after that epoch was settled.
  It stayed 0 at the next epoch too (block 8717595). The chain settles rewards by stake majority, and the owner's
  hotkey (UID 0) held about 95% of the stake without setting weights. `deploy run` now runs a validator for that
  hotkey as well. Both validators belong to the same person.
- `testnet-757-incentives.json`: read at block 8720445 on 23 December. With both validators voting, the chain settled
  incentives of 0.85 for UID 0 and 0.15 for UID 2, matching the weights. First seen after the epoch at block 8718315.

**No alpha has reached a miner on testnet yet.** Incentive is the share the chain assigns. Subtensor then burns the
miner share of every hotkey that belongs to the subnet owner's coldkey, and all our testnet miners do. So
`miner_emission_burned` is 1.0 and UID 2 holds 0 alpha. A miner on its own coldkey is paid: `scripts/demo.py` checks
this on a local chain running the official runtime.

All five hotkeys belong to one operator and run on one computer. The three miners are programs of different skill,
not people. UIDs 3 and 4 scored below the 0.6 pass mark and earned nothing.

Check it yourself with any Bittensor client connected to `test`, reading the weights and metagraph of NetUID 757.
