"""Add new official checkpoints to shamecoin/params.py from this PC's own chain. (Bruce Bogue only.)

What it does
  1. Reads data/mainnet/blocks.jsonl and follows the best chain back from its highest block.
  2. Refuses to do anything unless that chain contains EVERY checkpoint already in params.py.
     (If it does not, this PC is not on the official chain - fix that first.)
  3. Adds a checkpoint at every multiple of STEP (default 100) that is at least SAFETY (default 30)
     blocks below the tip and not yet listed. The newest blocks are never pinned, so a normal
     short fork near the tip cannot be locked in by mistake.
  4. Saves a backup of params.py first (params.py.bak_<time>), then writes the new list.

Usage (from the SHAMECOIN folder):   python shamecoin\\add_checkpoint.py
Options:  --dry-run   show what would be added and change nothing
          --step N    checkpoint spacing (default 100)
          --safety N  keep this many newest blocks unpinned (default 30)

After it adds checkpoints: restart the node and pool, and run 26_SIGN_RELEASE_BRUCE_ONLY.bat
(params.py changed, so the release signature must be made again).
"""

import argparse
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PARAMS = os.path.join(HERE, "params.py")
BLOCKS = os.path.join(HERE, os.pardir, "data", "mainnet", "blocks.jsonl")
HASH = re.compile(r"^[0-9a-f]{64}$")
ENTRY = re.compile(r'^\s*(\d+):\s*"([0-9a-f]{64})",\s*$')


def fail(msg):
    print("STOPPED: " + msg)
    sys.exit(1)


def load_chain(path):
    """Return {height: hash} for the chain that ends at the highest block in the file."""
    if not os.path.exists(path):
        fail(f"no chain file at {os.path.normpath(path)}")
    by_hash = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                b = json.loads(line)
                if HASH.match(b["hash"]) and isinstance(b["height"], int):
                    by_hash[b["hash"]] = b
            except (ValueError, KeyError, TypeError):
                continue                      # a half-written last line
    if not by_hash:
        fail("the chain file has no blocks")
    tip = max(by_hash.values(), key=lambda b: b["height"])
    chain, h = {}, tip["hash"]
    while h in by_hash:
        b = by_hash[h]
        chain[b["height"]] = h
        h = b["prev_hash"]
    if len(chain) != tip["height"]:           # heights 1..tip; the genesis block is not in the file
        fail("the chain file has a gap, so the best chain cannot be followed to block 1")
    return chain, tip["height"]


def read_params():
    with open(PARAMS, "r", encoding="utf-8") as f:
        lines = f.read().split("\n")
    start = None
    for i, ln in enumerate(lines):
        if ln.strip() == '"mainnet": {' and i > 0 and lines[i - 1].startswith("CHECKPOINTS"):
            start = i
            break
    if start is None:
        fail("could not find the mainnet checkpoint list in params.py (was it edited by hand?)")
    end, existing = None, {}
    for j in range(start + 1, len(lines)):
        if lines[j].strip() == "},":
            end = j
            break
        m = ENTRY.match(lines[j])
        if not m:
            fail(f"params.py line {j + 1} is not a checkpoint entry: {lines[j].strip()!r}")
        existing[int(m.group(1))] = m.group(2)
    if end is None:
        fail("the mainnet checkpoint list in params.py is not closed")
    return lines, start, end, existing


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--step", type=int, default=100)
    ap.add_argument("--safety", type=int, default=30)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    if a.step < 1 or a.safety < 11:
        fail("--step must be 1 or more and --safety must be at least 11 (above MAX_REORG_DEPTH)")

    chain, tip = load_chain(BLOCKS)
    lines, start, end, existing = read_params()

    for h, hx in sorted(existing.items()):
        if chain.get(h) != hx:
            fail(f"this PC's chain does NOT contain official checkpoint {h}. It is not on the "
                 "official chain, so nothing was changed.")
    top = tip - a.safety
    new = {h: chain[h] for h in range(a.step, top + 1, a.step) if h not in existing and h in chain}
    print(f"chain tip {tip}; {len(existing)} checkpoints listed; pinning up to block {max(top, 0)}")
    if not new:
        print("Nothing to add - the checkpoints are already up to date.")
        return
    for h in sorted(new):
        print(f"  + {h}: {new[h]}")
    if a.dry_run:
        print("(dry run: nothing written)")
        return

    merged = dict(existing)
    merged.update(new)
    body = [f'        {h}: "{merged[h]}",' for h in sorted(merged)]
    out = lines[:start + 1] + body + lines[end:]
    backup = PARAMS + ".bak_" + time.strftime("%Y%m%d_%H%M%S")
    shutil.copy2(PARAMS, backup)
    tmp = PARAMS + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    # the new file must still load and list every checkpoint before it replaces the old one
    ns = {}
    try:
        with open(tmp, "r", encoding="utf-8") as f:
            exec(compile(f.read(), tmp, "exec"), ns)
        ok = ns["CHECKPOINTS"]["mainnet"] == merged
    except Exception as e:                    # noqa: BLE001
        os.remove(tmp)
        fail(f"the edited params.py would not load ({e}); nothing was changed")
    if not ok:
        os.remove(tmp)
        fail("the edited checkpoint list did not match; nothing was changed")
    os.replace(tmp, PARAMS)
    print(f"Added {len(new)} checkpoint(s). Backup: {os.path.basename(backup)}")
    print("Next: restart the node and pool, then run 26_SIGN_RELEASE_BRUCE_ONLY.bat.")


if __name__ == "__main__":
    main()
