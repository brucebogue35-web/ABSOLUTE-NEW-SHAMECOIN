"""Transactions, blocks and consensus validation for SHAME COIN."""

import json
import time

from . import crypto, ed25519, params
from .shamehash import shamehash


class ValidationError(Exception):
    pass


def canonical(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()


# --------------------------------------------------------------------------
# Transactions (account model: balance + per-account nonce)
# --------------------------------------------------------------------------

class Transaction:
    FIELDS = ("from_pub", "to", "amount", "fee", "nonce", "memo")

    def __init__(self, from_pub, to, amount, fee, nonce, memo="", sig=""):
        self.from_pub = from_pub      # hex public key, "" for coinbase
        self.to = to
        self.amount = int(amount)
        self.fee = int(fee)
        self.nonce = int(nonce)
        self.memo = memo
        self.sig = sig

    @property
    def is_coinbase(self):
        return self.from_pub == ""

    def payload(self):
        return {k: getattr(self, k) for k in self.FIELDS}

    def signing_bytes(self, network: str) -> bytes:
        return params.TX_DOMAIN.encode() + b"|" + network.encode() + b"|" + canonical(self.payload())

    @property
    def txid(self) -> str:
        return crypto.sha3(canonical(self.payload())).hex()

    @property
    def sender(self):
        return crypto.pubkey_to_address(bytes.fromhex(self.from_pub)) if self.from_pub else None

    def sign(self, private_key: bytes, network: str):
        self.sig = ed25519.sign(private_key, self.signing_bytes(network)).hex()
        return self

    def to_dict(self):
        d = self.payload()
        d["sig"] = self.sig
        d["txid"] = self.txid
        return d

    @classmethod
    def from_dict(cls, d):
        try:
            return cls(d["from_pub"], d["to"], d["amount"], d["fee"], d["nonce"],
                       d.get("memo", ""), d.get("sig", ""))
        except (KeyError, TypeError, ValueError) as e:
            raise ValidationError(f"malformed transaction: {e}")

    def check_structure(self, network: str):
        """Context-free checks (signature, formats, ranges)."""
        if not isinstance(self.memo, str) or len(self.memo) > 128:
            raise ValidationError("memo too long")
        if self.amount < 0 or self.fee < 0:
            raise ValidationError("negative amount or fee")
        if self.is_coinbase:
            if self.sig:
                raise ValidationError("coinbase must not be signed")
            if not crypto.is_valid_address(self.to):
                raise ValidationError("bad coinbase address")
            return
        if not crypto.is_valid_address(self.to):
            raise ValidationError("bad recipient address")
        if self.amount <= 0:
            raise ValidationError("amount must be positive")
        if self.fee < params.MIN_FEE:
            raise ValidationError(f"fee below minimum {params.MIN_FEE} blush")
        try:
            pub = bytes.fromhex(self.from_pub)
            sig = bytes.fromhex(self.sig)
        except ValueError:
            raise ValidationError("bad hex in pubkey/signature")
        if not ed25519.verify(pub, self.signing_bytes(network), sig):
            raise ValidationError("bad signature")


# --------------------------------------------------------------------------
# Blocks
# --------------------------------------------------------------------------

def merkle_root(txids):
    layer = [bytes.fromhex(t) for t in txids] or [b"\0" * 32]
    while len(layer) > 1:
        if len(layer) % 2:
            layer.append(layer[-1])
        layer = [crypto.sha3(layer[i] + layer[i + 1]) for i in range(0, len(layer), 2)]
    return layer[0].hex()


class Block:
    VERSION = 1

    def __init__(self, height, prev_hash, timestamp, target, txs, nonce=0,
                 merkle=None, version=VERSION):
        self.version = version
        self.height = int(height)
        self.prev_hash = prev_hash
        self.timestamp = int(timestamp)
        self.target = int(target)
        self.txs = txs
        self.nonce = int(nonce)
        self.merkle = merkle or merkle_root([t.txid for t in txs])
        self._hash = None

    # Header layout (124 bytes, nonce LAST so miners only rewrite the tail):
    # version u32 | height u64 | prev 32 | merkle 32 | time u64 | target 32 | nonce u64
    def header_prefix(self) -> bytes:
        return (self.version.to_bytes(4, "little") + self.height.to_bytes(8, "little")
                + bytes.fromhex(self.prev_hash) + bytes.fromhex(self.merkle)
                + self.timestamp.to_bytes(8, "little") + self.target.to_bytes(32, "big"))

    def header(self) -> bytes:
        return self.header_prefix() + self.nonce.to_bytes(8, "little")

    @property
    def hash(self) -> str:
        if self._hash is None:
            self._hash = shamehash(self.header()).hex()
        return self._hash

    def work(self) -> int:
        return (1 << 256) // (self.target + 1)

    def to_dict(self):
        return {"version": self.version, "height": self.height, "prev_hash": self.prev_hash,
                "merkle": self.merkle, "timestamp": self.timestamp,
                "target": format(self.target, "064x"), "nonce": self.nonce,
                "hash": self.hash, "txs": [t.to_dict() for t in self.txs]}

    @classmethod
    def from_dict(cls, d):
        try:
            txs = [Transaction.from_dict(t) for t in d["txs"]]
            return cls(d["height"], d["prev_hash"], d["timestamp"], int(d["target"], 16),
                       txs, d["nonce"], d["merkle"], d.get("version", cls.VERSION))
        except (KeyError, TypeError, ValueError) as e:
            raise ValidationError(f"malformed block: {e}")


def make_genesis(net: params.Network) -> Block:
    # Block 0 pays the developer address, locking it into the genesis block ID forever.
    cb = Transaction("", params.GENESIS_DEVELOPER_ADDRESS, 0, 0, 0, params.GENESIS_MESSAGE)
    b = Block(0, "00" * 32, params.GENESIS_TIMESTAMP, net.genesis_target, [cb])
    while int(b.hash, 16) > b.target:      # deterministic: same nonce every time
        b.nonce += 1
        b._hash = None
    return b


# --------------------------------------------------------------------------
# Difficulty: LWMA (linear weighted moving average)
# --------------------------------------------------------------------------

def next_target(ancestors, net: params.Network) -> int:
    """ancestors: blocks from oldest to newest ending at the parent block."""
    chain = [b for b in ancestors if b.height >= 1]
    if len(chain) < 2:
        return net.initial_target
    chain = chain[-(params.DIFFICULTY_WINDOW + 1):]
    T = params.TARGET_BLOCK_TIME
    weighted, total_target, n = 0, 0, len(chain) - 1
    for i in range(1, len(chain)):
        st = max(1, min(6 * T, chain[i].timestamp - chain[i - 1].timestamp))
        weighted += i * st
        total_target += chain[i].target
    avg_target = total_target // n
    t = avg_target * weighted // (T * n * (n + 1) // 2)
    return max(1, min(params.MAX_TARGET, t))


def median_time(ancestors):
    ts = sorted(b.timestamp for b in ancestors[-params.MEDIAN_TIME_SPAN:])
    return ts[len(ts) // 2]


# --------------------------------------------------------------------------
# Ledger state
# --------------------------------------------------------------------------

class State:
    def __init__(self):
        self.balances = {}
        self.nonces = {}
        self.immature = {}        # height -> [(address, amount)]
        self.supply = 0
        self.pending_fees = 0     # network fees saved up since the last hourly developer payout

    def copy(self):
        s = State()
        s.balances = dict(self.balances)
        s.nonces = dict(self.nonces)
        s.immature = {h: list(v) for h, v in self.immature.items()}
        s.supply = self.supply
        s.pending_fees = self.pending_fees
        return s

    def balance(self, addr):
        return self.balances.get(addr, 0)

    def immature_balance(self, addr):
        return sum(a for v in self.immature.values() for (ad, a) in v if ad == addr)

    def apply_tx(self, tx: Transaction):
        sender = tx.sender
        if self.nonces.get(sender, 0) != tx.nonce:
            raise ValidationError(f"bad nonce for {sender}: expected {self.nonces.get(sender, 0)}")
        cost = tx.amount + tx.fee
        if self.balances.get(sender, 0) < cost:
            raise ValidationError("insufficient funds")
        self.balances[sender] -= cost
        self.balances[tx.to] = self.balances.get(tx.to, 0) + tx.amount
        self.nonces[sender] = tx.nonce + 1

    def apply_block(self, block: Block, network: str):
        if block.height == 0:
            return
        dev = params.dev_fee(block.height)
        if not block.txs or not block.txs[0].is_coinbase:
            raise ValidationError("first transaction must be coinbase")
        dev_tx = block.txs[1] if len(block.txs) > 1 and block.txs[1].is_coinbase else None
        n_cb = 2 if dev_tx else 1
        if len(block.txs) > params.MAX_BLOCK_TXS:
            raise ValidationError("too many transactions")
        seen = set()
        fees = 0
        for tx in block.txs[n_cb:]:
            if tx.is_coinbase:
                raise ValidationError("unexpected extra coinbase")
            if tx.txid in seen:
                raise ValidationError("duplicate transaction")
            seen.add(tx.txid)
            tx.check_structure(network)
            self.apply_tx(tx)
            fees += tx.fee
        cb = block.txs[0]
        cb.check_structure(network)
        if cb.nonce != block.height:
            raise ValidationError("coinbase nonce must equal height")
        reward = params.block_reward(block.height)
        if cb.amount != reward - dev:
            raise ValidationError(f"coinbase pays {cb.amount}, expected {reward - dev}")
        payouts = [(cb.to, cb.amount)]
        # Network fees are saved up and paid to the developer once an hour, together with the
        # developer fee, in every DEV_FEE_INTERVAL-th block.
        saved = self.pending_fees + fees
        payout = params.is_fee_payout_height(block.height)
        owed = (dev + saved) if payout else 0
        if owed:
            if dev_tx is None:
                raise ValidationError("developer fee payout missing")
            dev_tx.check_structure(network)
            if (dev_tx.to != params.developer_address(block.height, network) or dev_tx.amount != owed
                    or dev_tx.nonce != block.height):
                raise ValidationError("developer fees wrong amount or paid to the wrong address")
            payouts.append((dev_tx.to, dev_tx.amount))
        elif dev_tx is not None:
            raise ValidationError("unexpected developer payout")
        if self.supply + reward > params.MAX_SUPPLY:
            raise ValidationError("block would exceed maximum supply")
        self.supply += reward
        self.pending_fees = 0 if payout else saved
        for addr, amt in payouts:
            if amt:
                self.immature.setdefault(block.height, []).append((addr, amt))
        mature_h = block.height - params.COINBASE_MATURITY
        for addr, amt in self.immature.pop(mature_h, []):
            self.balances[addr] = self.balances.get(addr, 0) + amt


def check_header(block: Block, ancestors, net: params.Network, now=None):
    """Validate a block header against its ancestor list (oldest..parent)."""
    parent = ancestors[-1]
    now = int(now if now is not None else time.time())
    if block.version != Block.VERSION:
        raise ValidationError("unknown block version")
    if block.prev_hash != parent.hash or block.height != parent.height + 1:
        raise ValidationError("block does not connect to parent")
    if block.merkle != merkle_root([t.txid for t in block.txs]):
        raise ValidationError("merkle root mismatch")
    if block.target != next_target(ancestors, net):
        raise ValidationError("wrong difficulty target")
    if block.timestamp <= median_time(ancestors):
        raise ValidationError("timestamp too old")
    if block.timestamp > now + params.MAX_FUTURE_DRIFT:
        raise ValidationError("timestamp too far in future")
    if int(block.hash, 16) > block.target:
        raise ValidationError("insufficient proof of work (SHAMEHASH)")
