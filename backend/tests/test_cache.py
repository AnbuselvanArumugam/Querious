import threading
import time

from modules import cache


def setup_function():
    cache.clear()


def test_set_and_get():
    cache.set("k", "v", ttl_seconds=5)
    assert cache.get("k") == "v"


def test_missing_key_returns_none():
    assert cache.get("does-not-exist") is None


def test_expiry():
    cache.set("k", "v", ttl_seconds=0.01)
    time.sleep(0.05)
    assert cache.get("k") is None


def test_no_ttl_never_expires():
    cache.set("k", "v", ttl_seconds=None)
    time.sleep(0.02)
    assert cache.get("k") == "v"


def test_invalidate():
    cache.set("k", "v")
    cache.invalidate("k")
    assert cache.get("k") is None


def test_clear():
    cache.set("a", 1)
    cache.set("b", 2)
    cache.clear()
    assert cache.get("a") is None
    assert cache.get("b") is None


def test_concurrent_writes_do_not_crash_or_corrupt():
    # Not a proof of perfect linearizability, but exercises the lock under
    # real contention — this would be flaky/crash-prone without the lock.
    errors = []

    def writer(n):
        try:
            for i in range(200):
                cache.set(f"key-{n}", i, ttl_seconds=None)
                cache.get(f"key-{n}")
        except Exception as e:
            errors.append(e)

    threads = [threading.Thread(target=writer, args=(n,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    for n in range(8):
        assert cache.get(f"key-{n}") == 199
