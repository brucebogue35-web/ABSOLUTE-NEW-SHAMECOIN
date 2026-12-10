"""SHAME COIN bounty tracker: records who stays connected, so the bounty can be judged fairly.

The node runs this in the background. While a bounty is set up and running, it takes a sample every
5 minutes and records:
  * every other node connected to this node (from the node's own connected-node list), and
  * every miner sending shares to the pool on this PC (from the pool's own stats), with how much
    the pool has paid them.

Rules it checks (the ones in the BitcoinTalk bounty post):
  * You must stay connected for the whole bounty, from the start date to the end date.
    Short breaks are fine as long as you are back within a day (GRACE, 24 hours).
  * Mining on the pool, running a public node, or both.
  * One node per IP address. The developer's own address and nodes never count.
  * ONE winner gets the whole prize. The developer picks the winner from everyone who qualified,
    at his discretion: `bounty pick` draws one at random (Python's `secrets`), or he names one.

Files, in the node's data folder:
  bounty_setup.json    the bounty's dates, prize, winners, excluded nodes and registered node runners.
                       Written by `python shame.py bounty ...` (39-41 in the full lot). The node only reads it.
  bounty_records.json  what was seen, written only by the node.
Nothing is estimated: every number comes from a real sample.
"""

import json
import os
import secrets
import threading
import time
import urllib.parse
import urllib.request

from . import crypto, params
from .wallet import fmt

SAMPLE_EVERY = 300          # seconds between samples
GRACE = 86_400              # a break of up to a day is allowed; longer breaks disqualify
SHARE_WINDOW = 600          # a miner counts as mining if they sent a share in the last 10 minutes
SETUP_FILE = "bounty_setup.json"
RECORDS_FILE = "bounty_records.json"


# ---------------------------------------------------------------------------------------------- files
def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, data):
    tmp = path + ".part"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    for _ in range(10):                  # Windows: a reader may hold the file for a moment
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.1)
    os.replace(tmp, path)


def load_setup(data_dir):
    return _load(os.path.join(data_dir, SETUP_FILE), {})


def save_setup(data_dir, setup):
    os.makedirs(data_dir, exist_ok=True)
    _save(os.path.join(data_dir, SETUP_FILE), setup)


def load_records(data_dir):
    return _load(os.path.join(data_dir, RECORDS_FILE), {"nodes": {}, "miners": {}, "samples": 0})


def _host(url_or_ip):
    s = str(url_or_ip or "").strip()
    if "://" in s:
        return (urllib.parse.urlsplit(s).hostname or "").lower()
    return s.split(":")[0].lower()


def _iso(t):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(int(t))) if t else "-"


# ------------------------------------------------------------------------------------------- setup
def new_setup(start, end, prize, bug_prize=0):
    if end <= start:
        raise ValueError("the end date must be after the start date")
    if prize <= 0:
        raise ValueError("the prize must be more than 0")
    return {"start": int(start), "end": int(end), "prize": int(prize), "winners": 1,
            "bug_prize": int(bug_prize), "grace": GRACE, "exclude": [], "entrants": {},
            "picked": None, "created": int(time.time())}


def pick_winner(setup, records, address=None, now=None):
    """Choose the one winner from everyone who qualified: at random, or the address given.
    Saved in the setup so the report shows it. Only after the end date."""
    st = standings(setup, records, now)
    if not st.get("finished"):
        raise ValueError(f"the bounty hasn't ended yet (it ends {st.get('end_text', '-')})")
    eligible = [p["address"] for p in st["qualifying"]]
    if not eligible:
        raise ValueError("nobody qualified, so there is no one to pick")
    if address:
        if address not in eligible:
            raise ValueError(f"{address} did not qualify (not connected the whole time)")
        how = "chosen by the developer"
    else:
        address = secrets.choice(eligible)
        how = f"drawn at random from {len(eligible)}"
    setup["picked"] = {"address": address, "how": how, "at": int(now or time.time()), "from": len(eligible)}
    return setup["picked"]


def add_entrant(setup, node_url, address):
    """Register a node runner: their node's public address and the SHAME address to pay."""
    if not crypto.is_valid_address(address):
        raise ValueError("not a valid SHAME COIN address (starts with S)")
    if address == params.DEVELOPER_ADDRESS:
        raise ValueError("the developer's own address can't win the bounty")
    host = _host(node_url)
    if not host:
        raise ValueError("give the node's public address, like http://1.2.3.4:19420")
    setup.setdefault("entrants", {})[host] = {"node_url": node_url.strip().rstrip("/"), "address": address,
                                              "added": int(time.time())}
    return host


def add_exclusion(setup, value):
    """Leave out a node (node ID, IP or address) or a mining address, e.g. the developer's own machines."""
    v = value.strip()
    if v and v not in setup.setdefault("exclude", []):
        setup["exclude"].append(v)
    return v


# ----------------------------------------------------------------------------------------- tracker
class BountyTracker:
    """Samples connected nodes and pool miners while a bounty is running (see the module notes)."""

    def __init__(self, data_dir, own_node_id="", log=print):
        self.data_dir = data_dir
        self.own_node_id = own_node_id
        self.log = log
        self.lock = threading.Lock()
        self.records = load_records(data_dir)

    def running(self, now=None):
        s = load_setup(self.data_dir)
        now = now or time.time()
        return bool(s) and s["start"] <= now <= s["end"] + SAMPLE_EVERY

    def sample(self, connected_nodes, pool_miners, paid_lookup=None, now=None):
        """Record one sample. connected_nodes: the node's connected() list. pool_miners: the pool's
        miner_list (address, last_share). paid_lookup(address) -> total paid by the pool (blush) or None."""
        now = int(now or time.time())
        setup = load_setup(self.data_dir)
        if not setup or not (setup["start"] <= now <= setup["end"] + SAMPLE_EVERY):
            return False
        excl = set(setup.get("exclude", [])) | {params.DEVELOPER_ADDRESS}
        with self.lock:
            r = self.records
            if r.get("bounty") != [setup["start"], setup["end"]]:       # a new bounty: start fresh
                r = self.records = {"bounty": [setup["start"], setup["end"]], "nodes": {}, "miners": {},
                                    "samples": 0}
            last = r.get("last_sample") or setup["start"]
            step = max(0, min(now - last, 2 * SAMPLE_EVERY))              # time covered by this sample
            seen_nodes = {}
            for n in connected_nodes or []:
                nid = str(n.get("node_id") or "")
                url = str(n.get("address") or "")
                ip = str(n.get("ip") or "") or _host(url)
                if not (nid or url) or nid == self.own_node_id:
                    continue
                if {nid, url, ip, _host(url)} & excl:
                    continue
                seen_nodes[nid or "url:" + url] = {"node_id": nid, "url": url, "ip": ip}
            for key, info in seen_nodes.items():
                self._seen(r["nodes"], key, now, step, setup["start"], info)
            for m in pool_miners or []:
                a = str(m.get("address") or "")
                if not crypto.is_valid_address(a) or a in excl:
                    continue
                if now - int(m.get("last_share") or 0) > SHARE_WINDOW:
                    continue
                e = self._seen(r["miners"], a, now, step, setup["start"], {"address": a})
                if paid_lookup:
                    try:
                        paid = paid_lookup(a)
                    except Exception:
                        paid = None
                    if paid is not None:
                        e.setdefault("paid_first", int(paid))
                        e["paid_last"] = int(paid)
            r["samples"] = r.get("samples", 0) + 1
            r["last_sample"] = now
            _save(os.path.join(self.data_dir, RECORDS_FILE), r)
        return True

    @staticmethod
    def _seen(table, key, now, step, start, info):
        e = table.get(key)
        if e is None:
            e = table[key] = dict(info, first=now, last=now, seconds=0, longest_gap=now - start)
        else:
            e["longest_gap"] = max(e["longest_gap"], now - e["last"])
            e["last"] = now
            e.update({k: v for k, v in info.items() if v})
        e["seconds"] += step
        return e


# ------------------------------------------------------------------------------------------ report
def standings(setup, records, now=None):
    """Who qualifies so far, who is out and why, and the payout list if the bounty ended now."""
    now = int(now or time.time())
    if not setup:
        return {"set_up": False}
    start, end, grace = setup["start"], setup["end"], setup.get("grace", GRACE)
    upto = min(now, end)
    finished = now >= end
    entrants = setup.get("entrants", {})
    people = {}                     # payout address -> person
    unregistered = []
    out = []

    def check(e):
        """(still in, reason) for one node or miner record."""
        gaps = [e["longest_gap"], e["first"] - start, upto - e["last"]]
        worst = max(gaps)
        if e["first"] - start > grace:
            return False, f"joined {_iso(e['first'])}, more than a day after the start"
        if worst > grace:
            return False, f"a break of {worst // 3600} hours (more than a day)"
        return True, ""

    by_host = {}
    for key, n in records.get("nodes", {}).items():         # one node per IP: keep the longest-running
        h = _host(n.get("ip") or n.get("url"))
        if h not in by_host or n["seconds"] > by_host[h][1]["seconds"]:
            by_host[h] = (key, n)
    for h, (key, n) in by_host.items():
        ok, why = check(n)
        ent = entrants.get(h) or entrants.get(_host(n.get("url")))
        label = n.get("url") or n.get("ip") or key
        if not ok:
            out.append({"kind": "node", "who": label, "reason": why})
            continue
        if not ent:
            unregistered.append({"node": label, "node_id": n.get("node_id"), "hours": n["seconds"] // 3600})
            continue
        p = people.setdefault(ent["address"], {"address": ent["address"], "node_seconds": 0,
                                                "miner_seconds": 0, "earned": 0, "node": "", "mining": False})
        p["node_seconds"] += n["seconds"]
        p["node"] = label
    for a, m in records.get("miners", {}).items():
        ok, why = check(m)
        if not ok:
            out.append({"kind": "miner", "who": a, "reason": why})
            continue
        p = people.setdefault(a, {"address": a, "node_seconds": 0, "miner_seconds": 0, "earned": 0,
                                  "node": "", "mining": False})
        p["miner_seconds"] += m["seconds"]
        p["mining"] = True
        p["earned"] = max(0, int(m.get("paid_last", 0)) - int(m.get("paid_first", 0)))
    ranked = sorted(people.values(), key=lambda p: (-(p["node_seconds"] + p["miner_seconds"]), -p["earned"]))
    for p in ranked:
        p["score_hours"] = round((p["node_seconds"] + p["miner_seconds"]) / 3600, 1)
        p["earned_fmt"] = fmt(p["earned"])
    picked = setup.get("picked")
    payouts = ([{"address": picked["address"], "amount": setup["prize"], "amount_fmt": fmt(setup["prize"])}]
               if picked else [])
    return {"set_up": True, "finished": finished, "started": now >= start, "start": start, "end": end,
            "start_text": _iso(start), "end_text": _iso(end - 60), "now_text": _iso(now),
            "prize_fmt": fmt(setup["prize"]), "winners_max": 1, "picked": picked,
            "bug_prize_fmt": fmt(setup.get("bug_prize", 0)),
            "samples": records.get("samples", 0), "last_sample_text": _iso(records.get("last_sample")),
            "qualifying": ranked, "payouts": payouts,
            "out": out, "needs_payout_address": unregistered}


def report_text(st):
    if not st.get("set_up"):
        return ("No bounty is set up yet. Set one up with 39_BOUNTY_SETUP.bat\n"
                "(python shame.py bounty setup --start YYYY-MM-DD --end YYYY-MM-DD, end day included).")
    state = ("FINISHED" if st["finished"] else
             ("running, as of " if st["started"] else "not started yet, now ") + st["now_text"])
    L = [f"SHAME COIN BOUNTY  {st['start_text']}  through  {st['end_text']}   ({state})",
         f"Prize: {st['prize_fmt']} to ONE winner, picked by the developer from everyone who qualified.",
         f"Bug prize (judged by hand): {st['bug_prize_fmt']}",
         f"Samples taken: {st['samples']}  (last: {st['last_sample_text']}, one every "
         f"{SAMPLE_EVERY // 60} minutes while the node runs)", "",
         f"IN THE DRAW ({len(st['qualifying'])}), longest connected first:"]
    if not st["qualifying"]:
        L.append("  nobody yet")
    for i, p in enumerate(st["qualifying"], 1):
        what = " + ".join(x for x in (("pool mining" if p["mining"] else ""),
                                      ("node " + p["node"] if p["node"] else "")) if x)
        L.append(f"  {i:>3}. {p['address']}  {p['score_hours']} h  ({what}), earned from pool {p['earned_fmt']}")
    if st["needs_payout_address"]:
        L += ["", "NODES STILL IN BUT WITH NO PAYOUT ADDRESS (add them with 41_BOUNTY_ADD_NODE_RUNNER.bat):"]
        L += [f"  {n['node']}  ({n['hours']} h so far)" for n in st["needs_payout_address"]]
    if st["out"]:
        L += ["", "OUT:"] + [f"  {o['kind']} {o['who']}: {o['reason']}" for o in st["out"]]
    L.append("")
    if st["picked"]:
        pk = st["picked"]
        L.append(f"WINNER ({pk['how']}, {_iso(pk['at'])}): {pk['address']}")
        L.append(f"  Send {st['prize_fmt']} to it from the developer wallet, then post the txid.")
    elif st["finished"]:
        L.append("No winner picked yet: run 42_BOUNTY_PICK_WINNER.bat after checking the list above.")
    else:
        L.append("The winner is picked after the end date (42_BOUNTY_PICK_WINNER.bat).")
    return "\n".join(L)
