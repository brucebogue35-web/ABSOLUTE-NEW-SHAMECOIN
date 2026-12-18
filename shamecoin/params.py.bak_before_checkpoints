"""SHAME COIN consensus parameters.

SHAME COIN - a new proof-of-work cryptocurrency using the SHAMEHASH algorithm.
Created and developed by Bruce Bogue, Auckland, New Zealand (2026).

Changing anything in this file creates a different (incompatible) network.
"""

COIN_NAME = "SHAME COIN"
TICKER = "SHAME"
ALGORITHM = "SHAMEHASH"
DEVELOPER = "Bruce Bogue"
VERSION = "4.0.1"
OWNER = "Bruce Bogue"                  # sole owner and developer of SHAME COIN

# 1 SHAME = 100,000,000 blush (smallest unit)
UNIT_NAME = "blush"
COIN = 100_000_000

# Monetary policy (v2): 900,000,000,000,000 SHAME maximum supply, HALVING EVERY 2 YEARS.
# Each 2-year period mints half of what is left:
#   years 0-2: 450 trillion, years 2-4: 225 trillion, years 4-6: 112.5 trillion, ... and so on.
# 2 years = 730.5 days = 63,115,200 s = 2,103,840 blocks at 30 s per block.
# Starting reward = (900 trillion / 2) / 2,103,840 = 213,894,592.74469541 SHAME per block,
# halved (integer shift) every 2,103,840 blocks. Rewards reach zero after 55 halvings (~110 years);
# the total ever mined is 899,999,999,999,999.35 SHAME (0.65 SHAME short of the cap from
# rounding to whole blush). After that, miners are paid by transaction fees only.
MAX_SUPPLY = 900_000_000_000_000 * COIN
HALVING_INTERVAL = 2_103_840           # blocks (= 2 years at 30 s blocks)
HALVING_YEARS = 2
INITIAL_REWARD = (MAX_SUPPLY // 2) // HALVING_INTERVAL   # 21,389,459,274,469,541 blush
BLOCK_REWARD = INITIAL_REWARD          # the reward in the first 2 years (kept for compatibility)
MAX_HALVINGS = INITIAL_REWARD.bit_length()               # 55 - the reward is 0 from then on
LAST_REWARD_HEIGHT = MAX_HALVINGS * HALVING_INTERVAL     # 115,711,200

# Developer and network fees (consensus rules - every node enforces them; they cannot be switched
# off in the miner). ALL fees are paid to the owner and developer, Bruce Bogue, ONCE AN HOUR:
#   * the developer fee: 19,050 SHAME every 120th block (~1 hour at 30 s blocks), taken from that
#     block's reward, and
#   * the network fees: every transaction fee from the last 120 blocks, saved up by every node and paid
#     out in that same hourly block (miners never receive transaction fees).
# Both go to the same address, DEVELOPER_ADDRESS below, in one payment every 120 blocks.
# The 19,050 SHAME is paid while the block reward is at least 19,050 SHAME (the first 14 halving
# periods, ~28 years); the hourly network-fee payout continues forever.
# Total supply is unchanged, so the 900,000,000,000,000 SHAME cap still holds.
#
# PERMANENT. This address is Bruce Bogue's and is locked into the genesis block (block 0 pays it).
# Editing it changes the genesis block, so an edited copy is a different network: its nodes refuse
# to start on mainnet (MAINNET_GENESIS_HASH check below) and real SHAME COIN nodes never sync with it.
DEVELOPER_ADDRESS = "Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS"
DEV_FEE = 19_050 * COIN
DEV_FEE_INTERVAL = 120                 # blocks (~1 hour at 30 s blocks)

TARGET_BLOCK_TIME = 30            # seconds (target ~30 s per block)
DIFFICULTY_WINDOW = 60            # LWMA retarget window (blocks, ~30 minutes)
MAX_TARGET = (1 << 256) - 1
MAX_FUTURE_DRIFT = 2 * 60 * 60    # seconds a block timestamp may be ahead
MEDIAN_TIME_SPAN = 11
COINBASE_MATURITY = 10            # blocks before mined coins can be spent
MAX_BLOCK_TXS = 2_000
MIN_FEE = 1_000                   # blush per transaction

GENESIS_MESSAGE = ("SHAME COIN v4 genesis | SHAMEHASH | 900T supply, halving every 2 years | "
                   "owner Bruce Bogue | Auckland NZ")
GENESIS_TIMESTAMP = 1_796_641_200  # 2026-12-08 00:00:00 NZDT

# Every transaction signature covers this label, so a transaction signed for an earlier SHAME COIN
# network (v3 and before) can never be replayed on this one.
TX_DOMAIN = "SHAMECOIN-tx-v4"

DEFAULT_RPC_PORT = 19_420
ADDRESS_VERSION = 0x3F            # Base58Check leading byte -> addresses start with "S"


class Network:
    """Main network or a regression-test network with easy difficulty."""

    def __init__(self, name, initial_target, genesis_target):
        self.name = name
        self.initial_target = initial_target
        self.genesis_target = genesis_target


# ~4,096 SHAMEHASH attempts per block to start with; LWMA adjusts from there.
MAINNET = Network("mainnet", MAX_TARGET >> 12, MAX_TARGET >> 4)
# Regtest: blocks found in a handful of hashes - used by the automated tests.
REGTEST = Network("regtest", MAX_TARGET >> 1, MAX_TARGET >> 1)

NETWORKS = {"mainnet": MAINNET, "regtest": REGTEST}


def halving_era(height: int) -> int:
    """0 for blocks 1-2,103,840 (years 0-2), 1 for the next 2 years, and so on."""
    return (height - 1) // HALVING_INTERVAL if height >= 1 else 0


def block_reward(height: int) -> int:
    """Starting reward, halved every HALVING_INTERVAL blocks (2 years). 0 for the genesis block."""
    if height < 1:
        return 0
    era = halving_era(height)
    if era >= MAX_HALVINGS:
        return 0
    return INITIAL_REWARD >> era


def next_halving_height(height: int) -> int:
    """First block of the next halving period after `height`."""
    return (halving_era(max(1, height)) + 1) * HALVING_INTERVAL + 1


def is_fee_payout_height(height: int) -> bool:
    """True for the hourly payout blocks (every DEV_FEE_INTERVAL-th block), where the developer fee
    and the saved-up network fees are paid to the developer in one payment."""
    return height >= 1 and height % DEV_FEE_INTERVAL == 0


def dev_fee(height: int) -> int:
    """Developer fee paid in this block (19,050 SHAME every DEV_FEE_INTERVAL-th rewarded block, ~1 hour)."""
    if height % DEV_FEE_INTERVAL == 0 and block_reward(height) >= DEV_FEE:
        return DEV_FEE
    return 0


def developer_address_set() -> bool:
    from .crypto import is_valid_address
    return is_valid_address(DEVELOPER_ADDRESS)


# The official mainnet genesis block ID. It commits to DEVELOPER_ADDRESS. If the address (or any
# other genesis setting) is edited, the genesis ID no longer matches and the node refuses to start.
MAINNET_GENESIS_HASH = "007e4f776a3c5d1d04b802d98a16f34ac4398b6e24a6960b2ede313b86c71851"

# THE OFFICIAL SHAME COIN CHAIN IS ABSOLUTE (Bruce Bogue, 11 December 2026).
# Every mainnet node must contain these exact blocks. A chain with any other block at these heights
# is rejected, however much mining work it has. Only Bruce Bogue adds checkpoints, in official releases.
CHECKPOINTS = {
    "mainnet": {
        4968: "000001913305d3054c60e910c25090fc16405e80fd998d8c9577a23d26721b93",
    },
}
# A running node never replaces more than this many of its own blocks with another chain, so a
# miner with more GPU power cannot mine a hidden chain and swap it in for the real one.
MAX_REORG_DEPTH = 10

# Official website and node list. On mainnet, nodes ask the official website which public nodes
# to connect to (at start and every 10 minutes), so nobody has to type an IP address.
# The list is not trusted for anything else: every node it names must still have the same
# genesis block, and every block is fully checked as usual.
OFFICIAL_WEBSITE = "https://bdude.tail08d105.ts.net"
SEED_LIST_URLS = [OFFICIAL_WEBSITE + "/seeds.json"]
# Official GitHub repository (the dashboard shows its release download count)
GITHUB_REPO = "brucebogue35-web/ABSOLUTE-NEW-SHAMECOIN"
SEED_REFRESH_SECONDS = 600
MAX_SEED_NODES = 16
