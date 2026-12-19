"""SHAME COIN full node: HTTP/JSON API, peer-to-peer sync and web dashboard."""

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import backup, crypto, netguard, params
from .chain import Blockchain
from .core import Block, Transaction, ValidationError
from .wallet import fmt


class QuietHTTPServer(ThreadingHTTPServer):
    """A browser that closes the page (refresh, closed tab, auto-reload) while we are still sending it
    makes Windows raise WinError 10053/10054. That is normal and harmless, so don't print a traceback."""
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def http_json(url, data=None, timeout=10, headers=None):
    body = json.dumps(data).encode() if data is not None else None
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    req = urllib.request.Request(url, data=body, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(netguard.read_limited(r).decode())
    except urllib.error.HTTPError as e:      # node replied with an error message
        try:
            msg = json.loads(e.read().decode()).get("error", str(e))
        except Exception:
            msg = str(e)
        raise RuntimeError(f"node: {msg}") from None


class Node:
    def __init__(self, data_dir, network="mainnet", host="127.0.0.1",
                 port=params.DEFAULT_RPC_PORT, peers=(), public_url=None, log=print,
                 use_seeds=None, backup_dir=None):
        self.chain = Blockchain(data_dir, network)
        self.backups = backup.BlockBackup(self.chain, backup_dir, log) if backup_dir else None
        if self.backups:
            self.backups.restore()
        self.host, self.port = host, port
        self.public_url = public_url or f"http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}"
        self.peers = set(p.rstrip("/") for p in peers if p)
        self.guard = netguard.Guard(log)
        self.log = log
        self.started = time.time()
        self._stop = threading.Event()
        self.httpd = None
        from .miner import MinerController          # lazy: miner imports node
        self.miner = MinerController(f"http://127.0.0.1:{port}", log=log)
        self._gpu_cache = (0, None)
        from .peers import PeerTracker
        self.tracker = PeerTracker(self.chain.data_dir, log=log)
        # the official node list is used on mainnet only, unless switched off with --no-seeds
        self.use_seeds = (network == "mainnet") if use_seeds is None else bool(use_seeds)
        self.seed_nodes = []
        # dashboard glory: ranks, trophies, open treasury and kingdom stats (all real readings)
        from .glory import ChainStats, GloryBook, Kingdom
        self.stats = ChainStats()
        self.glory = GloryBook(self.chain.data_dir)
        self.kingdom = Kingdom(network)
        # bounty tracker: records who stays connected while a bounty runs (see bounty.py)
        from .bounty import BountyTracker
        self.bounty = BountyTracker(self.chain.data_dir, self.tracker.node_id, log=log)

    def _hdrs(self):
        return self.tracker.headers(self.chain.height, self.public_url)

    # ---------------------------------------------------------------- info
    def info(self):
        c = self.chain
        with c.lock:
            tip = c.tip
            target = c.next_target()
            recent = [c.block_at(h) for h in range(max(1, c.height - 30), c.height + 1)]
            if len(recent) >= 2:
                span = max(1, recent[-1].timestamp - recent[0].timestamp)
                hashrate = sum(b.work() for b in recent[1:]) / span
            else:
                hashrate = 0
            return {"coin": params.COIN_NAME, "ticker": params.TICKER,
                    "algorithm": params.ALGORITHM, "developer": params.DEVELOPER,
                    "version": params.VERSION, "network": c.network,
                    "height": c.height, "tip": tip.hash, "genesis": c.genesis.hash,
                    "difficulty": round((params.MAX_TARGET / max(1, target)), 3),
                    "next_target": format(target, "064x"),
                    "network_hashrate": round(hashrate, 2),
                    "supply": c.state.supply, "supply_fmt": fmt(c.state.supply),
                    "block_reward": params.block_reward(c.height + 1),
                    "block_reward_fmt": fmt(params.block_reward(c.height + 1)),
                    "max_supply_fmt": fmt(params.MAX_SUPPLY),
                    "halving_interval": params.HALVING_INTERVAL,
                    "halving_era": params.halving_era(c.height + 1),
                    "next_halving_height": params.next_halving_height(c.height + 1),
                    "owner": params.OWNER,
                    "developer_address": params.developer_address(c.height + 1, c.network),
                    "new_developer_address": params.DEVELOPER_ADDRESS,
                    "genesis_developer_address": params.GENESIS_DEVELOPER_ADDRESS,
                    "developer_address_switch_height": params.DEVELOPER_ADDRESS_SWITCH_HEIGHT.get(c.network, 1),
                    "developer_address_locked": True,
                    "developer_fee_fmt": f"{fmt(params.DEV_FEE)} + all network fees, paid together every "
                                         f"{params.DEV_FEE_INTERVAL} blocks (about once an hour)",
                    "network_fees_pending": c.state.pending_fees,
                    "network_fees_pending_fmt": fmt(c.state.pending_fees),
                    "supply_pct": c.state.supply * 100 / params.MAX_SUPPLY,
                    "dev_fee_fmt": fmt(params.DEV_FEE),
                    "dev_fee_interval": params.DEV_FEE_INTERVAL,
                    "target_block_time": params.TARGET_BLOCK_TIME,
                    "next_dev_fee_in": (params.DEV_FEE_INTERVAL
                                        - (c.height % params.DEV_FEE_INTERVAL)),
                    "mempool": len(c.mempool), "peers": sorted(self.peers),
                    "node_id": self.tracker.node_id,
                    "connected_nodes": len(self.tracker.connected()),
                    "known_peers": len(self.peers),
                    "official_website": params.OFFICIAL_WEBSITE,
                    "seed_nodes": list(self.seed_nodes),
                    "cumulative_work": c.work[tip.hash]}

    # ---------------------------------------------------------------- relay
    def _broadcast(self, path, payload):
        def run():
            for p in list(self.peers):
                try:
                    http_json(p + path, payload, timeout=5, headers=self._hdrs())
                except Exception:
                    pass
        threading.Thread(target=run, daemon=True).start()

    def submit_block(self, b: Block, relay=True):
        accepted = self.chain.add_block(b)
        if accepted:
            self.log(f"[block] height {b.height} accepted  {b.hash[:16]}...  "
                     f"txs={len(b.txs)}  tip={self.chain.height}")
            if relay:
                self._broadcast("/submit", b.to_dict())
        return accepted

    def submit_tx(self, t: Transaction, relay=True):
        known = t.txid in self.chain.mempool
        txid = self.chain.add_tx(t)
        if relay and not known:
            self._broadcast("/tx", t.to_dict())
        return txid

    # ---------------------------------------------------------------- sync
    def sync_with(self, peer):
        info = http_json(peer + "/info", timeout=5, headers=self._hdrs())
        if info.get("genesis") != self.chain.genesis.hash:
            raise ValidationError("peer is on a different network/genesis")
        self.tracker.outbound_ok(peer, info)
        if info["tip"] in self.chain.blocks:
            return 0
        start = max(0, self.chain.height - 60)
        added = 0
        while True:
            blocks = http_json(f"{peer}/blocks?from={start}&count=200", timeout=20,
                               headers=self._hdrs())["blocks"]
            if not blocks:
                break
            orphan = False
            for d in blocks:
                b = Block.from_dict(d)
                try:
                    if self.chain.add_block(b):
                        added += 1
                except ValidationError as e:
                    if "orphan" in str(e):
                        orphan = True
                        break
                    raise
            if orphan and start > 0:
                start = max(0, start - 500)     # deeper fork: walk back
                continue
            if len(blocks) < 200:
                break
            start = blocks[-1]["height"] + 1
        if added:
            self.log(f"[sync] {added} block(s) from {peer}; height now {self.chain.height}")
        return added

    def _backup_loop(self):
        while True:
            try:
                self.backups.save()
            except OSError as e:
                self.log(f"[backup] could not save (will try again): {e}")
            if self._stop.wait(backup.EVERY_SECONDS):
                return

    def _verify_loop(self):
        """After a fast restart, quietly work out again the SHAMEHASH of the blocks it trusted."""
        upto = self.chain.trusted_up_to
        if not upto:
            return
        self.log(f"[check] fast start: re-checking blocks 1-{upto} in the background")
        bad = self.chain.verify_trusted()
        if bad is None:
            self.log(f"[check] blocks 1-{upto} re-checked: all good")
        else:
            self.log(f"[WARNING] block {bad} in blocks.jsonl fails its SHAMEHASH - the file was changed. "
                     "Restart SHAME COIN: it will check every block and repair from the backup.")

    def _sync_loop(self):
        while not self._stop.is_set():
            for p in list(self.peers):
                try:
                    self.sync_with(p)
                    try:   # announce ourselves so peers sync back from us
                        http_json(p + "/peers", {"url": self.public_url}, timeout=5,
                                  headers=self._hdrs())
                    except Exception:
                        pass
                except Exception as e:
                    self.tracker.outbound_fail(p, e)
                    if not isinstance(e, (urllib.error.URLError, ConnectionError, TimeoutError)):
                        self.log(f"[sync] {p}: {e}")
            self._stop.wait(5)

    # ---------------------------------------------------------------- server
    def start(self, block=True, open_browser=False, mine=False, intensity=None):
        node = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, obj, ctype="application/json"):
                body = obj.encode() if isinstance(obj, str) else json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()
                self.wfile.write(body)

            timeout = netguard.SOCKET_TIMEOUT      # slow or stalled clients are cut off

            def _guarded(self, heavy, fn):
                ip = self.client_address[0]
                g = node.guard
                if g.blocked_now(ip):
                    return self._send(403, {"error": "blocked for sending invalid data - try again later"})
                if not g.allow(ip, heavy):
                    return self._send(429, {"error": "too many requests - slow down"})
                local = g.is_local(ip)               # this PC (your own pool, miner, dashboard) is never limited
                if not local and not g.inflight.acquire(blocking=False):
                    return self._send(503, {"error": "node busy - try again"})
                try:
                    node.tracker.inbound_seen(self.headers, ip)
                    fn()
                except ValidationError as e:
                    if self.command == "POST":
                        g.strike(ip, str(e)[:60])
                    self._send(400, {"error": str(e)})
                except (ConnectionError, TimeoutError):
                    pass
                except Exception as e:
                    node.log(f"[api] error on {self.command} {self.path[:60]} from {ip}: {e!r}"[:300])
                    self._send(500, {"error": "internal error"})
                finally:
                    if not local:
                        g.inflight.release()

            def do_GET(self):
                heavy = self.path.startswith("/template")
                self._guarded(heavy, lambda: node._get(self))

            def do_POST(self):
                def run():
                    try:
                        n = int(self.headers.get("Content-Length", 0))
                    except ValueError:
                        n = -1
                    if not 0 <= n <= netguard.MAX_BODY:
                        return self._send(413, {"error": "request too large"})
                    try:
                        data = json.loads(self.rfile.read(n) or b"{}")
                    except (ValueError, UnicodeDecodeError):
                        raise ValidationError("request is not valid JSON")
                    if not isinstance(data, dict):
                        raise ValidationError("request must be a JSON object")
                    node._post(self, data)
                self._guarded(True, run)

        from .winkeep import harden_console_process
        harden_console_process()         # no QuickEdit freezes, no efficiency-mode throttling
        self.httpd = QuietHTTPServer((self.host, self.port), Handler)
        threading.Thread(target=self._sync_loop, daemon=True).start()
        threading.Thread(target=self._peer_file_loop, daemon=True).start()
        threading.Thread(target=self._glory_loop, daemon=True).start()
        threading.Thread(target=self._bounty_loop, daemon=True).start()
        if self.backups:
            threading.Thread(target=self._backup_loop, daemon=True).start()
        threading.Thread(target=self._verify_loop, daemon=True).start()
        if self.use_seeds:
            threading.Thread(target=self._seed_loop, daemon=True).start()
        self.log(f"{params.COIN_NAME} node v{params.VERSION} ({self.chain.network}) by "
                 f"{params.DEVELOPER}")
        self.log(f"  algorithm : {params.ALGORITHM}")
        self.log(f"  genesis   : {self.chain.genesis.hash}")
        self.log(f"  dev fees  : {params.developer_address(self.chain.height + 1, self.chain.network)} "
                 f"(new developer wallet {params.DEVELOPER_ADDRESS} from block "
                 f"{params.DEVELOPER_ADDRESS_SWITCH_HEIGHT.get(self.chain.network, 1):,})")
        if getattr(self.chain, "old_network_file", None):
            self.log(f"  NOTE      : blocks from an older SHAME COIN network were moved aside to "
                     f"{os.path.basename(self.chain.old_network_file)}; this network starts from its own genesis")
        self.log(f"  node ID   : {self.tracker.node_id}")
        self.log(f"  nodes file: {os.path.join(self.chain.data_dir, 'connected_nodes.txt')}")
        try:
            from . import release
            self.log(f"  release   : {release.verify(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))['message']}")
        except Exception:
            pass
        self.log(f"  height    : {self.chain.height}")
        if self.backups:
            self.log(f"  backups   : {self.backups.dir} (every {backup.EVERY_SECONDS // 60} minutes)")
        self.log(f"  API       : http://{self.host}:{self.port}   dashboard: http://"
                 f"{'127.0.0.1' if self.host == '0.0.0.0' else self.host}:{self.port}/")
        dash = f"http://127.0.0.1:{self.port}/"
        if mine:
            addr = self._default_payout()
            if addr:
                try:
                    self.miner.start(addr, intensity)
                except RuntimeError as e:
                    self.log(f"[gpu] NOT MINING: {e}")
            else:
                self.log("[miner] no wallet loaded - open 1_WALLET_MANAGER.bat, then press START")
        if open_browser:
            import webbrowser
            threading.Timer(1.0, lambda: webbrowser.open(dash)).start()
        if block:
            try:
                self.httpd.serve_forever()
            except KeyboardInterrupt:
                self.log("node stopped")
            finally:
                self.miner.stop()
        else:
            threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    # ---------------------------------------------------------------- miners on the pool
    def _chain_stats(self):
        with self.chain.lock:
            self.stats.update(self.chain)
        return self.stats

    def _bounty_loop(self):
        """While a bounty is set up and running, sample connected nodes and pool miners every 5 minutes."""
        from .bounty import SAMPLE_EVERY
        last = 0
        while True:
            try:
                if self.bounty.running() and time.time() - last >= SAMPLE_EVERY:
                    last = time.time()
                    self.bounty.sample(self.tracker.connected(), self._bounty_pool_miners(), self._bounty_paid)
            except Exception as e:                  # never take the node down
                self.log(f"[bounty] {e}")
            time.sleep(30)

    def _bounty_pool_url(self):
        return getattr(self, "pool_stats_url", "http://127.0.0.1:19421/stats").rsplit("/stats", 1)[0]

    def _bounty_pool_miners(self):
        """Miners on the pool on this PC (the official pool). [] if no pool runs here."""
        try:
            with urllib.request.urlopen(self._bounty_pool_url() + "/stats", timeout=4) as r:
                return json.loads(r.read().decode()).get("miner_list") or []
        except Exception:
            return []

    def _bounty_paid(self, address):
        with urllib.request.urlopen(self._bounty_pool_url() + "/miner/" + address, timeout=4) as r:
            return int(json.loads(r.read().decode()).get("paid") or 0)

    def bounty_report(self):
        from .bounty import load_records, load_setup, standings
        return standings(load_setup(self.chain.data_dir), load_records(self.chain.data_dir))

    def _glory_loop(self):
        """Watches this node's miner for trophies (pool-solved blocks, 24-hour runs, cool days)."""
        while True:
            try:
                self.glory.watch(self.miner)
            except Exception as e:                  # never take the node down
                self.log(f"[glory] {e}")
            time.sleep(10)

    def glory_report(self, address):
        from .glory import glory_report
        m = self.miner.miner
        running = self.miner.running and m is not None and getattr(m, "address", None) == address
        uptime = int(time.time() - m.started) if running else 0
        return glory_report(self._chain_stats(), self.glory, address, running, uptime)

    def treasury(self):
        t = self._chain_stats().treasury_snapshot()
        with self.chain.lock:
            pending = self.chain.state.pending_fees
            height = self.chain.height
            addr = params.developer_address(height + 1, self.chain.network)
            bal = self.chain.state.balance(addr)
            imm = self.chain.state.immature_balance(addr)
        return {"address": addr, "owner": params.OWNER, "locked": True,
                "new_address": params.DEVELOPER_ADDRESS,
                "genesis_address": params.GENESIS_DEVELOPER_ADDRESS,
                "switch_height": params.DEVELOPER_ADDRESS_SWITCH_HEIGHT.get(self.chain.network, 1),
                "dev_fee_fmt": fmt(params.DEV_FEE), "interval": params.DEV_FEE_INTERVAL,
                "total": t["total"], "total_fmt": fmt(t["total"]),
                "dev_fees_fmt": fmt(t["dev_fees"]), "network_fees_fmt": fmt(t["network_fees"]),
                "payouts": t["payouts"], "last_height": t["last_height"], "last_time": t["last_time"],
                "last_amount_fmt": fmt(t["last_amount"]),
                "pending_network_fees_fmt": fmt(pending),
                "next_payout_in": params.DEV_FEE_INTERVAL - (height % params.DEV_FEE_INTERVAL),
                "balance_fmt": fmt(bal), "confirming_fmt": fmt(imm)}

    def pool_miners(self):
        """Who is mining on the pool, for the dashboard. A pool running on this PC is asked first
        (31_START_POOL.bat); otherwise the official pool, through the official website.
        Cached for 5 seconds; a failed look-up is retried after 15 seconds."""
        now = time.time()
        cache = getattr(self, "_pool_miners_cache", None)
        if cache and now < cache[0]:
            return cache[1]
        sources = [("this PC", getattr(self, "pool_stats_url", "http://127.0.0.1:19421/stats"))]
        if self.chain.network == "mainnet":           # the official pool mines mainnet only
            sources.append(("official pool", params.OFFICIAL_WEBSITE.rstrip("/") + "/api/pool"))
        out = {"online": False, "source": "", "miners": [], "pool": {},
               "message": "No pool found. Start one with 31_START_POOL.bat, or check your internet."}
        for where, url in sources:
            try:
                with urllib.request.urlopen(url, timeout=4) as r:
                    st = json.loads(r.read().decode())
                pool = st.get("pool") or {}
                rows = st.get("miner_list")
                if rows is None:                          # an older pool only lists its top 10
                    rows = st.get("top_miners") or []
                miners = []
                for m in rows[:500]:
                    a = str(m.get("address", ""))
                    if not crypto.is_valid_address(a):
                        continue
                    miners.append({"address": a,
                                   "hashrate": float(m.get("hashrate_estimate") or 0),
                                   "workers": int(m.get("workers") or 0),
                                   "share_percent": float(m.get("share_percent") or 0),
                                   "last_share": int(m.get("last_share") or 0),
                                   "unpaid_fmt": str(m.get("unpaid_fmt") or "")})
                out = {"online": True, "source": where, "miners": miners,
                       "pool": {"name": str(pool.get("name", "")), "stratum": str(pool.get("stratum", "")),
                                "hashrate": float(pool.get("hashrate_estimate") or 0),
                                "miners": int(pool.get("miners") or len(miners)),
                                "workers": int(pool.get("workers") or 0),
                                "blocks_found": int(pool.get("blocks_found") or 0)},
                       "message": ""}
                break
            except Exception:
                continue
        self._pool_miners_cache = (now + (5 if out["online"] else 15), out)
        return out

    def pool_me(self, address):
        """What the pool holds for one miner, for the dashboard in POOL mode: unpaid balance, earnings still
        confirming, total paid out and recent payments. Same pools, same order, as pool_miners().
        Cached per address for 5 seconds (15 after a failed look-up)."""
        now = time.time()
        cache = self.__dict__.setdefault("_pool_me_cache", {})
        hit = cache.get(address)
        if hit and now < hit[0]:
            return hit[1]
        local = getattr(self, "pool_stats_url", "http://127.0.0.1:19421/stats")
        sources = [("this PC", local.rsplit("/stats", 1)[0] + "/miner/" + address)]
        if self.chain.network == "mainnet":
            sources.append(("official pool", params.OFFICIAL_WEBSITE.rstrip("/") + "/api/pool/miner/" + address))
        out = {"online": False, "source": "", "address": address,
               "message": "No pool found. Start one with 31_START_POOL.bat, or check your internet."}
        for where, url in sources:
            try:
                with urllib.request.urlopen(url, timeout=4) as r:
                    st = json.loads(r.read().decode())
                if "balance_fmt" not in st:
                    continue
                pays = [{"amount_fmt": str(p.get("amount_fmt", "")), "txid": str(p.get("txid", "")),
                         "time": int(p.get("time") or 0)} for p in (st.get("payments") or [])[:20]]
                out = {"online": True, "source": where, "address": address,
                       "hashrate": float(st.get("hashrate_estimate") or 0),
                       "workers": len(st.get("workers") or []),
                       "balance_fmt": str(st.get("balance_fmt", "")),
                       "immature_fmt": str(st.get("immature_fmt", "")),
                       "paid_fmt": str(st.get("paid_fmt", "")),
                       "min_payout_fmt": str(st.get("min_payout_fmt", "")),
                       "payments": pays, "message": "",
                       "next_payout_in": int(st.get("next_payout_in") or 0),
                       "payout_interval": int(st.get("payout_interval") or 0),
                       "payout_note": str(st.get("payout_note") or "")[:300],
                       "confirmations_to_credit": int(st.get("confirmations_to_credit") or 12)}
                break
            except Exception:
                continue
        if len(cache) > 50:
            cache.clear()
        cache[address] = (now + (5 if out["online"] else 15), out)
        return out

    # ---------------------------------------------------------------- official node list
    @staticmethod
    def parse_seed_list(doc, network, genesis, own_url=""):
        """Return the node URLs in a seeds.json document that are safe to try.
        Only lists for this network and this genesis block are used; only plain http(s)
        URLs on the node port are accepted, and never this node itself."""
        if not isinstance(doc, dict):
            return []
        if doc.get("network", network) != network or doc.get("genesis", genesis) != genesis:
            return []
        out = []
        own = (own_url or "").rstrip("/")
        for u in doc.get("nodes") or []:
            if not isinstance(u, str):
                continue
            u = u.strip().rstrip("/")
            pu = urllib.parse.urlparse(u)
            if pu.scheme not in ("http", "https") or not pu.hostname or pu.path not in ("", "/"):
                continue
            if pu.query or pu.fragment or pu.username or pu.password:
                continue
            if u == own or u in out:
                continue
            out.append(u)
            if len(out) >= params.MAX_SEED_NODES:
                break
        return out

    def fetch_seeds(self):
        """Ask the official website which public nodes to connect to. Returns the URLs added."""
        added = []
        genesis = self.chain.block_at(0).hash
        for src in params.SEED_LIST_URLS:
            try:
                req = urllib.request.Request(src, headers={"User-Agent": f"SHAMECOIN/{params.VERSION}"})
                with urllib.request.urlopen(req, timeout=10) as r:
                    doc = json.loads(r.read(65536).decode("utf-8"))
            except Exception as e:
                self.log(f"[seeds] could not read the official node list ({src}): {e.__class__.__name__}")
                continue
            nodes = self.parse_seed_list(doc, self.chain.network, genesis, self.public_url)
            self.seed_nodes = nodes
            for u in nodes:
                if u not in self.peers:
                    self.peers.add(u)
                    added.append(u)
        if added:
            self.log(f"[seeds] official website lists {len(added)} new node(s): {', '.join(added)}")
        return added

    def _seed_loop(self):
        while not self._stop.is_set():
            self.fetch_seeds()
            self._stop.wait(params.SEED_REFRESH_SECONDS)

    def _write_peer_files(self):
        try:
            self.tracker.write_files(self.peers, self.chain.network)
        except OSError:
            pass

    def _peer_file_loop(self):
        """Keep data/<network>/connected_nodes.json and .txt up to date."""
        while not self._stop.is_set():
            self._write_peer_files()
            self._stop.wait(5)

    def stop(self):
        self._stop.set()
        self._write_peer_files()
        self.miner.stop()
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()

    # ---------------------------------------------------------------- routes
    def _get(self, h):
        u = urlparse(h.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        parts = [p for p in u.path.split("/") if p]
        c = self.chain
        if not parts:
            return h._send(200, dashboard_html(), "text/html; charset=utf-8")
        route = parts[0]
        if route in ("favicon.svg", "favicon.ico"):
            return h._send(200, FAVICON, "image/svg+xml")
        if route == "info":
            return h._send(200, self.info())
        if route == "solopool":
            out = {"online": False}
            try:
                with urllib.request.urlopen("http://127.0.0.1:19431/stats", timeout=3) as r:
                    p = json.loads(r.read().decode()).get("pool") or {}
                out = {"online": True}
                for k in ("hashrate_estimate", "miners", "workers", "blocks_found",
                          "blocks_confirmed", "blocks_orphaned", "fee_percent"):
                    out[k] = float(p.get(k) or 0)
            except Exception:
                pass
            return h._send(200, out)
        if route == "poolminers":
            return h._send(200, self.pool_miners())
        if route == "poolme":
            a = q.get("address", "").strip()
            if not crypto.is_valid_address(a):
                return h._send(400, {"error": "Give a valid SHAME COIN address (starts with S)."})
            return h._send(200, self.pool_me(a))
        if route == "block" and len(parts) == 2:
            with c.lock:
                key = parts[1]
                b = c.block_at(int(key)) if key.isdigit() else c.blocks.get(key)
            return h._send(200, b.to_dict()) if b else h._send(404, {"error": "not found"})
        if route == "blocks":
            start = int(q.get("from", 0))
            count = max(1, min(500, int(q.get("count", 100))))
            with c.lock:
                out = [c.block_at(i).to_dict() for i in range(start, min(c.height + 1, start + count))]
            return h._send(200, {"blocks": out})
        if route == "glory":
            a = q.get("address", "").strip()
            if not crypto.is_valid_address(a):
                return h._send(400, {"error": "Give a valid SHAME COIN address (starts with S)."})
            return h._send(200, self.glory_report(a))
        if route == "bounty":
            if not self._is_local(h):                 # it lists node IP addresses: this PC only
                return h._send(403, {"error": "The bounty standings are only shown on the node's own PC."})
            return h._send(200, self.bounty_report())
        if route == "treasury":
            return h._send(200, self.treasury())
        if route == "kingdom":
            return h._send(200, self.kingdom.report())
        if route == "recent":
            st = self.stats
            with c.lock:
                st.update(c)
                out = []
                for i in range(c.height, max(-1, c.height - int(q.get("count", 15))), -1):
                    b = c.block_at(i)
                    out.append({"height": b.height, "hash": b.hash, "timestamp": b.timestamp,
                                "txs": len(b.txs), "miner": b.txs[0].to,
                                "reward": b.txs[0].amount,
                                "reward_fmt": fmt(b.txs[0].amount),
                                "dev_fee": params.is_fee_payout_height(b.height),
                                "miner_first": st.is_first_block(b.txs[0].to, b.height)})
            return h._send(200, {"blocks": out})
        if route == "balance" and len(parts) == 2:
            addr = parts[1]
            if not crypto.is_valid_address(addr):
                return h._send(400, {"error": "invalid address"})
            with c.lock:
                bal = c.state.balance(addr)
                imm = c.state.immature_balance(addr)
                nonce = c.pending_nonce(addr)
                confirmed_nonce = c.state.nonces.get(addr, 0)
            return h._send(200, {"address": addr, "balance": bal, "balance_fmt": fmt(bal),
                                 "immature": imm, "immature_fmt": fmt(imm), "next_nonce": nonce,
                                 "confirmed_nonce": confirmed_nonce})
        if route == "tx" and len(parts) == 2:
            with c.lock:
                if parts[1] in c.mempool:
                    return h._send(200, {"status": "pending", "tx": c.mempool[parts[1]].to_dict()})
                try:                       # ?from=H only searches blocks from height H (faster)
                    since = int(parse_qs(urlparse(h.path).query).get("from", ["0"])[0])
                except ValueError:
                    since = 0
                t, b = c.find_tx(parts[1], since)
            if t:
                return h._send(200, {"status": "confirmed", "height": b.height, "tx": t.to_dict()})
            return h._send(404, {"error": "not found"})
        if route == "mempool":
            with c.lock:
                return h._send(200, {"txs": [t.to_dict() for t in c.mempool.values()]})
        if route == "peers":
            snap = self.tracker.snapshot(self.peers, show_ips=self._is_local(h))
            return h._send(200, dict(snap, peers=sorted(self.peers)))
        if route == "gpu":
            now = time.time()
            if q.get("refresh") or now - self._gpu_cache[0] > 15:
                from . import gpu
                rep = gpu.detect()
                rep["checked_at"] = int(now)          # when these readings were taken
                self._gpu_cache = (now, rep)
            return h._send(200, self._gpu_cache[1])
        if route == "miner":
            st = self.miner.status()
            st["can_control"] = self._is_local(h)
            st["default_address"] = self._default_payout()
            return h._send(200, st)
        if route == "template":
            addr = q.get("address", "")
            if not crypto.is_valid_address(addr):
                return h._send(400, {"error": "template needs a valid ?address="})
            return h._send(200, c.block_template(addr).to_dict())
        return h._send(404, {"error": "unknown endpoint"})

    def _post(self, h, data):
        parts = [p for p in urlparse(h.path).path.split("/") if p]
        route = parts[0] if parts else ""
        if route == "submit":
            b = Block.from_dict(data)
            try:
                ok = self.submit_block(b)
            except ValidationError as e:
                if "orphan" in str(e):
                    for p in list(self.peers):
                        threading.Thread(target=self._safe_sync, args=(p,), daemon=True).start()
                raise
            return h._send(200, {"accepted": ok, "hash": b.hash, "height": self.chain.height})
        if route == "miner":
            if not self._is_local(h):
                return h._send(403, {"error": "miner can only be controlled from this PC"})
            action = parts[1] if len(parts) > 1 else ""
            if action == "start":
                addr = str(data.get("address") or self._default_payout() or "").strip()
                if not crypto.is_valid_address(addr):
                    return h._send(400, {"error": "Enter a valid SHAME payout address (starts with S)"})
                if str(data.get("device", "gpu")).lower() != "gpu":
                    return h._send(400, {"error": "SHAME COIN mines on the GPU only"})
                intensity = data.get("intensity")
                q = parse_qs(urlparse(h.path).query)      # ?mode=pool also works (for the .bat files)
                mode = str(data.get("mode") or q.get("mode", ["solo"])[0]).lower()
                if mode not in ("solo", "pool"):
                    return h._send(400, {"error": "mode must be solo or pool"})
                pool = str(data.get("pool") or q.get("pool", [""])[0]).strip()
                pool = pool.replace("stratum tcp://", "stratum+tcp://")   # "+" arrives as a space in ?pool=
                ref = str(data.get("ref") or q.get("ref", [""])[0]).strip()
                if ref and not crypto.is_valid_address(ref):
                    return h._send(400, {"error": "'Referred by' must be a SHAME address (starts with S), or empty"})
                try:
                    started = self.miner.start(addr, int(intensity) if intensity else None,
                                               mode=mode, pool=pool, ref=ref)
                except ValueError as e:            # a badly written pool address
                    return h._send(400, {"error": str(e)})
                except RuntimeError as e:          # e.g. GPU not detected, or no pool found
                    return h._send(400, {"error": f"{'Pool' if mode == 'pool' else 'GPU'} mining refused: {e}"})
                return h._send(200, {"started": started, **self.miner.status()})
            if action == "stop":
                threading.Thread(target=self.miner.stop, daemon=True).start()
                return h._send(200, {"stopping": True})
            return h._send(404, {"error": "use /miner/start or /miner/stop"})
        if route == "tx":
            txid = self.submit_tx(Transaction.from_dict(data))
            return h._send(200, {"txid": txid})
        if route == "peers":
            raw = str(data.get("url", "")).strip().rstrip("/")
            if self._is_local(h):                 # you, on this PC, may add any address (e.g. a LAN node)
                url = raw if raw.startswith(("http://", "https://")) and len(raw) <= 200 else ""
            else:                                 # others: public internet nodes only, checked first
                url = netguard.public_peer_url(raw)
            if not url:
                raise ValidationError("peer address must be a public http(s)://host:port")
            if url != (self.public_url or "").rstrip("/") and url not in self.peers:
                if len(self.peers) >= netguard.MAX_PEERS:
                    return h._send(503, {"error": "peer list is full"})
                if self._is_local(h):
                    self.peers.add(url)
                    self.log(f"[peer] added {url}")
                else:
                    threading.Thread(target=self._check_then_add_peer, args=(url,), daemon=True).start()
            return h._send(200, {"peers": sorted(self.peers)})
        return h._send(404, {"error": "unknown endpoint"})

    def _check_then_add_peer(self, url):
        """Only a real node of this same network (same genesis block) becomes a peer."""
        try:
            info = http_json(url + "/info", timeout=8)
            if info.get("genesis") != self.chain.genesis.hash:
                self.log(f"[peer] refused {url}: it is not a {params.COIN_NAME} {self.chain.network} node")
                return
        except Exception:
            return
        if len(self.peers) < netguard.MAX_PEERS and url not in self.peers:
            self.peers.add(url)
            self.log(f"[peer] added {url} (checked: same network)")

    @staticmethod
    def _is_local(h):
        return netguard.Guard.is_local(h.client_address[0])

    @staticmethod
    def _default_payout():
        try:
            from . import walletstore
            from .wallet import Wallet
            p = walletstore.active_wallet_path()
            return Wallet.address_of(p) if p else None
        except Exception:
            return None

    def _safe_sync(self, p):
        try:
            self.sync_with(p)
        except Exception:
            pass


DASHBOARD_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard.html")


def dashboard_html():
    with open(DASHBOARD_FILE, "r", encoding="utf-8") as f:
        return f.read()


FAVICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><circle cx="32" cy="32" r="30" '
           'fill="#ff4fa3"/><text x="32" y="44" text-anchor="middle" font-size="34" font-weight="900" '
           'font-family="Arial" fill="#fff">S</text></svg>')
