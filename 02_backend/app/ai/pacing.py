"""One pace for every call to the model provider (T-100): the key allows 20 requests a minute
for the whole app, so every call starts through PACER, which admits at most CALLS_PER_WINDOW
starts in any rolling WINDOW_SECONDS and otherwise waits; a request takes longer instead of
failing with the provider's 429 or null. Threads share it (FastAPI's thread pool, a job's
thread). The pace is per process (the team runs one API process); waiters are not served in
arrival order, which is fine at four users. A wait past the caller's ceiling is refused with
ModelUnavailableError (a request's 503 model_unavailable), so a long queue cannot hold every
worker thread; a job passes no ceiling. wait_seconds() is the estimate the job envelope shows.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable

from app.ai.client import ModelUnavailableError

CALLS_PER_WINDOW = 20
# The provider's minute plus a second: a call reaches the service a little after it starts
# here, and not always equally late, so a start exactly 60 s after the oldest could still be
# the 21st inside the service's own minute.
WINDOW_SECONDS = 61.0
MAX_WAIT_SECONDS = 120.0


class Pacer:
    """Admits at most `limit` call starts in any rolling `window` seconds. The clock and sleep
    are parameters so that tests run in no time.
    """

    def __init__(
        self,
        limit: int = CALLS_PER_WINDOW,
        window: float = WINDOW_SECONDS,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.limit, self.window = limit, window
        self._clock, self._sleep = clock, sleep
        self._starts: deque[float] = deque()  # the starts still inside the window, oldest first
        self._held_until = 0.0  # after a provider 429: no start before this time
        self._lock = threading.Lock()

    def acquire(self, wait_ceiling: float | None = MAX_WAIT_SECONDS) -> float:
        """Wait until a call may start, record the start, and return the seconds waited. A wait
        that would pass `wait_ceiling` is refused instead (None: no ceiling, for a job); the
        error's retry_after is that wait, for the 503's Retry-After header.
        """
        started = self._clock()
        while True:
            with self._lock:
                now = self._clock()
                self._forget_old(now)
                delay = self._delay(now)
                if delay == 0:  # the test wait_seconds() makes, so the two always agree
                    self._starts.append(now)
                    return now - started
            if wait_ceiling is not None and now - started + delay > wait_ceiling:
                raise ModelUnavailableError(
                    f"the shared model budget is used up; about {math.ceil(delay)} seconds "
                    "until the next call",
                    retry_after=delay,
                )
            self._sleep(delay)

    def wait_seconds(self) -> int:
        """The estimated seconds until a call may start: 0 when one may start now."""
        with self._lock:
            now = self._clock()
            self._forget_old(now)
            return math.ceil(self._delay(now))

    def hold(self, seconds: float) -> None:
        """The provider refused a call (HTTP 429 or a null reply): no start for `seconds`."""
        with self._lock:
            self._held_until = max(self._held_until, self._clock() + seconds)

    def reset(self) -> None:
        """Forget every start and hold: an empty pace (each test starts with one)."""
        with self._lock:
            self._starts.clear()
            self._held_until = 0.0

    def _forget_old(self, now: float) -> None:
        # The same sum as _delay's, so float rounding cannot make the two disagree.
        while self._starts and self._starts[0] + self.window <= now:
            self._starts.popleft()

    def _delay(self, now: float) -> float:
        """Seconds until a start may be admitted; the lock is held and the window pruned."""
        until = self._held_until
        if len(self._starts) >= self.limit:
            until = max(until, self._starts[0] + self.window)
        return max(0.0, until - now)


PACER = Pacer()
