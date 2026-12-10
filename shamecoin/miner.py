"""SHAME COIN miner control - GPU ONLY.

SHAME COIN is mined on the GPU only (OpenCL, see gpu.py). There is no CPU miner.
This controller runs the GPU miner inside the node so the dashboard's START / STOP
buttons can control it. Mining is refused unless a GPU is detected, the SHAMEHASH
kernel compiles on it and it passes the bit-for-bit self-test.
"""

import threading

from .wallet import fmt


class MinerController:
    """Runs the GPU miner inside the node so the dashboard can start and stop it."""

    def __init__(self, node_url, log=print):
        self.node_url = node_url
        self.log = log
        self.miner = None
        self.thread = None
        self.lock = threading.Lock()
        self.last_error = None
        self.mode = "solo"                 # "solo" = blocks pay you directly; "pool" = mine on a pool
        self.pool_url = ""
        self.pool_where = ""

    @property
    def running(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, address, intensity=None, engine=None, mode="solo", pool="", ref=""):
        """Start GPU mining, solo (into this node) or on a pool.
        Raises RuntimeError (with the reason) if no GPU is detected or no pool can be found."""
        from . import gpu
        from .poolfind import find_pool
        mode = "pool" if str(mode).lower() == "pool" else "solo"
        with self.lock:
            if self.running:
                return False
            self.last_error = None
            if engine is None:
                rep = gpu.detect()
                if not rep["ok"]:
                    raise RuntimeError(rep["reason"] + (" " + rep["install_hint"]
                                                        if rep["install_hint"] else ""))
            if mode == "pool":
                url, where = find_pool(pool)
                if not url:
                    raise RuntimeError("no pool found. Start your pool (31_START_POOL.bat), or check that "
                                       "the official website is online.")
                gpu.parse_stratum_url(url)          # raises ValueError on a bad address
                import socket as _s
                self.miner = gpu.PoolGpuMiner(url, address, worker=_s.gethostname(), ref=ref,
                                              intensity=intensity or gpu.DEFAULT_INTENSITY,
                                              log=self.log, engine=engine)
                self.pool_url, self.pool_where = url, where if not pool else "given"
                self.log(f"[miner] pool mining on {url} ({self.pool_where})")
            else:
                self.miner = gpu.GpuMiner(self.node_url, address, intensity or gpu.DEFAULT_INTENSITY,
                                          log=self.log, engine=engine)
                self.pool_url, self.pool_where = "", ""
            self.mode = mode
            self.thread = threading.Thread(target=self._run, name="shame-gpu-miner", daemon=True)
            self.thread.start()
            return True

    def _run(self):
        try:
            self.miner.run()
        except Exception as e:                    # never take the node down
            self.last_error = str(e)
            self.log(f"[gpu] crashed: {e}")

    def stop(self, wait=True):
        with self.lock:
            if not self.miner:
                return False
            self.miner.stop()
            t = self.thread
        if wait and t:
            t.join(timeout=15)
        return True

    def status(self):
        from . import gpu
        base = {"running": self.running, "error": self.last_error,
                "default_intensity": gpu.DEFAULT_INTENSITY, "mode": self.mode,
                "pool_url": self.pool_url, "pool_where": self.pool_where}
        if self.miner:
            st = self.miner.status()
            err = st.pop("error", None)
            base.update(st)
            base["error"] = self.last_error or err
            if not self.running:
                base["state"] = "refused" if base["error"] else "stopped"
                base["hashrate"] = 0
        else:
            base.update({"device_type": "gpu", "state": "stopped", "hashrate": 0, "found": 0,
                         "earned": 0, "earned_fmt": fmt(0), "history": [], "address": None,
                         "uptime": 0, "last_block": None, "gpu": None})
        return base
