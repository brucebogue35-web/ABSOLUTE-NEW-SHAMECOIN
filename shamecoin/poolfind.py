"""Which pool to mine on, when none is given. SHAME COIN by Bruce Bogue."""

import json
import urllib.request

from . import params


def _get(url, timeout):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode())


def local_pool_url(stats_port=19421):
    """A pool running on this PC (31_START_POOL.bat). Miners on the same PC must connect to it
    directly: most home routers can't loop a connection to their own public IP back inside."""
    try:
        st = _get(f"http://127.0.0.1:{stats_port}/stats", 2)
        port = int(st["pool"].get("stratum_port") or 0)
        if not port:                               # older pool: read the port off its public address
            port = int(str(st["pool"].get("stratum", "")).rsplit(":", 1)[-1])
        return f"stratum+tcp://127.0.0.1:{port}"
    except Exception:
        return ""


def official_pool_url():
    """The official pool, as listed in the official node list on the official website."""
    for src in params.SEED_LIST_URLS:
        try:
            doc = _get(src, 10)
            for p in doc.get("pools") or []:
                if isinstance(p, str) and p.lower().startswith("stratum+tcp://"):
                    return p
        except Exception:
            continue
    return ""


def find_pool(given=""):
    """Returns (pool url, where it came from). url is "" if no pool can be found."""
    if given:
        return given, "given"
    url = local_pool_url()
    if url:
        return url, "your own pool, running on this PC"
    url = official_pool_url()
    if url:
        return url, "the official SHAME COIN pool (from the official node list)"
    return "", ""
