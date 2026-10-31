"""Specification of the shared model pace in app/ai/pacing.py (T-100).

Every test but the last runs a Pacer on FakeClock, which moves only when the pacer sleeps, so
none waits in real time. The last one runs real threads on the real clock for about a second.
"""

import threading
import time
from collections import deque

import pytest

from app.ai.client import ModelUnavailableError
from app.ai.pacing import CALLS_PER_WINDOW, WINDOW_SECONDS, Pacer


class FakeClock:
    """The clock and the sleep of a Pacer: time stands still until the pacer sleeps."""

    def __init__(self) -> None:
        self.now = 0.0
        self.sleeps: list[float] = []

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


def fake_pacer(
    limit: int = CALLS_PER_WINDOW, window: float = WINDOW_SECONDS
) -> tuple[Pacer, FakeClock]:
    """A pacer of the app's own limit and window, on a fake clock that starts at 0."""
    clock = FakeClock()
    return Pacer(limit, window, clock=clock.time, sleep=clock.sleep), clock


def test_twenty_starts_pass_with_no_wait():
    pacer, clock = fake_pacer()

    waits = [pacer.acquire() for _ in range(20)]

    assert waits == [0.0] * 20
    assert clock.sleeps == []


def test_the_21st_start_waits_until_the_first_leaves_the_window():
    pacer, clock = fake_pacer()
    pacer.acquire()  # the first start, at 0
    clock.now = 10.0
    for _ in range(19):
        pacer.acquire()  # the other 19, at 10

    waited = pacer.acquire()

    # The first start leaves the 61-second window at 61, which is 51 seconds after 10.
    assert waited == 51.0
    assert clock.now == 61.0


def test_41_calls_in_a_row_start_20_at_0_20_at_61_and_1_at_122():
    pacer, clock = fake_pacer()
    starts = []

    for _ in range(41):
        pacer.acquire()
        starts.append(clock.now)

    # A start that waited counts from when it was admitted, not from when it asked: call 41
    # waits for the 20 starts made at 61, not for the 20 made at 0.
    assert starts == [0.0] * 20 + [61.0] * 20 + [122.0]


def blocked_until_10(by: str) -> tuple[Pacer, FakeClock]:
    """A pacer that admits no start before 10: its window is full, or a refusal holds it."""
    pacer, clock = fake_pacer(limit=1, window=10.0)
    if by == "window":
        pacer.acquire()  # the one start the window allows, at 0
    else:
        pacer.hold(10)
    return pacer, clock


@pytest.mark.parametrize("by", ["window", "hold"])
@pytest.mark.parametrize(("now", "shown"), [(9.75, 1), (10.0, 0)])
def test_wait_seconds_is_zero_exactly_when_acquire_does_not_wait(by, now, shown):
    pacer, clock = blocked_until_10(by)
    clock.now = now  # a quarter second before the end, or the end itself

    assert pacer.wait_seconds() == shown
    assert (pacer.acquire() == 0) == (shown == 0)


def test_a_shorter_hold_does_not_cut_a_longer_one():
    pacer, _ = fake_pacer()

    pacer.hold(30)
    pacer.hold(5)

    assert pacer.wait_seconds() == 30
    assert pacer.acquire() == 30.0


def test_a_wait_past_the_ceiling_is_refused_with_the_number_wait_seconds_shows():
    pacer, clock = fake_pacer()
    for _ in range(20):
        pacer.acquire()
    clock.now = 0.5  # the 21st call asks half a second later: 60.5 seconds to wait
    shown = pacer.wait_seconds()

    with pytest.raises(ModelUnavailableError) as caught:
        pacer.acquire(wait_ceiling=60)

    assert shown == 61  # 60.5, rounded up
    assert f"about {shown} seconds" in str(caught.value)
    assert clock.sleeps == []  # refused at once, not after waiting
    assert len(pacer._starts) == 20  # and not recorded as a start
    assert caught.value.retry_after == 60.5  # the seconds the 503's Retry-After names


def test_a_wait_of_exactly_the_ceiling_is_admitted():
    pacer, _ = fake_pacer()
    pacer.hold(30)

    assert pacer.acquire(wait_ceiling=30) == 30.0


def test_no_ceiling_never_refuses():
    pacer, _ = fake_pacer()
    pacer.hold(3600)  # an hour, far past any request's ceiling

    assert pacer.acquire(wait_ceiling=None) == 3600.0


class LoggedStarts(deque):
    """A pacer's deque of starts that also records every start in `log`, which is never
    pruned, so a test can see every start the pacer admitted.
    """

    def __init__(self) -> None:
        super().__init__()
        self.log: list[float] = []

    def append(self, start: float) -> None:
        self.log.append(start)
        super().append(start)


def test_threads_share_one_pace():
    # Real threads, the real clock and real sleeps: five starts per 0.2 s, 25 threads at once.
    pacer = Pacer(limit=5, window=0.2)
    starts = LoggedStarts()
    pacer._starts = starts
    threads = [threading.Thread(target=pacer.acquire) for _ in range(25)]

    began = time.monotonic()
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    elapsed = time.monotonic() - began

    assert len(starts.log) == 25  # every thread was admitted
    for start in starts.log:
        in_window = [other for other in starts.log if start <= other < start + 0.2]
        assert len(in_window) <= 5
    # Five per 0.2 s: the last five start at least 0.8 s after the first five.
    assert elapsed >= 0.8
