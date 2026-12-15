"""Live progress of a running photo analysis, so the app can show "42% · Finding damage".

Gemini gives no percentage of its own, so progress is made of real milestones (photos prepared, AI has
read the photos, each damage-box batch finished, images saved) and, inside the long "AI reads the photos"
step, an estimate that creeps towards the end of that step until the real result arrives. It never goes
backwards. Kept in memory (one service process): a restart only loses the progress of running analyses.
"""

import asyncio
import math
import threading
import time

_TTL_SECONDS = 15 * 60
_lock = threading.Lock()
_store: dict[str, dict] = {}


def _cleanup(now: float) -> None:
    for key in [k for k, v in _store.items() if now - v["updated"] > _TTL_SECONDS]:
        del _store[key]


def update(progress_id: str | None, percent: float, stage: str, *, done: bool = False) -> None:
    """Moves progress forward (never back). A no-op without an id."""
    if not progress_id:
        return
    now = time.monotonic()
    with _lock:
        _cleanup(now)
        current = _store.get(progress_id)
        value = int(max(0, min(100, percent)))
        if current and not done:
            value = max(value, current["percent"])
        _store[progress_id] = {"percent": 100 if done else value, "stage": stage, "done": done, "updated": now}


def get(progress_id: str) -> dict:
    with _lock:
        current = _store.get(progress_id)
    if not current:
        return {"percent": 0, "stage": "Waiting to start", "done": False}
    return {"percent": current["percent"], "stage": current["stage"], "done": current["done"]}


async def creep(
    progress_id: str | None, start: float, end: float, stage: str, expected_seconds: float
) -> None:
    """Estimate for a step with no events: climbs from start towards (never reaching) end. Cancel it when the step ends."""
    if not progress_id:
        return
    began = time.monotonic()
    while True:
        elapsed = time.monotonic() - began
        update(progress_id, start + (end - start) * (1 - math.exp(-elapsed / max(1.0, expected_seconds))), stage)
        await asyncio.sleep(1.0)
