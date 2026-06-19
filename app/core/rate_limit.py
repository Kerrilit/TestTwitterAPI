import asyncio
import time
from collections import deque


class AsyncRateLimiter:
    def __init__(
        self,
        *,
        max_per_second: int = 0,
        max_per_minute: int = 0,
    ) -> None:
        self._limits = [
            (max_per_second, 1.0),
            (max_per_minute, 60.0),
        ]
        self._timestamps: dict[float, deque[float]] = {
            window: deque() for limit, window in self._limits if limit > 0
        }
        self._lock = asyncio.Lock()

    async def acquire(self) -> None:
        while True:
            async with self._lock:
                now = time.monotonic()
                wait_for = self._get_wait_seconds(now)
                if wait_for <= 0:
                    for limit, window in self._limits:
                        if limit > 0:
                            self._timestamps[window].append(now)
                    return

            await asyncio.sleep(wait_for)

    def _get_wait_seconds(self, now: float) -> float:
        wait_for = 0.0
        for limit, window in self._limits:
            if limit <= 0:
                continue

            timestamps = self._timestamps[window]
            while timestamps and now - timestamps[0] >= window:
                timestamps.popleft()

            if len(timestamps) >= limit:
                wait_for = max(wait_for, window - (now - timestamps[0]))

        return wait_for
