"""SHAME COIN automated test suite (stdlib unittest).

Run:  python -m unittest discover -s tests -v
"""

import collections
import json
import threading
import os
import shutil
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from shamecoin import crypto, ed25519, params                     # noqa: E402
from shamecoin.chain import Blockchain                             # noqa: E402
from shamecoin.core import Block, Transaction, ValidationError, make_genesis  # noqa: E402
from shamecoin.shamehash import shamehash                          # noqa: E402
from shamecoin.wallet import Wallet, fmt, parse_amount             # noqa: E402

NET = "regtest"


def mine(chain, addr, txs=None, ts=None, parent=None):
    """Build and solve a block on top of the tip (or a given parent hash)."""
    if parent is None:
        b = chain.block_template(addr)
        if txs is not None:
            cbs = [t for t in b.txs if t.is_coinbase]
            cbs = cbs[:1]
            cbs[0].amount = params.block_reward(b.height) - params.dev_fee(b.height)
            owed = ((params.dev_fee(b.height) + chain.state.pending_fees + sum(t.fee for t in txs))
                    if params.is_fee_payout_height(b.height) else 0)
            if owed:
                cbs.append(Transaction("", params.DEVELOPER_ADDRESS, owed, 0, b.height, "dev"))
            b = Block(b.height, b.prev_hash, b.timestamp, b.target, cbs + txs)
    else:
        from shamecoin.core import next_target
        anc = chain.window(parent)
        p = chain.blocks[parent]
        hgt = p.height + 1
        cbs = [Transaction("", addr, params.block_reward(hgt) - params.dev_fee(hgt), 0, hgt, "side")]
        if params.dev_fee(hgt):
            cbs.append(Transaction("", params.DEVELOPER_ADDRESS, params.dev_fee(hgt), 0, hgt, "dev"))
        b = Block(hgt, parent, p.timestamp + 60, next_target(anc, chain.net), cbs)
    prev = chain.blocks[b.prev_hash]
    b.timestamp = ts or max(prev.timestamp + 60, b.timestamp if parent is None else 0)
    b._hash = None
    while int(b.hash, 16) > b.target:
        b.nonce += 1
        b._hash = None
    return b


class TestEd25519(unittest.TestCase):
    def test_rfc8032_vector_1(self):
        sk = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
        pk = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
        sig = bytes.fromhex("e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e065224901555f"
                            "b8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
        self.assertEqual(ed25519.public_key(sk), pk)
        self.assertEqual(ed25519.sign(sk, b""), sig)
        self.assertTrue(ed25519.verify(pk, b"", sig))
        self.assertFalse(ed25519.verify(pk, b"x", sig))

    def test_rfc8032_vector_2(self):
        sk = bytes.fromhex("4ccd089b28ff96da9db6c346ec114e0f5b8a319f35aba624da8cf6ed4fb8a6fb")
        pk = bytes.fromhex("3d4017c3e843895a92b70aa74d1b7ebc9c982ccf2ec4968cc0cd55f12af4660c")
        sig = bytes.fromhex("92a009a9f0d4cab8720e820b5f642540a2b27b5416503f8fb3762223ebdb69da08"
                            "5ac1e43e15996e458f3613d0f11d8c387b2eaeb4302aeeb00d291612bb0c00")
        self.assertEqual(ed25519.public_key(sk), pk)
        self.assertEqual(ed25519.sign(sk, bytes([0x72])), sig)


class TestShamehash(unittest.TestCase):
    def test_known_vector(self):
        self.assertEqual(shamehash(b"").hex(),
                         "ffa215bd700efa7f95042fe45b31a81a18e2e527e3c9caebab3ea78e0b599fbe")

    def test_deterministic_and_sensitive(self):
        a = shamehash(b"SHAME COIN" * 10)
        self.assertEqual(a, shamehash(b"SHAME COIN" * 10))
        self.assertNotEqual(a, shamehash(b"SHAME COIN" * 10 + b"\0"))
        self.assertEqual(len(a), 32)


class TestAddressesAndWallet(unittest.TestCase):
    def test_address(self):
        w = Wallet.create()
        self.assertTrue(w.address.startswith("S"))
        self.assertTrue(crypto.is_valid_address(w.address))
        bad = w.address[:-1] + ("a" if w.address[-1] != "a" else "b")
        self.assertFalse(crypto.is_valid_address(bad))

    def test_encrypted_wallet(self):
        d = tempfile.mkdtemp()
        try:
            w = Wallet.create()
            p = os.path.join(d, "w.json")
            w.save(p, "hunter2")
            self.assertEqual(Wallet.load(p, "hunter2").address, w.address)
            with self.assertRaises(ValueError):
                Wallet.load(p, "wrong")
            with self.assertRaises(FileExistsError):
                w.save(p)
        finally:
            shutil.rmtree(d)

    def test_amounts(self):
        self.assertEqual(parse_amount("1.5"), 150_000_000)
        self.assertEqual(parse_amount("0.00000001"), 1)
        self.assertEqual(fmt(10_000 * params.COIN), "10,000.00000000 SHAME")
        self.assertEqual(fmt(params.MAX_SUPPLY), "900,000,000,000,000.00000000 SHAME")
        self.assertEqual(fmt(params.block_reward(1)), "213,894,592.74469541 SHAME")


class TestChain(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.chain = Blockchain(self.dir, NET)
        self.alice = Wallet.create()
        self.bob = Wallet.create()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def mine_n(self, n, addr=None):
        for _ in range(n):
            self.assertTrue(self.chain.add_block(mine(self.chain, addr or self.alice.address)))

    def test_genesis(self):
        g = make_genesis(params.REGTEST)
        self.assertEqual(g.hash, self.chain.genesis.hash)
        self.assertIn("Bruce Bogue", g.txs[0].memo)
        self.assertEqual(self.chain.height, 0)

    def test_mining_reward_and_maturity(self):
        self.mine_n(1)
        self.assertEqual(self.chain.state.balance(self.alice.address), 0)
        self.assertEqual(self.chain.state.immature_balance(self.alice.address), params.BLOCK_REWARD)
        self.mine_n(params.COINBASE_MATURITY)
        self.assertEqual(self.chain.state.balance(self.alice.address), params.BLOCK_REWARD)
        self.assertEqual(self.chain.state.supply, params.BLOCK_REWARD * (params.COINBASE_MATURITY + 1))

    def _send(self, w, to, amount, fee=params.MIN_FEE, nonce=None):
        n = self.chain.pending_nonce(w.address) if nonce is None else nonce
        return Transaction(w.public_key.hex(), to, amount, fee, n, "test").sign(w.private_key, NET)

    def test_transfer_and_fees(self):
        self.mine_n(params.COINBASE_MATURITY + 1)
        tx = self._send(self.alice, self.bob.address, 10 * params.COIN, 5000)
        self.chain.add_tx(tx)
        self.mine_n(1, self.bob.address)
        s = self.chain.state
        self.assertEqual(s.balance(self.bob.address), 10 * params.COIN)
        self.assertEqual(s.immature_balance(self.bob.address), params.BLOCK_REWARD)
        self.assertEqual(s.immature_balance(params.DEVELOPER_ADDRESS), 0)      # not paid yet...
        self.assertEqual(s.pending_fees, 5000)                                  # ...saved for the hourly payout
        self.assertEqual(s.nonces[self.alice.address], 1)
        self.assertEqual(len(self.chain.mempool), 0)

    def test_rejects_bad_transactions(self):
        self.mine_n(params.COINBASE_MATURITY + 1)
        too_much = self._send(self.alice, self.bob.address, params.BLOCK_REWARD + params.COIN)
        with self.assertRaises(ValidationError):
            self.chain.add_tx(too_much)
        forged = self._send(self.alice, self.bob.address, params.COIN)
        forged.amount = 2 * params.COIN                     # tamper after signing
        with self.assertRaises(ValidationError):
            self.chain.add_tx(forged)
        thief = Transaction(self.bob.public_key.hex(), self.bob.address, params.COIN,
                            params.MIN_FEE, 0).sign(self.alice.private_key, NET)
        with self.assertRaises(ValidationError):
            self.chain.add_tx(thief)
        ok = self._send(self.alice, self.bob.address, params.COIN)
        self.chain.add_tx(ok)
        self.mine_n(1)
        replay = Transaction.from_dict(ok.to_dict())
        with self.assertRaises(ValidationError):
            self.chain.add_tx(replay)
        other_net = Transaction(self.alice.public_key.hex(), self.bob.address, params.COIN,
                                params.MIN_FEE, 1).sign(self.alice.private_key, "mainnet")
        with self.assertRaises(ValidationError):
            self.chain.add_tx(other_net)

    def test_rejects_bad_blocks(self):
        self.mine_n(1)
        b = mine(self.chain, self.alice.address)
        b.txs[0].amount += 1                                 # greedy coinbase
        b.merkle = Block(0, "00" * 32, 0, 0, b.txs).merkle
        b._hash = None
        while int(b.hash, 16) > b.target:
            b.nonce += 1
            b._hash = None
        with self.assertRaises(ValidationError):
            self.chain.add_block(b)
        b2 = mine(self.chain, self.alice.address)
        b2.target += 1                                       # wrong difficulty
        b2._hash = None
        with self.assertRaises(ValidationError):
            self.chain.add_block(b2)
        b3 = mine(self.chain, self.alice.address, ts=int(time.time()) + 3 * 3600)
        with self.assertRaises(ValidationError):
            self.chain.add_block(b3)

    def test_reorg_to_most_work(self):
        self.mine_n(3)
        fork_point = self.chain.main[2]
        old_tip = self.chain.tip.hash
        side = fork_point
        for _ in range(3):                                   # 3 blocks beats 1 block
            b = mine(self.chain, self.bob.address, parent=side)
            self.chain.add_block(b)
            side = b.hash
        self.assertEqual(self.chain.tip.hash, side)
        self.assertNotIn(old_tip, self.chain.main)
        self.assertEqual(self.chain.height, 5)
        self.assertEqual(self.chain.state.immature_balance(self.bob.address), 3 * params.BLOCK_REWARD)

    def test_persistence(self):
        self.mine_n(5)
        tip = self.chain.tip.hash
        again = Blockchain(self.dir, NET)
        self.assertEqual(again.tip.hash, tip)
        self.assertEqual(again.state.supply, self.chain.state.supply)

    def test_difficulty_adjusts(self):
        t0 = self.chain.tip.timestamp
        for i in range(12):                                  # blocks every 5s -> harder
            self.chain.add_block(mine(self.chain, self.alice.address, ts=t0 + 5 * (i + 1)))
        self.assertLess(self.chain.next_target(), params.REGTEST.initial_target)

    def test_halving_every_two_years_and_cap(self):
        H = params.HALVING_INTERVAL
        self.assertEqual(H, 2_103_840)
        self.assertEqual(H * params.TARGET_BLOCK_TIME, int(2 * 365.25 * 24 * 3600))   # 2 years
        self.assertEqual(params.MAX_SUPPLY, 900_000_000_000_000 * params.COIN)
        r0 = params.block_reward(1)
        self.assertEqual(r0, 21_389_459_274_469_541)                  # 213,894,592.74469541 SHAME
        self.assertEqual(params.block_reward(0), 0)                   # genesis
        self.assertEqual(params.block_reward(H), r0)                  # last block of years 0-2
        self.assertEqual(params.block_reward(H + 1), r0 // 2)         # first halving
        self.assertEqual(params.block_reward(2 * H + 1), r0 // 4)
        self.assertEqual(params.block_reward(10 * H + 1), r0 >> 10)
        self.assertEqual(params.next_halving_height(1), H + 1)
        self.assertEqual(params.next_halving_height(H + 1), 2 * H + 1)
        # every 2-year period mints half of what the one before did
        first = H * r0
        self.assertAlmostEqual(first / params.MAX_SUPPLY, 0.5, places=9)
        self.assertEqual(params.block_reward(params.LAST_REWARD_HEIGHT), 1)   # 1 blush in the last period
        self.assertEqual(params.block_reward(params.LAST_REWARD_HEIGHT + 1), 0)
        total = sum(H * params.block_reward(e * H + 1) for e in range(params.MAX_HALVINGS + 1))
        self.assertLessEqual(total, params.MAX_SUPPLY)
        self.assertLess(params.MAX_SUPPLY - total, params.COIN)        # within 1 SHAME of 900 trillion

    def test_block_file_survives_half_written_line(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        chain = Blockchain(d, "regtest")
        t0 = params.GENESIS_TIMESTAMP
        for i in range(3):
            chain.add_block(mine(chain, self.alice.address, ts=t0 + 30 * (i + 1)))
        with open(chain.path, "ab") as f:                     # node closed mid-write
            f.write(b'{"height": 4, "half-written')
        chain.add_block(mine(chain, self.alice.address, ts=t0 + 30 * 4))
        chain.add_block(mine(chain, self.alice.address, ts=t0 + 30 * 5))
        again = Blockchain(d, "regtest")
        self.assertEqual(again.height, 5)                     # nothing after the broken line was lost

    def test_official_node_list(self):
        from shamecoin.node import Node
        g = "ab" * 32
        doc = {"network": "mainnet", "genesis": g, "nodes": [
            "http://118.82.234.81:19420", "http://118.82.234.81:19420/",   # duplicate
            "https://node.example.org:19420", "ftp://x:19420", "http://x:19420/admin",
            "http://user:pw@x:19420", "http://me:19420", 5, ""]}
        self.assertEqual(Node.parse_seed_list(doc, "mainnet", g, "http://me:19420"),
                         ["http://118.82.234.81:19420", "https://node.example.org:19420"])
        self.assertEqual(Node.parse_seed_list(dict(doc, genesis="cd" * 32), "mainnet", g), [])  # other chain
        self.assertEqual(Node.parse_seed_list(dict(doc, network="regtest"), "mainnet", g), [])
        self.assertEqual(Node.parse_seed_list("nonsense", "mainnet", g), [])
        many = {"nodes": [f"http://10.0.0.{i}:19420" for i in range(40)]}
        self.assertEqual(len(Node.parse_seed_list(many, "mainnet", g)), params.MAX_SEED_NODES)

    def test_node_reads_official_node_list_from_website(self):
        import http.server, threading as th, json as js
        from shamecoin.node import Node
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        node = Node(d, "regtest", port=0, use_seeds=True, log=lambda *a: None)
        body = js.dumps({"network": "regtest", "genesis": node.chain.block_at(0).hash,
                         "nodes": ["http://203.0.113.7:19420"]}).encode()

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200 if self.path == "/seeds.json" else 404)
                self.end_headers()
                if self.path == "/seeds.json":
                    self.wfile.write(body)

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        th.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        old = params.SEED_LIST_URLS
        params.SEED_LIST_URLS = [f"http://127.0.0.1:{srv.server_port}/seeds.json"]
        try:
            self.assertEqual(node.fetch_seeds(), ["http://203.0.113.7:19420"])
            self.assertIn("http://203.0.113.7:19420", node.peers)
            self.assertEqual(node.fetch_seeds(), [])                          # nothing new
            params.SEED_LIST_URLS = [f"http://127.0.0.1:{srv.server_port}/missing.json"]
            self.assertEqual(node.fetch_seeds(), [])                          # website down: no crash
        finally:
            params.SEED_LIST_URLS = old

    def test_halving_enforced_by_nodes(self):
        old = params.HALVING_INTERVAL
        params.HALVING_INTERVAL = 5                       # shrink 2 years to 5 blocks for the test
        try:
            d = tempfile.mkdtemp()
            self.addCleanup(shutil.rmtree, d, True)
            chain = Blockchain(d, "regtest")
            t0 = params.GENESIS_TIMESTAMP
            for i in range(12):
                chain.add_block(mine(chain, self.alice.address, ts=t0 + 30 * (i + 1)))
            r0 = params.INITIAL_REWARD
            got = [chain.block_at(h).txs[0].amount for h in (1, 5, 6, 10, 11)]   # no dev-fee blocks here
            self.assertEqual(got, [r0, r0, r0 // 2, r0 // 2, r0 // 4])
            cheat = mine(chain, self.alice.address, ts=t0 + 30 * 13)
            cheat.txs[0].amount = r0                       # claims the un-halved reward
            cheat.merkle = Block(0, "00" * 32, 0, 0, cheat.txs).merkle
            cheat._hash = None
            while int(cheat.hash, 16) > cheat.target:
                cheat.nonce += 1
                cheat._hash = None
            with self.assertRaises(ValidationError):
                chain.add_block(cheat)
        finally:
            params.HALVING_INTERVAL = old


class TestWalletStore(unittest.TestCase):
    """Create an address in any folder, load a wallet from any folder."""

    def setUp(self):
        from shamecoin import walletstore
        self.ws = walletstore
        self.dir = tempfile.mkdtemp()
        self.settings = os.path.join(self.dir, "settings.json")

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_create_in_chosen_folder_and_load(self):
        chosen = os.path.join(self.dir, "My Wallets", "deep", "bruce")      # no .json, new folders
        info = self.ws.create_wallet(chosen, "a1!b2", settings=self.settings)
        self.assertTrue(info["path"].endswith("bruce.json"))
        self.assertTrue(os.path.isfile(info["path"]))
        self.assertTrue(crypto.is_valid_address(info["address"]))
        self.assertEqual(self.ws.active_wallet_path(self.settings), info["path"])
        other = self.ws.create_wallet(os.path.join(self.dir, "usb", "spare.json"),
                                      "longer password #2", settings=self.settings)
        self.assertTrue(other["encrypted"])
        loaded = self.ws.set_active(info["path"], self.settings)          # switch back
        self.assertEqual(loaded["address"], info["address"])
        self.assertEqual(self.ws.active_wallet_path(self.settings), info["path"])
        self.assertEqual(self.ws.recent_wallets(self.settings)[:2], [info["path"], other["path"]])
        with self.assertRaises(FileExistsError):                          # never overwrite
            self.ws.create_wallet(info["path"], "a1!b2", settings=self.settings)

    def test_password_rule(self):
        for ok in ("abcde", "#$%^&", "Ab1!?", "a much longer pass phrase", "ñé€£¥"):
            self.ws.check_password(ok)
        for bad in ("", "abcd", "!@#$"):
            with self.assertRaises(ValueError):
                self.ws.check_password(bad)
        with self.assertRaises(ValueError):                               # no unprotected wallets
            self.ws.create_wallet(os.path.join(self.dir, "nopw.json"), "", settings=self.settings)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "nopw.json")))
        info = self.ws.create_wallet(os.path.join(self.dir, "pw.json"), "%&*!z",
                                     settings=self.settings)
        self.assertTrue(info["encrypted"])
        self.assertEqual(Wallet.load(info["path"], "%&*!z").address, info["address"])
        with self.assertRaises(ValueError):
            Wallet.load(info["path"], "%&*!Z")                            # case-sensitive

    def test_find_wallet_by_address_in_desktop_subfolder(self):
        home = os.path.join(self.dir, "home")
        target = os.path.join(home, "OneDrive", "Desktop", "and", "shame_wallet.json")
        info = self.ws.create_wallet(target, "Q!7#z", make_active=False, settings=self.settings)
        self.ws.create_wallet(os.path.join(home, "Documents", "other.json"), "abcde",
                              make_active=False, settings=self.settings)
        with open(os.path.join(home, "Documents", "notes.json"), "w") as f:
            f.write('{"not": "a wallet"}')
        old = os.environ.get("HOME"), os.environ.get("USERPROFILE")
        os.environ["HOME"] = os.environ["USERPROFILE"] = home
        try:
            hits = self.ws.find_wallets_for_address(info["address"], settings=self.settings)
        finally:
            for k, v in zip(("HOME", "USERPROFILE"), old):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertEqual(hits, [info["path"]])

    def test_rejects_bad_files(self):
        with self.assertRaises(FileNotFoundError):
            self.ws.set_active(os.path.join(self.dir, "missing.json"), self.settings)
        junk = os.path.join(self.dir, "junk.json")
        with open(junk, "w") as f:
            f.write('{"hello": 1}')
        with self.assertRaises(ValueError):
            self.ws.set_active(junk, self.settings)
        import json as _json
        a = self.ws.create_wallet(os.path.join(self.dir, "a.json"), "#$%^&", make_active=False,
                                  settings=self.settings)
        b = Wallet.create()
        with open(a["path"]) as f:
            d = _json.load(f)
        d["address"] = b.address                                           # tampered address
        tampered = os.path.join(self.dir, "t.json")
        with open(tampered, "w") as f:
            _json.dump(d, f)
        with self.assertRaises(ValueError):
            self.ws.set_active(tampered, self.settings)


class TestBlockTiming(unittest.TestCase):
    def test_difficulty_targets_30_seconds(self):
        import random
        from shamecoin.core import next_target
        self.assertEqual(params.TARGET_BLOCK_TIME, 30)

        class B:
            def __init__(s, h, ts, t):
                s.height, s.timestamp, s.target = h, ts, t
        rnd = random.Random(5)
        chain, t, times = [B(0, 0, params.MAINNET.genesis_target)], 0.0, []
        for h in range(1, 701):
            tgt = next_target(chain[-(params.DIFFICULTY_WINDOW + 2):], params.MAINNET)
            dt = rnd.expovariate(1) * ((1 << 256) / (tgt + 1)) / 20_000   # 20 kH/s miner
            t += dt
            chain.append(B(h, int(t), tgt))
            times.append(dt)
        avg = sum(times[300:]) / len(times[300:])
        self.assertTrue(25 <= avg <= 35, f"average block time {avg:.1f}s")


class TestMinimisedMiningSafety(unittest.TestCase):
    """A frozen console must never stall mining."""

    def test_log_never_blocks_when_console_frozen(self):
        import threading
        from shamecoin.log import NonBlockingLog
        frozen = threading.Event()
        log = NonBlockingLog(writer=lambda m: frozen.wait(), maxsize=50)   # console stuck
        t0 = time.time()
        for i in range(5000):
            log(f"[miner] status line {i}")
        self.assertLess(time.time() - t0, 1.0)          # callers were never held up
        self.assertGreater(log.dropped, 0)
        frozen.set()

    def test_windows_helpers_safe_everywhere(self):
        from shamecoin import winkeep
        r = winkeep.harden_console_process()
        self.assertIn("quickedit_off", r)
        winkeep.keep_awake(True)
        winkeep.keep_awake(False)
        if not winkeep.IS_WINDOWS:
            self.assertEqual(r, {"quickedit_off": False, "throttling_off": False})

    def test_throttling_struct_layout(self):
        import ctypes
        from shamecoin.winkeep import _PowerThrottlingState
        self.assertEqual(ctypes.sizeof(_PowerThrottlingState), 3 * ctypes.sizeof(ctypes.c_ulong))


def _build_c_kernel():
    """Compile shamehash.cl as plain C (needs gcc/cc). Returns the .so path or None."""
    import shutil
    import subprocess
    cc = shutil.which("gcc") or shutil.which("cc") or shutil.which("clang")
    if not cc:
        return None
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(tempfile.gettempdir(), "shamehash_cl_ref.so")
    r = subprocess.run([cc, "-O2", "-shared", "-fPIC", "-o", out,
                        os.path.join(here, "cl_host_shim.c")], capture_output=True)
    return out if r.returncode == 0 else None


C_KERNEL = None if sys.platform.startswith("win") else _build_c_kernel()


class FakeEngine:
    """Stand-in GPU: optional corruption, fixed time per batch, never finds blocks."""

    def __init__(self, inner=None, corrupt=False, delay=0.0, batch=64):
        self.inner, self.corrupt, self.delay, self.batch = inner, corrupt, delay, batch
        self.name = "fake GPU"
        self.calls = 0

    def set_work(self, prefix, target):
        if self.inner:
            self.inner.set_work(prefix, target)

    def run(self, nonce_start, count=None, store=False):
        self.calls += 1
        if self.delay:
            time.sleep(self.delay)
        if not self.inner:
            return [], None
        found, hashes = self.inner.run(nonce_start, count, store)
        if self.corrupt and hashes:
            hashes[0] = bytes([hashes[0][0] ^ 1]) + hashes[0][1:]
        return found, hashes


class TestGpu(unittest.TestCase):
    @unittest.skipUnless(C_KERNEL, "needs a C compiler")
    def test_kernel_bit_identical_to_python(self):
        from shamecoin.gpu import CReferenceEngine
        eng = CReferenceEngine(C_KERNEL, batch=32)
        import random as _r
        rnd = _r.Random(11)
        for start in (0, 0xFFFFFFFF - 5, (1 << 64) - 10, rnd.getrandbits(63)):
            prefix = bytes(rnd.getrandbits(8) for _ in range(116))
            eng.set_work(prefix, (1 << 256) - 1)
            _, hashes = eng.run(start, 12, store=True)
            for i in range(12):
                n = (start + i) & 0xFFFFFFFFFFFFFFFF
                self.assertEqual(hashes[i], shamehash(prefix + n.to_bytes(8, "little")))

    @unittest.skipUnless(C_KERNEL, "needs a C compiler")
    def test_target_check_exact(self):
        from shamecoin.gpu import CReferenceEngine
        eng = CReferenceEngine(C_KERNEL, batch=48)
        prefix = bytes(range(116))
        eng.set_work(prefix, (1 << 256) - 1)
        _, hashes = eng.run(500, store=True)
        vals = sorted(int.from_bytes(h, "big") for h in hashes)
        for target in (vals[0] - 1, vals[0], vals[5]):
            eng.set_work(prefix, target)
            found, _ = eng.run(500)
            expect = [500 + i for i, h in enumerate(hashes) if int.from_bytes(h, "big") <= target]
            self.assertEqual(sorted(found), expect)

    @unittest.skipUnless(C_KERNEL, "needs a C compiler")
    def test_self_test_refuses_a_bad_gpu(self):
        from shamecoin.gpu import CReferenceEngine, GpuMiner, self_test
        good = CReferenceEngine(C_KERNEL, batch=16)
        self.assertTrue(self_test(good)[0])
        bad = FakeEngine(CReferenceEngine(C_KERNEL, batch=16), corrupt=True)
        ok, msg = self_test(bad)
        self.assertFalse(ok)
        self.assertIn("refused", msg)
        bad.calls = 0
        m = GpuMiner("http://127.0.0.1:1", Wallet.create().address, engine=bad, log=lambda *_: None,
                     thermal_reader=lambda: None)
        self.assertEqual(m.run(), 0)
        self.assertEqual(m.state, "refused")
        self.assertEqual(bad.calls, 1)              # only the self-test ran - no mining

    def test_not_detected_means_no_mining(self):
        from shamecoin import gpu
        from shamecoin.miner import MinerController
        rep = gpu.detect()
        if rep["ok"]:
            self.skipTest("a real GPU is present")
        self.assertTrue(rep["reason"])
        mc = MinerController("http://127.0.0.1:1", log=lambda *_: None)
        with self.assertRaises(RuntimeError):
            mc.start(Wallet.create().address)
        self.assertFalse(mc.running)

    def test_gpu_only_no_cpu_miner(self):
        import socket
        import urllib.error
        import urllib.request
        from shamecoin import miner as miner_mod
        from shamecoin.node import Node
        self.assertFalse(hasattr(miner_mod, "Miner"))              # CPU miner removed
        self.assertFalse(hasattr(miner_mod, "_worker"))
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for gone in ("3_START_MINER.bat", "7_START_NODE_AND_MINE.bat"):
            self.assertFalse(os.path.exists(os.path.join(root, gone)))
        s_ = socket.socket(); s_.bind(("127.0.0.1", 0)); port = s_.getsockname()[1]; s_.close()
        d = tempfile.mkdtemp()
        node = Node(d, NET, "127.0.0.1", port, log=lambda *_: None)
        node.start(block=False)
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/miner/start",
                                         data=b'{"device": "cpu", "address": "%s"}' % Wallet.create().address.encode(),
                                         headers={"Content-Type": "application/json"})
            with self.assertRaises(urllib.error.HTTPError) as cm:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(cm.exception.code, 400)
            self.assertIn(b"GPU only", cm.exception.read())
            self.assertFalse(node.miner.running)
        finally:
            node.stop()
            shutil.rmtree(d)

    def test_nvidia_smi_parsing(self):
        from shamecoin.gpu import parse_nvsmi
        g = parse_nvsmi("NVIDIA GeForce RTX 3050 6GB Laptop GPU, 71, 85, 52.30, 6144, 621.40\n")
        self.assertEqual(g[0]["name"], "NVIDIA GeForce RTX 3050 6GB Laptop GPU")
        self.assertEqual((g[0]["temp_c"], g[0]["util_pct"], g[0]["driver"]), (71.0, 85.0, "621.40"))
        self.assertIsNone(parse_nvsmi("X, [N/A], [N/A], [N/A], 4096, 500\n")[0]["temp_c"])

    def test_thermal_guard(self):
        from shamecoin.gpu import THERMAL_EMERGENCY_C, THERMAL_LIMIT_C, THERMAL_RESUME_C, ThermalGuard
        self.assertEqual((THERMAL_LIMIT_C, THERMAL_RESUME_C, THERMAL_EMERGENCY_C), (90, 87, 93))
        temps = iter([89, 90, 91, 92, 94, 88, 87] + [86] * 12)
        g = ThermalGuard(85, reader=lambda: [{"temp_c": next(temps)}])
        g.update(); self.assertEqual((g.effective, g.paused), (85, False))     # 89°C: full 85%
        g.update(); self.assertEqual(g.effective, 75)                           # 90°C: reduce
        g.update(); g.update(); self.assertEqual(g.effective, 55)               # 91, 92°C
        g.update(); self.assertTrue(g.paused)                                   # 94°C emergency
        g.update(); self.assertTrue(g.paused)                                   # 88°C still hot
        g.update(); self.assertFalse(g.paused)                                  # 87°C resume
        for _ in range(12):
            g.update()
        self.assertEqual(g.effective, 85)                                       # back to 85%
        g2 = ThermalGuard(85, reader=lambda: None)                              # no sensor
        g2.update(); self.assertEqual((g2.effective, g2.paused), (85, False))

    def test_intensity_duty_cycle(self):
        from shamecoin.gpu import GpuMiner

        def run_for(intensity):
            eng = FakeEngine(delay=0.05)           # 50 ms batches: well above Windows' ~16 ms timer step
            m = GpuMiner("http://127.0.0.1:1", Wallet.create().address, intensity, engine=eng,
                         log=lambda *_: None, thermal_reader=lambda: None)
            m.block_stub = True
            from shamecoin.core import Block as _B
            blk = _B(1, "00" * 32, 0, 1, [Transaction("", m.address, 0, 0, 1)])
            import shamecoin.gpu as G
            orig = G.http_json
            G.http_json = lambda url, *a, **k: blk.to_dict() if "template" in url else {"tip": "00" * 32}
            try:
                t = __import__("threading").Thread(target=m._loop)
                t.start(); time.sleep(2.5); m.stop(); t.join()
            finally:
                G.http_json = orig
            return eng.calls
        from shamecoin.gpu import DEFAULT_INTENSITY
        self.assertEqual(DEFAULT_INTENSITY, 100)                           # flat out by default
        default_miner = GpuMiner("http://127.0.0.1:1", Wallet.create().address, engine=FakeEngine(),
                                 log=lambda *_: None)
        self.assertEqual((default_miner.intensity, default_miner.guard.effective), (100, 100))
        full, eighty_five, half = run_for(100), run_for(85), run_for(50)
        self.assertAlmostEqual(eighty_five / full, 0.85, delta=0.12)
        self.assertAlmostEqual(half / full, 0.50, delta=0.12)

    @unittest.skipUnless(C_KERNEL, "needs a C compiler")
    def test_gpu_miner_mines_real_blocks_on_a_node(self):
        import socket
        from shamecoin.gpu import CReferenceEngine
        from shamecoin.node import Node
        s_ = socket.socket(); s_.bind(("127.0.0.1", 0)); port = s_.getsockname()[1]; s_.close()
        d = tempfile.mkdtemp()
        node = Node(d, NET, "127.0.0.1", port, log=lambda *_: None)
        node.start(block=False)
        try:
            addr = Wallet.create().address
            node.miner.start(addr, intensity=100,
                             engine=CReferenceEngine(C_KERNEL, batch=32))
            t0 = time.time()
            while node.chain.height < 3 and time.time() - t0 < 60:
                time.sleep(0.2)
            st = node.miner.status()
            node.miner.stop()
            self.assertGreaterEqual(node.chain.height, 3)
            self.assertEqual(st["device_type"], "gpu")
            self.assertGreaterEqual(st["found"], 3)
            self.assertEqual(node.chain.block_at(1).txs[0].to, addr)
        finally:
            node.stop()
            shutil.rmtree(d)


class TestDeveloperLock(unittest.TestCase):
    ADDR = "Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS"

    def test_address_is_locked_in(self):
        self.assertEqual(params.GENESIS_DEVELOPER_ADDRESS, self.ADDR)
        self.assertTrue(crypto.is_valid_address(self.ADDR))
        g = make_genesis(params.MAINNET)
        self.assertEqual(g.txs[0].to, self.ADDR)                 # genesis pays the developer
        self.assertEqual(g.hash, params.MAINNET_GENESIS_HASH)    # checkpoint matches

    def test_setter_removed(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.assertFalse(os.path.exists(os.path.join(root, "0_SET_DEVELOPER_ADDRESS.bat")))
        with open(os.path.join(root, "shame.py"), encoding="utf-8") as f:
            self.assertNotIn("set-dev-address", f.read())

    def test_edited_address_refuses_to_run_mainnet(self):
        from shamecoin.chain import TamperedCopyError
        d = tempfile.mkdtemp()
        old = params.GENESIS_DEVELOPER_ADDRESS
        try:
            params.GENESIS_DEVELOPER_ADDRESS = Wallet.create().address    # someone edits the address
            with self.assertRaises(TamperedCopyError):
                Blockchain(d, "mainnet")
            other = make_genesis(params.MAINNET)
            self.assertNotEqual(other.hash, params.MAINNET_GENESIS_HASH)   # different network
        finally:
            params.GENESIS_DEVELOPER_ADDRESS = old
            shutil.rmtree(d)
        Blockchain(tempfile.mkdtemp(), "mainnet")                # official copy runs

    def test_release_sign_and_verify(self):
        from shamecoin import release
        root = tempfile.mkdtemp()
        old = params.DEVELOPER_ADDRESS
        try:
            for rel, txt in (("a.py", "print(1)"), ("sub/b.txt", "hello")):
                os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
                with open(os.path.join(root, rel), "w") as f:
                    f.write(txt)
            dev = Wallet.create()
            with self.assertRaises(PermissionError):              # not the developer wallet
                release.sign(root, dev)
            params.DEVELOPER_ADDRESS = dev.address                # stand-in for Bruce's key in this test
            release.sign(root, dev)
            r = release.verify(root)
            self.assertTrue(r["files_ok"] and r["signature_ok"], r)
            with open(os.path.join(root, "a.py"), "w") as f:      # tamper with a file
                f.write("print(2)")
            with open(os.path.join(root, "evil.py"), "w") as f:
                f.write("x")
            r = release.verify(root)
            self.assertFalse(r["files_ok"])
            self.assertIn("MODIFIED a.py", r["problems"])
            self.assertIn("EXTRA    evil.py", r["extras"])             # listed, not tampering
            os.remove(os.path.join(root, "a.py"))
            self.assertIn("MISSING  a.py", release.verify(root)["problems"])
            params.DEVELOPER_ADDRESS = Wallet.create().address    # signature from someone else
            self.assertFalse(release.verify(root)["signature_ok"])
        finally:
            params.DEVELOPER_ADDRESS = old
            shutil.rmtree(root)


class TestPublicPackage(unittest.TestCase):
    def test_package_is_built_even_when_windows_locks_the_old_one(self):
        """Windows: a File Explorer window open in dist\\public, or OneDrive syncing it, stops the old
        folder and ZIP being deleted. The package must still be built, never crash."""
        import shutil as sh
        import zipfile
        from shamecoin import release
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        out = tempfile.mkdtemp()
        self.addCleanup(sh.rmtree, out, True)
        f1, z1, r1 = release.build_public_package(root, out, log=lambda *_: None)
        notes = []
        real_rmtree, real_rename, real_replace = sh.rmtree, os.rename, os.replace

        def locked(*a, **k):
            raise PermissionError(5, "Access is denied")
        sh.rmtree = locked
        os.rename = locked
        calls = {"n": 0}

        def replace_locked(src, dst):                   # the old ZIP is locked too
            if dst == z1 and calls["n"] < 10:
                calls["n"] += 1
                raise PermissionError(5, "Access is denied")
            return real_replace(src, dst)
        os.replace = replace_locked
        try:
            import time as _t
            real_sleep = _t.sleep
            _t.sleep = lambda s: None
            try:
                f2, z2, r2 = release.build_public_package(root, out, log=notes.append)
            finally:
                _t.sleep = real_sleep
        finally:
            sh.rmtree, os.rename, os.replace = real_rmtree, real_rename, real_replace
        self.assertNotEqual(f2, f1)                     # built beside the locked folder
        self.assertTrue(r2["files_ok"], r2)
        self.assertNotEqual(z2, z1)
        self.assertIn("SHAMECOIN/shame.py", zipfile.ZipFile(z2).namelist())
        self.assertTrue(any("in use" in n for n in notes))
        # when nothing is locked, the old folder is simply replaced
        f3, z3, r3 = release.build_public_package(root, out, log=lambda *_: None)
        self.assertEqual((f3, z3), (f1, z1))
        self.assertTrue(r3["files_ok"])

    def test_public_package_contents_and_signature(self):
        import zipfile
        from shamecoin import release
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        out = tempfile.mkdtemp()
        old = params.DEVELOPER_ADDRESS
        try:
            folder, zp, r = release.build_public_package(root, out)
            self.assertTrue(r["files_ok"], r)
            self.assertFalse(r["signed"])
            names = zipfile.ZipFile(zp).namelist()
            for must in ("SHAMECOIN/shame.py", "SHAMECOIN/shamecoin/params.py", "SHAMECOIN/README.md",
                         "SHAMECOIN/LICENSE", "SHAMECOIN/CHECKSUMS.txt", "SHAMECOIN/VERIFY_RELEASE.bat",
                         "SHAMECOIN/shamecoin/shamehash.cl", "SHAMECOIN/requirements.txt"):
                self.assertIn(must, names)
            for never in ("tests/", ".github/", "SIGN_RELEASE", "MAKE_PUBLIC", "wallets/",
                          "settings.json", "data/", "__pycache__", "dist/"):
                self.assertFalse(any(never in n for n in names), never)
            folder, zp, r = release.build_public_package(root, out, github=True)
            self.assertTrue(r["files_ok"], r)
            names = zipfile.ZipFile(zp).namelist()
            for must in ("SHAMECOIN/.gitignore", "SHAMECOIN/.gitattributes",
                         "SHAMECOIN/.github/workflows/verify.yml", "SHAMECOIN/shame.py"):
                self.assertIn(must, names)
            self.assertNotIn("SHAMECOIN/.github/workflows/tests.yml", names)
            self.assertFalse(any(n.startswith("SHAMECOIN/tests/") or "packaging/" in n for n in names))
            with open(os.path.join(folder, "README.md"), encoding="utf-8") as f:
                readme = f.read()
            for gone in ("DEV-ONLY", "PUBLIC-ONLY", "SIGN_RELEASE_BRUCE_ONLY", "Uploading to GitHub (Bruce)",
                         "Before sharing (Bruce only)", "RUN_TESTS.bat", "tests/test_shamecoin.py"):
                self.assertNotIn(gone, readme)
            for kept in ("Tested by the developer on **Ubuntu 24.04.5 LTS**", "VERIFY_RELEASE.bat",
                         "Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS", "## 13. Before going public", "Installing on Linux"):
                self.assertIn(kept, readme)
            dev = Wallet.create()                         # stand-in for Bruce's key in this test
            params.DEVELOPER_ADDRESS = dev.address
            folder, zp, r = release.build_public_package(root, out, dev)
            self.assertTrue(r["files_ok"] and r["signature_ok"], r)
            self.assertIn("SHAMECOIN/RELEASE_SIGNATURE.json", zipfile.ZipFile(zp).namelist())
        finally:
            params.DEVELOPER_ADDRESS = old
            shutil.rmtree(out)


class TestConnectedNodes(unittest.TestCase):
    def test_tracking_counting_and_files(self):
        import json
        from shamecoin import peers as P
        d = tempfile.mkdtemp()
        try:
            t = P.PeerTracker(d, log=lambda *_: None)
            self.assertEqual(P.PeerTracker(d).node_id, t.node_id)          # ID is kept
            t.outbound_ok("http://a:19420", {"node_id": "aaaaaaaaaaaaaaaa", "height": 5,
                                             "version": "1.7.5"})
            t.inbound_seen({"X-Shame-Node-Id": "aaaaaaaaaaaaaaaa", "X-Shame-Height": "6"}, "1.2.3.4")
            t.inbound_seen({"X-Shame-Node-Id": "bbbbbbbbbbbbbbbb", "X-Shame-Node-Url": "http://b:19420",
                            "X-Shame-Height": "4"}, "5.6.7.8")
            t.inbound_seen({"X-Shame-Node-Id": t.node_id}, "127.0.0.1")    # ourselves: ignored
            t.inbound_seen({"X-Shame-Node-Id": "<script>"}, "9.9.9.9")      # junk: ignored
            t.inbound_seen({}, "9.9.9.8")                                    # dashboard/browser
            rows = t.connected()
            self.assertEqual(len(rows), 2)                                   # a counted once
            a = [r for r in rows if r["node_id"] == "aaaaaaaaaaaaaaaa"][0]
            self.assertEqual((a["direction"], a["height"]), ("both", 6))
            hidden = t.snapshot(set(), show_ips=False)
            self.assertTrue(all(r["ip"] == "" for r in hidden["connected"]))
            snap = t.write_files({"http://a:19420"}, "regtest")
            self.assertEqual(snap["connected_count"], 2)
            with open(os.path.join(d, "connected_nodes.json")) as f:
                self.assertEqual(json.load(f)["connected_count"], 2)
            with open(os.path.join(d, "connected_nodes.txt")) as f:
                self.assertIn("Connected nodes : 2", f.read())
            later = time.time() + P.CONNECTED_WINDOW + 5                  # nobody heard from
            self.assertEqual(t.connected(now=later), [])
        finally:
            shutil.rmtree(d)

    def test_same_clock_tick_keeps_the_newer_height(self):
        """Windows' clock moves only every ~15 ms, so both contacts can get the same time."""
        from shamecoin import peers as P
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        real = time.time
        frozen = real()
        time.time = lambda: frozen
        try:
            t = P.PeerTracker(d, log=lambda *_: None)
            t.outbound_ok("http://a:19420", {"node_id": "aaaaaaaaaaaaaaaa", "height": 5, "version": "x"})
            t.inbound_seen({"X-Shame-Node-Id": "aaaaaaaaaaaaaaaa", "X-Shame-Height": "6"}, "1.2.3.4")
            a = [r for r in t.connected() if r["node_id"] == "aaaaaaaaaaaaaaaa"][0]
        finally:
            time.time = real
        self.assertEqual((a["direction"], a["height"]), ("both", 6))

    def test_two_live_nodes_see_each_other(self):
        import socket
        from shamecoin.node import Node
        ports = []
        for _ in range(2):
            s_ = socket.socket(); s_.bind(("127.0.0.1", 0)); ports.append(s_.getsockname()[1]); s_.close()
        da, db = tempfile.mkdtemp(), tempfile.mkdtemp()
        a = Node(da, NET, "127.0.0.1", ports[0], log=lambda *_: None)
        b = Node(db, NET, "127.0.0.1", ports[1], peers=[f"http://127.0.0.1:{ports[0]}"],
                 log=lambda *_: None)
        a.start(block=False); b.start(block=False)
        try:
            t0 = time.time()
            while time.time() - t0 < 30 and not (a.info()["connected_nodes"] == 1
                                                 and b.info()["connected_nodes"] == 1):
                time.sleep(0.5)
            self.assertEqual(a.info()["connected_nodes"], 1)
            self.assertEqual(b.info()["connected_nodes"], 1)
            self.assertEqual(a.tracker.connected()[0]["node_id"], b.tracker.node_id)
            self.assertTrue(os.path.isfile(os.path.join(da, "connected_nodes.txt")))
        finally:
            a.stop(); b.stop()
            shutil.rmtree(da); shutil.rmtree(db)


class TestDeveloperFee(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.chain = Blockchain(self.dir, NET)
        self.miner = Wallet.create()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_network_fees_saved_and_paid_hourly(self):
        n = params.DEV_FEE_INTERVAL
        self._mine_to(params.COINBASE_MATURITY + 1)
        tx = Transaction(self.miner.public_key.hex(), params.DEVELOPER_ADDRESS, params.COIN,
                         7_000, 0).sign(self.miner.private_key, NET)
        self.chain.add_tx(tx)
        ts = params.GENESIS_TIMESTAMP + 60 * (self.chain.height + 1)
        tpl = self.chain.block_template(self.miner.address)
        self.assertEqual(sum(1 for t in tpl.txs if t.is_coinbase), 1)    # no payout in this block
        self.assertEqual(tpl.txs[0].amount, params.BLOCK_REWARD)          # miner gets no tx fee
        greedy = mine(self.chain, self.miner.address, ts=ts)
        greedy.txs[0].amount += 7_000                                     # miner tries to keep the fee
        with self.assertRaises(ValidationError):
            self.chain.add_block(self._solve(greedy))
        early = mine(self.chain, self.miner.address, ts=ts)
        early.txs.insert(1, Transaction("", params.DEVELOPER_ADDRESS, 7_000, 0, early.height, "early"))
        with self.assertRaises(ValidationError):                          # paid before the hour: invalid
            self.chain.add_block(self._solve(early))
        self.assertTrue(self.chain.add_block(mine(self.chain, self.miner.address, ts=ts)))
        self.assertEqual(self.chain.state.pending_fees, 7_000)
        self._mine_to(n - 1)
        self.assertEqual(self.chain.state.pending_fees, 7_000)            # still saved up
        short = mine(self.chain, self.miner.address, ts=params.GENESIS_TIMESTAMP + 60 * n)
        short.txs[1].amount = params.DEV_FEE                              # payout without the saved fees
        with self.assertRaises(ValidationError):
            self.chain.add_block(self._solve(short))
        self._mine_to(n)
        pay = self.chain.block_at(n).txs[1]
        self.assertEqual(pay.to, params.DEVELOPER_ADDRESS)
        self.assertEqual(pay.amount, params.DEV_FEE + 7_000)              # dev fee + network fees together
        self.assertEqual(self.chain.state.pending_fees, 0)                # reset after the payout

    def test_saved_fees_survive_a_restart(self):
        self._mine_to(params.COINBASE_MATURITY + 1)
        tx = Transaction(self.miner.public_key.hex(), params.DEVELOPER_ADDRESS, params.COIN,
                         9_000, 0).sign(self.miner.private_key, NET)
        self.chain.add_tx(tx)
        self._mine_to(self.chain.height + 1)
        again = Blockchain(self.dir, NET)                                 # rebuilt from the block file
        self.assertEqual(again.state.pending_fees, 9_000)

    def test_schedule(self):
        self.assertTrue(crypto.is_valid_address(params.DEVELOPER_ADDRESS))
        self.assertEqual(params.DEV_FEE, 19_050 * params.COIN)
        n = params.DEV_FEE_INTERVAL
        self.assertEqual(n * params.TARGET_BLOCK_TIME, 3600)            # 19,050 SHAME per hour
        self.assertEqual(params.dev_fee(n - 1), 0)
        self.assertEqual(params.dev_fee(n), 19_050 * params.COIN)
        self.assertEqual(params.dev_fee(2 * n), 19_050 * params.COIN)
        self.assertTrue(params.is_fee_payout_height(n))
        self.assertFalse(params.is_fee_payout_height(n + 1))
        self.assertFalse(params.is_fee_payout_height(0))
        self.assertEqual(params.dev_fee(0), 0)
        self.assertEqual(params.dev_fee(params.LAST_REWARD_HEIGHT // n * n + n), 0)

    def _mine_to(self, height):
        while self.chain.height < height:
            ts = params.GENESIS_TIMESTAMP + 60 * (self.chain.height + 1)   # real 60 s spacing
            self.assertTrue(self.chain.add_block(mine(self.chain, self.miner.address, ts=ts)))

    def test_paid_every_interval_and_supply_unchanged(self):
        n = params.DEV_FEE_INTERVAL
        self._mine_to(2 * n + params.COINBASE_MATURITY)
        s = self.chain.state
        dev = params.DEVELOPER_ADDRESS
        self.assertEqual(s.balance(dev), 2 * params.DEV_FEE)          # blocks n and 2n
        bn = self.chain.block_at(n)
        self.assertEqual(bn.txs[0].amount, params.BLOCK_REWARD - params.DEV_FEE)
        self.assertEqual(bn.txs[1].to, dev)
        self.assertEqual(self.chain.block_at(n + 1).txs[0].amount, params.BLOCK_REWARD)
        mined = s.balance(self.miner.address) + s.immature_balance(self.miner.address)
        self.assertEqual(mined + s.balance(dev), s.supply)              # nothing created from thin air
        self.assertEqual(s.supply, self.chain.height * params.BLOCK_REWARD)

    def _solve(self, b):
        b.merkle = Block(0, "00" * 32, 0, 0, b.txs).merkle
        b._hash = None
        while int(b.hash, 16) > b.target:
            b.nonce += 1
            b._hash = None
        return b

    def test_cannot_skip_or_redirect_fee(self):
        self._mine_to(params.DEV_FEE_INTERVAL - 1)
        ts = params.GENESIS_TIMESTAMP + 60 * params.DEV_FEE_INTERVAL
        skip = mine(self.chain, self.miner.address, ts=ts)
        skip.txs = [skip.txs[0]]
        skip.txs[0].amount = params.BLOCK_REWARD                         # miner keeps it all
        with self.assertRaises(ValidationError):
            self.chain.add_block(self._solve(skip))
        skip.txs[0].amount = params.BLOCK_REWARD - params.DEV_FEE        # fee just dropped
        with self.assertRaises(ValidationError):
            self.chain.add_block(self._solve(skip))
        steal = mine(self.chain, self.miner.address, ts=ts)
        steal.txs[1].to = self.miner.address                             # fee sent to miner
        with self.assertRaises(ValidationError):
            self.chain.add_block(self._solve(steal))
        good = mine(self.chain, self.miner.address, ts=ts)
        self.assertTrue(self.chain.add_block(good))


if __name__ == "__main__":
    unittest.main()


# ============================================================================ mining pool
def _free_port():
    import socket
    s_ = socket.socket()
    s_.bind(("127.0.0.1", 0))
    p = s_.getsockname()[1]
    s_.close()
    return p


class _LockedEngine:
    """Lets several in-process test miners share the C reference kernel one at a time
    (real miners each run as their own program on their own GPU)."""
    LOCK = threading.Lock()

    def __init__(self, inner):
        self.inner, self.batch, self.name, self.work = inner, inner.batch, inner.name, None

    def set_work(self, prefix, target):
        self.work = (prefix, target)

    def run(self, nonce_start, count=None, store=False):
        with self.LOCK:
            self.inner.set_work(*self.work)
            return self.inner.run(nonce_start, count, store)


class TestPool(unittest.TestCase):
    def test_pplns_split_fee_and_rounding(self):
        from shamecoin.pool import PoolLedger
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        L = PoolLedger(os.path.join(d, "s.json"), fee_percent=1.0, pplns_factor=2.0)
        a, b, c = (Wallet.create().address for _ in range(3))
        L.add_share(c, 1000, net_diff=100)          # old: falls outside the window of 200
        for _ in range(3):
            L.add_share(a, 50, net_diff=100)        # 150
        L.add_share(b, 50, net_diff=100)            # 50 -> window full: a 150, b 50
        self.assertEqual(L.window_weights(100), {b: 50, a: 150})
        rec = L.credit_block(10, "ab" * 32, 1_000_001, net_diff=100, finder=b)
        fee = 1_000_001 // 100
        self.assertEqual(rec["credits"][a], (1_000_001 - fee) * 150 // 200)
        self.assertEqual(rec["credits"][b], (1_000_001 - fee) * 50 // 200)
        self.assertNotIn(c, rec["credits"])
        self.assertEqual(sum(rec["credits"].values()) + rec["pool_kept"], 1_000_001)   # nothing lost
        self.assertGreaterEqual(rec["pool_kept"], fee)
        self.assertEqual(L.balances, {})                                     # not until mature
        self.assertEqual(L.immature_of(a), rec["credits"][a])
        L.mature(rec)
        self.assertEqual(L.balances[a], rec["credits"][a])
        self.assertEqual(L.immature_of(a), 0)
        rec2 = L.credit_block(11, "cd" * 32, 500, net_diff=100, finder=a)
        L.orphan(rec2)                                                       # orphaned: no credit
        self.assertEqual(L.balances[a], rec["credits"][a])
        self.assertEqual(L.totals["blocks_orphaned"], 1)
        with self.assertRaises(ValueError):
            PoolLedger(os.path.join(d, "x.json"), fee_percent=150)

    def test_ledger_survives_restart(self):
        from shamecoin.pool import PoolLedger
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, "s.json")
        a = Wallet.create().address
        L = PoolLedger(p)
        L.add_share(a, 7, 10)
        rec = L.credit_block(5, "ef" * 32, 10_000, 10, a)
        L.mature(rec)
        L.record_payment(a, 4_000, params.MIN_FEE, "11" * 32)
        L.credit_block(6, "12" * 32, 20_000, 10, a)
        again = PoolLedger(p)
        self.assertEqual(again.balances, L.balances)
        self.assertEqual(len(again.pending), 1)
        self.assertEqual(again.paid[a], 4_000)
        self.assertEqual(again.share_sum, 7)
        self.assertEqual(again.totals["tx_fees_spent"], params.MIN_FEE)

    def test_vardiff_moves_toward_target_rate(self):
        from shamecoin.pool import Pool, Session
        pool = Pool.__new__(Pool)
        pool.cfg = {"share_seconds": 10.0}
        pool.net_diff = 10**9
        sent = []
        pool._send_job = lambda s, clean=False: sent.append(s.diff)
        s = Session.__new__(Session)
        s.diff, s.last_retarget, s.shares_since_retarget = 1000, 0.0, 40
        pool._retarget(s, 10.0)                       # 40 shares in 10 s: far too fast -> x4 cap
        self.assertEqual(s.diff, 4000)
        s.last_retarget, s.shares_since_retarget = 100.0, 0
        pool._retarget(s, 140.0)                      # no shares for 40 s -> halve
        self.assertEqual(s.diff, 2000)
        s.last_retarget, s.shares_since_retarget = 200.0, 3
        pool._retarget(s, 231.0)                      # ~1 share / 10 s: on target, unchanged
        self.assertEqual(s.diff, 2000)
        pool.net_diff = 1500
        s.last_retarget, s.shares_since_retarget = 300.0, 100
        pool._retarget(s, 310.0)                      # never harder than the network
        self.assertEqual(s.diff, 1500)
        self.assertEqual(sent, [4000, 2000, 1500])

    def test_miner_finds_the_pool_on_this_pc(self):
        """A pool miner on the pool's own PC must connect to 127.0.0.1, not the public IP (routers
        usually can't loop back to their own public address)."""
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "shame_cli", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "shame.py"))
        cli = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cli)
        node, pool, pw, port = self._start(public_stratum="stratum+tcp://118.82.234.81:3333")
        url = cli.local_pool_url(pool.cfg["stats_port"])
        self.assertEqual(url, f"stratum+tcp://127.0.0.1:{pool.cfg['port']}")
        pool.stop()
        self.assertEqual(cli.local_pool_url(pool.cfg["stats_port"]), "")      # no pool here: fall back

    def test_stratum_url_parsing(self):
        from shamecoin.gpu import parse_stratum_url
        self.assertEqual(parse_stratum_url("stratum+tcp://118.82.234.81:3333"), ("118.82.234.81", 3333))
        self.assertEqual(parse_stratum_url("pool.example.org:4444"), ("pool.example.org", 4444))
        with self.assertRaises(ValueError):
            parse_stratum_url("stratum+tcp://nohostport")

    def _start(self, **kw):
        from shamecoin.node import Node
        from shamecoin.pool import Pool
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        port = _free_port()
        node = Node(os.path.join(d, "n"), NET, "127.0.0.1", port, log=lambda *_: None)
        node.start(block=False)
        self.addCleanup(node.stop)
        pw = Wallet.create()
        opts = dict(node_url=f"http://127.0.0.1:{port}", data_dir=os.path.join(d, "p"), host="127.0.0.1",
                    port=0, stats_port=0, fee_percent=1, min_payout=params.COIN, payout_interval=1,
                    start_diff=1, accounting_seconds=0.5, max_submits_per_second=100_000,
                    log=lambda *_: None)
        opts.update(kw)
        pool = Pool(pw, **opts)
        pool.start(block=False)
        self.addCleanup(pool.stop)
        return node, pool, pw, port

    def test_stratum_rejects_bad_input(self):
        import socket
        from shamecoin.shamehash import shamehash
        node, pool, pw, port = self._start(start_diff=16)
        s_ = socket.create_connection(("127.0.0.1", pool.cfg["port"]), timeout=10)
        f = s_.makefile("rb")

        def call(mid, method, prm):
            s_.sendall((json.dumps({"id": mid, "method": method, "params": prm}) + "\n").encode())
            while True:
                m = json.loads(f.readline())
                if m.get("id") == mid:
                    return m
                if m.get("method") == "mining.notify":
                    jobs.append(m["params"])
                if m.get("method") == "mining.set_target":
                    targets.append(int(m["params"][0], 16))
        jobs, targets = [], []
        self.assertEqual(call(1, "mining.authorize", ["x", "x"])["error"][0], 25)      # subscribe first
        sub = call(2, "mining.subscribe", ["test"])["result"]
        ex = int(sub["extranonce"], 16)
        self.assertEqual(sub["protocol"], "shamehash-stratum/1")
        self.assertFalse(call(3, "mining.authorize", ["not-an-address.rig", "x"])["result"])
        addr = Wallet.create().address
        self.assertTrue(call(4, "mining.authorize", [f"{addr}.rig1", "x"])["result"])
        while not jobs:
            m = json.loads(f.readline())
            if m.get("method") == "mining.notify":
                jobs.append(m["params"])
            elif m.get("method") == "mining.set_target":
                targets.append(int(m["params"][0], 16))
        jid, prefix = jobs[-1][0], bytes.fromhex(jobs[-1][1])
        share_t = targets[-1]
        good = bad = None
        n = ex << 48
        tries = 0
        while (good is None or bad is None) and tries < 400:  # find one passing and one failing nonce
            tries += 1
            h = int.from_bytes(shamehash(prefix + n.to_bytes(8, "little")), "big")
            if h <= share_t and good is None:
                good = n
            elif h > share_t and bad is None:
                bad = n
            n += 1
        self.assertIsNotNone(good)
        self.assertIsNotNone(bad)
        login = f"{addr}.rig1"
        self.assertEqual(call(5, "mining.submit", [login, "nojob", format(good, "016x")])["error"][0], 21)
        self.assertEqual(call(6, "mining.submit", [login, jid, "zz"])["error"][0], 20)
        other = ((ex ^ 1) << 48) | 5
        self.assertEqual(call(7, "mining.submit", [login, jid, format(other, "016x")])["error"][0], 20)
        self.assertEqual(call(8, "mining.submit", [login, jid, format(bad, "016x")])["error"][0], 23)
        self.assertEqual(call(9, "mining.submit", [f"{Wallet.create().address}.x", jid,
                                                   format(good, "016x")])["error"][0], 24)
        r = call(10, "mining.submit", [login, jid, format(good, "016x")])
        if r["error"] and r["error"][0] == 21:           # the share happened to solve a block: new job
            return
        self.assertTrue(r["result"])
        # resubmitting: duplicate (22), or stale (21) when that share also solved a regtest block
        self.assertIn(call(11, "mining.submit", [login, jid, format(good, "016x")])["error"][0], (21, 22))
        s_.sendall(b"x" * 5000 + b"\n")                  # over-long line: dropped
        s_.settimeout(5)
        try:
            rest = f.read()
        except OSError:
            rest = b""
        self.assertNotIn(b'"id":12', rest)
        s_.close()

    @unittest.skipUnless(C_KERNEL, "needs a C compiler")
    def test_pool_end_to_end_shares_blocks_and_payouts(self):
        from shamecoin.gpu import CReferenceEngine, PoolGpuMiner
        node, pool, pw, port = self._start()
        wallets = [Wallet.create(), Wallet.create()]
        miners = []
        for i, w in enumerate(wallets):
            m = PoolGpuMiner(f"stratum+tcp://127.0.0.1:{pool.cfg['port']}", w.address, worker=f"rig{i}",
                             engine=_LockedEngine(CReferenceEngine(C_KERNEL, batch=16)),
                             log=lambda *_: None, thermal_reader=lambda: [])
            threading.Thread(target=m.run, daemon=True).start()
            miners.append(m)
            self.addCleanup(m.stop)
        t0 = time.time()
        paid = lambda w: node.chain.state.balance(w.address)
        while time.time() - t0 < 120 and not all(paid(w) > 0 for w in wallets):
            time.sleep(0.5)
        for m in miners:
            m.stop()
        self.assertTrue(all(paid(w) > 0 for w in wallets), "both miners were paid on chain")
        pool.stop()                                     # freeze the books before checking them
        st = pool.stats()["pool"]
        self.assertGreaterEqual(st["blocks_confirmed"], 1)
        self.assertEqual(st["miners"], 2)
        self.assertTrue(all(m.accepted > 0 and m.rejected == 0 for m in miners))
        self.assertEqual(sum(m.rejected_gpu_solutions for m in miners), 0)
        L = pool.ledger
        found = [b for b in L.blocks if b["status"] == "confirmed"]
        for b in found:                                 # pool blocks pay the pool wallet
            self.assertEqual(node.chain.block_at(b["height"]).txs[0].to, pw.address)
        self.assertGreaterEqual(L.totals["pool_fees"], sum(b["reward"] // 100 for b in found))   # 1% per block
        ms = pool.miner_stats(wallets[0].address)
        self.assertGreater(ms["paid"], 0)


def _solve(b):
    """Find a nonce for a regtest block (about two tries)."""
    b.nonce = 0
    while True:
        b._hash = None
        if int(b.hash, 16) <= b.target:
            return b
        b.nonce += 1


class TestPoolMoneySafety(unittest.TestCase):
    def test_payout_round_says_why_it_waits_and_retries(self):
        """A payout round that can't go (node away, last payout still confirming) must say why, and must be
        retried on the next accounting pass rather than waiting a whole new payout interval."""
        from shamecoin.pool import Pool
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        dead = f"http://127.0.0.1:{_free_port()}"
        pool = Pool(Wallet.create(), node_url=dead, data_dir=os.path.join(d, "p"), host="127.0.0.1", port=0,
                    stats_port=0, log=lambda *_: None)
        self.assertEqual(pool.next_payout_at, 0.0)                 # first round runs as soon as it starts
        self.assertEqual(pool.do_payouts(), 0)
        self.assertTrue(pool.payout_blocked)
        self.assertEqual(pool.payout_note, "waiting for the node")
        pool.network = NET
        miner = Wallet.create().address
        pool.ledger.balances[miner] = 5 * params.COIN
        pool.ledger.queue_payouts([{"address": miner, "amount": 5 * params.COIN,
                                    "fee": params.MIN_FEE, "nonce": 0, "txid": "ab" * 32, "tx": {},
                                    "from_height": 0}])
        self.assertEqual(pool.do_payouts(), 0)
        self.assertTrue(pool.payout_blocked)
        self.assertEqual(pool.payout_note, "the pool can't reach its node")
        st = pool.miner_stats(Wallet.create().address)
        self.assertEqual(st["payout_note"], "the pool can't reach its node")
        self.assertEqual(st["next_payout_in"], 0)
        self.assertEqual(st["payout_interval"], 600)
        self.assertEqual(st["confirmations_to_credit"], params.COINBASE_MATURITY + 2)

    """Payouts must survive crashes, lost node mempools and nonce clashes: never twice, never lost."""

    def setUp(self):
        from shamecoin.node import Node
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.port = _free_port()
        self.node = Node(os.path.join(self.d, "n"), NET, "127.0.0.1", self.port, log=lambda *_: None)
        self.node.start(block=False)
        self.addCleanup(self.node.stop)
        self.pw = Wallet.create()
        self.mine_blocks(params.COINBASE_MATURITY + 3, self.pw.address)       # pool wallet has coins

    def mine_blocks(self, n, addr=None):
        for _ in range(n):
            b = self.node.chain.block_template(addr or Wallet.create().address)
            self.assertTrue(self.node.submit_block(_solve(b), relay=False))

    def make_pool(self):
        from shamecoin.pool import Pool
        p = Pool(self.pw, node_url=f"http://127.0.0.1:{self.port}", data_dir=os.path.join(self.d, "pool"),
                 host="127.0.0.1", port=0, stats_port=0, min_payout=params.COIN, log=lambda *_: None)
        p.refresh_job(force=True)
        return p

    def chain_bal(self, addr):
        return self.node.chain.state.balance(addr) + self.node.chain.state.immature_balance(addr)

    def test_crash_before_send_then_restart_pays_exactly_once(self):
        import shamecoin.pool as poolmod
        miner = Wallet.create().address
        p = self.make_pool()
        p.ledger.balances[miner] = 5 * params.COIN
        real = poolmod.http_json

        def down(url, *a, **k):                       # the pool "crashes" as it sends
            if url.endswith("/tx"):
                raise OSError("power cut")
            return real(url, *a, **k)
        poolmod.http_json = down
        try:
            p.do_payouts()
        finally:
            poolmod.http_json = real
        self.assertEqual(len(p.ledger.outbox), 1)
        self.assertNotIn(miner, p.ledger.balances)      # taken off before sending
        p2 = self.make_pool()                            # restart from the saved file
        self.assertEqual(len(p2.ledger.outbox), 1)
        for _ in range(3):
            p2.reconcile_payouts()                       # repeated calls must not pay again
        self.mine_blocks(4)
        self.assertTrue(p2.reconcile_payouts())
        self.assertEqual(self.chain_bal(miner), 5 * params.COIN)
        self.assertEqual(p2.ledger.paid[miner], 5 * params.COIN)
        self.assertEqual(p2.ledger.payments[0]["status"], "confirmed")

    def test_node_loses_mempool_payout_is_resent_once(self):
        miner = Wallet.create().address
        p = self.make_pool()
        p.ledger.balances[miner] = 3 * params.COIN
        self.assertEqual(p.do_payouts(), 1)
        self.node.chain.mempool.clear()                  # node restarted: pending tx gone
        self.mine_blocks(2)
        self.assertFalse(p.reconcile_payouts())          # resent, not yet confirmed
        self.assertEqual(len(self.node.chain.mempool), 1)
        self.mine_blocks(4)
        self.assertTrue(p.reconcile_payouts())
        self.assertEqual(self.chain_bal(miner), 3 * params.COIN)

    def test_nonce_used_by_other_tx_puts_payout_back_then_pays(self):
        import shamecoin.pool as poolmod
        miner = Wallet.create().address
        p = self.make_pool()
        p.ledger.balances[miner] = 2 * params.COIN
        real = poolmod.http_json
        poolmod.http_json = lambda url, *a, **k: (_ for _ in ()).throw(OSError("x")) \
            if url.endswith("/tx") else real(url, *a, **k)
        try:
            p.do_payouts()
        finally:
            poolmod.http_json = real
        nonce = p.ledger.outbox[0]["nonce"]
        other = Transaction(self.pw.public_key.hex(), Wallet.create().address, params.COIN, params.MIN_FEE,
                            nonce, "owner sent by hand")
        other.sign(self.pw.private_key, NET)
        self.node.submit_tx(other, relay=False)
        self.mine_blocks(1)
        p.reconcile_payouts()
        self.assertEqual(p.ledger.outbox, [])
        self.assertEqual(p.ledger.balances[miner], 2 * params.COIN)  # back on balance, not lost
        self.assertEqual(p.ledger.totals["payouts_requeued"], 1)
        self.assertEqual(p.do_payouts(), 1)
        self.mine_blocks(4)
        self.assertTrue(p.reconcile_payouts())
        self.assertEqual(self.chain_bal(miner), 2 * params.COIN)

    def test_unreachable_node_never_orphans_blocks(self):
        p = self.make_pool()
        rec = p.ledger.credit_block(3, "aa" * 32, 100 * params.COIN, 10, Wallet.create().address)
        p.node_height = 500
        p.node = "http://127.0.0.1:1"                    # node down
        p.check_maturity()
        self.assertEqual(len(p.ledger.pending), 1)
        self.assertEqual(p.ledger.totals["blocks_orphaned"], 0)
        p.node = f"http://127.0.0.1:{self.port}"         # node back: block 3 is not ours -> orphaned
        self.mine_blocks(3)
        p.check_maturity()
        self.assertEqual(p.ledger.totals["blocks_orphaned"], 1)
        self.assertIsNone(p.ledger.credit_block(3, "aa" * 32, 1, 10, "x"))   # never counted twice

    def test_damaged_state_file_uses_backup_and_never_starts_from_zero(self):
        from shamecoin.pool import PoolLedger
        path = os.path.join(self.d, "st", "pool_state.json")
        L = PoolLedger(path)
        L.balances["Sabc"] = 7
        L.save()
        L.balances["Sabc"] = 9
        L.save()                                         # .bak now holds 7, main file 9
        with open(path, "w") as f:
            f.write("{broken")
        again = PoolLedger(path)
        self.assertEqual(again.balances["Sabc"], 7)
        self.assertTrue(again.load_problems)
        with open(path + ".bak", "w") as f:
            f.write("also broken")
        with self.assertRaises(RuntimeError):
            PoolLedger(path)


class TestPoolRobustness(unittest.TestCase):
    def test_only_the_miner_coinbase_is_shared(self):
        from shamecoin.pool import Pool, PoolLedger
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = Pool.__new__(Pool)
        p.address, p.net_diff, p.log = params.DEVELOPER_ADDRESS, 10, (lambda *_: None)
        p.ledger = PoolLedger(os.path.join(d, "s.json"))
        p.ledger.add_share("Sminer", 10, 10)
        cb = Transaction("", params.DEVELOPER_ADDRESS, 1000, 0, 120, "block")
        fees = Transaction("", params.DEVELOPER_ADDRESS, 555, 0, 120, "hourly fees")
        b = Block(120, "00" * 32, 0, 1, [cb, fees])
        p._credit(b, "Sminer")
        self.assertEqual(p.ledger.pending[0]["reward"], 1000)

    def test_share_log_stays_small_and_fair(self):
        from shamecoin.pool import PoolLedger, MAX_SHARE_ENTRIES
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        L = PoolLedger(os.path.join(d, "s.json"))
        for i in range(int(MAX_SHARE_ENTRIES * 1.5)):
            L.add_share("Sa" if i % 3 else "Sb", 1, net_diff=10**9)   # a: 2/3 of the work
        self.assertLessEqual(len(L.shares), MAX_SHARE_ENTRIES)
        self.assertEqual(L.share_sum, int(MAX_SHARE_ENTRIES * 1.5))
        w = L.window_weights(40_000)                     # window 80,000: partly in grouped shares
        self.assertAlmostEqual(w["Sa"] / sum(w.values()), 2 / 3, places=2)
        w = L.window_weights(10**9)                      # whole log
        self.assertAlmostEqual(w["Sa"] / sum(w.values()), 2 / 3, places=2)
        L.save()
        self.assertEqual(PoolLedger(L.path).share_sum, L.share_sum)

    def test_idle_miner_gets_easier_work(self):
        from shamecoin.pool import Pool, Session
        p = Pool.__new__(Pool)
        p.cfg, p.lock, p.sessions = {"share_seconds": 10.0}, threading.RLock(), {}
        sent = []
        p._send_job = lambda s, clean=False: sent.append(s.diff)
        s = Session.__new__(Session)
        s.workers, s.diff, s.shares_since_retarget = {"S.x": "S"}, 1000, 0
        s.last_retarget = time.time() - 40
        p.sessions["a"] = s
        p._idle_retarget()
        self.assertEqual(sent, [500])
        p._idle_retarget()                              # not again straight away
        self.assertEqual(sent, [500])

    def test_line_reader_keeps_partial_messages_across_timeouts(self):
        import socket
        from shamecoin.gpu import _Lines
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        a.settimeout(0.2)
        r = _Lines(a)
        b.sendall(b'{"id": 1, "res')
        with self.assertRaises(socket.timeout):
            r.readline()
        b.sendall(b'ult": true}\n{"id": 2}\n')
        self.assertEqual(json.loads(r.readline()), {"id": 1, "result": True})
        self.assertEqual(json.loads(r.readline()), {"id": 2})
        b.close()
        self.assertEqual(r.readline(), b"")


class TestPoolUnderStress(unittest.TestCase):
    def _node(self):
        from shamecoin.node import Node
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        port = _free_port()
        node = Node(os.path.join(d, "n"), NET, "127.0.0.1", port, log=lambda *_: None)
        node.start(block=False)
        self.addCleanup(node.stop)
        return node, port, d

    def _pool(self, port, d, sport=0, **kw):
        from shamecoin.pool import Pool
        opts = dict(node_url=f"http://127.0.0.1:{port}", data_dir=os.path.join(d, "p"), host="127.0.0.1",
                    port=sport, stats_port=0, min_payout=params.COIN, payout_interval=1, start_diff=1,
                    accounting_seconds=0.5, max_submits_per_second=100_000, log=lambda *_: None)
        opts.update(kw)
        p = Pool(self.pw, **opts)
        p.start(block=False)
        self.addCleanup(p.stop)
        return p

    def setUp(self):
        self.pw = Wallet.create()

    def test_garbage_and_slow_clients_never_stop_the_pool(self):
        import socket
        import random as rnd
        node, port, d = self._node()
        pool = self._pool(port, d, max_conn_per_ip=500)
        P = pool.cfg["port"]
        # 1) fuzz: random junk, wrong types, odd methods
        junk = [b"\x00\xff\xfe\n", b"[]\n", b"null\n", b'{"id":1}\n', b'{"method":5}\n',
                b'{"id":1,"method":"mining.subscribe","params":{"a":1}}\n',
                b'{"id":2,"method":"mining.authorize","params":[null,null]}\n',
                b'{"id":3,"method":"mining.submit","params":[1,2,3]}\n',
                b'{"id":4,"method":"mining.submit","params":["a","b",123456789012345678901234567890]}\n',
                b'{"id":5,"method":"mining.submit","params":"x"}\n', b"{" * 3000 + b"\n"]
        for i in range(60):
            c = socket.create_connection(("127.0.0.1", P), timeout=5)
            for _ in range(5):
                try:
                    c.sendall(rnd.choice(junk))
                except OSError:
                    break
            c.close()
        # 2) a client that subscribes and logs in, then never reads anything
        lazy = socket.create_connection(("127.0.0.1", P), timeout=5)
        lazy.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4096)
        lazy.sendall(b'{"id":1,"method":"mining.subscribe","params":[]}\n'
                     + ('{"id":2,"method":"mining.authorize","params":["%s.lazy","x"]}\n'
                        % Wallet.create().address).encode())
        time.sleep(0.5)
        t0 = time.time()
        for _ in range(600):                               # lots of new work for everyone
            pool.refresh_job(force=True)
        self.assertLess(time.time() - t0, 60, "a client that never reads must not slow new work")
        # 3) a normal miner still gets work and has its shares accepted
        from shamecoin.shamehash import shamehash
        good = socket.create_connection(("127.0.0.1", P), timeout=10)
        f = good.makefile("rb")
        good.sendall(b'{"id":1,"method":"mining.subscribe","params":[]}\n')
        ex = None
        job = target = None
        good.sendall(('{"id":2,"method":"mining.authorize","params":["%s.ok","x"]}\n'
                      % Wallet.create().address).encode())
        login = None
        t0 = time.time()
        while (job is None or target is None or ex is None) and time.time() - t0 < 20:
            m = json.loads(f.readline())
            if m.get("id") == 1:
                ex = int(m["result"]["extranonce"], 16)
            elif m.get("method") == "mining.set_target":
                target = int(m["params"][0], 16)
            elif m.get("method") == "mining.notify":
                job = m["params"]
        self.assertIsNotNone(job)
        n = ex << 48
        while int.from_bytes(shamehash(bytes.fromhex(job[1]) + n.to_bytes(8, "little")), "big") > target:
            n += 1
        login = [k for k in pool.sessions.values() if k.workers and k.extranonce == ex][0]
        good.sendall(json.dumps({"id": 9, "method": "mining.submit",
                                 "params": [list(login.workers)[0], job[0], format(n, "016x")]}).encode() + b"\n")
        while True:
            m = json.loads(f.readline())
            if m.get("id") == 9:
                break
        self.assertIn(True, (m.get("result"), m.get("error") and m["error"][0] == 21))
        good.close()
        lazy.close()

    @unittest.skipUnless(C_KERNEL, "needs a C compiler")
    def test_miners_survive_pool_restart_and_silent_pool(self):
        from shamecoin.gpu import CReferenceEngine, PoolGpuMiner
        node, port, d = self._node()
        sport = _free_port()
        pool = self._pool(port, d, sport=sport)
        logs = []
        m = PoolGpuMiner(f"stratum+tcp://127.0.0.1:{sport}", Wallet.create().address, worker="r",
                         engine=_LockedEngine(CReferenceEngine(C_KERNEL, batch=16)),
                         log=logs.append, thermal_reader=lambda: [])
        m.SILENCE_LIMIT = 4
        threading.Thread(target=m.run, daemon=True).start()
        self.addCleanup(m.stop)
        t0 = time.time()
        while m.accepted < 3 and time.time() - t0 < 60:
            time.sleep(0.2)
        self.assertGreaterEqual(m.accepted, 3)
        pool.stop()                                       # pool goes away...
        time.sleep(2)
        before = m.accepted
        pool2 = self._pool(port, d, sport=sport)          # ...and comes back on the same port
        t0 = time.time()
        while m.accepted < before + 3 and time.time() - t0 < 90:
            time.sleep(0.2)
        self.assertGreaterEqual(m.accepted, before + 3, "miner reconnected by itself")
        # a pool that answers but then goes silent: the miner notices and reconnects
        pool2.refresh_job = lambda force=False: False     # the pool freezes: no new work...
        pool2.handle_message = lambda s, msg: None        # ...and no answers to anything
        t0 = time.time()
        while not any("no message from the pool" in str(x) for x in logs) and time.time() - t0 < 40:
            time.sleep(0.3)
        self.assertTrue(any("no message from the pool" in str(x) for x in logs))
        self.assertEqual(m.rejected, 0)
        self.assertEqual(m.rejected_gpu_solutions, 0)


class TestPoolFastMiners(unittest.TestCase):
    def test_one_bad_rig_does_not_block_its_whole_ip(self):
        from shamecoin.pool import Pool, STRIKES_TO_BAN
        p = Pool.__new__(Pool)
        p.lock, p.banned, p.log = threading.RLock(), {}, (lambda *_: None)
        p.strikes = collections.defaultdict(collections.deque)
        for _ in range(STRIKES_TO_BAN - 1):
            p.ban("1.2.3.4", "test")
        self.assertNotIn("1.2.3.4", p.banned)
        p.ban("1.2.3.4", "test")
        self.assertIn("1.2.3.4", p.banned)

    def test_flooding_miner_is_never_banned_and_blocks_are_never_dropped(self):
        import socket
        from shamecoin.node import Node
        from shamecoin.pool import Pool
        from shamecoin.shamehash import shamehash
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        port = _free_port()
        node = Node(os.path.join(d, "n"), NET, "127.0.0.1", port, log=lambda *_: None)
        node.start(block=False)
        self.addCleanup(node.stop)
        pool = Pool(Wallet.create(), node_url=f"http://127.0.0.1:{port}", data_dir=os.path.join(d, "p"),
                    host="127.0.0.1", port=0, stats_port=0, start_diff=1, max_submits_per_second=5,
                    log=lambda *_: None)
        pool.start(block=False)
        self.addCleanup(pool.stop)
        c = socket.create_connection(("127.0.0.1", pool.cfg["port"]), timeout=10)
        f = c.makefile("rb")
        addr = Wallet.create().address
        c.sendall(b'{"id":1,"method":"mining.subscribe","params":[]}\n'
                  + ('{"id":2,"method":"mining.authorize","params":["%s.r","x"]}\n' % addr).encode())
        ex = job = None
        while job is None:
            m = json.loads(f.readline())
            if m.get("id") == 1:
                ex = int(m["result"]["extranonce"], 16)
            if m.get("method") == "mining.notify":
                job = m["params"]
        prefix, btarget = bytes.fromhex(job[1]), int(job[3], 16)
        n, blocks, junk = ex << 48, None, []
        while blocks is None or len(junk) < 60:     # one block-solving nonce, many that are not
            hv = int.from_bytes(shamehash(prefix + n.to_bytes(8, "little")), "big")
            if hv <= btarget and blocks is None:
                blocks = n
            elif hv > btarget:
                junk.append(n)
            n += 1
        burst = b"".join(json.dumps({"id": 100 + i, "method": "mining.submit",
                                     "params": [f"{addr}.r", job[0], format(x, "016x")]}).encode() + b"\n"
                         for i, x in enumerate(junk[:12]))
        burst += json.dumps({"id": 99, "method": "mining.submit",
                             "params": [f"{addr}.r", job[0], format(blocks, "016x")]}).encode() + b"\n"
        c.sendall(burst)                            # 13 submits at once, limit is 5 a second
        answers = {}
        while 99 not in answers:
            m = json.loads(f.readline())
            if m.get("id") is not None:
                answers[m["id"]] = m
        self.assertIs(answers[99]["result"], True, "the block-solving share was accepted despite the flood")
        t0 = time.time()
        while node.chain.height < 1 and time.time() - t0 < 10:
            time.sleep(0.1)
        self.assertEqual(node.chain.height, 1)
        self.assertEqual(pool.ledger.totals["blocks_found"], 1)
        self.assertEqual(pool.banned, {})
        c.close()


class TestV4NetworkRestart(unittest.TestCase):
    """v4.0.0 restarted SHAME COIN with a new developer address and genesis block."""

    def test_new_developer_address_and_genesis(self):
        from shamecoin.core import make_genesis
        self.assertEqual(params.GENESIS_DEVELOPER_ADDRESS, "Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS")
        g = make_genesis(params.NETWORKS["mainnet"])
        self.assertEqual(g.txs[0].to, params.GENESIS_DEVELOPER_ADDRESS)
        self.assertEqual(g.hash, params.MAINNET_GENESIS_HASH)

    def test_v3_transactions_cannot_be_replayed(self):
        import hashlib
        from shamecoin import ed25519
        w = Wallet.create()
        t = Transaction(w.public_key.hex(), Wallet.create().address, params.COIN, params.MIN_FEE, 0, "")
        old = b"SHAMECOIN-tx|" + NET.encode() + b"|" + __import__("shamecoin.core", fromlist=["canonical"]).canonical(t.payload())
        t.sig = ed25519.sign(w.private_key, old).hex()          # signed the v3 way
        with self.assertRaises(ValidationError):
            t.check_structure(NET)
        t.sign(w.private_key, NET)                              # signed the v4 way
        t.check_structure(NET)

    def test_old_network_blocks_are_moved_aside(self):
        from shamecoin.chain import Blockchain
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        with open(os.path.join(d, "blocks.jsonl"), "w") as f:
            f.write(json.dumps({"height": 1, "prev_hash": "04778182" + "0" * 56, "txs": []}) + "\n")
        c = Blockchain(d, NET)
        self.assertEqual(c.height, 0)
        self.assertTrue(c.old_network_file and os.path.exists(c.old_network_file))
        self.assertFalse(os.path.exists(os.path.join(d, "blocks.jsonl")))
        c2 = Blockchain(d, NET)                                 # this network's own file is left alone
        self.assertIsNone(c2.old_network_file)

    def test_pool_balances_from_old_network_are_set_aside(self):
        from shamecoin.pool import PoolLedger
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        p = os.path.join(d, "pool_state.json")
        L = PoolLedger(p)
        L.balances["Sold"] = 5 * params.COIN                    # a v3 pool file: no network recorded
        L.save()
        L = PoolLedger(p)
        self.assertTrue(L.bind_network("aa" * 32, log=lambda *_: None))
        self.assertEqual(L.balances, {})
        self.assertEqual(L.genesis, "aa" * 32)
        aside = [f for f in os.listdir(d) if "_OLD_NETWORK_" in f and f.endswith(".json")]
        self.assertEqual(len(aside), 1)
        with open(os.path.join(d, aside[0])) as f:
            self.assertEqual(json.load(f)["balances"]["Sold"], 5 * params.COIN)   # kept, not deleted
        L.balances["Snew"] = 1
        L.save()
        L2 = PoolLedger(p)
        self.assertFalse(L2.bind_network("aa" * 32, log=lambda *_: None))       # same network: kept
        self.assertEqual(L2.balances["Snew"], 1)
        fresh = PoolLedger(os.path.join(d, "x", "s.json"))
        self.assertFalse(fresh.bind_network("bb" * 32, log=lambda *_: None))    # empty: just recorded
        self.assertEqual(fresh.genesis, "bb" * 32)


class TestDashboardMiningControl(unittest.TestCase):
    """The dashboard's START/STOP controls solo AND pool mining, both inside the node."""

    @unittest.skipUnless(C_KERNEL, "needs a C compiler")
    def test_node_miner_mines_on_the_pool_and_stops(self):
        import urllib.request
        from shamecoin.gpu import CReferenceEngine
        from shamecoin.miner import MinerController
        from shamecoin.node import Node
        from shamecoin.pool import Pool
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        port = _free_port()
        node = Node(os.path.join(d, "n"), NET, "127.0.0.1", port, log=lambda *_: None)
        node.start(block=False)
        self.addCleanup(node.stop)
        pool = Pool(Wallet.create(), node_url=f"http://127.0.0.1:{port}", data_dir=os.path.join(d, "p"),
                    host="127.0.0.1", port=0, stats_port=0, start_diff=1, max_submits_per_second=100_000,
                    log=lambda *_: None)
        pool.start(block=False)
        self.addCleanup(pool.stop)
        mc = MinerController(f"http://127.0.0.1:{port}", log=lambda *_: None)
        me = Wallet.create().address
        url = f"stratum+tcp://127.0.0.1:{pool.cfg['port']}"
        self.assertTrue(mc.start(me, 100, engine=_LockedEngine(CReferenceEngine(C_KERNEL, batch=16)),
                                 mode="pool", pool=url))
        self.addCleanup(mc.stop)
        t0 = time.time()
        while time.time() - t0 < 60 and mc.status().get("shares_accepted", 0) < 3:
            time.sleep(0.2)
        st = mc.status()
        self.assertTrue(st["running"])
        self.assertEqual((st["mode"], st["pool_url"]), ("pool", url))
        self.assertGreaterEqual(st["shares_accepted"], 3)
        self.assertEqual(st["shares_rejected"], 0)
        self.assertIn(me, [w.split(".")[0] for w in pool._worker_rates()])     # the pool sees this miner
        # the dashboard's "Miners on the pool" list: the pool lists every miner, the node passes it on
        row = [m for m in pool.stats()["miner_list"] if m["address"] == me][0]
        self.assertEqual((row["workers"], row["share_percent"]), (1, 100.0))
        self.assertGreater(row["hashrate_estimate"], 0)
        node.pool_stats_url = f"http://127.0.0.1:{pool.cfg['stats_port']}/stats"
        pm = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/poolminers", timeout=10).read())
        self.assertTrue(pm["online"])
        self.assertEqual(pm["source"], "this PC")
        self.assertEqual([m["address"] for m in pm["miners"]], [me])
        self.assertEqual(pm["pool"]["miners"], 1)
        # POOL mode "your pool balance": the node asks the pool what it holds for this address
        me_st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/poolme?address={me}", timeout=10).read())
        self.assertTrue(me_st["online"])
        self.assertEqual(me_st["source"], "this PC")
        want = pool.miner_stats(me)
        for k in ("balance_fmt", "immature_fmt", "paid_fmt", "min_payout_fmt"):
            self.assertEqual(me_st[k], want[k])
        self.assertEqual(me_st["workers"], 1)
        mc.stop()
        self.assertFalse(mc.status()["running"])
        # START again in solo mode: mines blocks into the node itself
        self.assertTrue(mc.start(me, 100, engine=_LockedEngine(CReferenceEngine(C_KERNEL, batch=16)), mode="solo"))
        t0 = time.time()
        while time.time() - t0 < 60 and mc.status().get("found", 0) < 1:
            time.sleep(0.2)
        self.assertEqual(mc.status()["mode"], "solo")
        self.assertGreaterEqual(mc.status()["found"], 1)

    def test_pool_miner_list_when_no_pool_is_running(self):
        import urllib.request
        from shamecoin.node import Node
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        port = _free_port()
        node = Node(os.path.join(d, "n"), NET, "127.0.0.1", port, log=lambda *_: None)
        node.pool_stats_url = f"http://127.0.0.1:{_free_port()}/stats"        # nothing listening there
        node.start(block=False)
        self.addCleanup(node.stop)
        pm = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/poolminers", timeout=15).read())
        self.assertFalse(pm["online"])
        self.assertEqual(pm["miners"], [])
        self.assertIn("31_START_POOL.bat", pm["message"])
        me = json.loads(urllib.request.urlopen(
            f"http://127.0.0.1:{port}/poolme?address={params.DEVELOPER_ADDRESS}", timeout=15).read())
        self.assertFalse(me["online"])
        self.assertIn("31_START_POOL.bat", me["message"])
        with self.assertRaises(urllib.error.HTTPError) as bad:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/poolme?address=nonsense", timeout=10)
        self.assertEqual(bad.exception.code, 400)
        html = urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=10).read().decode()
        self.assertIn('id="pm_track"', html)            # the miners list replaced the hashrate graph
        self.assertNotIn('id="hchart"', html)

    def test_http_control_checks_mode_and_reports_problems(self):
        import urllib.error
        import urllib.request
        from shamecoin.node import Node
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        port = _free_port()
        node = Node(os.path.join(d, "n"), NET, "127.0.0.1", port, log=lambda *_: None)
        node.start(block=False)
        self.addCleanup(node.stop)
        me = Wallet.create().address

        def post(q, body):
            req = urllib.request.Request(f"http://127.0.0.1:{port}/miner/start{q}", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
            try:
                return 200, json.loads(urllib.request.urlopen(req, timeout=30).read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        code, r = post("?mode=turbo", {"address": me})
        self.assertEqual((code, r["error"]), (400, "mode must be solo or pool"))
        code, r = post("?mode=pool&pool=stratum+tcp://nohostport", {"address": me})
        self.assertEqual(code, 400)                 # bad pool address, or no GPU here: a clear refusal
        self.assertTrue(r["error"])
        st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/miner", timeout=10).read())
        self.assertFalse(st["running"])
        self.assertIn(st["mode"], ("solo", "pool"))


class TestGlory(unittest.TestCase):
    """Dashboard glory (4.0.1): ranks, trophies, open treasury and first-block welcomes - all from real data."""

    def test_ranks(self):
        from shamecoin.glory import rank_for
        self.assertEqual(rank_for(0)["rank"], "Mortal")
        self.assertEqual((rank_for(1)["rank"], rank_for(1)["next_rank"], rank_for(1)["to_next"]), ("Hero", "Demigod", 99))
        self.assertEqual(rank_for(50)["progress_pct"], round(100 * 49 / 99, 2))
        self.assertEqual(rank_for(100)["rank"], "Demigod")
        top = rank_for(5000)
        self.assertEqual((top["rank"], top["next_rank"], top["progress_pct"]), ("God of SHAME", None, 100.0))

    def test_chain_stats_count_blocks_treasury_and_follow_reorgs(self):
        from shamecoin.glory import ChainStats
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        c = Blockchain(d, NET)
        a, b = Wallet.create().address, Wallet.create().address
        for i in range(params.DEV_FEE_INTERVAL + 2):
            self.assertTrue(c.add_block(mine(c, b if i % 10 == 0 else a, ts=params.GENESIS_TIMESTAMP + 60 * (i + 1))))
        st = ChainStats()
        st.update(c)
        n = c.height
        na = sum(1 for h in range(1, n + 1) if c.block_at(h).txs[0].to == a)
        self.assertEqual(st.miner(a)["count"], na)
        self.assertEqual(st.miner(a)["count"] + st.miner(b)["count"], n)
        self.assertEqual(st.miner(b)["first"][0], 1)
        self.assertTrue(st.is_first_block(b, 1))
        self.assertFalse(st.is_first_block(b, 4))
        self.assertEqual(st.miner(a)["hundredth"][0], next(h for h in range(1, n + 1)
                                                           if sum(1 for k in range(1, h + 1) if c.block_at(k).txs[0].to == a) == 100))
        t = st.treasury_snapshot()
        paid = c.block_at(params.DEV_FEE_INTERVAL).txs[1].amount
        self.assertEqual((t["payouts"], t["total"], t["last_height"]), (1, paid, params.DEV_FEE_INTERVAL))
        self.assertEqual(t["dev_fees"], params.DEV_FEE)
        # a reorganisation that replaces the tip is followed exactly
        fork_parent = c.block_at(c.height - 1).hash
        x = mine(c, b, parent=fork_parent)
        c.add_block(x)
        y = mine(c, b, parent=x.hash)
        self.assertTrue(c.add_block(y))
        self.assertEqual(c.tip.hash, y.hash)
        st.update(c)
        self.assertEqual(st.miner(a)["count"] + st.miner(b)["count"], c.height)
        self.assertEqual(st.miner(b)["count"], sum(1 for h in range(1, c.height + 1) if c.block_at(h).txs[0].to == b))

    def test_trophies_are_recorded_from_the_real_miner(self):
        import types
        from shamecoin.glory import DAY, ChainStats, GloryBook, glory_report
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        me = Wallet.create().address
        book = GloryBook(d)
        guard = types.SimpleNamespace(temp=80.0, limit=90)
        m = types.SimpleNamespace(address=me, found=0, last_block=None, guard=guard, started=time.time() - DAY - 5)
        ctl = types.SimpleNamespace(miner=m, running=True, mode="pool")
        book.watch(ctl)
        m.found, m.last_block = 1, {"height": 42, "time": int(time.time())}
        guard.temp = 88.5
        book.watch(ctl)
        rec = GloryBook(d).get(me)                       # saved to glory.json
        self.assertEqual([p["height"] for p in rec["pool_blocks"]], [42])
        self.assertTrue(rec["marathon"])
        self.assertTrue(rec["cool_day"])
        rep = glory_report(ChainStats(), book, me)
        self.assertEqual((rep["blocks"], rep["pool_blocks"], rep["rank"]), (1, 1, "Hero"))
        self.assertEqual({t["id"]: t["earned"] for t in rep["trophies"]},
                         {"first": True, "hundred": False, "marathon": True, "cool": True})
        # a hot run never earns the cool day
        other = Wallet.create().address
        hot = types.SimpleNamespace(address=other, found=0, last_block=None,
                                    guard=types.SimpleNamespace(temp=91.0, limit=90), started=time.time() - DAY - 5)
        book.watch(types.SimpleNamespace(miner=hot, running=True, mode="solo"))
        self.assertTrue(book.get(other)["marathon"])
        self.assertFalse(book.get(other)["cool_day"])

    def test_node_endpoints(self):
        import urllib.request
        from shamecoin.node import Node
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        port = _free_port()
        node = Node(os.path.join(d, "n"), NET, "127.0.0.1", port, log=lambda *_: None)
        me = Wallet.create().address
        for _ in range(3):
            self.assertTrue(node.chain.add_block(mine(node.chain, me)))
        node.start(block=False)
        self.addCleanup(node.stop)

        def get(path):
            return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10).read())
        g = get("/glory?address=" + me)
        self.assertEqual((g["blocks"], g["solo_blocks"], g["rank"]), (3, 3, "Hero"))
        rec = get("/recent?count=5")["blocks"]
        self.assertEqual([b["miner_first"] for b in rec if b["height"] >= 1], [False, False, True])
        t = get("/treasury")
        self.assertEqual((t["address"], t["locked"], t["payouts"]), (params.DEVELOPER_ADDRESS, True, 0))
        k = get("/kingdom")                             # regtest: nothing fetched from the internet
        self.assertIsNone(k["github_downloads"])
        self.assertEqual(k["github_repo"], params.GITHUB_REPO)


class TestBounty(unittest.TestCase):
    """Bounty tracker (4.0.1): who stayed connected the whole time (breaks of up to a day allowed);
    one winner, picked by the developer from everyone who qualified."""

    PRIZE = 1_000_000_000_000 * params.COIN

    def setUp(self):
        from shamecoin import bounty
        self.b = bounty
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.t0 = 1_800_000_000

    def run_bounty(self, days, script):
        """Sample every 5 minutes for `days` days. script(t) -> (nodes, miners, paid dict)."""
        b = self.b
        setup = b.new_setup(self.t0, self.t0 + days * 86_400, self.PRIZE, 10_000_000 * params.COIN)
        self.addr = {k: Wallet.create().address for k in "ABCDFHIJ"}
        b.add_entrant(setup, "http://10.0.0.1:19420", self.addr["A"])
        b.add_entrant(setup, "http://10.0.0.2:19420", self.addr["B"])
        b.add_entrant(setup, "http://10.0.0.9:19420", self.addr["I"])
        b.save_setup(self.d, setup)
        tr = b.BountyTracker(self.d, own_node_id="me" * 16, log=lambda *_: None)
        t = self.t0
        while t <= setup["end"]:
            nodes, miners, paid = script(t)
            tr.sample(nodes, miners, paid.get, now=t)
            t += b.SAMPLE_EVERY
        self.end = setup["end"]
        return b.standings(b.load_setup(self.d), b.load_records(self.d), now=self.end + 60)

    def test_who_is_in_the_draw(self):
        day = 86_400

        def script(t):
            el = t - self.t0
            nodes = [{"node_id": "a" * 32, "address": "http://10.0.0.1:19420", "ip": "10.0.0.1"},
                     {"node_id": "b" * 32, "address": "http://10.0.0.2:19420", "ip": "10.0.0.2"},
                     {"node_id": "d" * 32, "address": "http://10.0.0.4:19420", "ip": "10.0.0.4"},   # never registered
                     {"node_id": "e" * 32, "address": "http://10.0.0.1:19421", "ip": "10.0.0.1"},   # 2nd node, same IP
                     {"node_id": "me" * 16, "address": "http://127.0.0.1:19420", "ip": "127.0.0.1"}]  # this node
            if not (day <= el < day + 2 * 3600):                   # I: 2-hour break, still in
                nodes.append({"node_id": "i" * 32, "address": "http://10.0.0.9:19420", "ip": "10.0.0.9"})
            miners = [{"address": self.addr["B"], "last_share": t},       # B mines AND runs a node
                      {"address": self.addr["H"], "last_share": t - 30},
                      {"address": self.addr["J"], "last_share": t},
                      {"address": params.DEVELOPER_ADDRESS, "last_share": t}]
            if not (day <= el < 2 * day + 3600):                   # C: away more than a day -> out
                miners.append({"address": self.addr["C"], "last_share": t})
            if el >= 2 * day:                                      # F: joined two days late -> out
                miners.append({"address": self.addr["F"], "last_share": t})
            miners.append({"address": "not-an-address", "last_share": t})
            paid = {self.addr["H"]: 0 if el < day else 5 * params.COIN, self.addr["J"]: 2 * params.COIN}
            return nodes, miners, paid

        st = self.run_bounty(3, script)
        who = [p["address"] for p in st["qualifying"]]
        a = self.addr
        self.assertEqual(who[0], a["B"])                           # node + mining: most connected time
        self.assertEqual(set(who), {a["A"], a["B"], a["H"], a["I"], a["J"]})
        self.assertEqual(st["qualifying"][who.index(a["H"])]["earned"], 5 * params.COIN)
        self.assertEqual(st["qualifying"][who.index(a["J"])]["earned"], 0)
        self.assertEqual({o["who"] for o in st["out"]}, {a["C"], a["F"]})
        self.assertEqual([n["node"] for n in st["needs_payout_address"]], ["http://10.0.0.4:19420"])
        self.assertNotIn(params.DEVELOPER_ADDRESS, who)
        self.assertTrue(st["finished"])
        self.assertEqual((st["payouts"], st["picked"]), ([], None))          # nobody picked yet
        self.assertIn("No winner picked yet", self.b.report_text(st))
        # the developer picks: a random draw only ever lands on someone in the draw
        setup = self.b.load_setup(self.d)
        recs = self.b.load_records(self.d)
        drawn = {self.b.pick_winner(dict(setup), recs, now=self.end + 60)["address"] for _ in range(60)}
        self.assertTrue(drawn <= set(who))
        self.assertGreater(len(drawn), 1)
        with self.assertRaises(ValueError):                    # out of the draw: can't be chosen
            self.b.pick_winner(setup, recs, a["C"], now=self.end + 60)
        pk = self.b.pick_winner(setup, recs, a["J"], now=self.end + 60)
        self.assertEqual(pk["how"], "chosen by the developer")
        self.b.save_setup(self.d, setup)
        st = self.b.standings(self.b.load_setup(self.d), recs, now=self.end + 60)
        self.assertEqual(st["payouts"], [{"address": a["J"], "amount": self.PRIZE, "amount_fmt": fmt(self.PRIZE)}])
        self.assertIn("WINNER (chosen by the developer", self.b.report_text(st))
        self.assertIn("10.0.0.4", self.b.report_text(st))

    def test_no_pick_before_the_end(self):
        st = self.run_bounty(1, lambda t: ([], [{"address": self.addr["A"], "last_share": t}], {}))
        self.assertEqual(len(st["qualifying"]), 1)
        with self.assertRaises(ValueError):
            self.b.pick_winner(self.b.load_setup(self.d), self.b.load_records(self.d), now=self.end - 60)

    def test_nothing_is_recorded_outside_the_bounty_dates(self):
        b = self.b
        b.save_setup(self.d, b.new_setup(self.t0, self.t0 + 86_400, 100))
        tr = b.BountyTracker(self.d, log=lambda *_: None)
        m = [{"address": Wallet.create().address, "last_share": self.t0 - 10}]
        self.assertFalse(tr.sample([], m, now=self.t0 - 10))
        self.assertFalse(tr.sample([], m, now=self.t0 + 2 * 86_400))
        self.assertEqual(b.load_records(self.d)["samples"], 0)
        self.assertFalse(b.BountyTracker(tempfile.mkdtemp(), log=lambda *_: None).running())

    def test_setup_checks(self):
        b = self.b
        with self.assertRaises(ValueError):
            b.new_setup(10, 5, 100)
        s = b.new_setup(0, 10, 100)
        with self.assertRaises(ValueError):
            b.add_entrant(s, "http://1.2.3.4:19420", params.DEVELOPER_ADDRESS)
        with self.assertRaises(ValueError):
            b.add_entrant(s, "http://1.2.3.4:19420", "Snotreal")
        self.assertEqual(b.add_entrant(s, "http://1.2.3.4:19420/", Wallet.create().address), "1.2.3.4")
        self.assertFalse(b.standings({}, {})["set_up"])

    def test_node_route_and_command(self):
        import subprocess
        import urllib.request
        from shamecoin.node import Node
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        run = lambda *a: subprocess.run([sys.executable, os.path.join(root, "shame.py"), "bounty", *a,
                                         "--datadir", os.path.join(d, "n")], capture_output=True, text=True)
        r = run("setup", "--start", "2026-12-12", "--end", "2027-02-12")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotEqual(run("setup", "--start", "2026-12-12", "--end", "2027-02-12").returncode, 0)
        self.assertEqual(run("add-node", "--node", "http://5.6.7.8:19420", "--address",
                             Wallet.create().address).returncode, 0)
        self.assertIn("1,000,000,000,000", run("report").stdout)
        self.assertIn("hasn't ended", run("pick").stderr)
        port = _free_port()
        node = Node(os.path.join(d, "n"), NET, "127.0.0.1", port, log=lambda *_: None)
        node.start(block=False)
        self.addCleanup(node.stop)
        st = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/bounty", timeout=10).read())
        self.assertTrue(st["set_up"])
        self.assertEqual((st["winners_max"], st["prize_fmt"]), (1, fmt(self.PRIZE)))


class TestPoolReferrals(unittest.TestCase):
    """New miners list (4.0.1): the pool remembers each miner's first share and who referred them."""

    def test_password_forms(self):
        from shamecoin.pool import referrer_from_password as r
        a = Wallet.create().address
        for pw in (f"ref={a}", f"REF:{a}", f"x,ref={a}", f"x; ref={a}", a, f" ref= {a}"):
            self.assertEqual(r(pw), a, pw)
        for pw in ("x", "", None, "ref=Snope", "ref=", 123):
            self.assertEqual(r(pw), "", pw)

    def test_ledger_rules_and_old_files(self):
        from shamecoin.pool import PoolLedger
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        path = os.path.join(d, "pool_state.json")
        old, a, b, c = (Wallet.create().address for _ in range(4))
        with open(path, "w") as f:                 # a file from before 4.0.1: no miners list yet
            json.dump({"balances": {old: 5}, "paid": {}, "shares": [[old, 3]]}, f)
        L = PoolLedger(path)
        self.assertEqual(L.miners, {old: {"first": None, "ref": ""}})
        self.assertTrue(L.note_miner(a, "", now=100))
        self.assertTrue(L.note_miner(b, a, now=200))
        self.assertFalse(L.note_miner(b, c, now=300))          # the first referrer sticks
        self.assertTrue(L.note_miner(c, c, now=400))           # can't refer yourself
        self.assertFalse(L.note_miner(old, a, now=500))        # joined before the list: may still name one
        L.save()
        L2 = PoolLedger(path)
        rep = L2.miners_report()
        self.assertEqual([m["address"] for m in rep["miners"]], [c, b, a, old])    # newest first
        self.assertEqual({m["address"]: m["referred_by"] for m in rep["miners"]}, {a: "", b: a, c: "", old: a})
        self.assertEqual(rep["referrers"], [{"address": a, "referred": 2, "first_referral": 0}])
        self.assertEqual((rep["total"], rep["referred"]), (4, 2))

    def test_referred_miner_shows_on_the_pool(self):
        import socket
        import urllib.request
        from shamecoin.node import Node
        from shamecoin.pool import Pool
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        port = _free_port()
        node = Node(os.path.join(d, "n"), NET, "127.0.0.1", port, log=lambda *_: None)
        node.start(block=False)
        self.addCleanup(node.stop)
        pool = Pool(Wallet.create(), node_url=f"http://127.0.0.1:{port}", data_dir=os.path.join(d, "p"),
                    host="127.0.0.1", port=0, stats_port=0, start_diff=1, log=lambda *_: None)
        pool.start(block=False)
        self.addCleanup(pool.stop)
        friend, newbie = Wallet.create().address, Wallet.create().address

        def mine_one_share(addr, password):
            c = socket.create_connection(("127.0.0.1", pool.cfg["port"]), timeout=10)
            f = c.makefile("rb")
            c.sendall(b'{"id":1,"method":"mining.subscribe","params":[]}\n'
                      + json.dumps({"id": 2, "method": "mining.authorize",
                                    "params": [f"{addr}.r", password]}).encode() + b"\n")
            ex = job = None
            while job is None:
                m = json.loads(f.readline())
                if m.get("id") == 1:
                    ex = int(m["result"]["extranonce"], 16)
                if m.get("method") == "mining.notify":
                    job = m["params"]
            prefix, btarget, n = bytes.fromhex(job[1]), int(job[3], 16), ex << 48
            while int.from_bytes(shamehash(prefix + n.to_bytes(8, "little")), "big") <= btarget:
                n += 1                              # a share that does not solve a block
            c.sendall(json.dumps({"id": 9, "method": "mining.submit",
                                  "params": [f"{addr}.r", job[0], format(n, "016x")]}).encode() + b"\n")
            while True:
                m = json.loads(f.readline())
                if m.get("id") == 9:
                    c.close()
                    return m["result"]

        self.assertIs(mine_one_share(friend, "x"), True)
        self.assertIs(mine_one_share(newbie, f"ref={friend}"), True)
        rep = json.loads(urllib.request.urlopen(
            f"http://127.0.0.1:{pool.cfg['stats_port']}/miners", timeout=10).read())
        rows = {m["address"]: m for m in rep["miners"]}
        self.assertEqual(rows[newbie]["referred_by"], friend)
        self.assertEqual(rows[friend]["referred_by"], "")
        self.assertIsInstance(rows[newbie]["first_seen"], int)
        self.assertEqual(rep["referrers"][0]["address"], friend)


class TestHardening(unittest.TestCase):
    """Code seal (only the developer can approve program changes) and API protection."""

    def test_only_the_developer_signature_unlocks_changed_code(self):
        from shamecoin import release
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            copy = os.path.join(d, "SHAMECOIN")
            shutil.copytree(root, copy, ignore=shutil.ignore_patterns("__pycache__", "data", "pool_data*",
                                                                     "dist", "wallets"))
            for f in (release.CHECKSUMS, release.SIGNATURE):
                if os.path.exists(os.path.join(copy, f)):
                    os.remove(os.path.join(copy, f))
            self.assertFalse(release.seal_check(copy)[0])
            dev, other = Wallet.create(), Wallet.create()
            real = params.DEVELOPER_ADDRESS
            params.DEVELOPER_ADDRESS = dev.address
            try:
                with self.assertRaises(PermissionError):
                    release.sign(copy, other)
                release.sign(copy, dev)
                self.assertTrue(release.seal_check(copy)[0])
                with open(os.path.join(copy, "notes.txt"), "w") as f:
                    f.write("my notes")
                self.assertTrue(release.seal_check(copy)[0])            # notes and logs are fine
                with open(os.path.join(copy, "shamecoin", "node.py"), "a") as f:
                    f.write("\n# changed\n")
                ok, why, lines = release.seal_check(copy)
                self.assertFalse(ok)
                self.assertIn("MODIFIED shamecoin/node.py", lines)
                release.sign(copy, dev)
                self.assertTrue(release.seal_check(copy)[0])
                with open(os.path.join(copy, "shamecoin", "evil.py"), "w") as f:
                    f.write("x = 1\n")
                self.assertFalse(release.seal_check(copy)[0])           # an added program file
                os.remove(os.path.join(copy, "shamecoin", "evil.py"))
                sig = os.path.join(copy, release.SIGNATURE)
                with open(sig) as f:
                    data = json.load(f)
                data["public_key"] = other.public_key.hex()
                with open(sig, "w") as f:
                    json.dump(data, f)
                self.assertFalse(release.seal_check(copy)[0])           # a forged signature
            finally:
                params.DEVELOPER_ADDRESS = real

    def test_peer_addresses_and_limits(self):
        from shamecoin import netguard
        for bad in ("http://127.0.0.1:19420", "http://192.168.1.1", "http://10.0.0.5:80", "ftp://8.8.8.8",
                    "http://169.254.169.254/latest", "http://user:pw@8.8.8.8", "http://[::1]:80", "nonsense"):
            self.assertEqual(netguard.public_peer_url(bad), "", bad)
        self.assertEqual(netguard.public_peer_url("http://8.8.8.8:19420/"), "http://8.8.8.8:19420")
        g = netguard.Guard(log=lambda *_: None)
        self.assertTrue(all(g.allow("127.0.0.1", True) for _ in range(500)))
        self.assertLess(sum(g.allow("203.0.113.9", True) for _ in range(200)), 60)
        for _ in range(netguard.STRIKES_TO_BLOCK):
            g.strike("203.0.113.9", "bad block")
        self.assertTrue(g.blocked_now("203.0.113.9"))
        self.assertFalse(g.blocked_now("127.0.0.1"))

    def test_node_refuses_oversized_requests_and_future_blocks(self):
        import socket
        import urllib.error
        import urllib.request
        from shamecoin.node import Node, http_json
        self.assertLessEqual(params.MAX_FUTURE_DRIFT, 15 * 60)
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            n = Node(d, "regtest", "127.0.0.1", port, log=lambda *_: None)
            n.start(block=False)
            try:
                url = f"http://127.0.0.1:{port}"
                req = urllib.request.Request(url + "/tx", data=b"x", method="POST",
                                             headers={"Content-Length": str(50 * 1024 * 1024)})
                with self.assertRaises(urllib.error.HTTPError) as e:
                    urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5)
                self.assertEqual(e.exception.code, 413)
                self.assertEqual(http_json(url + "/info")["height"], 0)
            finally:
                n.stop()


class TestNewDeveloperWallet(unittest.TestCase):
    """v4.1.0: from block 24,000 the hourly fees go to Bruce's new developer wallet, on the same chain."""
    NEW = "SNfysp4WSaTty3yTqnMvhpgpaWzbAqcrv9"
    OLD = "Sf8wfXeRfLgB6yEXnAEFP94QDDgi22WFuS"

    def test_addresses_and_switch_height(self):
        self.assertEqual(params.DEVELOPER_ADDRESS, self.NEW)
        self.assertTrue(crypto.is_valid_address(self.NEW))
        self.assertEqual(params.DEVELOPER_ADDRESS_SWITCH_HEIGHT["mainnet"], 24_000)
        self.assertTrue(params.is_fee_payout_height(24_000))          # switch lands on a payout block
        self.assertEqual(params.developer_address(23_880, "mainnet"), self.OLD)
        self.assertEqual(params.developer_address(23_999, "mainnet"), self.OLD)
        self.assertEqual(params.developer_address(24_000, "mainnet"), self.NEW)
        self.assertEqual(params.developer_address(10_000_000, "mainnet"), self.NEW)
        self.assertEqual(make_genesis(params.MAINNET).hash, params.MAINNET_GENESIS_HASH)  # same chain

    def _chain_with_switch(self, switch):
        old_sw = dict(params.DEVELOPER_ADDRESS_SWITCH_HEIGHT)
        old_iv = params.DEV_FEE_INTERVAL
        params.DEVELOPER_ADDRESS_SWITCH_HEIGHT["regtest"] = switch
        params.DEV_FEE_INTERVAL = 2
        return old_sw, old_iv

    def test_payouts_switch_at_height_and_wrong_address_rejected(self):
        old_sw, old_iv = self._chain_with_switch(5)
        d = tempfile.mkdtemp()
        try:
            chain = Blockchain(d, "regtest")
            miner = Wallet.create()
            paid = []
            for _ in range(8):
                b = mine(chain, miner.address)
                if params.is_fee_payout_height(b.height):
                    paid.append((b.height, b.txs[1].to))
                    wrong = self.NEW if b.height < 5 else self.OLD
                    bad = Block.from_dict(b.to_dict())
                    bad.txs[1].to = wrong                       # pays the wrong wallet for this height
                    from shamecoin.core import merkle_root
                    bad.merkle = merkle_root([x.txid for x in bad.txs])
                    bad._hash = None
                    while int(bad.hash, 16) > bad.target:
                        bad.nonce += 1
                        bad._hash = None
                    with self.assertRaises(ValidationError):
                        chain.add_block(bad)
                self.assertTrue(chain.add_block(b))
            self.assertEqual(chain.height, 8)
            self.assertEqual(paid, [(2, self.OLD), (4, self.OLD), (6, self.NEW), (8, self.NEW)])
            self.assertGreater(chain.state.balance(self.OLD) + chain.state.immature_balance(self.OLD), 0)
            self.assertGreater(chain.state.immature_balance(self.NEW), 0)
        finally:
            params.DEVELOPER_ADDRESS_SWITCH_HEIGHT.clear()
            params.DEVELOPER_ADDRESS_SWITCH_HEIGHT.update(old_sw)
            params.DEV_FEE_INTERVAL = old_iv
            shutil.rmtree(d, ignore_errors=True)
