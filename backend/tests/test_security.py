from app.core.security import (RateLimiter, create_access_token, decode_access_token, hash_password,
                               verify_password)


def test_password_roundtrip():
    h = hash_password("correct horse battery")
    assert h != "correct horse battery" and verify_password("correct horse battery", h)
    assert not verify_password("wrong", h)
    assert not verify_password("x", "garbage")


def test_token_roundtrip_and_tamper():
    t = create_access_token("user123")
    assert decode_access_token(t) == "user123"
    assert decode_access_token(t[:-2] + "xx") is None
    assert decode_access_token("not.a.token") is None


def test_rate_limiter_window():
    rl = RateLimiter(3, window_seconds=10)
    assert [rl.allow("k", now=t) for t in (0, 1, 2, 3)] == [True, True, True, False]
    assert rl.allow("other", now=3)
    assert rl.allow("k", now=11)  # earliest hits aged out
