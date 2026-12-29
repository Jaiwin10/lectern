"""Takes turns calling a service, so all workers together stay inside its limits."""

from __future__ import annotations

import threading
import time
from functools import lru_cache
from typing import Any

from .config import settings

_lock = threading.Lock()
_next_slot: dict[str, float] = {}

# Reserves the next free moment, shared by every worker through Redis.
_RESERVE = """
local now = redis.call('TIME'); now = now[1] + now[2] / 1000000
local slot = math.max(now, tonumber(redis.call('GET', KEYS[1]) or '0'))
redis.call('SET', KEYS[1], string.format('%.3f', slot + tonumber(ARGV[1])), 'EX', 600)
return tostring(slot - now)
"""


@lru_cache(maxsize=1)
def _redis() -> Any:
    import redis
    return redis.Redis.from_url(settings.redis_url, socket_timeout=5)


def wait_turn(service: str, gap: float) -> None:
    """Wait until at least `gap` seconds after the previous caller's turn."""
    if settings.job_backend == "celery":
        wait = float(_redis().eval(_RESERVE, 1, f"lectern:turn:{service}", gap))
    else:
        with _lock:
            now = time.monotonic()
            slot = max(now, _next_slot.get(service, 0.0))
            _next_slot[service] = slot + gap
        wait = slot - now
    if wait > 0:
        time.sleep(wait)
