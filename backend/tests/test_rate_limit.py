from app.engines.rate_limit import SlidingWindowRateLimiter


def test_allows_up_to_limit_then_blocks():
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=10.0)
    for i in range(5):
        allowed, retry_after = limiter.allow("u1", now=100.0 + i)
        assert allowed is True
        assert retry_after == 0.0

    allowed, retry_after = limiter.allow("u1", now=104.5)
    assert allowed is False
    assert retry_after > 0.0


def test_sliding_window_releases_old_events():
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=10.0)
    for i in range(5):
        assert limiter.allow("u1", now=10.0 + i)[0] is True

    # Still blocked at t=19.9 (event at t=10.0 is still inside 10s window)
    assert limiter.allow("u1", now=19.9)[0] is False

    # Allowed at t=20.0 (event at t=10.0 expired)
    assert limiter.allow("u1", now=20.0)[0] is True

    # Next one blocked again until t=21.0
    assert limiter.allow("u1", now=20.5)[0] is False
    assert limiter.allow("u1", now=21.0)[0] is True


def test_users_have_independent_windows():
    limiter = SlidingWindowRateLimiter(max_requests=5, window_seconds=10.0)
    for _ in range(5):
        assert limiter.allow("u1", now=1.0)[0] is True

    assert limiter.allow("u1", now=2.0)[0] is False
    assert limiter.allow("u2", now=2.0)[0] is True
