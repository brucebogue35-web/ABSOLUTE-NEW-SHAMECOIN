"""Blockchain storage, fork choice (most cumulative work), reorgs and mempool."""

import json
import os
import threading
import time

from . import params
from .core import (Block, State, Transaction, ValidationError, check_header,
                   make_genesis, next_target)


class TamperedCopyError(SystemExit):
    pass


def check_developer_lock(genesis, network):
    """Refuse to run a copy whose developer address / genesis has been changed."""
    if genesis.txs[0].to != params.DEVELOPER_ADDRESS:
        raise TamperedCopyError("Genesis block does not pay the developer address. This copy is corrupt.")
    if network == "mainnet" and genesis.hash != params.MAINNET_GENESIS_HASH:
        raise TamperedCopyError(
            "This copy of SHAME COIN has been modified: its genesis block does not match the official "
            f"SHAME COIN network ({params.MAINNET_GENESIS_HASH[:16]}...). The developer address "
            "and genesis settings are locked. Download an official copy from Bruce Bogue.")


class Blockchain:
    def __init__(self, data_dir: str, network: str = "mainnet"):
        self.network = network
        self.net = params.NETWORKS[network]
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.path = os.path.join(data_dir, "blocks.jsonl")
        self.lock = threading.RLock()

        g = make_genesis(self.net)
        check_developer_lock(g, network)
        self.genesis = g
        self.blocks = {g.hash: g}           # every known valid-header block
        self.work = {g.hash: g.work()}      # cumulative work
        self.invalid = set()
        self.main = [g.hash]                # best chain, index = height
        self.state = State()
        self.mempool = {}                   # txid -> Transaction
        self._load()

    # ------------------------------------------------------------ storage
    def _set_aside_old_network(self):
        """A blocks file from an earlier SHAME COIN network (e.g. v3) can never join this chain:
        move it aside (kept, not deleted) so this network starts clean."""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    first = json.loads(line)
                    break
                else:
                    return
            if int(first.get("height", -1)) != 1 or first.get("prev_hash") == self.genesis.hash:
                return
        except (OSError, ValueError, AttributeError):
            return
        aside = os.path.join(self.data_dir, f"blocks_OLD_NETWORK_{time.strftime('%Y%m%d_%H%M%S')}.jsonl")
        os.replace(self.path, aside)
        self.old_network_file = aside

    def _load(self):
        self.old_network_file = None
        if not os.path.exists(self.path):
            return
        self._set_aside_old_network()
        if not os.path.exists(self.path):
            return
        loaded = 0
        with open(self.path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    b = Block.from_dict(json.loads(line))
                    if self._add(b, persist=False, check_time=False):
                        loaded += 1
                except (ValidationError, json.JSONDecodeError, ValueError):
                    continue
        self.loaded = loaded

    def _persist(self, b: Block):
        # If the node was closed half-way through writing a block, the file ends without a newline.
        # Start on a fresh line so the half-written line can't swallow this block too.
        try:
            with open(self.path, "rb") as f:
                f.seek(0, os.SEEK_END)
                if f.tell() == 0:
                    needs_nl = False
                else:
                    f.seek(-1, os.SEEK_END)
                    needs_nl = f.read(1) != b"\n"
        except FileNotFoundError:
            needs_nl = False
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(("\n" if needs_nl else "") + json.dumps(b.to_dict()) + "\n")
            f.flush()

    # ------------------------------------------------------------ queries
    @property
    def tip(self) -> Block:
        return self.blocks[self.main[-1]]

    @property
    def height(self) -> int:
        return len(self.main) - 1

    def block_at(self, height):
        return self.blocks[self.main[height]] if 0 <= height < len(self.main) else None

    def ancestors(self, block_hash, count):
        out = []
        h = block_hash
        while h in self.blocks and len(out) < count:
            b = self.blocks[h]
            out.append(b)
            if b.height == 0:
                break
            h = b.prev_hash
        return list(reversed(out))

    def window(self, parent_hash):
        n = max(params.DIFFICULTY_WINDOW + 1, params.MEDIAN_TIME_SPAN)
        return self.ancestors(parent_hash, n)

    def next_target(self):
        return next_target(self.window(self.tip.hash), self.net)

    def find_tx(self, txid, since=0):
        for i in range(len(self.main) - 1, max(0, int(since)) - 1, -1):
            for t in self.blocks[self.main[i]].txs:
                if t.txid == txid:
                    return t, self.blocks[self.main[i]]
        return None, None

    # ------------------------------------------------------------ blocks
    def add_block(self, b: Block) -> bool:
        with self.lock:
            return self._add(b, persist=True, check_time=True)

    def _add(self, b: Block, persist: bool, check_time: bool) -> bool:
        if b.hash in self.blocks or b.hash in self.invalid:
            return False
        if b.prev_hash not in self.blocks:
            raise ValidationError("orphan block (unknown parent)")
        cp = params.CHECKPOINTS.get(self.network, {}).get(b.height)
        if cp is not None and b.hash != cp:
            self.invalid.add(b.hash)
            raise ValidationError(f"block {b.height} is not the official SHAME COIN block (checkpoint)")
        anc = self.window(b.prev_hash)
        check_header(b, anc, self.net, now=None if check_time else 2 ** 62)

        if b.prev_hash == self.main[-1]:
            new_state = self.state.copy()
            try:
                new_state.apply_block(b, self.network)
            except ValidationError:
                self.invalid.add(b.hash)
                raise
            self._store(b, persist)
            self.state = new_state
            self.main.append(b.hash)
            self._refresh_mempool()
            return True

        # side branch
        self._store(b, persist)
        if self._rank(b.hash) > self._rank(self.main[-1]):
            if persist and self.reorg_depth(b.hash) > params.MAX_REORG_DEPTH:
                self.refused_reorgs = getattr(self, "refused_reorgs", 0) + 1
                return True                 # kept on disk, but this node stays on its own chain
            self._reorganize(b.hash)
        return True

    def checkpoints_passed(self, tip):
        """How many official checkpoint blocks the chain ending at tip contains."""
        cps = params.CHECKPOINTS.get(self.network, {})
        if not cps:
            return 0
        tip_h = self.blocks[tip].height
        need = {h: v for h, v in cps.items() if h <= tip_h}
        if not need:
            return 0
        found, h, lowest = 0, tip, min(need)
        while h in self.blocks:
            b = self.blocks[h]
            if need.get(b.height) == h:
                found += 1
            if b.height <= lowest:
                break
            h = b.prev_hash
        return found

    def _rank(self, tip):
        """Fork choice: the chain with the official checkpoints always wins; then most work."""
        return (self.checkpoints_passed(tip), self.work[tip])

    def reorg_depth(self, new_tip):
        """How many blocks of the current best chain switching to new_tip would throw away."""
        h = new_tip
        while h in self.blocks:
            b = self.blocks[h]
            if b.height < len(self.main) and self.main[b.height] == h:
                return self.height - b.height
            h = b.prev_hash
        return self.height

    def _store(self, b, persist):
        self.blocks[b.hash] = b
        self.work[b.hash] = self.work[b.prev_hash] + b.work()
        if persist:
            self._persist(b)

    def _reorganize(self, new_tip):
        path = []
        h = new_tip
        while True:
            path.append(h)
            if self.blocks[h].height == 0:
                break
            h = self.blocks[h].prev_hash
        path.reverse()
        state = State()
        old_main = self.main
        for i, h in enumerate(path[1:], start=1):
            try:
                state.apply_block(self.blocks[h], self.network)
            except ValidationError:
                for bad in path[i:]:
                    self.invalid.add(bad)
                    self.blocks.pop(bad, None)
                return False
        # return transactions from the abandoned branch to the mempool
        new_set = set(path)
        for h in old_main:
            if h not in new_set:
                for t in self.blocks[h].txs:
                    if not t.is_coinbase:
                        self.mempool[t.txid] = t
        self.main = path
        self.state = state
        self._refresh_mempool()
        return True

    # ------------------------------------------------------------ mempool
    def _refresh_mempool(self):
        confirmed = {t.txid for h in self.main[-200:] for t in self.blocks[h].txs}
        txs = [t for t in self.mempool.values() if t.txid not in confirmed]
        self.mempool = {}
        tmp = self.state.copy()
        for t in sorted(txs, key=lambda t: (t.sender, t.nonce)):
            try:
                tmp.apply_tx(t)
                self.mempool[t.txid] = t
            except ValidationError:
                pass

    def add_tx(self, tx: Transaction) -> str:
        with self.lock:
            if tx.is_coinbase:
                raise ValidationError("coinbase not accepted in mempool")
            if tx.txid in self.mempool:
                return tx.txid
            tx.check_structure(self.network)
            tmp = self.state.copy()
            for t in sorted(self.mempool.values(), key=lambda t: (t.sender, t.nonce)):
                try:
                    tmp.apply_tx(t)
                except ValidationError:
                    pass
            tmp.apply_tx(tx)
            self.mempool[tx.txid] = tx
            return tx.txid

    def pending_nonce(self, addr):
        with self.lock:
            n = self.state.nonces.get(addr, 0)
            mine = sorted(t.nonce for t in self.mempool.values() if t.sender == addr)
            for x in mine:
                if x == n:
                    n += 1
            return n

    # ------------------------------------------------------------ mining
    def block_template(self, miner_address: str) -> Block:
        with self.lock:
            tmp = self.state.copy()
            chosen, fees = [], 0
            for t in sorted(self.mempool.values(), key=lambda t: (t.sender, t.nonce)):
                if len(chosen) >= params.MAX_BLOCK_TXS - 1:
                    break
                try:
                    tmp.apply_tx(t)
                    chosen.append(t)
                    fees += t.fee
                except ValidationError:
                    pass
            height = self.height + 1
            dev = params.dev_fee(height)
            cb = Transaction("", miner_address, params.block_reward(height) - dev, 0, height,
                             f"{params.COIN_NAME} block {height}")
            coinbases = [cb]
            owed = (dev + self.state.pending_fees + fees) if params.is_fee_payout_height(height) else 0
            if owed:
                coinbases.append(Transaction("", params.DEVELOPER_ADDRESS, owed, 0, height,
                                             f"hourly developer + network fees - {params.DEVELOPER}"))
            anc = self.window(self.tip.hash)
            from .core import median_time
            ts = max(int(time.time()), median_time(anc) + 1)
            return Block(height, self.tip.hash, ts, next_target(anc, self.net), coinbases + chosen)
