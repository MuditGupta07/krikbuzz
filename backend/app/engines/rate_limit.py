import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    def __init__(self, max_requests: int = 5, window_seconds: float = 10.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._events: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, now: float | None = None) -> tuple[bool, float]:
        """
        Check whether `key` is permitted to proceed at timestamp `now`.
        Returns (allowed, retry_after_seconds).
        """
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.window_seconds
        bucket = self._events[key]

        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= self.max_requests:
            retry_after = max(0.0, self.window_seconds - (ts - bucket[0]))
            return False, retry_after

        bucket.append(ts)
        return True, 0.0

    def reset(self, key: str | None = None) -> None:
        if key is None:
            self._events.clear()
        else:
            self._events.pop(key, None)


chat_rate_limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=10.0)
