"""In-process pub/sub for the counsellor console's live feed (WebSocket /api/console/live).

ponytail: process-local fan-out; run one app process, or swap for Redis pub/sub / Mongo change streams
when scaling horizontally.
"""

from __future__ import annotations

import asyncio
from contextlib import suppress

_subscribers: set[asyncio.Queue] = set()


def subscribe() -> asyncio.Queue:
    q: asyncio.Queue = asyncio.Queue(maxsize=200)
    _subscribers.add(q)
    return q


def unsubscribe(q: asyncio.Queue) -> None:
    _subscribers.discard(q)


def publish(event: dict) -> None:
    for q in list(_subscribers):
        with suppress(asyncio.QueueFull):  # a stalled client drops events rather than blocking turns
            q.put_nowait(event)


def subscriber_count() -> int:
    return len(_subscribers)
