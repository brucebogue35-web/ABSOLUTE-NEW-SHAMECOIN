"""Automatic local checkpoints (every 1200 blocks) and automatic block backups."""

import json
import os
import tempfile
import unittest
from unittest import mock

from test_shamecoin import NET, mine            # also sets the import path

from shamecoin import backup, params            # noqa: E402
from shamecoin import chain as chainmod         # noqa: E402
from shamecoin.chain import Blockchain          # noqa: E402
from shamecoin.wallet import Wallet             # noqa: E402


def grow(c, n, addr):
    for _ in range(n):
        with c.lock:
            c._add(mine(c, addr), persist=True, check_time=False)


class AutoCheckpoints(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(params, "AUTO_CHECKPOINT_EVERY", 10)
        p.start()
        self.addCleanup(p.stop)
        self.c, self.w = Blockchain(tempfile.mkdtemp(), NET), Wallet.create()
        grow(self.c, 35, self.w.address)

    def test_noted_every_n_blocks_once_deep(self):
        self.assertEqual(sorted(self.c._read_auto()), [10, 20])         # 30 is not 10 deep yet
        self.assertEqual(self.c._read_auto()[20]["hash"], self.c.main[20])

    def test_fast_restart_gives_the_same_chain_and_rechecks(self):
        a = self.c
        b = Blockchain(a.data_dir, NET)
        self.assertEqual((b.trusted_up_to, b.tip.hash, b.state.balances), (20, a.tip.hash, a.state.balances))
        self.assertIsNone(b.verify_trusted())
        self.assertEqual(b.trusted_up_to, 0)

    def test_forged_checkpoint_means_a_full_check(self):
        a = self.c
        d = json.load(open(a.auto_path))
        d["points"]["20"]["fingerprint"] = "00" * 32
        json.dump(d, open(a.auto_path, "w"))
        b = Blockchain(a.data_dir, NET)
        self.assertEqual((b.trusted_up_to, b.tip.hash), (0, a.tip.hash))
        self.assertEqual(sorted(b._read_auto()), [10, 20])              # noted again, correctly

    def test_edited_block_under_a_checkpoint_is_caught(self):
        a = self.c
        lines = open(a.path).read().splitlines()
        blk = json.loads(lines[4])                                      # block 5
        blk["timestamp"] += 1                                           # header changes, hash kept
        lines[4] = json.dumps(blk)
        open(a.path, "w").write("\n".join(lines) + "\n")
        b = Blockchain(a.data_dir, NET)
        self.assertEqual(b.trusted_up_to, 0)                            # fell back to a full check
        self.assertLessEqual(b.height, 5)                               # nothing after the edit joins
        self.assertNotEqual(b.block_at(5).hash if b.height == 5 else None, a.main[5])

    def test_bad_hash_found_in_background(self):
        b = Blockchain(self.c.data_dir, NET)
        real = chainmod.shamehash
        with mock.patch.object(chainmod, "shamehash",
                               lambda h: b"\xff" * 32 if h == b.blocks[b.main[7]].header() else real(h)):
            self.assertEqual(b.verify_trusted(), 7)
        self.assertFalse(os.path.exists(b.auto_path))


class Backups(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.c, self.w = Blockchain(tempfile.mkdtemp(), NET), Wallet.create()
        grow(self.c, 15, self.w.address)
        self.assertTrue(backup.BlockBackup(self.c, self.root, log=lambda m: None).save())

    def test_deleted_blocks_come_back(self):
        os.remove(self.c.path)
        b = Blockchain(self.c.data_dir, NET)
        self.assertEqual(backup.BlockBackup(b, self.root, log=lambda m: None).restore(), 15)
        self.assertEqual(b.tip.hash, self.c.tip.hash)
        self.assertEqual(Blockchain(self.c.data_dir, NET).tip.hash, self.c.tip.hash)   # file rewritten

    def test_cut_short_blocks_are_repaired(self):
        lines = open(self.c.path).read().splitlines()
        open(self.c.path, "w").write("\n".join(lines[:6]) + "\n")
        b = Blockchain(self.c.data_dir, NET)
        backup.BlockBackup(b, self.root, log=lambda m: None).restore()
        self.assertEqual(b.tip.hash, self.c.tip.hash)

    def test_short_chain_never_replaces_a_longer_backup(self):
        short = Blockchain(tempfile.mkdtemp(), NET)
        bk = backup.BlockBackup(short, self.root, log=lambda m: None)
        bk.dir = backup.BlockBackup(self.c, self.root).dir
        bk.latest = os.path.join(bk.dir, "blocks_latest.jsonl.gz")
        grow(short, 2, self.w.address)
        self.assertFalse(bk.save())

    def test_pool_balances_are_copied(self):
        p = os.path.join(tempfile.mkdtemp(), "pool_state.json")
        open(p, "w").write('{"x": 1}')
        backup.save_pool_state(p, self.root)
        self.assertEqual(open(os.path.join(self.root, "pool", "pool_state_latest.json")).read(), '{"x": 1}')


if __name__ == "__main__":
    unittest.main()
