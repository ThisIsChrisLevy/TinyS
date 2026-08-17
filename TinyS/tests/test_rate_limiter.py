import pytest

from crawler.rate_limiter import RateLimiter


class FakeClock:
    """Deterministic clock so tests don't do real sleeping."""

    def __init__(self, start: float = 0.0):
        self.t = start

    def now(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt


def test_first_call_never_waits():
    clock = FakeClock(100.0)
    slept = []
    limiter = RateLimiter(default_delay=1.0, clock=clock.now, sleep=slept.append)
    limiter.wait("example.com")
    assert slept == []


def test_waits_for_remaining_delay():
    clock = FakeClock(100.0)
    slept = []

    def fake_sleep(seconds):
        slept.append(seconds)
        clock.advance(seconds)

    limiter = RateLimiter(default_delay=1.0, clock=clock.now, sleep=fake_sleep)
    limiter.wait("example.com")
    clock.advance(0.3)
    limiter.wait("example.com")
    assert slept == pytest.approx([0.7])


def test_no_wait_once_enough_time_has_passed():
    clock = FakeClock(100.0)
    slept = []
    limiter = RateLimiter(default_delay=1.0, clock=clock.now, sleep=slept.append)
    limiter.wait("example.com")
    clock.advance(2.0)
    limiter.wait("example.com")
    assert slept == []


def test_delay_override_takes_precedence_over_default():
    clock = FakeClock(100.0)
    slept = []

    def fake_sleep(seconds):
        slept.append(seconds)
        clock.advance(seconds)

    limiter = RateLimiter(default_delay=1.0, clock=clock.now, sleep=fake_sleep)
    limiter.wait("example.com", delay_override=5.0)
    clock.advance(1.0)
    limiter.wait("example.com", delay_override=5.0)
    assert slept == [4.0]


def test_domains_are_tracked_independently():
    clock = FakeClock(100.0)
    slept = []
    limiter = RateLimiter(default_delay=1.0, clock=clock.now, sleep=slept.append)
    limiter.wait("a.com")
    limiter.wait("b.com")
    assert slept == []
