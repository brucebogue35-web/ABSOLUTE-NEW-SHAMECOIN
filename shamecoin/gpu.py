"""SHAME COIN GPU miner (OpenCL) for SHAMEHASH.

Safety order, every time GPU mining starts:
  1. DETECT   - an OpenCL GPU must be found (plus nvidia-smi details on NVIDIA cards).
  2. COMPILE  - the SHAMEHASH kernel (shamehash.cl) must build on that GPU.
  3. SELF-TEST- the GPU must produce bit-identical hashes to the CPU reference for
                several nonces. Any mismatch = mining refused (no wasted/invalid work).
  4. MINE     - at the chosen intensity (default 100%), with a temperature guard
                (reduce intensity from 90°C, pause at 93°C).

Every solution the GPU reports is re-checked on the CPU before it is submitted.

Needs:  python -m pip install pyopencl numpy   (INSTALL_GPU_SUPPORT.bat does this)
"""

import collections
import json
import os
import random
import shutil
import socket
import subprocess
import sys
import threading
import time

from . import params
from .core import Block
from .node import http_json
from .shamehash import shamehash
from .wallet import fmt
from .winkeep import disable_power_throttling, keep_awake

KERNEL_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "shamehash.cl")
PAD_BYTES = 262_144
MAX_FOUND = 16

DEFAULT_INTENSITY = 100         # % of the time the GPU is hashing (100 = flat out)
THERMAL_LIMIT_C = 90            # at/above this, reduce intensity in steps
THERMAL_RESUME_C = 87           # at/below this: resume after a pause, climb back to the chosen intensity
THERMAL_EMERGENCY_C = 93        # at/above this, pause until it cools to THERMAL_RESUME_C
MIN_INTENSITY = 25


# ----------------------------------------------------------------------------- nvidia-smi
def _nvsmi_path():
    p = shutil.which("nvidia-smi")
    if p:
        return p
    for c in (r"C:\Windows\System32\nvidia-smi.exe",
              r"C:\Program Files\NVIDIA Corporation\NVSMI\nvidia-smi.exe"):
        if os.path.isfile(c):
            return c
    return None


def parse_nvsmi(text):
    """Parse `nvidia-smi --query-gpu=name,temperature.gpu,utilization.gpu,power.draw,
    memory.total,driver_version --format=csv,noheader,nounits` output."""
    gpus = []
    for line in text.strip().splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 6:
            continue

        def num(x):
            try:
                return float(x)
            except ValueError:
                return None
        gpus.append({"name": parts[0], "temp_c": num(parts[1]), "util_pct": num(parts[2]),
                     "power_w": num(parts[3]), "mem_mb": num(parts[4]), "driver": parts[5]})
    return gpus


def nvidia_smi():
    """Return a list of NVIDIA GPUs with live readings, or None if nvidia-smi is unavailable."""
    exe = _nvsmi_path()
    if not exe:
        return None
    try:
        flags = 0x08000000 if sys.platform.startswith("win") else 0     # CREATE_NO_WINDOW
        out = subprocess.run(
            [exe, "--query-gpu=name,temperature.gpu,utilization.gpu,power.draw,memory.total,"
                  "driver_version", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, creationflags=flags)
        if out.returncode != 0:
            return None
        return parse_nvsmi(out.stdout)
    except Exception:
        return None


# ----------------------------------------------------------------------------- detection
def detect():
    """Find OpenCL GPUs. Never raises; returns a report the dashboard can show."""
    report = {"ok": False, "opencl": False, "devices": [], "nvidia": nvidia_smi(),
              "reason": "", "install_hint": "",
              "limits": {"reduce_c": THERMAL_LIMIT_C, "resume_c": THERMAL_RESUME_C,
                         "emergency_c": THERMAL_EMERGENCY_C, "min_intensity": MIN_INTENSITY}}
    try:
        import pyopencl as cl        # noqa: F401
        import numpy                 # noqa: F401
    except ImportError:
        report["reason"] = "GPU support is not installed (pyopencl / numpy missing)."
        report["install_hint"] = "Run INSTALL_GPU_SUPPORT.bat (python -m pip install pyopencl numpy)"
        return report
    report["opencl"] = True
    try:
        for pi, plat in enumerate(cl.get_platforms()):
            try:
                devs = plat.get_devices(device_type=cl.device_type.GPU)
            except cl.Error:
                devs = []
            for di, d in enumerate(devs):
                report["devices"].append({
                    "platform": plat.name.strip(), "platform_index": pi, "device_index": di,
                    "name": d.name.strip(), "vendor": d.vendor.strip(),
                    "global_mem_mb": d.global_mem_size // (1 << 20),
                    "max_alloc_mb": d.max_mem_alloc_size // (1 << 20),
                    "compute_units": d.max_compute_units,
                    "opencl_version": d.version.strip()})
    except Exception as e:
        report["reason"] = f"OpenCL error while listing GPUs: {e}"
        return report
    if not report["devices"]:
        report["reason"] = ("No OpenCL GPU found. Update the NVIDIA driver (it includes OpenCL) "
                            "and make sure the laptop is not in integrated-graphics-only mode.")
        return report
    # prefer NVIDIA, then the GPU with the most memory
    report["devices"].sort(key=lambda d: ("nvidia" not in d["vendor"].lower(),
                                          -d["global_mem_mb"]))
    report["ok"] = True
    report["reason"] = f"Detected {report['devices'][0]['name']}"
    return report


def choose_batch(global_mem_bytes, max_alloc_bytes, requested=None):
    """Work-items per launch: each needs 256 KiB of GPU memory for its SHAMEHASH pad."""
    if requested:
        return max(64, int(requested) // 64 * 64)
    by_alloc = max_alloc_bytes // PAD_BYTES
    by_mem = int(global_mem_bytes * 0.5) // PAD_BYTES       # leave half the VRAM free
    return max(64, min(8192, by_alloc, by_mem) // 64 * 64)


def header_words(prefix: bytes):
    """116-byte header prefix -> 16 little-endian u64 words (nonce area zero)."""
    assert len(prefix) == 116
    raw = prefix + b"\0" * 12
    return [int.from_bytes(raw[i * 8:i * 8 + 8], "little") for i in range(16)]


# ----------------------------------------------------------------------------- engines
class OpenCLEngine:
    """Runs shamehash.cl on a real GPU through pyopencl."""

    def __init__(self, device_index=0, batch=None):
        import numpy as np
        import pyopencl as cl
        self.np, self.cl = np, cl
        rep = detect()
        if not rep["ok"]:
            raise RuntimeError(rep["reason"])
        info = rep["devices"][min(device_index, len(rep["devices"]) - 1)]
        plat = cl.get_platforms()[info["platform_index"]]
        self.device = plat.get_devices(device_type=cl.device_type.GPU)[info["device_index"]]
        self.name = self.device.name.strip()
        self.ctx = cl.Context([self.device])
        self.queue = cl.CommandQueue(self.ctx)
        with open(KERNEL_FILE, "r", encoding="utf-8") as f:
            src = f.read()
        try:
            self.prg = cl.Program(self.ctx, src).build()
        except cl.RuntimeError as e:
            raise RuntimeError(f"SHAMEHASH kernel failed to compile on {self.name}: {e}")
        self.kernel = cl.Kernel(self.prg, "shamehash_search")
        self.batch = choose_batch(self.device.global_mem_size, self.device.max_mem_alloc_size,
                                  batch)
        mf = cl.mem_flags
        self.pads = cl.Buffer(self.ctx, mf.READ_WRITE, size=self.batch * PAD_BYTES)
        self.count_buf = cl.Buffer(self.ctx, mf.READ_WRITE, size=4)
        self.nonce_buf = cl.Buffer(self.ctx, mf.READ_WRITE, size=MAX_FOUND * 8)
        self.hash_buf = cl.Buffer(self.ctx, mf.READ_WRITE, size=self.batch * 32)
        self.hdr_buf = cl.Buffer(self.ctx, mf.READ_ONLY, size=16 * 8)
        self.tgt_buf = cl.Buffer(self.ctx, mf.READ_ONLY, size=32)
        self.zero = np.zeros(1, dtype=np.uint32)

    def set_work(self, prefix: bytes, target: int):
        np, cl = self.np, self.cl
        cl.enqueue_copy(self.queue, self.hdr_buf, np.array(header_words(prefix), dtype=np.uint64))
        cl.enqueue_copy(self.queue, self.tgt_buf,
                        np.frombuffer(target.to_bytes(32, "big"), dtype=np.uint8).copy())

    def run(self, nonce_start: int, count=None, store=False):
        """Hash `count` nonces from nonce_start. Returns (found_nonces, hashes or None)."""
        np, cl = self.np, self.cl
        n = count or self.batch
        cl.enqueue_copy(self.queue, self.count_buf, self.zero)
        self.kernel.set_args(self.hdr_buf, np.uint64(nonce_start & 0xFFFFFFFFFFFFFFFF),
                             self.tgt_buf, self.pads, self.count_buf, self.nonce_buf,
                             np.uint32(1 if store else 0), self.hash_buf)
        cl.enqueue_nd_range_kernel(self.queue, self.kernel, (n,), None)
        cnt = np.zeros(1, dtype=np.uint32)
        cl.enqueue_copy(self.queue, cnt, self.count_buf).wait()
        found = []
        if cnt[0]:
            nonces = np.zeros(MAX_FOUND, dtype=np.uint64)
            cl.enqueue_copy(self.queue, nonces, self.nonce_buf).wait()
            found = [int(x) for x in nonces[:min(int(cnt[0]), MAX_FOUND)]]
        hashes = None
        if store:
            hb = np.zeros(n * 4, dtype=np.uint64)
            cl.enqueue_copy(self.queue, hb, self.hash_buf).wait()
            hashes = [b"".join(int(hb[i * 4 + j]).to_bytes(8, "little") for j in range(4))
                      for i in range(n)]
        return found, hashes


class CReferenceEngine:
    """The same kernel compiled as plain C and run on the CPU. Used by the tests to
    exercise the whole GPU-miner path on machines without a GPU."""

    def __init__(self, lib_path, batch=64):
        import ctypes
        self.ct = ctypes
        self.lib = ctypes.CDLL(lib_path)
        self.name = "SHAMEHASH C reference (test engine)"
        self.batch = batch
        self.pads = (ctypes.c_uint64 * (batch * 32768))()
        self.hdr = None
        self.tgt = None

    def set_work(self, prefix, target):
        ct = self.ct
        self.hdr = (ct.c_uint64 * 16)(*header_words(prefix))
        self.tgt = (ct.c_uint8 * 32)(*target.to_bytes(32, "big"))

    def run(self, nonce_start, count=None, store=False):
        ct = self.ct
        n = count or self.batch
        cnt = ct.c_uint32(0)
        nonces = (ct.c_uint64 * MAX_FOUND)()
        hashes = (ct.c_uint64 * (n * 4))()
        self.lib.run_batch(self.hdr, ct.c_uint64(nonce_start & 0xFFFFFFFFFFFFFFFF), self.tgt,
                           self.pads, ct.byref(cnt), nonces, ct.c_uint32(1 if store else 0),
                           hashes, ct.c_uint32(n))
        found = list(nonces)[:min(cnt.value, MAX_FOUND)]
        hs = ([b"".join(hashes[i * 4 + j].to_bytes(8, "little") for j in range(4))
               for i in range(n)] if store else None)
        return found, hs


def self_test(engine, samples=8):
    """GPU hashes must equal the CPU reference exactly. Returns (ok, message)."""
    rnd = random.Random()
    prefix = bytes(rnd.getrandbits(8) for _ in range(116))
    start = rnd.getrandbits(63)
    engine.set_work(prefix, (1 << 256) - 1)
    found, hashes = engine.run(start, count=samples, store=True)
    for i in range(samples):
        expect = shamehash(prefix + ((start + i) & 0xFFFFFFFFFFFFFFFF).to_bytes(8, "little"))
        if hashes[i] != expect:
            return False, (f"GPU self-test FAILED on nonce {start + i}: GPU {hashes[i].hex()[:16]}... "
                           f"!= CPU {expect.hex()[:16]}... Mining refused.")
    if len(found) != min(samples, MAX_FOUND):
        return False, "GPU self-test FAILED: target check reported wrong solutions. Mining refused."
    return True, f"GPU self-test passed ({samples} hashes identical to CPU SHAMEHASH)"


# ----------------------------------------------------------------------------- miner
class ThermalGuard:
    def __init__(self, intensity, limit=THERMAL_LIMIT_C, resume=THERMAL_RESUME_C,
                 emergency=THERMAL_EMERGENCY_C, reader=None):
        self.target = intensity
        self.effective = intensity
        self.limit, self.resume, self.emergency = limit, resume, emergency
        self.reader = reader or nvidia_smi
        self.temp = None
        self.reading = None
        self.paused = False
        self.note = ""

    def update(self):
        gpus = self.reader()
        self.reading = gpus[0] if gpus else None
        t = self.reading["temp_c"] if self.reading else None
        self.temp = t
        if t is None:
            self.note = "no temperature reading - mining continues at the set intensity"
            self.paused = False
            self.effective = self.target
            return
        if t >= self.emergency:
            self.paused = True
            self.note = f"EMERGENCY {t:.0f}°C - paused until {self.resume}°C"
        elif self.paused and t <= self.resume:
            self.paused = False
            self.effective = MIN_INTENSITY
            self.note = f"cooled to {t:.0f}°C - resuming gently"
        elif t >= self.limit:
            self.effective = max(MIN_INTENSITY, self.effective - 10)
            self.note = f"{t:.0f}°C is above {self.limit}°C - easing off to {self.effective}%"
        elif t <= self.resume and self.effective < self.target:
            self.effective = min(self.target, self.effective + 5)
            self.note = f"{t:.0f}°C - back up to {self.effective}%"
        else:
            if not self.paused:
                self.note = f"{t:.0f}°C - OK"


class GpuMiner:
    """Same interface as miner.Miner (run / stop / status), hashing on the GPU."""

    def __init__(self, node_url, address, intensity=DEFAULT_INTENSITY, log=print,
                 stop_event=None, engine=None, device_index=0, batch=None, max_blocks=None,
                 thermal_reader=None):
        self.node = node_url.rstrip("/")
        self.address = address
        self.intensity = max(MIN_INTENSITY, min(100, int(intensity)))
        self.log = log
        self.stop_event = stop_event or threading.Event()
        self.engine = engine
        self.device_index = device_index
        self.batch = batch
        self.max_blocks = max_blocks
        self.guard = ThermalGuard(self.intensity, reader=thermal_reader)
        self.found = 0
        self.earned = 0
        self.rate = 0.0
        self.history = collections.deque(maxlen=180)
        self.total_hashes = 0
        self.started = time.time()
        self.height = None
        self.last_block = None
        self.state = "starting"
        self.threads = 0
        self.device = None
        self.error = None
        self.rejected_gpu_solutions = 0

    def stop(self):
        self.stop_event.set()

    def prepare(self):
        """Detect + compile + self-test. Raises RuntimeError with a clear reason on failure."""
        self.state = "detecting GPU"
        if self.engine is None:
            rep = detect()
            if not rep["ok"]:
                raise RuntimeError(rep["reason"] + (f" {rep['install_hint']}" if rep["install_hint"] else ""))
            self.log(f"[gpu] detected: {rep['devices'][0]['name']} "
                     f"({rep['devices'][0]['global_mem_mb']} MB, {rep['devices'][0]['opencl_version']})")
            self.state = "compiling SHAMEHASH kernel"
            self.engine = OpenCLEngine(self.device_index, self.batch)
        self.device = self.engine.name
        self.state = "self-testing GPU"
        ok, msg = self_test(self.engine)
        self.log(f"[gpu] {msg}")
        if not ok:
            raise RuntimeError(msg)
        self.log(f"[gpu] {self.device}: batch {self.engine.batch} nonces "
                 f"({self.engine.batch * PAD_BYTES // (1 << 20)} MB scratch), intensity {self.intensity}%")

    def run(self):
        disable_power_throttling()
        keep_awake(True)
        try:
            try:
                self.prepare()
            except Exception as e:
                self.error = str(e)
                self.state = "refused"
                self.log(f"[gpu] NOT MINING: {e}")
                return 0
            self._loop()
        finally:
            keep_awake(False)
            self.rate = 0.0
            if self.state != "refused":
                self.state = "stopped"
            self.log("[gpu] stopped")
        return self.found

    def _loop(self):
        self.log(f"{params.COIN_NAME} GPU miner | {params.ALGORITHM} | {self.device}")
        self.log(f"  payout : {self.address}")
        self.log(f"  fees   : {fmt(params.DEV_FEE)} + all network fees, paid together every "
                 f"{params.DEV_FEE_INTERVAL} blocks (~1 hour) to developer {params.DEVELOPER}")
        self.log(f"  reward : {fmt(params.block_reward(1))} at launch, halving every "
                 f"{params.HALVING_YEARS} years ({params.HALVING_INTERVAL:,} blocks)")
        block, tip, last_template, last_tip_check = None, None, 0, 0
        nonce = 0
        last_sample, sample_hashes = time.time(), 0
        last_log, last_thermal = 0, 0
        self.state = "mining"
        while not self.stop_event.is_set() and (self.max_blocks is None
                                                or self.found < self.max_blocks):
            now = time.time()
            if now - last_thermal >= 5:
                last_thermal = now
                self.guard.update()
            if self.guard.paused:
                self.state = "paused (too hot)"
                self.stop_event.wait(2)
                continue
            need_new = block is None or now - last_template > 20
            if not need_new and now - last_tip_check > 1:
                last_tip_check = now
                try:
                    need_new = http_json(self.node + "/info", timeout=5)["tip"] != tip
                except Exception:
                    pass
            if need_new:
                try:
                    block = Block.from_dict(http_json(
                        f"{self.node}/template?address={self.address}", timeout=10))
                except Exception as e:
                    self.state = "waiting for node"
                    self.log(f"[gpu] cannot reach node ({e}); retrying in 5s")
                    block = None
                    self.stop_event.wait(5)
                    continue
                tip, self.height = block.prev_hash, block.height
                self.engine.set_work(block.header_prefix(), block.target)
                nonce = random.getrandbits(63)          # fresh random range per template
                last_template = now
                self.state = "mining"
            t0 = time.perf_counter()               # fine-grained even on Windows
            found, _ = self.engine.run(nonce)
            busy = time.perf_counter() - t0
            n = self.engine.batch
            nonce = (nonce + n) & 0xFFFFFFFFFFFFFFFF
            self.total_hashes += n
            sample_hashes += n
            for fnonce in found:
                block.nonce = fnonce
                block._hash = None
                if int(block.hash, 16) > block.target:      # CPU re-check of every GPU result
                    self.rejected_gpu_solutions += 1
                    self.log("[gpu] WARNING: GPU reported a nonce that fails the CPU check - ignored")
                    continue
                try:
                    r = http_json(self.node + "/submit", block.to_dict(), timeout=15)
                    if r.get("accepted"):
                        self.found += 1
                        self.earned += block.txs[0].amount
                        self.last_block = {"height": block.height, "hash": block.hash,
                                           "time": int(time.time()), "reward": block.txs[0].amount}
                        self.log(f"[gpu] BLOCK FOUND! height {block.height}  {block.hash[:16]}...  "
                                 f"reward {fmt(block.txs[0].amount)}")
                    else:
                        self.log(f"[gpu] block not accepted: {r}")
                except Exception as e:
                    self.log(f"[gpu] submit failed: {e}")
                block = None                              # start straight on the next block
                break
            # intensity: hash for `busy` seconds, rest for busy*(100-I)/I seconds
            eff = self.guard.effective
            if eff < 100 and busy > 0:
                self.stop_event.wait(busy * (100 - eff) / eff)
            now = time.time()
            if now - last_sample >= 2:
                self.rate = sample_hashes / (now - last_sample)
                self.history.append((int(now), round(self.rate, 1)))
                last_sample, sample_hashes = now, 0
            if now - last_log >= 10:
                last_log = now
                temp = f"{self.guard.temp:.0f}°C" if self.guard.temp is not None else "temp n/a"
                self.log(f"[gpu] {self.rate:,.0f} H/s | {temp} | intensity {self.guard.effective}% "
                         f"| height {self.height} | blocks found {self.found}")

    def status(self):
        g = self.guard
        return {"device_type": "gpu", "state": self.state, "threads": 0, "address": self.address,
                "hashrate": round(self.rate, 1), "found": self.found, "earned": self.earned,
                "earned_fmt": fmt(self.earned), "total_hashes": self.total_hashes,
                "uptime": int(time.time() - self.started), "height": self.height,
                "last_block": self.last_block, "history": list(self.history),
                "gpu": {"device": self.device, "intensity": self.intensity,
                        "effective_intensity": g.effective, "temp_c": g.temp,
                        "reading": g.reading, "thermal_note": g.note,
                        "limits": {"reduce_c": g.limit, "resume_c": g.resume,
                                   "emergency_c": g.emergency, "min_intensity": MIN_INTENSITY},
                        "batch": getattr(self.engine, "batch", None),
                        "rejected_solutions": self.rejected_gpu_solutions},
                "error": self.error}


# ----------------------------------------------------------------------------- pool mining
def parse_stratum_url(url: str):
    """'stratum+tcp://host:3333' -> ('host', 3333)."""
    u = url.strip()
    for pre in ("stratum+tcp://", "stratum://", "tcp://"):
        if u.lower().startswith(pre):
            u = u[len(pre):]
            break
    u = u.rstrip("/")
    host, _, port = u.rpartition(":")
    if not host or not port.isdigit():
        raise ValueError(f"pool address must look like stratum+tcp://host:3333 (got {url!r})")
    return host.strip("[]"), int(port)


class _Lines:
    """Reads newline-ended messages from a socket. Unlike sock.makefile(), a read timeout never
    loses part of a message."""

    def __init__(self, sock, limit=65536):
        self.sock, self.buf, self.limit = sock, b"", limit

    def readline(self):
        """Returns one line (bytes), b"" when the connection closed, or raises socket.timeout."""
        while b"\n" not in self.buf:
            if len(self.buf) > self.limit:
                raise ConnectionError("message from pool too long")
            chunk = self.sock.recv(65536)
            if not chunk:
                return b""
            self.buf += chunk
        line, _, self.buf = self.buf.partition(b"\n")
        return line + b"\n"


class PoolGpuMiner(GpuMiner):
    """Mines on a SHAME COIN pool (shamehash-stratum/1) with the same GPU engine, self-test,
    CPU re-check and heat guard as solo mining. Shares are found against the pool's share target."""

    SILENCE_LIMIT = 120              # seconds without any message from the pool -> reconnect
    REPLY_LIMIT = 60                 # seconds a share may wait for an answer -> reconnect
    MAX_SHARES_PER_SECOND = 15       # above this, ask the pool for harder shares instead of flooding it

    def __init__(self, pool_url, address, worker="", ref="", **kw):
        super().__init__(node_url="", address=address, **kw)
        from . import crypto
        # who told you about the pool (sent as the stratum password; the pool records it once)
        self.ref = ref.strip() if ref and crypto.is_valid_address(ref.strip()) and ref.strip() != address else ""
        self.pool_url = pool_url
        self.host, self.port = parse_stratum_url(pool_url)
        self.worker = "".join(ch for ch in worker if ch.isalnum() or ch in "-_")[:32] or "rig1"
        self.login = f"{address}.{self.worker}"
        self.sock = None
        self.conn = 0                    # connection number; old connections' messages are ignored
        self.wlock = threading.Lock()
        self.jlock = threading.Lock()
        self.extranonce = None
        self.job = None                  # (job_id, prefix bytes, height, block_target)
        self.share_target = None
        self.version = 0                 # bumps whenever the work changes
        self.accepted = self.rejected = self.stale = 0
        self.last_reject = ""
        self.pending = {}                # msg id -> sent time
        self.msg_id = 10
        self.connected = False
        self.last_msg = 0.0
        self.sent_times = collections.deque()     # when recent (non-block) shares were sent
        self.last_suggest = 0.0

    # ---------------------------------------------------------------- connection
    def _send(self, method, params_):
        with self.wlock:
            self.msg_id += 1
            mid = self.msg_id
            data = (json.dumps({"id": mid, "method": method, "params": params_}) + "\n").encode()
            self.sock.sendall(data)
            return mid

    def _drop(self, why=""):
        """Close the current connection; the mining loop reconnects."""
        if self.connected and why:
            self.log(f"[pool] {why} - reconnecting")
        self.connected = False
        self.conn += 1
        s, self.sock = self.sock, None
        if s is not None:
            for fn in (lambda: s.shutdown(socket.SHUT_RDWR), s.close):
                try:
                    fn()
                except OSError:
                    pass
        with self.jlock:
            self.job, self.share_target = None, None
            self.pending.clear()

    def _handle(self, msg, conn):
        m = msg.get("method")
        if m == "mining.set_target":
            t = int(str(msg["params"][0]), 16)
            if t <= 0:
                raise ValueError("bad target")
            with self.jlock:
                if conn == self.conn:
                    self.share_target = t
                    self.version += 1
        elif m == "mining.notify":
            jid, prefix, height, btarget = msg["params"][:4]
            pre = bytes.fromhex(prefix)
            if len(pre) != 116:
                raise ValueError("bad job")
            with self.jlock:
                if conn == self.conn:
                    self.job = (str(jid), pre, int(height), int(str(btarget), 16))
                    self.height = int(height)
                    self.version += 1
        elif msg.get("id") == 2:
            if msg.get("result") is not True:
                err = msg.get("error") or [24, "login refused"]
                self.error = f"pool refused the login: {err[1] if isinstance(err, list) and len(err) > 1 else err}"
                self.log(f"[pool] {self.error}")
                self.state = "refused"
                self.stop_event.set()
        else:
            with self.jlock:
                if conn != self.conn or self.pending.pop(msg.get("id"), None) is None:
                    return
            if msg.get("result") is True:
                self.accepted += 1
            else:
                err = msg.get("error") or [20, "rejected"]
                if isinstance(err, list) and err and err[0] == 21:
                    self.stale += 1
                else:
                    self.rejected += 1
                    self.last_reject = str(err[1] if isinstance(err, list) and len(err) > 1 else err)
                    self.log(f"[pool] share rejected: {self.last_reject}")

    def _reader(self, sock, f, conn):
        while not self.stop_event.is_set() and conn == self.conn:
            try:
                line = f.readline()
            except socket.timeout:
                continue                   # the mining loop watches for a silent pool
            except (OSError, ValueError):
                break
            if not line:
                break
            self.last_msg = time.time()
            try:
                msg = json.loads(line)
                if isinstance(msg, dict):
                    self._handle(msg, conn)
            except Exception:              # one odd message must never stop the miner
                continue
        if conn == self.conn:
            self.connected = False

    def _connect(self):
        self._drop()
        sock = socket.create_connection((self.host, self.port), timeout=15)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass
        f = _Lines(sock)
        try:
            sock.sendall((json.dumps({"id": 1, "method": "mining.subscribe",
                                      "params": [f"SHAMEMINER/{params.VERSION}"]}) + "\n").encode())
            r = {}
            for _ in range(20):            # the subscribe answer (skip anything else first)
                line = f.readline()
                if not line:
                    raise ConnectionError("pool closed the connection")
                try:
                    r = json.loads(line)
                except ValueError:
                    raise ConnectionError("that address is not a SHAME COIN pool") from None
                if isinstance(r, dict) and r.get("id") == 1:
                    break
            res = r.get("result") if isinstance(r, dict) else None
            if not isinstance(res, dict) or "extranonce" not in res:
                raise ConnectionError(f"pool refused subscribe: {r.get('error') if isinstance(r, dict) else r}")
            if res.get("protocol") not in (None, "shamehash-stratum/1"):
                raise ConnectionError(f"pool speaks {res.get('protocol')}, not shamehash-stratum/1")
            extranonce = int(res["extranonce"], 16) & 0xFFFF
        except Exception:
            sock.close()
            raise
        sock.settimeout(5)                 # reader wakes up regularly; silence is checked separately
        self.sock = sock
        self.extranonce = extranonce
        conn = self.conn
        self.last_msg = time.time()
        self.connected = True
        threading.Thread(target=self._reader, args=(sock, f, conn), daemon=True).start()
        with self.wlock:                   # id 2 = the login; its answer is checked by the reader
            sock.sendall((json.dumps({"id": 2, "method": "mining.authorize",
                                      "params": [self.login, f"ref={self.ref}" if self.ref else "x"]})
                          + "\n").encode())
        self.log(f"[pool] connected to {self.host}:{self.port} as {self.worker} "
                 f"(extranonce {self.extranonce:04x})")

    # ---------------------------------------------------------------- mining loop
    def _loop(self):
        self.log(f"{params.COIN_NAME} GPU pool miner | {params.ALGORITHM} | {self.device}")
        self.log(f"  pool   : {self.pool_url}")
        self.log(f"  payout : {self.address}  (worker {self.worker})")
        backoff = 5
        fails = 0
        last_sample, sample_hashes = time.time(), 0
        last_log, last_thermal = 0, 0
        version, counter = -1, 0
        while not self.stop_event.is_set():
            if not self.connected:
                self.state = "connecting to pool"
                try:
                    self._connect()
                    backoff = 5
                    fails = 0
                    self.error = None
                except Exception as e:
                    fails += 1
                    self.error = f"cannot connect to the pool {self.host}:{self.port}"
                    self.log(f"[pool] cannot connect to {self.host}:{self.port} ({e}); retrying in {backoff}s")
                    if fails == 2:
                        self.log("[pool] Is the pool running? Start it with 31_START_POOL.bat (it needs the node). "
                                 "If the pool is on THIS PC, mine on it directly: --pool stratum+tcp://127.0.0.1:3333 "
                                 "(home routers usually can't connect to their own public IP from inside).")
                    self.stop_event.wait(backoff)
                    backoff = min(60, backoff * 2)
                    continue
                version = -1
            now = time.time()
            if now - self.last_msg > self.SILENCE_LIMIT:
                self._drop(f"no message from the pool for {self.SILENCE_LIMIT}s")
                continue
            with self.jlock:
                oldest = min(self.pending.values(), default=None)
            if oldest is not None and now - oldest > self.REPLY_LIMIT:
                self._drop(f"the pool did not answer shares for {self.REPLY_LIMIT}s")
                continue
            if now - last_thermal >= 5:
                last_thermal = now
                self.guard.update()
            if self.guard.paused:
                self.state = "paused (too hot)"
                self.stop_event.wait(2)
                continue
            with self.jlock:
                job, target, v = self.job, self.share_target, self.version
            if job is None or target is None:
                self.state = "waiting for work from pool"
                self.stop_event.wait(0.2)
                continue
            if v != version:
                version = v
                self.engine.set_work(job[1], target)
                counter = random.getrandbits(47)
                self.state = "mining"
            nonce = (self.extranonce << 48) | counter
            t0 = time.perf_counter()               # fine-grained even on Windows
            found, _ = self.engine.run(nonce)
            busy = time.perf_counter() - t0
            n = self.engine.batch
            counter = (counter + n) & ((1 << 48) - 1)
            self.total_hashes += n
            sample_hashes += n
            for fnonce in found:
                if fnonce >> 48 != self.extranonce:
                    continue
                h = int.from_bytes(shamehash(job[1] + fnonce.to_bytes(8, "little")), "big")
                if h > target:                         # CPU re-check of every GPU result
                    self.rejected_gpu_solutions += 1
                    self.log("[gpu] WARNING: GPU reported a nonce that fails the CPU check - ignored")
                    continue
                is_block = h <= job[3]
                now2 = time.time()
                while self.sent_times and now2 - self.sent_times[0] > 1:
                    self.sent_times.popleft()
                if not is_block and len(self.sent_times) >= self.MAX_SHARES_PER_SECOND:
                    # finding shares faster than the pool wants them: ask for harder ones
                    if now2 - self.last_suggest > 5:
                        self.last_suggest = now2
                        try:
                            cur = (1 << 256) // (target + 1)
                            with self.wlock:
                                self.msg_id += 1
                                self.sock.sendall((json.dumps({"id": self.msg_id, "method": "mining.suggest_difficulty",
                                                               "params": [max(2, cur * 4)]}) + "\n").encode())
                        except (OSError, AttributeError):
                            pass
                    continue
                if not is_block:
                    self.sent_times.append(now2)
                try:
                    with self.jlock:
                        mid = self._send("mining.submit", [self.login, job[0], format(fnonce, "016x")])
                        self.pending[mid] = time.time()
                    if h <= job[3]:
                        self.found += 1
                        self.last_block = {"height": job[2], "time": int(time.time())}
                        self.log(f"[pool] this share solved block {job[2]}! The pool shares the reward (PPLNS).")
                except (OSError, AttributeError) as e:
                    self._drop(f"lost connection ({e})")
                    break
            eff = self.guard.effective
            if eff < 100 and busy > 0:
                self.stop_event.wait(busy * (100 - eff) / eff)
            now = time.time()
            if now - last_sample >= 2:
                self.rate = sample_hashes / (now - last_sample)
                self.history.append((int(now), round(self.rate, 1)))
                last_sample, sample_hashes = now, 0
            if now - last_log >= 10:
                last_log = now
                temp = f"{self.guard.temp:.0f}°C" if self.guard.temp is not None else "temp n/a"
                diff = (1 << 256) // (target + 1)
                self.log(f"[pool] {self.rate:,.0f} H/s | {temp} | intensity {self.guard.effective}% | "
                         f"shares accepted {self.accepted}, rejected {self.rejected}, stale {self.stale} | "
                         f"share difficulty {diff:,}")
        self._drop()

    def status(self):
        st = super().status()
        st.update({"mode": "pool", "pool": self.pool_url, "worker": self.worker,
                   "connected": self.connected, "shares_accepted": self.accepted,
                   "shares_rejected": self.rejected, "shares_stale": self.stale,
                   "last_reject": self.last_reject})
        return st
