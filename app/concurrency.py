"""Fix for attack A6 (see AI_ATTACKS.md): heavy work must not block the event loop, and
there is a cap on how many heavy requests run at the same time.

`heavy(fn, *args)` runs a blocking function in a worker thread, at most MAX_HEAVY at once.
A request that cannot get a slot within QUEUE_TIMEOUT seconds gets 503 + Retry-After
instead of hanging until the client gives up.
"""
import asyncio
import os

from fastapi import HTTPException
from starlette.concurrency import run_in_threadpool

MAX_HEAVY = int(os.environ.get("MAX_HEAVY", "4"))
QUEUE_TIMEOUT = float(os.environ.get("QUEUE_TIMEOUT", "30"))
_slots = asyncio.Semaphore(MAX_HEAVY)


async def heavy(fn, *args):
    try:
        await asyncio.wait_for(_slots.acquire(), QUEUE_TIMEOUT)
    except asyncio.TimeoutError:
        raise HTTPException(503, "server busy, try again later", headers={"Retry-After": "10"})
    try:
        return await run_in_threadpool(fn, *args)
    finally:
        _slots.release()
