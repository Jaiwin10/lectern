import time
from concurrent.futures import ThreadPoolExecutor

from app import pace


def test_callers_take_turns():
    start = time.monotonic()
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda _: pace.wait_turn("test", 0.05), range(4)))
    assert 0.14 < time.monotonic() - start < 0.6
    pace.wait_turn("another", 5)  # a different service doesn't wait
    assert time.monotonic() - start < 1
