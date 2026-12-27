"""The sums of the load test. The test itself runs by hand (benchmarks/load/run.py)."""

import pytest
from benchmarks.load.run import percentile, summary

pytestmark = pytest.mark.unit


def test_percentile_is_the_nearest_rank() -> None:
    values = [float(n) for n in range(100, 0, -1)]
    assert [percentile(values, p) for p in (50, 95, 99)] == [50, 95, 99]
    assert percentile([7.0], 99) == 7
    assert percentile([1.0, 2.0], 50) == 1


def test_a_refused_or_lost_answer_is_an_error() -> None:
    found = summary([("/cases", 0.01, 200), ("/cases", 0.03, 503), ("/cases", 0.02, 0)], 2.0)
    assert (found["requests"], found["failed"], found["per_second"]) == (3, 2, 1.5)
    assert found["error_percent"] == pytest.approx(66.67, abs=0.01)
    assert (found["p50"], found["p99"]) == (20, 30)
