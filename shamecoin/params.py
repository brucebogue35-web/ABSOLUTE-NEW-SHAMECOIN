"""SHAME COIN consensus parameters.

SHAME COIN - a new proof-of-work cryptocurrency using the SHAMEHASH algorithm.
Created and developed by Bruce Bogue, Auckland, New Zealand (2026).

Changing anything in this file creates a different (incompatible) network.
"""

COIN_NAME = "SHAME COIN"
TICKER = "SHAME"
ALGORITHM = "SHAMEHASH"
DEVELOPER = "Bruce Bogue"
VERSION = "4.1.0"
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
# Both go to the same address in one payment every 120 blocks: GENESIS_DEVELOPER_ADDRESS up to
# block 23,999, then the new developer wallet DEVELOPER_ADDRESS from block 24,000 (see below).
# The 19,050 SHAME is paid while the block reward is at least 19,050 SHAME (the first 14 halving
# periods, ~28 years); the hourly network-fee payout continues forever.
# Total supply is unchanged, so the 900,000,000,000,000 SHAME cap still holds.
#
# PERMANENT. The genesis address is Bruce Bogue's and is locked into the genesis block (block 0 pays it).
# Editing it changes the genesis block, so an edited copy is a different network: its nodes refuse
# to start on mainnet (MAINNET_GENESIS_HASH check below) and real SHAME COIN nodes never sync with it.
GENESIS_DEVELOPER_ADDRESS = "Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS"

# NEW DEVELOPER WALLET (Bruce Bogue, 19 December 2026). Same chain, same genesis, same balances:
# from block DEVELOPER_ADDRESS_SWITCH_HEIGHT onward every hourly developer + network fee payout goes
# to the new wallet below instead of the genesis address. Blocks before that height still pay the
# genesis address, so every old block stays valid. Every node must run this version before the
# switch height: an older node rejects the first payout to the new wallet and falls off the chain.
# The new wallet also signs official releases from now on.
DEVELOPER_ADDRESS = "SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9"
DEVELOPER_ADDRESS_SWITCH_HEIGHT = {"mainnet": 24_000, "regtest": 1}


def developer_address(height: int, network: str = "mainnet") -> str:
    """The address that must receive the hourly fee payout in block `height`."""
    switch = DEVELOPER_ADDRESS_SWITCH_HEIGHT.get(network, 1)
    return DEVELOPER_ADDRESS if height >= switch else GENESIS_DEVELOPER_ADDRESS
DEV_FEE = 19_050 * COIN
DEV_FEE_INTERVAL = 120                 # blocks (~1 hour at 30 s blocks)

TARGET_BLOCK_TIME = 30            # seconds (target ~30 s per block)
DIFFICULTY_WINDOW = 60            # LWMA retarget window (blocks, ~30 minutes)
MAX_TARGET = (1 << 256) - 1
MAX_FUTURE_DRIFT = 15 * 60         # seconds a block timestamp may be ahead (15 min: stops time-warp tricks)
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
    return is_valid_address(DEVELOPER_ADDRESS) and is_valid_address(GENESIS_DEVELOPER_ADDRESS)


# The official mainnet genesis block ID. It commits to GENESIS_DEVELOPER_ADDRESS. If the address (or any
# other genesis setting) is edited, the genesis ID no longer matches and the node refuses to start.
MAINNET_GENESIS_HASH = "007e4f776a3c5d1d04b802d98a16f34ac4398b6e24a6960b2ede313b86c71851"

# THE OFFICIAL SHAME COIN CHAIN IS ABSOLUTE (Bruce Bogue, 11 December 2026).
# Every mainnet node must contain these exact blocks. A chain with any other block at these heights
# is rejected, however much mining work it has. Only Bruce Bogue adds checkpoints, in official releases.
CHECKPOINTS = {
    "mainnet": {
        100: "000002c16fdb9f787afa117a8148575aedbfcf54576ec64e3235085a7e54fc94",
        200: "0000008c937f0fd6f2b0bc17556b4c56135cee62a327f0a26b701459697d0906",
        300: "000000dad99bca1991d55170a01bdb73364f47749f7276f4beda29f165cab89f",
        400: "000000f506431cb9b34cac7c0723553cb87d9ce8335448daf31e825b03f4daab",
        500: "0000008c407b3d5f04413c6649d1c118790fe702470c565b3fea66a660d88444",
        600: "0000002ee8b194ca11c992ae10a8aca00740f9a7c246bb024d85233e933fdfc3",
        700: "000000602fa08739241d6d3a385d7d8d9cfdad61bb1903365cff19db7daad1b1",
        800: "000000e0eda71e3f933d746f73532be31ae0fa162bc156add7e461bb470c08b5",
        900: "00000089a12ae68b0c4aff8ab3c25d81be5deecfb54e6fb54691fac658ede791",
        1000: "000000e3ba9d2690cc10ab3d84ec147dc97542f1ae5d89ff4783d21ab6c21370",
        1100: "000000bca65285b6f61e4dc9105080eb43e3d1a7f1e4b281500b07fb67dafc1e",
        1200: "000000986e8f76149e19a86d84c403143b9afd3bbf319fd848284d02a2261a7a",
        1300: "0000008b8fd881418cd18175f1c90ff2e47e72d34cafa4bb393221d8f9503493",
        1400: "000001173646f792d14da50d2b369c58595d5501292a38bd52bfdaf35054cfd4",
        1500: "0000010967aa55da83c7b33822d44d88665e30d8cffeac8a7b1aff64bdd6359d",
        1600: "000000e87fcc1a0cd3414785b8ebd9e368e798b74c74083d103d8e7e16cbc5aa",
        1700: "0000002231fbf1fffb127610d90b4eafa3f2f57e53ee6b847db56a51b89721e7",
        1800: "000000a8582585b14b394e75407f7debab1ad14a08721fa8b9f5a9ef7f78f065",
        1900: "000000b052f96c04da1a023c87e7c3d90505a4d8859806b4d2eac40759b9737f",
        2000: "000000a8e4188f442e12ca20ce4d55470102fc47fcb1ace348c965860f60031c",
        2100: "0000007d9de15206ae3ce98e6348d42c4e364c04b782c599062d1a7fd3f0ac48",
        2200: "000000d81b6b96922b5ad2edb8c96a2f0019516c65292c9be45e5bcd4090a4dd",
        2300: "00000a23d72eac1bb2a97d066b63f4b27756068af31ea9e037100329107578ab",
        2400: "000001286a68a59a8b61ef33bfb8625dc15d3051ed54a7319358beea1559ef6a",
        2500: "00000156097401c5a9d214c0fcdaa0fec80879a47c206493e9200210d58431a9",
        2600: "0000023c7b5fa8b860f4ef3b62a488030b9c7790c0a47fb854568a15dc1f1394",
        2700: "0000024b36c58c2326410d32e8600bf2cf81affea83f8e25571f30b5e515796a",
        2800: "000001f8a0396fff6abe2f9bbb3279d9f7e8d642dc5cd5945fea7ee720520470",
        2900: "0000000c8d79841771abc1fd47f2e4296f07d56cc9e1281c2b831365503fc0aa",
        3000: "00000050adbd3814330309d479646849b7251cd6f176a2093b2306dc8e3a8030",
        3100: "0000006e90f6934494179acf72b05da16119bd2a72ca804d38aa2faba31abfe0",
        3200: "000000508b66394d5ebaddd931e8b2c86e533e5cdff8388c3c157ffde88517a8",
        3300: "0000003a4262d56225540e81c2dfb36f88c0839c1abe2625fe5e676c034981f3",
        3400: "000000f471e849f6a75d7ec49346ea361f168c89c2384a9fd6e152c522e1f345",
        3500: "0000007fbc9f20c04b48738cb4a0438ba7d5237fee56723d4b74a5c93ccf92fa",
        3600: "0000002e82bfa2e7f09c7277cd44cd21c98ad3e65f84c7082500a72bfe4165e4",
        3700: "00000041f2fc5c4d85cb898a349b5460961938c4b9739b0ca8cd994fd401de3b",
        3800: "0000023f33d3c050b2c2bae2568b16bc2ac3951bf477f281720d6a19857e316e",
        3900: "0000046c43ccaf94871f326ac5b7ccb539f34ce321617250efbf7a6e6ed0cbc6",
        4000: "0000050d05705d3953b5bbb67b4851b06487cb92db809ea0799ae8976a97dca3",
        4100: "0000026fc6229eea1c533a2174f00823108a974b4feebcf765abb91a15f77879",
        4200: "000008eb6b6a010ab66679950ebefc8df32240964a0b8db8b0c7c7a33303f83c",
        4300: "00000210c4b18b23dad753d3eef6060ae0e798dd3226fb076b02cc829ec3372f",
        4400: "0000072ecb4d2b7d67f4bfc8fa3e88f3e9adb104b6a37b5e3ae85da089c64ce8",
        4500: "000007735f130c70c24bf70ab3953366ffc58b9768dad496d653d0e6df0d1d3e",
        4600: "0000047ef3bb2d2c2656dcb073e4bd764bb5e66cc1d398cfec0ef69d1093a154",
        4700: "000006cca22b8a9e483c88b1f728c78f88335b9587618028277c42720839d871",
        4800: "0000027fdee3dace1223d556d542d7d5bf0a64aac229c751020f25372c434915",
        4900: "000002eebdeaaf5f1cf34bb486f2a9184c237c605d140a5f936cf61a7560210d",
        4968: "000001913305d3054c60e910c25090fc16405e80fd998d8c9577a23d26721b93",
        5000: "000007a30ed47ea7befbb5393932f16041f3168677cb649681fb4b2350816532",
        5100: "0000019786d7539d9b9e209d3c4623f8a81bfbbcea3b24fea261119c905d3ac8",
        5200: "000009280cf782758ad84b8519d4a16a1b4d5ba22efa955eddc6eee4f1a38a4d",
        5300: "000005c19abc1b586d2d6a732c70a1253d74c19b2bd4436b332edb0daa3ef04f",
        5400: "0000009f1d9237aa99910e0ead23dcbb68e280ab3ad36bc41cb9cad99f0a0e6f",
        5500: "000003829ded5272e071b893ce89e9bee63556189c04a3eea49576778db5c879",
        5600: "000008e315b587167a103e8a92d730754ca83e90c793613246903f74e9bd881a",
        5700: "000004e3dd9a4ad4eff9b060822f22f4387b3cbc728c1be6ca8dc4137e430cd2",
        5800: "0000015e1647a0736297fd6bf845a655ab4bad133a1953482b5cf4c299d414f1",
        5900: "0000006a7673f6d30eb8a0946366776394ee0a421c8e6265051fdc97be349cfe",
        6000: "0000015d69c9bb653a4026e62cb6ce3e1de7750e487aaaacc5a3f73e0bb149e1",
        6100: "0000027a4af207b655a2bce5f7224448ef23f88281e62e3b15bdb20dcfd57310",
        6200: "000000fb68ee696ee22503c81117a5ebf2e90fee1f0eea06cad47ca498431228",
        6300: "000000b7b0d2d6e38b8dad747308068a37acb0e324860c51f339fc8b39aea59c",
        6400: "0000005bfa162cc612bd6e8ad68acbe892aa6b2e903b057b608a78ecfa748b5f",
        6500: "0000006128932c8248bb3b01aeed0a9a0f5612388de4f2c250ae6bb9dda174bf",
        6600: "000000586875343ba607dc55a9ecb8f1c550daa86972cf75584b6b2447548806",
        6700: "0000009d8a48c4ac7e724a3887972b2c29bfed06db6e32b20a9337c784e915a4",
        6800: "000000812ea3974dcce0fd753bf0c6eba0ebac7944c166190c294161a74de1e5",
        6900: "000001331ff8d8ce6efdbc59d3280ce81c361566c03259987a47bed4473e30f3",
        7000: "000000594f97ae98672481b2baa56e3895f762ee5e7ca18bd1eea7bdd3a3da29",
        7100: "00000020032ffd3c648302d6bb81b681deea56082bb761ec0e353fe44721a371",
        7200: "0000007f6e01368b0c2968118029f9a12c96134fef8eb950fc8e90394b0ef832",
        7300: "0000014590a11bb568cf5c0eba54f9dd5ceb269e156b1417d5305ca53ad521e3",
        7400: "0000007ac69ac906c115675245cabe4c6e3beeb989722f3ccae070f83f890e34",
        7500: "0000016d689a8977317b13f05885b76874b4a5c5f024b0b4b594f4cf4c642fa5",
        7600: "000000d2c48b9bee61f64bc3d3fb43edc36b609a6af1cbf5d82f31a570b94461",
        7700: "0000007c01ae168ec0ace5248b177dfd1acb37c163371e1dd76fd2697b736b2c",
        7800: "000000abcf6fcd5b636aa594c65f1cad53f32ec8b6a603a53f94da0e2b9ca900",
        7900: "000001721dfa805da4dd1e9e745c14e5fc759765f69bbc6bc2ffa6b949d1e736",
        8000: "0000006466badd01b9ea0e781236d16f3fab09200cb1c5fc086c88bfa7197f19",
        8100: "00000019e6813d9582ac6a660f455f86d1fee2b18dd2949743588fbe5c0dc6d8",
        8200: "0000021b249d4006536074e689d1be5242f0d0db4949760ef4535f7172bc6601",
        8300: "000002bc22917b9a94ffe7eef41e6887f2386fe59aad7d6303d26fe7c203f606",
        8400: "000001e058f27db01da8ca6755ea89ce0598ff5ea6b4c45cb85e14610585cd04",
        8500: "000001d7b1d1ab10ed65774f5373592cec31c0541755d1bad0263d686ef12477",
        8600: "000000f9711a6be5d0f52022dc430fa828fcef6ebe4c707f2c4828961b64651a",
        8700: "0000003d1bda34f30ebfdcfaf4b4f44c79b2d02cf079866a964cf7e3bad5e2eb",
        8800: "000000e15cfd76ce9b152622a4d972b2866b775a650775a963519765151b4e1d",
        8900: "000001273ba1fda0776d0971b31f7ec7e4bfff26e21cde68335af9e71364c7e5",
        9000: "000001aa2e72750ca0ffbfe9feb7b8e497e51886cdf470208beba2ed34e1d970",
        9100: "0000007c69e4a2672018fb59f8e622df55790306ec5539ca6c3ce65c6f1331e8",
        9200: "00000106be84e31917642c8dee9a9e5c00ebbdf23767fd6560bced5aff7454e2",
        9300: "0000013d4f18b298edac8ea1b67f334e8e805a9edaa878e60a0ec001dc7ff09b",
        9400: "0000004185c4692c9081e739f6851fb0eb02f803751a3159f68402a3edc68b42",
        9500: "000001a807a754488b423cf8c953ccfafe54af809a0b3671fd4fae59ffcea359",
        9600: "0000000c80de4e3f1201a6c8deb13df477caa761f48c5e6c32f0f0e5ae04aadb",
        9700: "000000c493cca01703676af575ee926ab83c2f43fbc0f9593ac886091a3909e9",
        9800: "000002116c9b881fde30105f6a5db96ecd61432bd6a804864fc051d15fb726e1",
        9900: "000000670f2dbbfbf83d81280f985c0485868287b1ad19ade7f04ddbb96064bf",
        10000: "000001d3a72b8d318d523b1f499bf3299dc058b3a62e7cde776a64d9f5962ef4",
        10100: "00000050901b38b77a833eee77bd730a1c97df0150ebb00003f4c587cf76869a",
        10200: "000000f38dc9476d3a3cbda615f00c318e20f95cbca5a2df3183169ce66f04cb",
        10300: "000000e87dcdd900c605cf3ee32332d44b89bc3c0a0e4aafd9a4083549ec142a",
        10400: "0000014339d65a26776ffbdc0f97045c744dd6c79e8ce930973d77ad23c6d973",
        10500: "0000006584f9149e1df1bbed1d34d3f54df2700f560351f5ac5fd3e4544ed028",
        10600: "00000190ab7c053c239c3a24801b007a014d31c3709e3e145ad88ac37fc77b5f",
        10700: "00000205f3b8a85d41210904b8075ff2a17309199864e50cd28765d75a3c26b0",
        10800: "000000c232461f96bb4e0568689374f158b350ff65d9e7357d89774a3cb89f81",
        10900: "0000008023d06ebc02b9e8e608d53f0445734169f5e1ee2069bd856c12a09407",
        11000: "000000854a52780ba11804406a909588ac09575bf3cd09af12e70c3797a366f8",
        11100: "0000002a9d452f65eea080be4311ada23064bfab22d7e9257e99f9ae656f1576",
        11200: "000000c34055aa79c8007ab4325b0773a851083e9a9399236add538a9bf440de",
        11300: "000000dc86d479f2f7bae4bcf7f2595c8649ae5d83842132cb7aeca805398c06",
        11400: "000001abcd2339180b442ce17949e29609594cd903f059c88dd7046917e47dc4",
        11500: "0000013c2d8ca4d00e19101d3e473f490e9cc425b0e6fbdbbe2324db08bc8957",
        11600: "0000007edf4b03d0ffcc04a6acd57dcbc32fe2155f1fc9153ac5ca3dea936f7c",
        11700: "0000001a4a8d068de823a19c740d12fa7d50cf2cf272a9a747a316f490b5f395",
        11800: "00000109b9d73ad678febe49ff0bd63bc949898cc5e296b06d9a7ac20a67d31b",
        11900: "0000020a9871a1e6c89e903e0c70a0891c55ed7a014108946224a0ac1728738f",
        12000: "00000177bbdecc4f5bbe10d8315e1381988469a2cd6bf5216fe671ea1c815c73",
        12100: "000000b7a7bab230619caa62435488762957822dd69f3712ec619d54b8947735",
        12200: "000001d724ef1ab6f6001dfbac07f2763403a41b3587c8a763b736ba2facba0c",
        12300: "000000dee06585b8ffec2b345af5f9c15cf727cf266c99e8d82aecea0dc57632",
        12400: "0000003a9d514be1d9c07115b9e60cd7f6e565e80eca4acc977c5246f89d10bc",
        12500: "000002470ed4b6ed0ac95bf71b49129e3314c7cd94196ca3670a8b6dd65e1a11",
        12600: "00000032f22e39350ac2c97740833070691d0b6b74ec59e13be515c6aa52836a",
        12700: "000001a482eb4ae4d8f0a0186d41a8313e0ab1af1bffdd3dff98263034800c59",
        12800: "000001320b816af1a779c979c96e798f28b41fb0e150b13796e93b004644ddc8",
        12900: "000000cffaef2a1d64c8c936ff91b453c6d48d68f14f290f566656e5d21b6651",
        13000: "000001ef898546dc93ec11187495883f51f0d0b04c23b4ba9879a31f95326db3",
        13100: "000001e27206c48c802a79f93d9e2e2e3e1d0a7496f162551c3dccbb4a30360b",
        13200: "0000006b3a8abb3cc112629e7a92eff07bba0e5f85967f451b54944072cca996",
        13300: "000000d6301c8bf47a61dc2c30b683dad3b7c8f608cd2da0f4c034b939738ea3",
        13400: "00000170e8633f1d9dfec620b0c7320f836286dbcc21ff3a0e8b35edc4a69192",
        13500: "0000019f05a2343869bb95b228be2ac38ff776efc29284f6ed5560f2a939be7f",
        13600: "000002968ef417950e8304546998592c99b7d8627799b2b4f3015697c9e5bc72",
        13700: "00000176457852890b9ac27dba724308d7a7a11a615fdfacda93c70badae85f0",
        13800: "000001d2d3fbae7e4a5a9f0d7c54c24f3332f013e51a217b012243e1ffd70f18",
        13900: "000000ca0b3ae94fdf0772300be46ef384905df52d2afc80d0b18dcec72a1770",
        14000: "0000017e9f2951441d219dbbcf57d039bc7a04e337839062466e8644afd992a4",
        14100: "0000029e3646cd532bc4009979436ff68ace75ce8b014510f71960a8dbb347f2",
        14200: "0000009fcdd9a8feda8770917dbda71eb9e8e2b6f09794a09da44b27537a57b3",
        14300: "0000017054ff6e5ef91f6fe708a62604b6011ba3cc9f1bd7b3c447400ef1fadc",
        14400: "0000014b0c2b3463c267dbcf27b1e4b2fd4572f839364af0b40655e99f535c46",
        14500: "0000001a53447c46e6e78b9fe352601494d952fe3dfff24f6d774dbf3439e932",
        14600: "00000245dfb28a3f7c3dadf536189f7a0188e0f68b8723800818be2fbfe07236",
        14700: "000000bc3d9803f1ab2f845194ef496d213c34e1b3f0fb25c522a2878f030394",
        14800: "0000018a10bd3fdbe4a5ff384ac179946430de63fab0da441e4b451fc83661d1",
        14900: "0000017fbc5f4087ef894bc2d55836aac70fba9e3d6aba6fd9f477cc2df13d07",
        15000: "00000375387519055d3607f21bfb820b6ef4cf783bfab187187c14f4266797ea",
        15100: "000003dadcce5aeb08bcbe4b6f812e3c5e46ba2232c30746ca0eec67602a0467",
        15200: "0000032651e038aa6c0cb3d8492dbe13ebda87beac1a020f5d14e7bbb6576f71",
        15300: "000000de6bc3e0dbba3f3837b9fef9c274ee3817a0e05066fc2528a25048b170",
        15400: "0000007b456e30df6b17bb912b917a09b26417199b35084e0c5a1a0575bf4131",
        15500: "0000028e76ca0b860789e7778a871f7ce83f119b74dc07631e04ad53b6e7a4ee",
        15600: "00000c74e7c1531126d10151c882671135390aef5e917b47df1ef4dfbec975d7",
        15700: "00000deb60db4035bf168db4ac7978d2ffe93c3b5f78f8d1f705d66d0f005153",
        15800: "00000b5103776f7f443ef3eaa7d442e870a8ab179d0767b8480b11ecc7c6e1dc",
        15900: "000005893f90b8ff1ca7034027f528fb6afd4c84115a2b176478d077b6cb84f1",
        16000: "00000aab69f97fb1cb622b16245212c8d4c7a7e1284eb34b7d9fb08ff7c27d4d",
        16100: "00000680b267d0636ef2179bc5a8197e7e2532b6cd680e9173d72c93d362e417",
        16200: "000001007e5142a17123232bed9311682c7e597f8a936fa6014317b657b06379",
        16300: "0000061d44f3a70d1f703376feca93738ff80ea3256862a26a3576b3cb9e43aa",
        16400: "000007e4eb7eab7e6433ee8cb4670dc7c265621df39fc4fdfd32f67469505f2e",
        16500: "0000099343f8b63ed4b8991e917d841d0ee64f122c5db00bdcb908c36bb9ee89",
        16600: "00000ae8a418a60292dbb3e54f473316ac361c6f78aa44e71f20b0eb3f5f993c",
        16700: "00000e6ed367708994de3cb668c4dff6e7a3f50b649f56d2fb061123532d6063",
        16800: "000005a50698544c5dd24e6522fda729798435f9bb32f36067d06da6ce8c9d97",
        16900: "00000ab75dc3e370b8a2f61592fb19b395c9a916551bb8680b1241ae9dd08def",
        17000: "00000366f54e20465b21a21773a07e80de66b936c99949aea8adc8b972954722",
        17100: "000002be3304ac8678aa23193aa4fe458791a3a19f53f8db7ce4ddc1601a4425",
        17200: "0000079822e6ffb1b9f6a2859ceb62ce9ee25156eaa30f2492a0eee12c5c6d6e",
        17300: "0000075326421016d87fcbeabd25cd31cbc3e1a39c3f729317f457363d376271",
        17400: "000008d5ebd8a1794d8d92ddf476d0375517a50826c82ae6e910f599fe3f3735",
        17500: "0000081093e659764f1d4e01cdfbeca65eb2a16f854a3187213073df8cd28b9a",
        17600: "0000034f55c3532e34e7e3a3ac620416e96af8d4812f7fae06a8446fa6b28829",
        17700: "000004d3f14afab81fca523fd46f30f7225a4ca8073f2e9cd964f300d1c328dc",
        17800: "000005eba828d56fb5f6c7c1874ef9beab5d95f2e9e2331c2662cfe86190375c",
        17900: "0000087d015a0344460ed0ea8c7da3c0e061e72e8469505f9259260817c70ec6",
        18000: "0000029789e67d534ad506a9c494750c96b5b5ea2ada584327f3590bf588b02e",
        18100: "0000043b73be9da057da8394c94f296e826fc892584a3a02aa03103785f0cb92",
        18200: "000005d6041ca3c7d2091612572f220de5290badc9ef62a6e04c4a5b38ef3875",
        18300: "0000063701efcabad28d28961aa6734b5c30da51100f42ba43401ba7301ec4ec",
        18400: "0000021e0eb7e091e317e84275c7e6969876bf7f624b12d1a1e2b2005c3fcd4b",
        18500: "0000073a83c715708d42de59c3ced15f8a24fe485f163eeecd8613fba12cd99a",
        18600: "00000125e7db5670afcea78371b0b5233bb24ec9bfca6dbbb1c6bbfe89eb6a76",
        18700: "00000452efd0bc92d5d76213b188cba367f5828eabe29dfae831853d5cd0e2e4",
        18800: "00000430c3c2285a618fc92f3df459504ea112b00a3b5e5e41f67e643dadd91e",
        18900: "000000acbe2a45b759275c15ef4e59bbb4350f93e92249803e5cd5579f32bb02",
        19000: "0000081a0d3d752644d8a51b6717e3de15910b5e5c29ee2028bd1f401c9fa033",
        19100: "000003c18158d960f3f3e07ac6cc5bdfb775cbcc7f5cd684e8c92a04c7316262",
        19200: "000002f1521b26d41c783a51a45b5270f84ce4d6358c6de940d942b10cf9b4ab",
        19300: "000007d4fffd0af704c5becbd47bc0221bf683d268e896fa6bde97bbce9bafae",
        19400: "0000006e75821a92ae9f1352af10a445e2ba95a3a776e2e28887ae2dbdf4799f",
        19500: "000002dc4df514b0cf0578985af91af8a61a401129627febdbb583e5ce5ce63f",
        19600: "000001b5a9ffe1741fd188fc362bb9f010e26dd373692c61c37f65bdafac2809",
        19700: "0000088bda0be313b5b0a3c192b0ed32aef9f9bc62f9c9ac3b121013bd9e30cc",
        19800: "000003c95ad51c078d3c225654b1e1789831ada4ba6e8b96e3a84e4a7caace3e",
        19900: "0000077275c65000d8296f87193f7f47c6be8dae96bda4a8d1dce1430c41936c",
        20000: "0000056987348cb545445cd2a5e059acd7a22344129d173ffadf5b8366e95190",
        20100: "000009cdaaa6f6134f71a0f737c568bf015e327f2a84694b315128b16f1ea260",
        20200: "000003168644dc148fedf844f11b05d43f0e8ce214abee84d8db8af359e360e8",
        20300: "0000070a09921e35aad31d83f6c4532e1745522f3336ef07afc4433aedbbe3b9",
        20400: "000005e0e62ee7cdd1e31e8acf09ef08336af3db10fb41739440f3d8908ee660",
        20500: "0000081f42f9026d2387f66fe3d5d2015dc6a95b2e5fdd18f28d4cdbb6864f66",
    },
}
# A running node never replaces more than this many of its own blocks with another chain, so a
# miner with more GPU power cannot mine a hidden chain and swap it in for the real one.
MAX_REORG_DEPTH = 10
# Every this many blocks each node notes a local checkpoint (once it is MAX_REORG_DEPTH deep), so a
# restart doesn't have to work out SHAMEHASH again for every old block. Local only: it never
# decides which chain wins (the official CHECKPOINTS above do that).
AUTO_CHECKPOINT_EVERY = 1200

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
