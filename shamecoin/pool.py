"""SHAME COIN mining pool: stratum server, PPLNS share accounting and automatic payouts.

Pure standard-library Python, like the rest of SHAME COIN. The pool runs next to a SHAME COIN node
and talks to it through the node's normal web API (template, submit, block, balance, tx).

How it works
  * Miners connect over TCP (default port 3333) with the SHAMEHASH stratum protocol below.
  * Every miner works on blocks that pay the POOL wallet. Each session gets its own 16-bit
    "extranonce": the top 16 bits of every nonce it tries, so no two miners repeat work.
  * Miners send "shares": hashes that beat an easier share target. The pool checks every share
    on the CPU. A share that also beats the block target is a block: the pool submits it.
  * Rewards are split PPLNS ("pay per last N shares"): the block reward, minus the pool fee, is
    shared out by the difficulty of the most recent shares worth PPLNS_FACTOR x the network
    difficulty. This rewards miners who stay, not pool-hoppers.
  * Credits wait until the block has COINBASE_MATURITY confirmations and is still on the main
    chain, then become balances. Balances at or above the minimum payout are paid automatically
    with normal signed transactions from the pool wallet.

SHAMEHASH stratum protocol (shamehash-stratum/1) - one JSON object per line, UTF-8:
  client -> {"id": 1, "method": "mining.subscribe", "params": ["SHAMEMINER/3.0"]}
  pool   <- {"id": 1, "result": {"protocol": "shamehash-stratum/1", "session": "<hex>",
                                 "extranonce": "<4 hex digits>"}, "error": null}
  client -> {"id": 2, "method": "mining.authorize", "params": ["<SHAME address>[.worker]", "x"]}
            (password "ref=<SHAME address>" = who told you about the pool; recorded with your first share)
  pool   <- {"id": 2, "result": true, "error": null}
  pool   <- {"id": null, "method": "mining.set_target", "params": ["<64 hex share target>"]}
  pool   <- {"id": null, "method": "mining.notify",
             "params": ["<job id>", "<232 hex: 116-byte header without nonce>", <height>,
                        "<64 hex block target>", <clean_jobs true/false>]}
  client -> {"id": 3, "method": "mining.submit", "params": ["<address.worker>", "<job id>",
                                                           "<16 hex nonce, big-endian u64>"]}
  pool   <- {"id": 3, "result": true, "error": null}       or  "error": [code, "message"]
  The header hashed is the 116-byte prefix followed by the nonce as 8 bytes little-endian.
  The nonce's top 16 bits must equal the session's extranonce.
  Error codes: 20 other, 21 stale job, 22 duplicate share, 23 share above target,
               24 not authorised, 25 not subscribed, 26 too many submits.

Money safety
  * Every payout is written to the "outbox" in pool_state.json BEFORE it is sent, with its signed
    transaction. If the pool, the node or the PC stops at any moment, the same signed transaction
    is re-sent after restart until it is in a block - it can never be paid twice (same nonce) and
    is never lost. Only if the pool wallet's nonce was used by a different transaction (e.g. the
    owner sent coins from the pool wallet by hand) is the payout put back on the miner's balance.
  * A pool block only counts as orphaned when the node answers with a different block at that
    height - never because the node is unreachable.
"""

import collections
import json
import os
import queue
import shutil
import secrets
import socket
import sys
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.error
import urllib.request
from urllib.parse import urlparse

from . import backup, crypto, params
from .core import Block, Transaction
from .node import http_json
from .shamehash import shamehash
from .wallet import fmt

PROTOCOL = "shamehash-stratum/1"
DIFF1 = (1 << 256) - 1
DEFAULT_STRATUM_PORT = 3333
DEFAULT_STATS_PORT = 19421
MAX_LINE = 4096                 # bytes per protocol line
MAX_SUBMITS_PER_SECOND = 30     # per session
BAN_AFTER_INVALID = 50          # invalid shares in a row before the session is dropped
STRIKES_TO_BAN = 5              # dropped sessions from one IP within STRIKE_WINDOW before the IP is blocked
STRIKE_WINDOW = 600
BAN_SECONDS = 600
HASHRATE_WINDOW = 600           # seconds of shares used for hashrate estimates
JOB_REFRESH_SECONDS = 20
JOBS_KEPT = 8
MATURITY_MARGIN = 2             # extra confirmations on top of COINBASE_MATURITY before crediting
MAX_PAYOUTS_PER_ROUND = 200
MAX_SHARE_ENTRIES = 100_000     # share log entries kept before the oldest are grouped together
COMPACT_CHUNK = 1_000
SEND_QUEUE = 256                # messages waiting for a slow miner before it is dropped
CONFIRMATIONS_FOR_PAYMENT = 3   # a payout counts as done after this many blocks
IS_WINDOWS = os.name == "nt"


def diff_to_target(d) -> int:
    return DIFF1 // max(1, int(d))


def target_to_diff(t) -> int:
    return max(1, DIFF1 // max(1, int(t)))


# ============================================================================ accounting
def referrer_from_password(pw):
    """The stratum password may name who told you about the pool: "ref=S..." (or ref:S...),
    alone or among other words like "x,ref=S...". A password that is just an address also counts."""
    for part in str(pw or "").replace(";", ",").replace(" ", ",").split(","):
        part = part.strip()
        if part[:4].lower() in ("ref=", "ref:"):
            part = part[4:].strip()
        if crypto.is_valid_address(part):
            return part
    return ""


class PoolLedger:
    """Shares, PPLNS credits, balances, the payout outbox and payment history.
    Saved atomically as JSON (with a backup copy) after every change of money."""

    def __init__(self, path, fee_percent=1.0, pplns_factor=2.0):
        self.path = path
        self.fee_bp = int(round(float(fee_percent) * 100))       # basis points: 1% = 100
        if not 0 <= self.fee_bp <= 10_000:
            raise ValueError("pool fee must be between 0 and 100 percent")
        self.pplns_factor = float(pplns_factor)
        self.lock = threading.RLock()
        self.load_problems = []
        # share log, oldest first: [address, difficulty] or, for grouped old shares,
        # [{address: difficulty, ...}, total difficulty]
        self.shares = collections.deque()
        self.share_sum = 0
        self.balances = {}                         # address -> blush, matured and unpaid
        self.pending = []                          # blocks waiting for maturity, with credits
        self.blocks = collections.deque(maxlen=200)
        self.payments = collections.deque(maxlen=1000)
        self.outbox = []                           # payouts sent but not yet safely in a block
        self.paid = {}                             # address -> total blush paid
        # every miner who ever sent an accepted share: address -> {"first": time or None, "ref": referrer}
        self.miners = {}
        self.genesis = None                        # the network these balances belong to
        self.totals = {"blocks_found": 0, "blocks_confirmed": 0, "blocks_orphaned": 0,
                       "paid": 0, "pool_fees": 0, "tx_fees_spent": 0, "payouts_requeued": 0}
        self.load()

    # ---------------------------------------------------------------- persistence
    def load(self):
        d = None
        problems = []
        for p in (self.path, self.path + ".bak"):
            if not os.path.exists(p):
                continue
            try:
                with open(p, "r", encoding="utf-8") as f:
                    d = json.load(f)
                if p != self.path:
                    problems.append(f"{os.path.basename(self.path)} was damaged; loaded the backup copy")
                break
            except (OSError, ValueError) as e:
                problems.append(f"{p}: {e}")
        if d is None:
            if problems:                           # files exist but none can be read: never start at zero
                raise RuntimeError("pool balances file can't be read (" + "; ".join(problems) +
                                   "). Restore pool_state.json from a backup before starting the pool.")
            return
        self.load_problems = problems
        self.shares = collections.deque()
        for key, x in d.get("shares", []):
            self.shares.append([dict((a, int(v)) for a, v in key.items()) if isinstance(key, dict) else key,
                                int(x)])
        self.share_sum = sum(x for _, x in self.shares)
        self.balances = {a: int(v) for a, v in d.get("balances", {}).items()}
        self.pending = d.get("pending", [])
        self.blocks = collections.deque(d.get("blocks", []), maxlen=200)
        self.payments = collections.deque(d.get("payments", []), maxlen=1000)
        self.outbox = d.get("outbox", [])
        self.paid = {a: int(v) for a, v in d.get("paid", {}).items()}
        if "miners" in d:
            self.miners = {a: {"first": m.get("first"), "ref": str(m.get("ref") or "")}
                           for a, m in d["miners"].items() if crypto.is_valid_address(a)}
        else:                                      # older file: these miners joined before the list began
            known = set(self.paid) | set(self.balances) | {k for k, _ in self.shares if isinstance(k, str)}
            self.miners = {a: {"first": None, "ref": ""} for a in known if crypto.is_valid_address(a)}
        self.totals.update(d.get("totals", {}))
        self.genesis = d.get("genesis")

    def save(self):
        with self.lock:
            d = {"version": 2, "saved_at": int(time.time()), "genesis": self.genesis,
                 "shares": list(self.shares),
                 "balances": self.balances, "pending": self.pending, "blocks": list(self.blocks),
                 "payments": list(self.payments), "outbox": self.outbox, "paid": self.paid,
                 "miners": self.miners, "totals": self.totals}
            os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            for attempt in range(20):              # Windows: antivirus/indexer can hold the file briefly
                try:
                    if os.path.exists(self.path):
                        shutil.copyfile(self.path, self.path + ".bak")
                    os.replace(tmp, self.path)
                    return
                except PermissionError:
                    if attempt == 19:
                        raise
                    time.sleep(0.1)

    def has_data(self):
        with self.lock:
            return bool(self.shares or self.balances or self.pending or self.outbox or self.payments
                        or self.totals.get("blocks_found"))

    def bind_network(self, genesis, log=print):
        """Balances only mean something on the network they were earned on. If the node is on a
        different network (e.g. SHAME COIN restarted as v4), set the old file aside and start fresh.
        Returns True if the old balances were set aside."""
        with self.lock:
            if self.genesis == genesis:
                return False
            if self.genesis is None and not self.has_data():
                self.genesis = genesis
                self.save()
                return False
            stamp = time.strftime("%Y%m%d_%H%M%S")
            aside = self.path[:-5] + f"_OLD_NETWORK_{stamp}.json"
            self.save()
            os.replace(self.path, aside)
            bak = self.path + ".bak"
            if os.path.exists(bak):
                os.replace(bak, aside + ".bak")
            fee_bp, factor, path = self.fee_bp, self.pplns_factor, self.path
            PoolLedger.__init__(self, path, fee_percent=fee_bp / 100, pplns_factor=factor)
            self.genesis = genesis
            self.save()
        log(f"[pool] the node is on a different SHAME COIN network than the saved pool balances: "
            f"they were set aside in {os.path.basename(aside)} and this pool starts fresh")
        return True

    # ---------------------------------------------------------------- shares and PPLNS
    def window_size(self, net_diff):
        return max(1, int(self.pplns_factor * max(1, net_diff)))

    def add_share(self, address, diff, net_diff):
        diff = int(diff)
        with self.lock:
            last = self.shares[-1] if self.shares else None
            if last is not None and last[0] == address:
                last[1] += diff                    # same miner again: just add on (order is kept)
            else:
                self.shares.append([address, diff])
            self.share_sum += diff
            keep = 2 * self.window_size(net_diff)              # keep up to two windows
            while self.shares and self.share_sum - self.shares[0][1] >= keep:
                self.share_sum -= self.shares.popleft()[1]
            if len(self.shares) > MAX_SHARE_ENTRIES:
                self._compact()

    def note_miner(self, address, ref="", now=None):
        """Remember a miner the first time one of their shares is accepted, and who referred them.
        The first referrer given sticks; nobody can refer themselves. True if they are new."""
        with self.lock:
            m = self.miners.get(address)
            ok_ref = ref if ref and ref != address and crypto.is_valid_address(ref) else ""
            if m is None:
                self.miners[address] = {"first": int(now or time.time()), "ref": ok_ref}
                return True
            if not m["ref"] and ok_ref and m["first"] is None:   # joined before the list: may still name one
                m["ref"] = ok_ref
            return False

    def miners_report(self, limit=2000):
        """New miners (newest first) and how many miners each referrer brought in."""
        with self.lock:
            rows = [{"address": a, "first_seen": m["first"], "referred_by": m["ref"]}
                    for a, m in self.miners.items()]
        rows.sort(key=lambda r: -(r["first_seen"] or 0))
        counts = collections.Counter(r["referred_by"] for r in rows if r["referred_by"])
        refs = [{"address": a, "referred": n, "first_referral": min(
                    (r["first_seen"] or 0) for r in rows if r["referred_by"] == a)}
                for a, n in counts.items()]
        refs.sort(key=lambda r: (-r["referred"], r["first_referral"]))
        return {"total": len(rows), "referred": sum(counts.values()), "miners": rows[:limit],
                "referrers": refs[:500]}

    def _compact(self):
        """Group the oldest shares into blocks of COMPACT_CHUNK so the log stays small.
        Only shares at the old end of the window are grouped; they are then counted pro rata."""
        out = collections.deque()
        target = int(MAX_SHARE_ENTRIES * 0.8)
        while self.shares and len(self.shares) + len(out) > target:
            group, total = {}, 0
            for _ in range(min(COMPACT_CHUNK, len(self.shares))):
                key, d = self.shares.popleft()
                for a, v in (key.items() if isinstance(key, dict) else ((key, d),)):
                    group[a] = group.get(a, 0) + v
                total += d
            out.append([group, total])
            if len(out) * 2 > target:
                break
        out.extend(self.shares)
        self.shares = out

    def window_weights(self, net_diff):
        """Difficulty per address over the newest shares worth one PPLNS window."""
        need = self.window_size(net_diff)
        weights, total = {}, 0
        with self.lock:
            for key, d in reversed(self.shares):
                take = min(d, need - total)
                if isinstance(key, dict):
                    for a, v in key.items():
                        part = v * take // d if take < d else v
                        if part:
                            weights[a] = weights.get(a, 0) + part
                else:
                    weights[key] = weights.get(key, 0) + take
                total += take
                if total >= need:
                    break
        return weights

    def credit_block(self, height, block_hash, reward, net_diff, finder):
        """Split a found block's reward (minus the pool fee) over the PPLNS window."""
        with self.lock:
            if any(p["hash"] == block_hash for p in self.pending) or \
                    any(b.get("hash") == block_hash for b in self.blocks):
                return None                        # already counted
            weights = self.window_weights(net_diff)
            fee = reward * self.fee_bp // 10_000
            share_out = reward - fee
            total_w = sum(weights.values())
            credits = {}
            if total_w:
                for addr, w in weights.items():
                    amt = share_out * w // total_w
                    if amt > 0:
                        credits[addr] = amt
            kept = reward - sum(credits.values())              # pool fee + rounding dust
            rec = {"height": height, "hash": block_hash, "reward": reward, "finder": finder,
                   "found_at": int(time.time()), "status": "immature", "credits": credits,
                   "pool_kept": kept}
            self.pending.append(rec)
            self.blocks.appendleft({k: v for k, v in rec.items() if k != "credits"})
            self.totals["blocks_found"] += 1
            self.save()
            return rec

    def _set_status(self, rec, status):
        for b in self.blocks:
            if b["height"] == rec["height"] and b["hash"] == rec["hash"]:
                b["status"] = status

    def mature(self, rec):
        with self.lock:
            if rec not in self.pending:
                return
            for addr, amt in rec["credits"].items():
                self.balances[addr] = self.balances.get(addr, 0) + int(amt)
            self.totals["pool_fees"] += int(rec.get("pool_kept", 0))
            self.totals["blocks_confirmed"] += 1
            self.pending = [p for p in self.pending if p is not rec]
            self._set_status(rec, "confirmed")
            self.save()

    def orphan(self, rec):
        with self.lock:
            if rec not in self.pending:
                return
            self.totals["blocks_orphaned"] += 1
            self.pending = [p for p in self.pending if p is not rec]
            self._set_status(rec, "orphaned")
            self.save()

    def immature_of(self, address):
        with self.lock:
            return sum(int(p["credits"].get(address, 0)) for p in self.pending)

    def due_payouts(self, min_payout, limit=MAX_PAYOUTS_PER_ROUND):
        with self.lock:
            return sorted(((a, b) for a, b in self.balances.items() if b >= min_payout),
                          key=lambda x: -x[1])[:limit]

    # ---------------------------------------------------------------- payouts (write-ahead)
    def queue_payouts(self, entries):
        """entries: dicts with address, amount, fee, nonce, txid, tx (signed), from_height.
        Takes the amounts off the balances and records them in the outbox, then saves - all
        before anything is sent, so a crash can never pay twice or lose a payment."""
        with self.lock:
            for e in entries:
                a, amt, fee = e["address"], int(e["amount"]), int(e["fee"])
                if self.balances.get(a, 0) < amt:
                    raise ValueError(f"balance of {a} is below {amt}")
                self.balances[a] -= amt
                if self.balances[a] <= 0:
                    self.balances.pop(a, None)
                self.paid[a] = self.paid.get(a, 0) + amt
                self.totals["paid"] += amt
                self.totals["tx_fees_spent"] += fee
                e = dict(e, status="sending", created=int(time.time()), tries=0, last_error="")
                self.outbox.append(e)
                self.payments.appendleft({"address": a, "amount": amt, "txid": e["txid"],
                                          "time": e["created"], "status": "sending"})
            self.save()

    def _payment_status(self, txid, status, height=None):
        for p in self.payments:
            if p.get("txid") == txid:
                p["status"] = status
                if height is not None:
                    p["height"] = height

    def payout_update(self, txid, status, height=None, error=None):
        with self.lock:
            for e in self.outbox:
                if e["txid"] == txid:
                    e["status"] = status
                    if height is not None:
                        e["height"] = height
                    if error is not None:
                        e["tries"] = e.get("tries", 0) + 1
                        e["last_error"] = str(error)[:200]
            self._payment_status(txid, status, height)
            self.save()

    def payout_done(self, txid, height):
        with self.lock:
            self.outbox = [e for e in self.outbox if e["txid"] != txid]
            self._payment_status(txid, "confirmed", height)
            self.save()

    def payout_requeue(self, txid, why):
        """The payout's transaction can never confirm: put the amount back on the balance."""
        with self.lock:
            e = next((x for x in self.outbox if x["txid"] == txid), None)
            if e is None:
                return
            a, amt, fee = e["address"], int(e["amount"]), int(e["fee"])
            self.balances[a] = self.balances.get(a, 0) + amt
            self.paid[a] = self.paid.get(a, 0) - amt
            if self.paid[a] <= 0:
                self.paid.pop(a, None)
            self.totals["paid"] -= amt
            self.totals["tx_fees_spent"] -= fee
            self.totals["payouts_requeued"] += 1
            self.outbox = [x for x in self.outbox if x["txid"] != txid]
            self._payment_status(txid, f"cancelled ({why}) - back on balance")
            self.save()

    def record_payment(self, address, amount, fee, txid):
        """Record a payment that is already confirmed (used by tools and tests)."""
        with self.lock:
            self.balances[address] = self.balances.get(address, 0) - int(amount)
            if self.balances[address] <= 0:
                self.balances.pop(address, None)
            self.paid[address] = self.paid.get(address, 0) + int(amount)
            self.totals["paid"] += int(amount)
            self.totals["tx_fees_spent"] += int(fee)
            self.payments.appendleft({"address": address, "amount": int(amount), "txid": txid,
                                      "time": int(time.time()), "status": "confirmed"})
            self.save()


# ============================================================================ stratum
class Session:
    def __init__(self, pool, sock, ip):
        self.pool, self.sock, self.ip = pool, sock, ip
        self.id = secrets.token_hex(4)
        self.extranonce = None
        self.subscribed = False
        self.workers = {}                  # "address.worker" -> address
        self.refs = {}                     # address -> who referred them (from the login password)
        self.agent = ""
        self.diff = pool.cfg["start_diff"]
        self.job_target = {}               # job id -> share target that session must meet
        self.last_retarget = time.time()
        self.shares_since_retarget = 0
        self.valid = self.invalid = self.stale = 0
        self.invalid_streak = 0
        self.submits = collections.deque()
        self.connected_at = time.time()
        self.last_share_at = None
        self.alive = True
        # messages go out through a queue and their own thread, so one slow or stuck miner
        # can never hold up new work for everyone else
        self.outq = queue.Queue(maxsize=SEND_QUEUE)
        threading.Thread(target=self._writer, daemon=True).start()

    def _writer(self):
        while True:
            data = self.outq.get()
            if data is None or not self.alive:
                return
            try:
                self.sock.sendall(data)
            except OSError:
                self.kill()
                return

    def kill(self):
        if self.alive:
            self.alive = False
            for fn in (lambda: self.sock.shutdown(socket.SHUT_RDWR), self.sock.close):
                try:
                    fn()
                except OSError:
                    pass
        try:
            self.outq.put_nowait(None)
        except queue.Full:
            pass

    def send(self, obj):
        if not self.alive:
            return
        data = (json.dumps(obj, separators=(",", ":")) + "\n").encode()
        try:
            self.outq.put_nowait(data)
        except queue.Full:                 # miner is not reading at all: drop it
            self.kill()

    def reply(self, msg_id, result=None, error=None):
        self.send({"id": msg_id, "result": result, "error": error})


class _StratumHandler(socketserver.StreamRequestHandler):
    timeout = 900                          # drop connections silent for 15 minutes

    def handle(self):
        pool = self.server.pool
        ip = self.client_address[0]
        try:
            self.request.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        except OSError:
            pass
        s = pool.open_session(self.request, ip)
        if s is None:
            return
        try:
            while s.alive and not pool.stopping.is_set():
                line = self.rfile.readline(MAX_LINE + 1)
                if not line:
                    break
                if len(line) > MAX_LINE:
                    pool.log(f"[pool] {ip}: line too long - disconnected")
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line.decode("utf-8"))
                    if not isinstance(msg, dict):
                        raise ValueError
                except (ValueError, UnicodeDecodeError):
                    s.invalid_streak += 1
                    if s.invalid_streak >= BAN_AFTER_INVALID:
                        break
                    continue
                try:
                    pool.handle_message(s, msg)
                except Exception as e:             # a bug or odd input must never kill the session thread
                    pool.log(f"[pool] error handling {str(msg.get('method'))[:40]!r} from {ip}: {e}")
                    s.reply(msg.get("id"), None, [20, "pool error - please retry"])
                if s.invalid_streak >= BAN_AFTER_INVALID:
                    pool.ban(ip, "too many invalid shares or messages")
                    break
        except (OSError, socket.timeout):
            pass
        finally:
            pool.close_session(s)
            s.kill()


class _StratumServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    # on Windows "reuse address" lets a second program take the same port; refuse that there
    allow_reuse_address = not IS_WINDOWS
    request_queue_size = 128

    def server_bind(self):
        if IS_WINDOWS and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class _StatsServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = not IS_WINDOWS

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return                         # a browser closed the page mid-reply: harmless (WinError 10053)
        super().handle_error(request, client_address)


class Job:
    def __init__(self, job_id, block):
        self.id = job_id
        self.block = block
        self.prefix = block.header_prefix()
        self.target = block.target
        self.height = block.height
        self.prev = block.prev_hash
        self.created = time.time()
        self.seen = set()                  # nonces already submitted for this job


# ============================================================================ the pool
class Pool:
    def __init__(self, wallet, node_url="http://127.0.0.1:19420", data_dir="pool_data",
                 host="0.0.0.0", port=DEFAULT_STRATUM_PORT, stats_host="127.0.0.1",
                 stats_port=DEFAULT_STATS_PORT, fee_percent=1.0, min_payout=10_000 * params.COIN,
                 payout_interval=600, share_seconds=10, start_diff=1000, pplns_factor=2.0,
                 public_stratum="", name="SHAME COIN pool", max_conn_per_ip=32,
                 max_connections=2000, accounting_seconds=15,
                 max_submits_per_second=MAX_SUBMITS_PER_SECOND, log=print, backup_dir=None):
        self.backup_dir, self.next_backup = backup_dir, 0.0
        self.wallet = wallet               # pays the miners; receives every block the pool finds
        self.address = wallet.address
        self.node = node_url.rstrip("/")
        self.log = log
        self.cfg = {"host": host, "port": int(port), "stats_host": stats_host,
                    "stats_port": int(stats_port), "fee_percent": float(fee_percent),
                    "min_payout": int(min_payout), "payout_interval": int(payout_interval),
                    "share_seconds": float(share_seconds), "start_diff": max(1, int(start_diff)),
                    "pplns_factor": float(pplns_factor), "public_stratum": public_stratum,
                    "name": name, "max_conn_per_ip": int(max_conn_per_ip),
                    "max_connections": int(max_connections),
                    "accounting_seconds": float(accounting_seconds),
                    "max_submits_per_second": int(max_submits_per_second)}
        self.ledger = PoolLedger(os.path.join(data_dir, "pool_state.json"), fee_percent, pplns_factor)
        self.lock = threading.RLock()
        self.sessions = {}                 # id -> Session
        self.per_ip = collections.Counter()
        self.banned = {}                   # ip -> until
        self.strikes = collections.defaultdict(collections.deque)   # ip -> times sessions were dropped
        self.used_extranonces = set()
        self.next_extranonce = secrets.randbelow(1 << 16)
        self.jobs = collections.OrderedDict()
        self.job = None
        self.network = None                # node's network name (for signing payouts)
        self.net_diff = 1
        self.node_height = 0
        self.next_payout_at = 0.0      # first payout round runs as soon as the pool starts
        self.payout_note = ""         # why payouts are waiting, for miners to see
        self.payout_blocked = False
        self.worker_shares = collections.defaultdict(collections.deque)   # worker -> (time, diff)
        self.started = time.time()
        self.stopping = threading.Event()
        self.stratum = None
        self.stats_httpd = None
        self.last_error = ""

    # ---------------------------------------------------------------- lifecycle
    def start(self, block=True):
        self.refresh_job(force=True)
        self.stratum = _StratumServer((self.cfg["host"], self.cfg["port"]), _StratumHandler)
        self.stratum.pool = self
        self.cfg["port"] = self.stratum.server_address[1]
        threading.Thread(target=self.stratum.serve_forever, daemon=True).start()
        self._start_stats()
        threading.Thread(target=self._job_loop, daemon=True).start()
        threading.Thread(target=self._money_loop, daemon=True).start()
        self.log(f"[pool] {self.cfg['name']} | stratum on port {self.cfg['port']} | "
                 f"stats on http://{self.cfg['stats_host']}:{self.cfg['stats_port']}/stats")
        self.log(f"[pool] pool wallet {self.address} | fee {self.cfg['fee_percent']}% | "
                 f"PPLNS window {self.cfg['pplns_factor']}x network difficulty | "
                 f"minimum payout {fmt(self.cfg['min_payout'])}")
        if self.address in (params.DEVELOPER_ADDRESS, params.GENESIS_DEVELOPER_ADDRESS):
            self.log("[pool] NOTE: the pool wallet is the developer wallet. It works, but a separate "
                     "pool wallet keeps pool money apart from your fees.")
        for msg in self.ledger.load_problems:
            self.log(f"[pool] WARNING: {msg}")
        if self.ledger.outbox:
            self.log(f"[pool] {len(self.ledger.outbox)} payout(s) from last time are being followed up")
        if block:
            try:
                while not self.stopping.is_set():
                    self.stopping.wait(1)
            except KeyboardInterrupt:
                pass
            self.stop()

    def stop(self):
        if self.stopping.is_set() and self.stratum is None:
            return
        self.stopping.set()
        for srv in (self.stratum, self.stats_httpd):
            if srv:
                try:
                    srv.shutdown()
                    srv.server_close()
                except Exception:
                    pass
        self.stratum = self.stats_httpd = None
        with self.lock:
            for s in list(self.sessions.values()):
                s.kill()
        self.ledger.save()
        self.log("[pool] stopped (state saved)")

    # ---------------------------------------------------------------- sessions
    def ban(self, ip, why):
        """Drop the session; block the IP only if it keeps misbehaving (many rigs can share one IP)."""
        now = time.time()
        with self.lock:
            q = self.strikes[ip]
            q.append(now)
            while q and now - q[0] > STRIKE_WINDOW:
                q.popleft()
            if len(self.strikes) > 5000:
                self.strikes.clear()
            block = len(q) >= STRIKES_TO_BAN
            if block:
                self.banned[ip] = now + BAN_SECONDS
        if block:
            self.log(f"[pool] {ip} blocked for {BAN_SECONDS // 60} minutes: {why}")
        else:
            self.log(f"[pool] dropped a connection from {ip}: {why}")

    def open_session(self, sock, ip):
        with self.lock:
            now = time.time()
            if len(self.banned) > 1000:
                self.banned = {k: v for k, v in self.banned.items() if v > now}
            if self.banned.get(ip, 0) > now:
                return None
            if len(self.sessions) >= self.cfg["max_connections"] or \
                    self.per_ip[ip] >= self.cfg["max_conn_per_ip"]:
                return None
            s = Session(self, sock, ip)
            self.sessions[s.id] = s
            self.per_ip[ip] += 1
            return s

    def close_session(self, s):
        with self.lock:
            s.alive = False
            if self.sessions.pop(s.id, None) is not None:
                self.per_ip[s.ip] -= 1
                if self.per_ip[s.ip] <= 0:
                    del self.per_ip[s.ip]
            if s.extranonce is not None:
                self.used_extranonces.discard(s.extranonce)

    def _alloc_extranonce(self):
        with self.lock:
            for _ in range(1 << 16):
                x = self.next_extranonce
                self.next_extranonce = (self.next_extranonce + 1) & 0xFFFF
                if x not in self.used_extranonces:
                    self.used_extranonces.add(x)
                    return x
        raise RuntimeError("pool is full")

    # ---------------------------------------------------------------- protocol
    def handle_message(self, s, msg):
        mid, method, p = msg.get("id"), msg.get("method"), msg.get("params") or []
        if not isinstance(p, list):
            p = []
        if method == "mining.subscribe":
            if s.extranonce is None:
                try:
                    s.extranonce = self._alloc_extranonce()
                except RuntimeError as e:
                    return s.reply(mid, None, [20, str(e)])
            s.subscribed = True
            s.agent = str(p[0])[:64] if p else ""
            return s.reply(mid, {"protocol": PROTOCOL, "session": s.id,
                                 "extranonce": format(s.extranonce, "04x")})
        if method == "mining.authorize":
            if not s.subscribed:
                return s.reply(mid, False, [25, "subscribe first"])
            login = str(p[0]) if p else ""
            addr, _, worker = login.partition(".")
            worker = "".join(ch for ch in worker if ch.isalnum() or ch in "-_")[:32] or "default"
            if not crypto.is_valid_address(addr):
                s.invalid_streak += 5
                return s.reply(mid, False, [24, "log in with your SHAME address, e.g. S...ABC.rig1"])
            if len(s.workers) >= 16:
                return s.reply(mid, False, [24, "too many workers on one connection"])
            s.workers[login] = addr
            s.workers.setdefault(f"{addr}.{worker}", addr)
            ref = referrer_from_password(p[1] if len(p) > 1 else "")
            if ref and ref != addr:
                s.refs[addr] = ref
            s.reply(mid, True)
            self.log(f"[pool] miner connected: {addr[:10]}...{addr[-4:]}.{worker} from {s.ip}")
            self._send_job(s, clean=True)
            return
        if method == "mining.submit":
            return self._submit(s, mid, p)
        if method == "mining.suggest_difficulty":
            # a miner finding shares too fast can ask for harder ones (never easier than vardiff)
            try:
                want = int(float(p[0])) if p else 0
            except (TypeError, ValueError, OverflowError):
                want = 0
            new = max(1, min(max(want, s.diff), max(1, self.net_diff)))
            s.reply(mid, True)
            if new != s.diff and s.workers:
                s.diff = new
                s.last_retarget, s.shares_since_retarget = time.time(), 0
                self._send_job(s, clean=False)
            return
        if method == "mining.extranonce.subscribe":
            return s.reply(mid, True)
        s.reply(mid, None, [20, f"unknown method {method!r}"])

    def _send_job(self, s, clean=False):
        job = self.job
        if job is None or not s.workers:
            return
        target = diff_to_target(s.diff)
        target = max(target, job.target)                  # never harder than the block itself
        # A miner can briefly combine the new target with the job it already has, so an easier
        # target applies to the jobs it still holds too. Shares are always credited at the
        # target they were accepted against, so this is fair.
        for jid in list(s.job_target):
            if jid in self.jobs:
                s.job_target[jid] = max(s.job_target[jid], target)
            else:
                s.job_target.pop(jid, None)
        s.job_target[job.id] = max(s.job_target.get(job.id, 0), target)
        s.send({"id": None, "method": "mining.set_target", "params": [format(target, "064x")]})
        s.send({"id": None, "method": "mining.notify",
                "params": [job.id, job.prefix.hex(), job.height, format(job.target, "064x"), bool(clean)]})

    def _submit(self, s, mid, p):
        now = time.time()
        while s.submits and now - s.submits[0] > 1:
            s.submits.popleft()
        s.submits.append(now)
        over = len(s.submits) > self.cfg["max_submits_per_second"]
        if len(s.submits) > 3 * self.cfg["max_submits_per_second"]:
            return s.reply(mid, False, [26, "too many submits - slow down"])     # not checked at all
        if len(p) < 3:
            s.invalid_streak += 1
            return s.reply(mid, False, [20, "submit needs [worker, job id, nonce]"])
        login, job_id, nonce_hex = str(p[0]), str(p[1]), str(p[2])
        addr = s.workers.get(login)
        if addr is None:
            s.invalid_streak += 1
            return s.reply(mid, False, [24, "worker not authorised"])
        job = self.jobs.get(job_id)
        if job is None or job_id not in s.job_target:
            s.stale += 1
            return s.reply(mid, False, [21, "stale job"])
        try:
            if len(nonce_hex) != 16:
                raise ValueError
            nonce = int(nonce_hex, 16)
        except ValueError:
            s.invalid_streak += 1
            s.invalid += 1
            return s.reply(mid, False, [20, "nonce must be 16 hex digits"])
        if nonce >> 48 != s.extranonce:
            s.invalid_streak += 1
            s.invalid += 1
            return s.reply(mid, False, [20, "nonce is outside your extranonce range"])
        with self.lock:
            if nonce in job.seen:
                s.invalid += 1
                s.invalid_streak += 1
                return s.reply(mid, False, [22, "duplicate share"])
            job.seen.add(nonce)
        h = int.from_bytes(shamehash(job.prefix + nonce.to_bytes(8, "little")), "big")
        if over and h > job.target:
            # too fast: not counted - but a share that solves a block is never thrown away
            return s.reply(mid, False, [26, "too many submits - slow down"])
        share_target = s.job_target[job_id]
        if h > share_target:
            s.invalid += 1
            s.invalid_streak += 1
            return s.reply(mid, False, [23, "share is above the target"])
        # ---- valid share
        diff = target_to_diff(share_target)
        s.valid += 1
        s.invalid_streak = 0
        s.last_share_at = now
        s.shares_since_retarget += 1
        worker = login if "." in login else f"{addr}.default"
        with self.lock:
            dq = self.worker_shares[worker]
            dq.append((now, diff))
            while dq and now - dq[0][0] > HASHRATE_WINDOW:
                dq.popleft()
        self.ledger.add_share(addr, diff, self.net_diff)
        if self.ledger.note_miner(addr, s.refs.get(addr, ""), now):
            ref = s.refs.get(addr, "")
            self.log(f"[pool] new miner: {addr[:10]}...{addr[-4:]}"
                     + (f" (referred by {ref[:10]}...{ref[-4:]})" if ref else ""))
        s.reply(mid, True)
        if h <= job.target:
            self._found_block(job, nonce, addr)
        self._retarget(s, now)

    def _retarget(self, s, now):
        elapsed = now - s.last_retarget
        if elapsed < 30 and s.shares_since_retarget < 8:
            return
        want = self.cfg["share_seconds"]
        if s.shares_since_retarget == 0:
            new = s.diff // 2
        else:
            per_share = elapsed / s.shares_since_retarget
            new = int(s.diff * want / max(0.001, per_share))
        new = max(s.diff // 4, min(s.diff * 4, new))
        new = max(1, min(new, max(1, self.net_diff)))
        s.last_retarget, s.shares_since_retarget = now, 0
        if abs(new - s.diff) * 5 > s.diff:                    # change of more than 20%
            s.diff = new
            self._send_job(s, clean=False)

    def _found_block(self, job, nonce, finder):
        b = Block.from_dict(job.block.to_dict())
        b.nonce = nonce
        b._hash = None
        if int(b.hash, 16) > b.target:
            return
        try:
            r = http_json(self.node + "/submit", b.to_dict(), timeout=15)
        except Exception as e:
            # the node may have taken the block even though its answer was lost: ask it
            time.sleep(1)
            try:
                got = http_json(f"{self.node}/block/{b.height}", timeout=10)
            except Exception:
                got = {}
            if got.get("hash") != b.hash:
                self.log(f"[pool] block {b.height} was not accepted by the node: {e}")
                return
            r = {"accepted": True}
        if not r.get("accepted"):
            self.log(f"[pool] block {b.height} not accepted: {r}")
            return
        self._credit(b, finder)
        self.refresh_job(force=True)

    def _credit(self, b, finder):
        # only the block's first transaction is the miner's reward. (The hourly developer +
        # network fee payment is a second coinbase and is never shared out, even if the pool
        # wallet happens to be the developer's.)
        cb = b.txs[0]
        reward = cb.amount if cb.is_coinbase and cb.to == self.address else 0
        if reward <= 0:
            self.log(f"[pool] block {b.height} does not pay the pool wallet - not shared out")
            return
        rec = self.ledger.credit_block(b.height, b.hash, reward, self.net_diff, finder)
        if rec is not None:
            self.log(f"[pool] BLOCK FOUND! height {b.height} {b.hash[:16]}... reward {fmt(reward)} "
                     f"(found by {finder[:10]}...) - {len(rec['credits'])} miner(s) share it")

    # ---------------------------------------------------------------- jobs from the node
    def refresh_job(self, force=False):
        try:
            info = http_json(self.node + "/info", timeout=5)
        except Exception as e:
            self.last_error = f"node not reachable: {e}"
            return False
        self.network = info.get("network", self.network)
        if info.get("genesis") and self.ledger.genesis != info["genesis"]:
            self.ledger.bind_network(info["genesis"], self.log)
        self.node_height = info.get("height", self.node_height)
        tip_changed = self.job is None or info.get("tip") != self.job.prev
        if not (force or tip_changed or time.time() - self.job.created >= JOB_REFRESH_SECONDS):
            return False
        try:
            blk = Block.from_dict(http_json(f"{self.node}/template?address={self.address}", timeout=10))
        except Exception as e:
            self.last_error = f"no block template from node: {e}"
            return False
        job = Job(secrets.token_hex(4), blk)
        with self.lock:
            if tip_changed:
                self.jobs.clear()
            self.jobs[job.id] = job
            while len(self.jobs) > JOBS_KEPT:
                self.jobs.popitem(last=False)
            self.job = job
            self.net_diff = target_to_diff(blk.target)
            sessions = list(self.sessions.values())
        self.last_error = ""
        for s in sessions:
            if s.workers:
                s.diff = max(1, min(s.diff, self.net_diff))
                self._send_job(s, clean=tip_changed)
        return True

    def _job_loop(self):
        while not self.stopping.is_set():
            try:
                self.refresh_job()
                self._idle_retarget()
            except Exception as e:
                self.last_error = str(e)
            self.stopping.wait(1)

    def _idle_retarget(self):
        """Miners that find no shares never call retarget, so make their work easier here."""
        now = time.time()
        with self.lock:
            sessions = list(self.sessions.values())
        for s in sessions:
            if s.workers and s.shares_since_retarget == 0 and \
                    now - s.last_retarget >= max(30.0, 3 * self.cfg["share_seconds"]) and s.diff > 1:
                s.diff = max(1, s.diff // 2)
                s.last_retarget = now
                self._send_job(s, clean=False)

    # ---------------------------------------------------------------- maturity and payouts
    def check_maturity(self):
        recs = list(self.ledger.pending)
        if not recs:
            return
        info_code, info = self._get("/info")
        if info_code != 200:
            return                                        # node unreachable: decide nothing
        self.node_height = int(info.get("height", self.node_height))
        for rec in recs:
            code, b = self._get(f"/block/{rec['height']}")
            if code is None:
                return
            if code != 200 or b.get("hash") != rec["hash"]:
                # the node answered with a different block (or none) at that height
                if self.node_height >= rec["height"] + 3:
                    self.ledger.orphan(rec)
                    self.log(f"[pool] block {rec['height']} was orphaned (another chain won); credits removed")
                continue
            if self.node_height >= rec["height"] + params.COINBASE_MATURITY + MATURITY_MARGIN:
                self.ledger.mature(rec)
                self.log(f"[pool] block {rec['height']} confirmed: {len(rec['credits'])} miner(s) credited")

    def _get(self, path, timeout=10):
        """GET from the node. Returns (status, json) - status None if the node can't be reached."""
        try:
            with urllib.request.urlopen(self.node + path, timeout=timeout) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read().decode())
            except Exception:
                return e.code, {}
        except Exception:
            return None, {}

    def reconcile_payouts(self):
        """Follow every payout in the outbox until it is safely in a block. Returns True when
        the outbox is empty."""
        L = self.ledger
        with L.lock:
            items = sorted((dict(e) for e in L.outbox), key=lambda e: e["nonce"])
        self.node_unreachable = False
        if not items:
            return True
        code, info = self._get("/info")
        if code != 200:
            self.node_unreachable = True
            return False
        height = int(info.get("height", 0))
        bcode, bal = self._get(f"/balance/{self.address}")
        if bcode != 200:
            self.node_unreachable = True
            return False
        confirmed_nonce = int(bal.get("confirmed_nonce", bal.get("next_nonce", 0)))
        for e in items:
            code, r = self._get(f"/tx/{e['txid']}?from={max(0, int(e.get('from_height', 0)) - 20)}")
            if code is None:
                self.node_unreachable = True
                return False
            if code == 200 and r.get("status") == "confirmed":
                h = int(r.get("height", height))
                if height - h + 1 >= CONFIRMATIONS_FOR_PAYMENT:
                    L.payout_done(e["txid"], h)
                elif e.get("status") != "confirming":
                    L.payout_update(e["txid"], "confirming", h)
                continue
            if code == 200 and r.get("status") == "pending":
                if e.get("status") != "pending":
                    L.payout_update(e["txid"], "pending")
                continue
            # the node doesn't know the transaction (e.g. the node restarted and lost its mempool)
            if confirmed_nonce > int(e["nonce"]):
                # that nonce was used by a different transaction: this one can never confirm
                L.payout_requeue(e["txid"], "pool wallet nonce used by another transaction")
                self.log(f"[pool] payout {e['txid'][:16]}... can't confirm (the pool wallet sent another "
                         f"transaction with the same number); {fmt(e['amount'])} put back on "
                         f"{e['address'][:10]}...'s balance")
                continue
            try:
                http_json(self.node + "/tx", e["tx"], timeout=10)     # identical signed tx: safe to resend
                L.payout_update(e["txid"], "pending")
            except Exception as ex:
                L.payout_update(e["txid"], "waiting to resend", error=ex)
                if e.get("tries", 0) % 20 == 0:
                    self.log(f"[pool] payout {e['txid'][:16]}... to {e['address'][:10]}... not accepted yet "
                             f"({ex}); it will be re-sent automatically")
                return False                       # later payouts depend on this one's nonce
        with L.lock:
            return not L.outbox

    def do_payouts(self):
        """Pay every balance at or above the minimum. Waits until earlier payouts are confirmed."""
        self.payout_blocked = True
        if not self.network:
            self.payout_note = "waiting for the node"
            return 0
        if not self.reconcile_payouts():
            with self.ledger.lock:
                waiting = [e for e in self.ledger.outbox if e.get("status") == "waiting to resend"]
                busy = bool(self.ledger.outbox)
            if getattr(self, "node_unreachable", False):
                self.payout_note = "the pool can't reach its node"
            elif waiting:
                self.payout_note = ("the node has not accepted the last payout yet; it is re-sent automatically"
                                    + (f" ({waiting[0].get('error')})" if waiting[0].get("error") else ""))
            elif busy:
                self.payout_note = (f"waiting for the last payout to get {CONFIRMATIONS_FOR_PAYMENT} "
                                    "confirmations (about 1-2 minutes)")
            else:
                self.payout_note = "the pool can't reach its node"
            return 0
        self.payout_blocked = False
        self.payout_note = ""
        due = self.ledger.due_payouts(self.cfg["min_payout"])
        if not due:
            return 0
        code, info = self._get(f"/balance/{self.address}")
        if code != 200:
            self.payout_blocked = True
            self.payout_note = "the pool can't reach its node"
            return 0
        icode, ninfo = self._get("/info")
        from_height = int(ninfo.get("height", 0)) if icode == 200 else 0
        spendable, nonce = int(info["balance"]), int(info["next_nonce"])
        entries = []
        for addr, amt in due:
            fee = params.MIN_FEE
            if spendable < amt + fee:
                self.log("[pool] some payouts wait: the pool wallet's coins are not all spendable yet "
                         f"(spendable {fmt(spendable)})")
                self.payout_blocked = True
                self.payout_note = "the pool wallet's coins are not all spendable yet"
                break
            tx = Transaction(self.wallet.public_key.hex(), addr, amt, fee, nonce, "SHAME COIN pool payout")
            tx.sign(self.wallet.private_key, self.network)
            entries.append({"address": addr, "amount": amt, "fee": fee, "nonce": nonce, "txid": tx.txid,
                            "tx": tx.to_dict(), "from_height": from_height})
            spendable -= amt + fee
            nonce += 1
        if not entries:
            return 0
        self.ledger.queue_payouts(entries)         # saved BEFORE sending
        sent = 0
        for e in entries:
            try:
                http_json(self.node + "/tx", e["tx"], timeout=10)
                self.ledger.payout_update(e["txid"], "pending")
                self.log(f"[pool] paid {fmt(e['amount'])} to {e['address']}  txid {e['txid'][:16]}...")
                sent += 1
            except Exception as ex:
                self.ledger.payout_update(e["txid"], "waiting to resend", error=ex)
                self.log(f"[pool] payout to {e['address'][:10]}... will be re-sent automatically ({ex})")
                break
        return sent

    def _money_loop(self):
        # A payout round runs right after start, then every payout_interval. A round that has to wait
        # (last payout still confirming, node away, coins not spendable) is retried on every accounting
        # pass until it goes, instead of waiting a whole new interval.
        while not self.stopping.wait(self.cfg["accounting_seconds"]):
            try:
                self.check_maturity()
                self.reconcile_payouts()
                if time.time() >= self.next_payout_at:
                    self.do_payouts()
                    if not self.payout_blocked:
                        self.next_payout_at = time.time() + self.cfg["payout_interval"]
                self.ledger.save()
                if self.backup_dir and time.time() >= self.next_backup:
                    try:
                        backup.save_pool_state(self.ledger.path, self.backup_dir)
                    except OSError as e:
                        self.log(f"[backup] could not copy the pool balances (will try again): {e}")
                    self.next_backup = time.time() + backup.EVERY_SECONDS
            except Exception as e:
                self.last_error = f"accounting: {e}"
                self.log(f"[pool] accounting error (will retry): {e}")

    # ---------------------------------------------------------------- statistics
    def _worker_rates(self):
        now = time.time()
        rates = {}
        with self.lock:
            for w, dq in list(self.worker_shares.items()):
                while dq and now - dq[0][0] > HASHRATE_WINDOW:
                    dq.popleft()
                if not dq:
                    del self.worker_shares[w]
                    continue
                span = max(60.0, min(HASHRATE_WINDOW, now - dq[0][0]))
                rates[w] = (sum(d for _, d in dq) / span, dq[-1][0])
        return rates

    def stats(self):
        rates = self._worker_rates()
        miners = {}
        for w, (r, last) in rates.items():
            addr = w.split(".", 1)[0]
            m = miners.setdefault(addr, {"address": addr, "hashrate_estimate": 0.0, "workers": 0, "last_share": 0})
            m["hashrate_estimate"] += r
            m["workers"] += 1
            m["last_share"] = max(m["last_share"], int(last))
        total_rate = sum(m["hashrate_estimate"] for m in miners.values())
        ranked = sorted(miners.values(), key=lambda m: -m["hashrate_estimate"])
        L = self.ledger
        with L.lock:
            for m in ranked:
                m["share_percent"] = round(100 * m["hashrate_estimate"] / total_rate, 2) if total_rate else 0.0
                m["hashrate_estimate"] = round(m["hashrate_estimate"], 1)
                m["unpaid_fmt"] = fmt(L.balances.get(m["address"], 0))
        # every miner on the pool right now (up to 500), and the top 10 kept for older pages
        miner_list = ranked[:500]
        top = [{"address": m["address"], "hashrate_estimate": m["hashrate_estimate"], "workers": m["workers"]}
               for m in ranked[:10]]
        with L.lock:
            blocks = [dict({k: v for k, v in b.items() if k != "credits"}, miners_paid=len(b.get("credits") or {}))
                      for b in list(L.blocks)[:20]]
            payments = [dict(p, amount_fmt=fmt(p["amount"])) for p in list(L.payments)[:20]]
            totals = dict(L.totals)
            # for trackers (miningboard.com): blocks found in the last 24 hours that weren't orphaned
            day_ago = time.time() - 86400
            found = [b for b in L.blocks if b.get("status") != "orphaned"]
            blocks_24h = sum(1 for b in found if int(b.get("found_at") or 0) >= day_ago)
            last_block_at = max((int(b.get("found_at") or 0) for b in found), default=0)
            unpaid = sum(L.balances.values())
            pending = len(L.pending)
            sending = len(L.outbox)
        for b in blocks:
            b["reward_fmt"] = fmt(b["reward"])
        return {
            "generated_at": int(time.time()),
            "pool": {"name": self.cfg["name"], "stratum": self.cfg["public_stratum"],
                     "stratum_port": self.cfg["port"],
                     "protocol": PROTOCOL, "scheme": f"PPLNS (window = {self.cfg['pplns_factor']:g} x network difficulty)",
                     "fee_percent": self.cfg["fee_percent"], "min_payout_fmt": fmt(self.cfg["min_payout"]),
                     "min_payout": int(self.cfg["min_payout"]), "blocks_24h": blocks_24h,
                     "last_block_at": last_block_at,
                     "payout_interval_minutes": round(self.cfg["payout_interval"] / 60, 1),
                     "hashrate_estimate": round(sum(r for r, _ in rates.values()), 1),
                     "miners": len(miners), "workers": len(rates), "connections": len(self.sessions),
                     "blocks_found": totals["blocks_found"], "blocks_confirmed": totals["blocks_confirmed"],
                     "blocks_orphaned": totals["blocks_orphaned"], "blocks_waiting": pending,
                     "total_paid_fmt": fmt(totals["paid"]), "unpaid_balances_fmt": fmt(unpaid),
                     "payouts_confirming": sending,
                     "pool_wallet": self.address, "uptime": int(time.time() - self.started),
                     "status": "ok" if not self.last_error else self.last_error},
            "network": {"name": self.network, "height": self.node_height, "difficulty": self.net_diff},
            "top_miners": top, "miner_list": miner_list, "blocks": blocks, "payments": payments,
        }

    def miner_stats(self, address):
        rates = self._worker_rates()
        workers = [{"worker": w.split(".", 1)[1] if "." in w else "default",
                    "hashrate_estimate": round(r, 1), "last_share": int(last)}
                   for w, (r, last) in rates.items() if w.split(".", 1)[0] == address]
        L = self.ledger
        with L.lock:
            bal = L.balances.get(address, 0)
            paid = L.paid.get(address, 0)
            pays = [dict(p, amount_fmt=fmt(p["amount"])) for p in L.payments if p["address"] == address][:20]
        imm = L.immature_of(address)
        return {"address": address, "hashrate_estimate": round(sum(w["hashrate_estimate"] for w in workers), 1),
                "workers": workers, "balance": bal, "balance_fmt": fmt(bal), "immature": imm,
                "immature_fmt": fmt(imm), "paid": paid, "paid_fmt": fmt(paid),
                "min_payout_fmt": fmt(self.cfg["min_payout"]), "payments": pays,
                "next_payout_in": max(0, int(self.next_payout_at - time.time())),
                "payout_interval": int(self.cfg["payout_interval"]), "payout_note": self.payout_note,
                "confirmations_to_credit": params.COINBASE_MATURITY + MATURITY_MARGIN}

    def _start_stats(self):
        pool = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                parts = [p for p in urlparse(self.path).path.split("/") if p]
                if parts == ["stats"]:
                    return self._send(200, pool.stats())
                if len(parts) == 2 and parts[0] == "miner":
                    if not crypto.is_valid_address(parts[1]):
                        return self._send(400, {"error": "invalid address"})
                    return self._send(200, pool.miner_stats(parts[1]))
                if parts == ["miners"]:
                    return self._send(200, pool.ledger.miners_report())
                self._send(404, {"error": "use /stats, /miners or /miner/<address>"})

        self.stats_httpd = _StatsServer((self.cfg["stats_host"], self.cfg["stats_port"]), H)
        self.cfg["stats_port"] = self.stats_httpd.server_address[1]
        threading.Thread(target=self.stats_httpd.serve_forever, daemon=True).start()
