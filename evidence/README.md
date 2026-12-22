# Testnet evidence, NetUID 757

Read from the public Bittensor testnet, public information only.

- `testnet-757-round-0.json`: the first validator round. The validator committed to its secret, examined three
  miners, and set weights with commit-reveal. The chain later revealed 0.85 to UID 0 (the owner, withheld as burn)
  and 0.15 to UID 2. `incentive` was still 0 when this was read, because the reveal came after that epoch was settled.

All five hotkeys belong to one operator and run on one computer. The three miners are programs of different skill,
not people. UIDs 3 and 4 scored below the 0.6 pass mark and earned nothing.

Check it yourself with any Bittensor client connected to `test`, reading the weights and metagraph of NetUID 757.
