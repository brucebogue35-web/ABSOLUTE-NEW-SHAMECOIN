"""SHAME COIN glory: ranks, trophies, the open treasury and the kingdom stats for the dashboard.

Every number here is a real reading:
  * blocks mined and the treasury come from the blockchain itself (ChainStats),
  * blocks your shares solved on the pool, 24-hour runs and cool days are recorded by this node while
    its miner runs and kept in glory.json in the node's data folder (GloryBook),
  * website views come from the website's own counter (/api/stats) and GitHub downloads from the website's
    GitHub figures, or straight from the GitHub API (Kingdom).
Nothing is estimated or made up. A value that cannot be read is reported as missing (None).
"""

import json
import os
import threading
import time
import urllib.request

from . import params

# Ascension ranks: (title, blocks needed). Blocks = blocks on the chain paid to your address (solo)
# plus blocks your shares solved on the pool, as recorded by this node.
RANKS = [("Mortal", 0), ("Hero", 1), ("Demigod", 100), ("God of SHAME", 1000)]
DAY = 86_400


def rank_for(blocks: int) -> dict:
    """Current rank, the next one and progress towards it."""
    i = max(k for k, (_, need) in enumerate(RANKS) if blocks >= need)
    title, need = RANKS[i]
    out = {"rank": title, "rank_index": i, "ranks": [{"title": t, "blocks": n} for t, n in RANKS]}
    if i + 1 < len(RANKS):
        nt, nn = RANKS[i + 1]
        out.update(next_rank=nt, next_rank_blocks=nn, to_next=nn - blocks,
                   progress_pct=round(100 * (blocks - need) / (nn - need), 2))
    else:
        out.update(next_rank=None, next_rank_blocks=None, to_next=0, progress_pct=100.0)
    return out


class ChainStats:
    """Who mined which blocks, and what the developer treasury has received, read from the main chain.

    Kept up to date incrementally. If a reorganisation replaces any block already counted, it is
    simply rebuilt from block 1, so the numbers always match the chain exactly."""

    def __init__(self):
        self.lock = threading.Lock()
        self._reset()

    def _reset(self):
        self.hashes = []          # main-chain hash at each counted height
        self.miners = {}          # address -> {"count", "first": (h, ts), "hundredth": (h, ts)}
        self.first_height = {}    # address -> height of its first block
        self.treasury = {"total": 0, "dev_fees": 0, "network_fees": 0, "payouts": 0,
                         "last_height": None, "last_time": None, "last_amount": 0}

    def update(self, chain):
        """Call with chain.lock held."""
        with self.lock:
            main = chain.main
            n = len(self.hashes)
            # blocks link to their parents, so if the last counted block is still on the main chain,
            # every block before it is too
            if n > len(main) or (n and self.hashes[n - 1] != main[n - 1]):
                self._reset()
            if not self.hashes:
                self.hashes.append(main[0])
            for h in range(len(self.hashes), len(main)):
                b = chain.blocks[main[h]]
                self.hashes.append(b.hash)
                miner = b.txs[0].to
                m = self.miners.setdefault(miner, {"count": 0, "first": None, "hundredth": None})
                m["count"] += 1
                if m["count"] == 1:
                    m["first"] = (h, b.timestamp)
                    self.first_height[miner] = h
                if m["count"] == 100:
                    m["hundredth"] = (h, b.timestamp)
                if params.is_fee_payout_height(h) and len(b.txs) > 1 and b.txs[1].is_coinbase:
                    amt, dev = b.txs[1].amount, params.dev_fee(h)
                    t = self.treasury
                    t["total"] += amt
                    t["dev_fees"] += dev
                    t["network_fees"] += amt - dev
                    t["payouts"] += 1
                    t["last_height"], t["last_time"], t["last_amount"] = h, b.timestamp, amt

    def miner(self, address):
        with self.lock:
            m = self.miners.get(address)
            return dict(m) if m else {"count": 0, "first": None, "hundredth": None}

    def is_first_block(self, address, height):
        with self.lock:
            return self.first_height.get(address) == height

    def treasury_snapshot(self):
        with self.lock:
            return dict(self.treasury)


class GloryBook:
    """Trophies this node has seen earned by its own miner, kept in glory.json."""

    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, "glory.json")
        self.lock = threading.Lock()
        self.data = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            if isinstance(d, dict) and isinstance(d.get("addresses"), dict):
                self.data = d["addresses"]
        except (OSError, ValueError):
            pass
        # the run being watched now
        self._run_miner = None
        self._run_max_temp = None
        self._run_readings = 0
        self._run_found = 0

    def _rec(self, address):
        return self.data.setdefault(address, {"pool_blocks": [], "marathon": None, "cool_day": None,
                                              "best_run": 0})

    def _save(self):
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"note": "SHAME COIN trophies earned by this PC's miner", "addresses": self.data},
                          f, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass

    def get(self, address):
        with self.lock:
            r = self.data.get(address)
            return json.loads(json.dumps(r)) if r else {"pool_blocks": [], "marathon": None,
                                                         "cool_day": None, "best_run": 0}

    def watch(self, controller, cool_limit_c=None):
        """Look at the node's miner once (called every few seconds). Records:
          * every block the miner's pool shares solved (solo blocks are already on the chain),
          * the 24-hour marathon (one unbroken run of 24 hours),
          * the cool day (an unbroken 24-hour run whose every temperature reading stayed below the
            heat guard's reduce limit, 90°C; it needs real nvidia-smi readings)."""
        m = getattr(controller, "miner", None)
        running = bool(getattr(controller, "running", False))
        if m is None:
            return
        with self.lock:
            if m is not self._run_miner:                    # a new run started
                self._run_miner, self._run_max_temp, self._run_readings = m, None, 0
                self._run_found = getattr(m, "found", 0)
            if not running:
                return
            addr = getattr(m, "address", None)
            if not addr:
                return
            rec = self._rec(addr)
            changed = False
            guard = getattr(m, "guard", None)
            t = getattr(guard, "temp", None) if guard else None
            if t is not None:
                self._run_readings += 1
                self._run_max_temp = t if self._run_max_temp is None else max(self._run_max_temp, t)
            found = getattr(m, "found", 0)
            if found > self._run_found:
                if getattr(controller, "mode", "solo") == "pool" and getattr(m, "last_block", None):
                    h = m.last_block.get("height")
                    if h is not None and all(p["height"] != h for p in rec["pool_blocks"]):
                        rec["pool_blocks"].append({"height": int(h), "time": int(time.time())})
                        changed = True
                self._run_found = found
            uptime = int(time.time() - getattr(m, "started", time.time()))
            if uptime > rec["best_run"]:
                rec["best_run"] = uptime
                changed = changed or uptime // 600 != (uptime - 15) // 600   # save about every 10 min
            if uptime >= DAY:
                now = int(time.time())
                if not rec["marathon"]:
                    rec["marathon"] = now
                    changed = True
                limit = cool_limit_c if cool_limit_c is not None else getattr(guard, "limit", 90)
                if (not rec["cool_day"] and self._run_readings > 0 and self._run_max_temp is not None
                        and self._run_max_temp < limit):
                    rec["cool_day"] = now
                    changed = True
            if changed:
                self._save()

    def run_status(self):
        with self.lock:
            return {"max_temp_c": self._run_max_temp, "readings": self._run_readings}


def glory_report(stats: ChainStats, book: GloryBook, address: str, miner_running=False, uptime=0):
    """Everything the dashboard's Glory panel shows for one address."""
    m = stats.miner(address)
    rec = book.get(address)
    solo, pool = m["count"], len(rec["pool_blocks"])
    blocks = solo + pool
    rep = {"address": address, "blocks": blocks, "solo_blocks": solo, "pool_blocks": pool}
    rep.update(rank_for(blocks))
    first = m["first"]
    pool_sorted = sorted(rec["pool_blocks"], key=lambda p: p["time"])
    run = book.run_status() if miner_running else {"max_temp_c": None, "readings": 0}

    def when(h_ts):
        return {"height": h_ts[0], "time": h_ts[1]} if h_ts else None

    first_any = when(first)
    if pool_sorted and (first_any is None or pool_sorted[0]["time"] < first_any["time"]):
        first_any = dict(pool_sorted[0])
    hundredth = when(m["hundredth"]) if solo >= 100 else None
    if blocks >= 100 and hundredth is None:          # the 100th came from a mix of solo and pool blocks
        hundredth = {"height": None, "time": None}
    rep["trophies"] = [
        {"id": "first", "title": "1st block", "desc": "Mine your first block",
         "earned": blocks >= 1, "when": first_any},
        {"id": "hundred", "title": "100 blocks", "desc": "Mine 100 blocks (your 100th block)",
         "earned": blocks >= 100, "when": hundredth, "progress": min(blocks, 100), "goal": 100},
        {"id": "marathon", "title": "24 h run", "desc": "Mine for 24 hours without stopping",
         "earned": bool(rec["marathon"]), "when": {"time": rec["marathon"]} if rec["marathon"] else None,
         "progress": min(DAY, uptime if miner_running else 0), "goal": DAY, "best": rec["best_run"]},
        {"id": "cool", "title": "Cool day", "desc": "A 24-hour run with every reading under 90°C",
         "earned": bool(rec["cool_day"]), "when": {"time": rec["cool_day"]} if rec["cool_day"] else None,
         "run_max_temp_c": run["max_temp_c"]},
    ]
    return rep


class Kingdom:
    """GitHub downloads and website views, read at most every 10 minutes."""

    TTL = 600

    def __init__(self, network="mainnet"):
        self.network = network
        self.lock = threading.Lock()
        self.cache = (0, None)

    @staticmethod
    def _get(url, timeout=6):
        req = urllib.request.Request(url, headers={"User-Agent": "SHAME-COIN-node",
                                                   "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())

    def github_downloads(self):
        """Total downloads of every file in every GitHub release (GitHub counts these itself)."""
        total, releases = 0, 0
        for page in range(1, 6):
            rows = self._get(f"https://api.github.com/repos/{params.GITHUB_REPO}/releases?per_page=100&page={page}")
            if not isinstance(rows, list):
                raise ValueError("unexpected GitHub reply")
            for rel in rows:
                releases += 1
                total += sum(int(a.get("download_count") or 0) for a in rel.get("assets") or [])
            if len(rows) < 100:
                break
        return total, releases

    def website_stats(self):
        """The website's own /api/stats (SHAMECOIN_WEBSITE/server.py): the one on this PC first
        (port 8080), otherwise the official website."""
        for url in ("http://127.0.0.1:8080/api/stats", params.OFFICIAL_WEBSITE.rstrip("/") + "/api/stats"):
            try:
                d = self._get(url, timeout=4)
                if isinstance(d, dict) and isinstance(d.get("site"), dict):
                    return d
            except Exception:
                continue
        return None

    def report(self):
        now = time.time()
        with self.lock:
            if self.cache[1] is not None and now < self.cache[0]:
                return self.cache[1]
        out = {"github_repo": params.GITHUB_REPO, "github_downloads": None, "github_releases": None,
               "website": params.OFFICIAL_WEBSITE, "website_views": None, "checked_at": int(now)}
        if self.network == "mainnet":
            site = self.website_stats()
            if site:
                v = site["site"].get("total_views")
                if isinstance(v, (int, float)) and v >= 0:
                    out["website_views"] = int(v)
                    out["website_today"] = int(site["site"].get("today_views") or 0)
                    out["website_since"] = str(site["site"].get("counting_since") or "")
                g = site.get("github") or {}
                if g.get("available") and isinstance(g.get("release_downloads"), (int, float)):
                    out["github_downloads"] = int(g["release_downloads"])
                    out["github_releases"] = int(g.get("releases") or 0)
            else:
                out["website_note"] = "website not reachable (start it with 06_START_WEBSITE.bat)"
            if out["github_downloads"] is None:
                try:
                    out["github_downloads"], out["github_releases"] = self.github_downloads()
                except Exception as e:
                    out["github_note"] = f"GitHub not reachable ({type(e).__name__})"
        ok = out["github_downloads"] is not None or out["website_views"] is not None
        with self.lock:
            self.cache = (now + (self.TTL if ok else 120), out)
        return out
