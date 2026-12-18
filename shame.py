#!/usr/bin/env python3
"""SHAME COIN command line - node, miner and wallet.

SHAME COIN / SHAMEHASH - created and developed by Bruce Bogue.

  python shame.py node   [--port 19420] [--peer http://IP:19420] [--public]
  python shame.py mine   [--intensity 100] [--node URL]     (GPU only)
  python shame.py wallet-manager            (window: create / load wallets anywhere)
  python shame.py wallet create  --file "D:\\My Wallets\\bruce.json" [--password]
  python shame.py wallet load    --file "D:\\My Wallets\\bruce.json"
  python shame.py wallet new     [--name main] [--password]
  python shame.py wallet balance [--name main]
  python shame.py wallet send    --to ADDRESS --amount 1.5 [--fee 0.0001] [--name main]
  python shame.py info
"""

import argparse
import json
import getpass
import socket
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from shamecoin import params                       # noqa: E402
from shamecoin.core import Transaction              # noqa: E402
from shamecoin.node import Node, http_json          # noqa: E402
from shamecoin.wallet import Wallet, fmt, parse_amount  # noqa: E402

DEFAULT_NODE = f"http://127.0.0.1:{params.DEFAULT_RPC_PORT}"


def wallet_path(name):
    return os.path.join(HERE, "wallets", f"{name}.json")


def resolve_wallet(a):
    """--file beats --name beats the active (loaded) wallet beats wallets/main.json."""
    from shamecoin import walletstore
    if getattr(a, "file", None):
        return walletstore.normalise(a.file)
    if getattr(a, "name", None):
        return wallet_path(a.name)
    p = walletstore.active_wallet_path()
    if not p:
        sys.exit("No wallet loaded. Run 1_WALLET_MANAGER.bat to create or load one.")
    return p


def require_seal():
    """Refuse to run unless every program file is exactly as the developer signed it."""
    from shamecoin import release
    ok, why, lines = release.seal_check(HERE)
    if ok:
        print(f"  Code seal OK - {why}")
        return
    print()
    print(f"  ===== {params.COIN_NAME} WILL NOT START: CODE SEAL BROKEN =====")
    print(f"  {why}")
    for ln in lines[:30]:
        print(f"    {ln}")
    print()
    print("  Only the developer can approve program changes, by signing them with the developer wallet:")
    print("    run 26_SIGN_RELEASE_BRUCE_ONLY.bat")
    print("  If YOU did not make or approve these changes, do NOT sign. Restore the files from your backup.")
    sys.exit(1)


def cmd_node(a):
    if a.network == "mainnet":
        require_seal()
    data = a.datadir or os.path.join(HERE, "data", a.network)
    host = "0.0.0.0" if a.public else "127.0.0.1"
    from shamecoin.log import make_log
    from shamecoin import backup
    Node(data, a.network, host, a.port, a.peer, a.public_url, log=make_log(),
         use_seeds=False if a.no_seeds else None,
         backup_dir=None if a.datadir else backup.default_dir()).start(
        open_browser=a.open, mine=a.mine or a.gpu, intensity=a.intensity)


def _load(a):
    path = resolve_wallet(a)
    if not os.path.exists(path):
        sys.exit(f"No wallet at {path}. Run 1_WALLET_MANAGER.bat to create or load one.")
    pw = getpass.getpass("Wallet password: ") if Wallet.is_encrypted(path) else ""
    try:
        return Wallet.load(path, pw)
    except ValueError:
        sys.exit("Wrong wallet password.")


def _ask_new_password():
    from shamecoin.walletstore import MIN_PASSWORD, check_password
    while True:
        pw = getpass.getpass(f"New wallet password (at least {MIN_PASSWORD} characters, "
                             "any letters/symbols): ")
        try:
            check_password(pw)
        except ValueError as e:
            print(e)
            continue
        if pw == getpass.getpass("Repeat password: "):
            return pw
        print("Passwords do not match - try again.")


def cmd_wallet(a):
    from shamecoin import walletstore
    if a.action == "create":
        if not a.file:
            sys.exit('create needs --file "path where the wallet should be saved"')
        try:
            info = walletstore.create_wallet(a.file, _ask_new_password())
        except (OSError, ValueError) as e:
            sys.exit(str(e))
        print(f"New {params.COIN_NAME} address: {info['address']}")
        print(f"Saved to: {info['path']}  (now the active wallet)")
        print("BACK UP THIS FILE. Anyone with it can spend your SHAME; lose it and the coins are gone.")
        return
    if a.action == "load":
        if not a.file:
            sys.exit('load needs --file "path of your wallet file"')
        try:
            info = walletstore.set_active(a.file)
        except (OSError, ValueError) as e:
            sys.exit(str(e))
        print(f"Loaded wallet {info['path']}")
        print(f"Address: {info['address']}  (miner, balance and send now use this wallet)")
        return
    if a.action == "show":
        p = walletstore.active_wallet_path()
        print(f"Active wallet: {p or '(none)'}")
        if p:
            print(f"Address      : {Wallet.address_of(p)}")
        return
    if a.action == "new":
        try:
            info = walletstore.create_wallet(a.file or wallet_path(a.name or "main"),
                                             _ask_new_password())
        except (OSError, ValueError) as e:
            sys.exit(str(e))
        print(f"New {params.COIN_NAME} wallet saved to {info['path']}  (now the active wallet)")
        print(f"Address: {info['address']}")
        print("BACK UP THIS FILE. Anyone with it can spend your SHAME; lose it and the coins are gone.")
    elif a.action == "address":
        print(Wallet.address_of(resolve_wallet(a)))
    elif a.action == "balance":
        addr = a.address or Wallet.address_of(resolve_wallet(a))
        r = http_json(f"{a.node}/balance/{addr}")
        print(f"Address  : {addr}")
        print(f"Spendable: {r['balance_fmt']}")
        print(f"Immature : {r['immature_fmt']}  (mined coins unlock after "
              f"{params.COINBASE_MATURITY} blocks)")
    elif a.action == "send":
        if not a.to or not a.amount:
            sys.exit("send needs --to ADDRESS and --amount N")
        w = _load(a)
        amount = parse_amount(a.amount)
        fee = parse_amount(a.fee)
        info = http_json(f"{a.node}/balance/{w.address}")
        if info["balance"] < amount + fee:
            sys.exit(f"Insufficient spendable balance: {info['balance_fmt']}")
        tx = Transaction(w.public_key.hex(), a.to, amount, fee, info["next_nonce"], a.memo or "")
        tx.sign(w.private_key, http_json(f"{a.node}/info")["network"])
        try:
            r = http_json(f"{a.node}/tx", tx.to_dict())
        except RuntimeError as e:
            sys.exit(f"Rejected: {e}")
        print(f"Sent {fmt(amount)} to {a.to} (fee {fmt(fee)})")
        print(f"txid: {r['txid']}")


def text_wallet_menu(node):
    """Wallet manager without a window (used if tkinter is unavailable)."""
    from shamecoin import walletstore
    while True:
        p = walletstore.active_wallet_path()
        print(f"\n=== {params.COIN_NAME} Wallet Manager ===")
        print(f"Active wallet: {p or '(none)'}")
        if p:
            print(f"Address      : {Wallet.address_of(p)}")
        print("1) Create new address (choose where to save it)")
        print("2) Load wallet file from any location")
        print("3) Show balance")
        print("4) Quit")
        c = input("Choose 1-4: ").strip()
        try:
            if c == "1":
                path = input(f"Save as [{os.path.join(walletstore.default_save_folder(), 'shame_wallet.json')}]: ").strip() \
                    or os.path.join(walletstore.default_save_folder(), "shame_wallet.json")
                info = walletstore.create_wallet(path, _ask_new_password())
                print(f"Created {info['address']}\nSaved to {info['path']}\nBACK UP THIS FILE.")
            elif c == "2":
                info = walletstore.set_active(input("Path of wallet file: "))
                print(f"Loaded {info['address']}")
            elif c == "3" and p:
                r = http_json(f"{node}/balance/{Wallet.address_of(p)}", timeout=5)
                print(f"Spendable {r['balance_fmt']}   Immature {r['immature_fmt']}")
            elif c == "4":
                return
        except Exception as e:
            print(f"Error: {e}")


def cmd_wallet_manager(a):
    if a.text:
        return text_wallet_menu(a.node)
    try:
        from shamecoin import wallet_gui
    except ImportError:
        print("Window toolkit (tkinter) not available - using the text menu.")
        return text_wallet_menu(a.node)
    wallet_gui.run(a.node)


def cmd_gpu_detect(a):
    from shamecoin import gpu
    rep = gpu.detect()
    print(f"OpenCL (pyopencl) installed : {'yes' if rep['opencl'] else 'NO'}")
    for i, d in enumerate(rep["devices"]):
        print(f"GPU {i}: {d['name']}  [{d['vendor']}]  {d['global_mem_mb']} MB, "
              f"{d['compute_units']} compute units, {d['opencl_version']}")
    if rep["nvidia"]:
        for g in rep["nvidia"]:
            print(f"nvidia-smi : {g['name']}  {g['temp_c']}°C  {g['util_pct']}% busy  "
                  f"{g['power_w']} W  driver {g['driver']}")
    else:
        print("nvidia-smi : not found (temperature guard will have no readings)")
    print(("READY: " if rep["ok"] else "NOT READY: ") + rep["reason"])
    if rep["install_hint"]:
        print(rep["install_hint"])
    if rep["ok"] and a.selftest:
        from shamecoin.gpu import OpenCLEngine, self_test
        ok, msg = self_test(OpenCLEngine(0))
        print(msg)
        if not ok:
            sys.exit(1)
    if not rep["ok"]:
        sys.exit(1)


def cmd_pool(a):
    require_seal()
    from shamecoin.pool import Pool
    from shamecoin.log import make_log
    from shamecoin.walletstore import normalise as walletstore_normalise
    if a.file and not os.path.exists(walletstore_normalise(a.file)) and \
            not any(c in a.file for c in "\\/:") and os.path.exists(wallet_path(a.file.removesuffix(".json"))):
        a.name, a.file = a.file.removesuffix(".json"), None          # --file pool  ==  wallets\pool.json
    if not 0 <= a.fee <= 100:
        sys.exit("--fee must be between 0 and 100 (percent).")
    try:
        min_payout = parse_amount(a.min_payout)
    except ValueError as e:
        sys.exit(f"--min-payout: {e}")
    if min_payout <= params.MIN_FEE:
        sys.exit("--min-payout must be more than the transaction fee.")
    try:
        info = http_json(a.node.rstrip("/") + "/info", timeout=5)
    except Exception:
        sys.exit(f"The pool needs a running SHAME COIN node at {a.node}. Start the node first "
                 "(2_START_NODE.bat or 05_START_NODE_ONLY.bat), then start the pool.")
    w = _load(a)
    log = make_log()
    from shamecoin import backup
    datadir = a.datadir if os.path.isabs(a.datadir) else os.path.join(HERE, a.datadir)
    if info.get("network") != "mainnet" and a.datadir == "pool_data":
        datadir = os.path.join(HERE, f"pool_data_{info.get('network')}")
    public = f"stratum+tcp://{a.public_host}:{a.port}" if a.public_host else f"stratum+tcp://YOUR-IP:{a.port}"
    try:
        pool = Pool(w, node_url=a.node, data_dir=datadir, port=a.port, stats_port=a.stats_port,
                    fee_percent=a.fee, min_payout=min_payout,
                    payout_interval=max(60, int(a.payout_minutes * 60)), start_diff=a.start_diff,
                    public_stratum=public, name=f"{params.COIN_NAME} pool", log=log,
                    backup_dir=None if os.path.isabs(a.datadir) else backup.default_dir())
    except RuntimeError as e:
        sys.exit(str(e))
    log(f"Miners connect with:  python shame.py pool-mine --pool {public}")
    try:
        pool.start(block=True)
    except OSError as e:
        if getattr(e, "errno", None) in (98, 10048, 48) or getattr(e, "winerror", None) == 10048:
            sys.exit(f"Port {a.port} or {a.stats_port} is already in use - is the pool already running? "
                     "Close the other pool window, or use --port / --stats-port.")
        raise
    finally:
        log.flush()


from shamecoin.poolfind import local_pool_url, official_pool_url  # noqa: E402  (kept for tools)


def cmd_pool_mine(a):
    from shamecoin import crypto, gpu
    from shamecoin.log import make_log
    from shamecoin.winkeep import harden_console_process
    harden_console_process()
    if getattr(a, "wallet", None) and not a.file:
        a.file = a.wallet
    addr = (a.address or Wallet.address_of(resolve_wallet(a))).strip()
    if not crypto.is_valid_address(addr):
        sys.exit(f"{addr!r} is not a valid SHAME COIN address (it starts with S).")
    from shamecoin.poolfind import find_pool
    pool, where = find_pool(a.pool)
    if a.pool:
        where = "given with --pool"
    if pool:
        try:
            gpu.parse_stratum_url(pool)
        except ValueError as e:
            sys.exit(str(e))
    if not pool:
        sys.exit("No pool given and the official pool list could not be read. "
                 "Use --pool stratum+tcp://HOST:3333")
    rep = gpu.detect()                       # GPU must be detected BEFORE any mining
    if not rep["ok"]:
        sys.exit(f"GPU mining refused: {rep['reason']} {rep['install_hint']}".strip())
    log = make_log()
    log(f"Mining pool: {pool}  -  {where}")
    if a.ref and not crypto.is_valid_address(a.ref.strip()):
        sys.exit(f"--ref {a.ref!r} is not a SHAME COIN address (it starts with S).")
    m = gpu.PoolGpuMiner(pool, addr, worker=a.worker or socket.gethostname(), ref=a.ref or "", intensity=a.intensity,
                         log=log, device_index=a.device, batch=a.batch)
    try:
        m.run()
    except KeyboardInterrupt:
        m.stop()
    log.flush()
    if m.state == "refused":
        sys.exit(1)


def cmd_gpu_mine(a):
    from shamecoin import gpu
    from shamecoin.log import make_log
    from shamecoin.winkeep import harden_console_process
    harden_console_process()
    if getattr(a, "wallet", None) and not a.file:
        a.file = a.wallet
    addr = a.address or Wallet.address_of(resolve_wallet(a))
    rep = gpu.detect()                       # GPU must be detected BEFORE any mining
    if not rep["ok"]:
        sys.exit(f"GPU mining refused: {rep['reason']} {rep['install_hint']}".strip())
    log = make_log()
    m = gpu.GpuMiner(a.node, addr, a.intensity, log=log, device_index=a.device, batch=a.batch)
    try:
        m.run()
    except KeyboardInterrupt:
        m.stop()
    log.flush()
    if m.state == "refused":
        sys.exit(1)


def cmd_release(a):
    from shamecoin import release
    if a.action == "verify":
        r = release.verify(HERE)
        for line in (r["problems"] + r["extras"])[:60]:
            print(line)
        print(r["message"])
        sys.exit(0 if r["files_ok"] and (r["signature_ok"] or not r["signed"]) else 1)
    if a.action == "package":                    # public package; signed if Bruce gives his wallet
        w = None
        if a.file or a.sign:
            path = find_developer_wallet(a.file)
            pw = getpass.getpass("Developer wallet password: ") if Wallet.is_encrypted(path) else ""
            try:
                w = Wallet.load(path, pw)
            except ValueError:
                sys.exit("Wrong wallet password.")
            if w.address != params.DEVELOPER_ADDRESS:
                sys.exit(f"That wallet is {w.address}, not the developer wallet {params.DEVELOPER_ADDRESS}.")
        for gh in ([True] if a.github else [False, True]):     # default: both public editions
            folder, zp, r = release.build_public_package(HERE, os.path.join(HERE, "dist"), w, github=gh)
            print(("GitHub public edition: " if gh else "Public package       : ") + zp)
            print("   " + r["message"])
        return
    if a.action == "sign":                       # Bruce only
        path = find_developer_wallet(a.file)
        pw = getpass.getpass("Developer wallet password: ") if Wallet.is_encrypted(path) else ""
        try:
            w = Wallet.load(path, pw)
            d = release.sign(HERE, w)
        except ValueError:
            sys.exit("Wrong wallet password.")
        except PermissionError as e:
            sys.exit(str(e))
        print(f"Signed {params.COIN_NAME} v{params.VERSION} with {d['developer_address']}")
        print(f"Wallet used: {path}")
        print(f"Wrote {release.CHECKSUMS} and {release.SIGNATURE}. Do not change any file after signing.")


def pick_file_window(title):
    try:
        import tkinter
        from tkinter import filedialog
    except ImportError:
        return ""
    root = tkinter.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    p = filedialog.askopenfilename(title=title, filetypes=[("SHAME COIN wallet", "*.json"),
                                                          ("All files", "*.*")])
    root.destroy()
    return p or ""


def find_developer_wallet(entry):
    """Accepts a wallet FILE PATH, or the developer ADDRESS (then searches for its wallet file),
    or nothing (uses the loaded wallet if it is the developer's, otherwise opens a file picker)."""
    from shamecoin import crypto, walletstore
    dev = params.DEVELOPER_ADDRESS
    entry = (entry or "").strip().strip('"').strip()
    if entry and crypto.is_valid_address(entry):
        if entry != dev:
            sys.exit(f"{entry} is not the developer address. Only {dev} can sign a release.")
        print(f"Searching for the wallet file of {dev} ...")
        hits = walletstore.find_wallets_for_address(dev)
        if not hits:
            sys.exit("Could not find a wallet file for that address in the loaded/recent wallets or in\n"
                     "Desktop, Documents and Downloads (including OneDrive). Run the signer again and\n"
                     "enter the wallet FILE path instead, e.g.  C:\\Users\\you\\Desktop\\shame_wallet.json")
        print(f"Found: {hits[0]}")
        return hits[0]
    if entry:
        path = walletstore.normalise(entry)
        if not os.path.isfile(path):
            sys.exit(f"No wallet file at: {path}\nEnter the full path of the wallet .json file, or the "
                     f"developer address {dev}, or press Enter to choose the file in a window.")
        return path
    active = walletstore.active_wallet_path()
    if active and Wallet.address_of(active) == dev:
        print(f"Using the loaded developer wallet: {active}")
        return active
    path = pick_file_window(f"Choose the wallet file for {dev}")
    if not path:
        sys.exit("No wallet chosen. Run again and enter the wallet file path or the developer address.")
    return path

def cmd_bounty(a):
    """Set up and judge the SHAME COIN bounty (the node records who stays connected; see shamecoin/bounty.py)."""
    import datetime
    from shamecoin import bounty
    data = a.datadir or os.path.join(HERE, "data", a.network)
    setup = bounty.load_setup(data)

    def day(text):
        try:
            return int(datetime.datetime.strptime(text, "%Y-%m-%d").timestamp())     # midnight, this PC's time
        except ValueError:
            raise SystemExit(f"Dates are YYYY-MM-DD, for example 2026-12-12 (got {text!r}).")

    if a.action == "setup":
        if setup and not a.force:
            raise SystemExit("A bounty is already set up. Add --force to replace it (its records start again).")
        if not (a.start and a.end):
            raise SystemExit("Give --start YYYY-MM-DD and --end YYYY-MM-DD.")
        try:
            new = bounty.new_setup(day(a.start), day(a.end) + 86_400, int(round(a.prize * params.COIN)),
                                   int(round(a.bug_prize * params.COIN)))
        except ValueError as e:
            raise SystemExit(str(e))
        bounty.save_setup(data, new)
        print(f"Bounty set up: {a.start} 00:00 through {a.end} 23:59 (this PC's time), prize {fmt(new['prize'])} "
              f"to one winner you pick, bug prize {fmt(new['bug_prize'])}.")
        print("Your node records who is connected every 5 minutes while it runs. Keep it running the whole time.")
        print("Leave out your own other machines with: python shame.py bounty exclude NODE-ID-or-IP")
        return
    if not setup and a.action != "report":
        raise SystemExit("No bounty is set up yet. Run: python shame.py bounty setup --start ... --end ...")
    if a.action == "add-node":
        if not (a.node and a.address):
            raise SystemExit("Give --node http://THEIR-IP:19420 and --address THEIR_SHAME_ADDRESS.")
        try:
            host = bounty.add_entrant(setup, a.node, a.address)
        except ValueError as e:
            raise SystemExit(str(e))
        bounty.save_setup(data, setup)
        print(f"Registered node {a.node} ({host}) - pays {a.address}.")
        return
    if a.action == "exclude":
        if not a.value:
            raise SystemExit("Give the node ID, IP address or SHAME address to leave out.")
        bounty.add_exclusion(setup, a.value)
        bounty.save_setup(data, setup)
        print(f"Left out of the bounty: {a.value}")
        return
    if a.action == "pick":
        if setup.get("picked") and not a.force:
            pk = setup["picked"]
            raise SystemExit(f"A winner is already picked: {pk['address']} ({pk['how']}). "
                             "Add --force to pick again.")
        try:
            pk = bounty.pick_winner(setup, bounty.load_records(data), a.value)
        except ValueError as e:
            raise SystemExit(str(e))
        bounty.save_setup(data, setup)
        print(f"WINNER ({pk['how']}): {pk['address']}")
        print(f"Send {fmt(setup['prize'])} to it from the developer wallet, then post the txid.")
        return
    st = bounty.standings(setup, bounty.load_records(data))
    print(json.dumps(st, indent=1) if a.json else bounty.report_text(st))


def cmd_info(a):
    i = http_json(f"{a.node}/info")
    for k in ("coin", "algorithm", "developer", "network", "height", "difficulty",
              "network_hashrate", "supply_fmt", "block_reward_fmt", "next_halving_height",
              "mempool", "peers", "tip"):
        print(f"{k:>17}: {i.get(k, '-')}")


def main():
    ap = argparse.ArgumentParser(prog="shame", description=f"{params.COIN_NAME} ({params.ALGORITHM}) "
                                 f"by {params.DEVELOPER}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("node", help="run a full node")
    n.add_argument("--port", type=int, default=params.DEFAULT_RPC_PORT)
    n.add_argument("--peer", action="append", default=[], help="peer node URL (repeatable)")
    n.add_argument("--public", action="store_true", help="listen on all interfaces (LAN/internet)")
    n.add_argument("--public-url", help="URL other nodes should use to reach you")
    n.add_argument("--network", default="mainnet", choices=list(params.NETWORKS))
    n.add_argument("--datadir")
    n.add_argument("--open", action="store_true", help="open the dashboard in your browser")
    n.add_argument("--mine", action="store_true",
                   help="start GPU mining to the loaded wallet at once (GPU must be detected)")
    n.add_argument("--gpu", action="store_true", help="same as --mine (mining is GPU only)")
    n.add_argument("--intensity", type=int, default=100, help="GPU intensity %% (default 100)")
    n.add_argument("--no-seeds", action="store_true",
                   help="don't ask the official website for nodes to connect to")
    n.set_defaults(fn=cmd_node)

    w = sub.add_parser("wallet", help="wallet commands")
    w.add_argument("action", choices=["create", "load", "show", "new", "address", "balance", "send"])
    w.add_argument("--name")
    w.add_argument("--file")
    w.add_argument("--address")
    w.add_argument("--password", action="store_true", help=argparse.SUPPRESS)  # always on now
    w.add_argument("--to")
    w.add_argument("--amount")
    w.add_argument("--fee", default="0.0001")
    w.add_argument("--memo")
    w.add_argument("--node", default=DEFAULT_NODE)
    w.set_defaults(fn=cmd_wallet)

    wm = sub.add_parser("wallet-manager", help="create / load wallets in any folder")
    wm.add_argument("--node", default=DEFAULT_NODE)
    wm.add_argument("--text", action="store_true", help="text menu instead of a window")
    wm.set_defaults(fn=cmd_wallet_manager)

    gd = sub.add_parser("gpu-detect", help="check the GPU is detected and ready for SHAMEHASH")
    gd.add_argument("--selftest", action="store_true", help="also compile + self-test the kernel")
    gd.set_defaults(fn=cmd_gpu_detect)

    for name in ("mine", "gpu-mine"):           # mining is GPU only; both names run the GPU miner
        gm = sub.add_parser(name, help="mine SHAME on the GPU (GPU only, default intensity 100%%)")
        gm.add_argument("--intensity", type=int, default=100)
        gm.add_argument("--device", type=int, default=0, help="GPU number from gpu-detect")
        gm.add_argument("--batch", type=int, help="nonces per GPU launch (auto by default)")
        gm.add_argument("--address")
        gm.add_argument("--file")
        gm.add_argument("--wallet", help="same as --file")
        gm.add_argument("--node", default=DEFAULT_NODE)
        gm.set_defaults(fn=cmd_gpu_mine)

    pl = sub.add_parser("pool", help="run a SHAME COIN mining pool (stratum) next to your node")
    pl.add_argument("--node", default=DEFAULT_NODE)
    pl.add_argument("--file", help="pool wallet file (default: your active wallet)")
    pl.add_argument("--name")
    pl.add_argument("--port", type=int, default=3333, help="stratum port (default 3333)")
    pl.add_argument("--stats-port", type=int, default=19421, help="local stats port (default 19421)")
    pl.add_argument("--fee", type=float, default=1.0, help="pool fee in percent (default 1)")
    pl.add_argument("--min-payout", default="10000", help="minimum payout in SHAME (default 10000)")
    pl.add_argument("--payout-minutes", type=float, default=10, help="minutes between payout rounds")
    pl.add_argument("--start-diff", type=int, default=1000, help="starting share difficulty")
    pl.add_argument("--public-host", default="", help="your public IP or host name, shown to miners")
    pl.add_argument("--datadir", default="pool_data")
    pl.set_defaults(fn=cmd_pool)

    pm = sub.add_parser("pool-mine", help="mine SHAME on a pool with your GPU (stratum)")
    pm.add_argument("--pool", default="", help="stratum+tcp://host:3333 (default: official pool)")
    pm.add_argument("--address")
    pm.add_argument("--file")
    pm.add_argument("--wallet", help="same as --file")
    pm.add_argument("--name")
    pm.add_argument("--worker", default="", help="name for this PC (default: the computer name)")
    pm.add_argument("--ref", default="", help="SHAME address of whoever told you about the pool (optional)")
    pm.add_argument("--intensity", type=int, default=100)
    pm.add_argument("--device", type=int, default=0)
    pm.add_argument("--batch", type=int)
    pm.set_defaults(fn=cmd_pool_mine)

    rl = sub.add_parser("release", help="verify this copy is the official release (or sign it: Bruce only)")
    rl.add_argument("action", choices=["verify", "sign", "package"])
    rl.add_argument("--sign", action="store_true", help="package: sign it (asks for the developer wallet)")
    rl.add_argument("--github", action="store_true", help="package: GitHub-uploadable public edition")
    rl.add_argument("--file", help="developer wallet file path, or the developer address (sign)")
    rl.add_argument("--name")
    rl.set_defaults(fn=cmd_release)

    b = sub.add_parser("bounty", help="set up and judge the SHAME COIN bounty")
    b.add_argument("action", choices=["setup", "add-node", "exclude", "report", "pick"])
    b.add_argument("value", nargs="?", help="exclude: a node ID, IP or SHAME address. "
                   "pick: the winner's address (leave out to draw one at random)")
    b.add_argument("--start", help="setup: first day, YYYY-MM-DD")
    b.add_argument("--end", help="setup: last day (included: the bounty ends at midnight after it), YYYY-MM-DD")
    b.add_argument("--prize", type=float, default=1_000_000_000_000,
                   help="setup: prize in SHAME for the one winner (1,000,000,000,000)")
    b.add_argument("--bug-prize", type=float, default=10_000_000, help="setup: bug prize in SHAME (10,000,000)")
    b.add_argument("--force", action="store_true", help="setup: replace the bounty; pick: pick again")
    b.add_argument("--node", help="add-node: the node runner's public address, http://IP:19420")
    b.add_argument("--address", help="add-node: the node runner's SHAME payout address")
    b.add_argument("--json", action="store_true", help="report: print JSON")
    b.add_argument("--network", default="mainnet", choices=list(params.NETWORKS))
    b.add_argument("--datadir")
    b.set_defaults(fn=cmd_bounty)

    i = sub.add_parser("info", help="show node / network info")
    i.add_argument("--node", default=DEFAULT_NODE)
    i.set_defaults(fn=cmd_info)

    a = ap.parse_args()
    try:
        a.fn(a)
    except FileNotFoundError as e:                 # friendly message, never a traceback
        sys.exit(f"File not found: {e.filename}")
    except KeyboardInterrupt:
        sys.exit(1)


if __name__ == "__main__":
    main()
