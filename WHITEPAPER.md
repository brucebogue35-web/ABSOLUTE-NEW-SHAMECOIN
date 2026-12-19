# SHAME COIN — Technical Specification v4.0

**Created, owned and developed by Bruce Bogue — Auckland, New Zealand, December 2026**

SHAME COIN (ticker **SHAME**) is a new proof-of-work cryptocurrency secured by **SHAMEHASH**, a new
memory-touching hash algorithm. It runs on its own blockchain from its own genesis block, so it is not a fork
or copy of another coin's chain.

## 1. Coin parameters

| Parameter | Value |
|---|---|
| Name / ticker | SHAME COIN / SHAME |
| Smallest unit | 1 blush = 0.00000001 SHAME |
| PoW algorithm | SHAMEHASH v1 |
| Target block time | 30 seconds |
| Maximum supply | **900,000,000,000,000 SHAME** (hard cap) |
| Halving | Every 2 years = 2,103,840 blocks; each 2-year period mints half of what is left (450T, 225T, 112.5T, …) |
| Block reward | **213,894,592.74469541 SHAME** at launch, halved every 2,103,840 blocks |
| Rewarded blocks | 115,711,200 (55 halvings, ≈110 years); fees only afterwards |
| Premine | None. Every coin is mined |
| Developer and network fees | 19,050 SHAME every 120th block (about once an hour; taken from that block's reward, while the reward is at least 19,050 SHAME) **plus all transaction fees**, both paid to the owner's permanent address `Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS` |
| Difficulty algorithm | LWMA, 60-block window (~30 min), recalculated every block |
| Coinbase maturity | 10 blocks |
| Minimum fee | 1,000 blush (0.00001 SHAME) |
| Max transactions / block | 2,000 |
| Signatures | Ed25519 (RFC 8032) |
| Addresses | Base58Check, version byte 0x3F (addresses start with **S**) |
| Default port | 19420 (HTTP/JSON API + peer sync) |

### Genesis block
Height 0, timestamp 2026-12-08 00:00 NZDT, coinbase message:

> SHAME COIN v4 genesis | SHAMEHASH | 900T supply, halving every 2 years | owner Bruce Bogue | Auckland NZ

The genesis coinbase pays 0 SHAME to the developer address `Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS`, which locks
that address into the genesis block ID. From block 24,000 (v4.1.0) the hourly fee payout goes to Bruce Bogue's
new developer wallet `SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9` instead; the genesis block and all earlier blocks are unchanged.
Nodes refuse to start on mainnet if their genesis doesn't match:

Mainnet genesis hash: `007e4f776a3c5d1d04b802d98a16f34ac4398b6e24a6960b2ede313b86c71851`

## 2. SHAMEHASH v1

SHAMEHASH is built only from standard primitives (BLAKE2b, SHAKE256, SHA3-256), so every platform gets the
same result without third-party code.

```
seed   = BLAKE2b-512(header, personalisation = "SHAMEHASH.Bogue1")
pad    = SHAKE256(seed) -> 262,144 bytes   (4,096 cells x 64 bytes)
state  = seed
for r in 0 .. 1023:
    i      = uint32_le(state[0..4]) mod 4096
    cell   = pad[i]
    state  = BLAKE2b-512(state || cell || uint32_le(r))
    pad[i] = state XOR cell
result = SHA3-256(state || seed[0..32])
```

A block is valid when `int(result, big-endian) <= target`.

What this design does:
* **Data-dependent reads.** Each round's address comes from the previous round's output, so the work can't be
  run in parallel inside a single hash.
* **Write-back.** Cells change during the hash, so a miner must hold the full 256 KiB pad per nonce instead of
  recomputing cells on demand.
* **Domain separation.** The personalisation string `SHAMEHASH.Bogue1` keeps SHAMEHASH outputs from colliding
  with plain BLAKE2b uses elsewhere.

Test vector: `SHAMEHASH("") = ffa215bd700efa7f95042fe45b31a81a18e2e527e3c9caebab3ea78e0b599fbe`

## 3. Block header (124 bytes)

| Field | Size | Encoding |
|---|---|---|
| version | 4 | uint32 LE |
| height | 8 | uint64 LE |
| prev_hash | 32 | raw |
| merkle_root | 32 | SHA3-256 binary tree of txids |
| timestamp | 8 | uint64 LE |
| target | 32 | uint256 BE |
| nonce | 8 | uint64 LE (**last**, so miners only rewrite the tail) |

Block hash = SHAMEHASH(header). Rules: the parent must be known, the target must equal the LWMA result, the
timestamp must be later than the median of the last 11 blocks and no more than 2 hours in the future.

## 4. Transactions and ledger

SHAME COIN uses an **account model**: each address has a balance and a nonce. A transaction is
`{from_pub, to, amount, fee, nonce, memo, sig}`. The txid is the SHA3-256 hash of the canonical JSON payload.
The signature covers `"SHAMECOIN-tx-v4|" + network + "|" + payload`, so a transaction signed for one network
(mainnet or regtest), or for an earlier SHAME COIN network (v3 and before), can't be replayed on this one. Nonces must be sequential, which stops the same
transaction being replayed on the same chain.

The first transaction in each block is the coinbase. It pays exactly `reward(height) + fees` and becomes
spendable after 10 more blocks.

```
H        = 2,103,840                     # blocks in 2 years at 30 s
R0       = (900e12 SHAME / 2) / H        # = 21,389,459,274,469,541 blush = 213,894,592.74469541 SHAME
era      = (height - 1) // H
reward   = R0 >> era   for 1 <= height, era < 55
           0           otherwise (genesis, and after 55 halvings)
```

Each 2-year period therefore mints half of what remains. The total ever mined is
899,999,999,999,999.35 SHAME. Nodes also reject any block that would push total supply over
900,000,000,000,000 SHAME.

**Developer and network fees.** Every node keeps a running total of the transaction (network) fees in each block;
miners never receive them. On every 120th block (about once an hour) the miner's coinbase pays the block reward minus
19,050 SHAME, and a second coinbase transaction pays the developer address 19,050 SHAME **plus every network fee saved
up since the last payout**, in one payment. The running total then goes back to zero. The 19,050 SHAME is charged while
the block reward is at least 19,050 SHAME (the first 14 halving periods); the hourly network-fee payout continues
forever. Other blocks carry no developer payout at all. Nodes reject any block that pays early, leaves out, shrinks or
redirects the hourly payout. Because the 19,050 SHAME comes out of the block reward, total supply and the 900 trillion
cap are unchanged.

## 5. Consensus and networking

* **Fork choice:** the chain with the most cumulative work wins. Reorganisations rebuild the ledger from genesis
  along the new best chain, and transactions from the abandoned branch go back into the mempool.
* **Peers:** nodes talk over HTTP/JSON. New blocks and transactions are pushed to peers. Every 5 seconds a node
  also polls its peers and pulls missing blocks, walking back automatically if it finds a deeper fork.

## 6. GPU mining (the only miner)
The reference software mines on the GPU only; it ships no CPU miner. (Nodes still compute SHAMEHASH on the CPU
to *verify* blocks: that is one hash per block, not mining.)

`shamecoin/shamehash.cl` is an OpenCL implementation of SHAMEHASH v1. Each work-item hashes one nonce and owns
256 KiB of GPU memory for its pad. The kernel is checked to produce bit-identical results to the reference
implementation. Miners self-test it on the GPU before mining, and every GPU solution is re-checked on the CPU
before it's submitted.

### Pool mining: shamehash-stratum/1
Pools are outside consensus: a pool block is an ordinary block whose coinbase pays the pool wallet.
The reference pool speaks newline-delimited JSON over TCP (default port 3333). Each connection gets a 16-bit
extranonce that fills the top 16 bits of the 64-bit nonce, so connections search disjoint nonce ranges.
Jobs carry the 116-byte header prefix; a share is a nonce whose SHAMEHASH is at or below the connection's
share target `T_share = (2^256 - 1) / d`, never harder than the block target. Difficulty `d` retargets towards one
share per 10 s (at most ×4 or ÷4 per step). Rewards use PPLNS over the last `2 × D_network` share-difficulty:
fee `f` = 1% is kept, the rest is split pro rata (rounding remainder kept by the pool), credited after
`COINBASE_MATURITY + 2` confirmations, and paid as standard signed transactions above a minimum payout.

### Block explorer
The official website includes a block explorer (`/explorer`). It is outside consensus: it reads the node's
public JSON API (`/info`, `/blocks`, `/block`, `/tx`, `/balance`, `/mempool`), derives each sender's address
from its public key with the same rule as the wallet, and keeps an in-memory index of blocks, transactions
and per-address history that follows the node's best chain, unwinding any reorganised blocks.

## 7. Roadmap ideas
* Binary P2P protocol and peer discovery
* GUI wallet
