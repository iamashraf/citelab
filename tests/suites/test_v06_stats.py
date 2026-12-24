import pytest

from citelab.suites.base import CaseFailed
from citelab.suites.v06_latency import stats


def test_a_path_with_no_samples_and_no_percentiles_passes():
    stats({"samples": 0}, "found")
    stats({"samples": 5}, "none")


@pytest.mark.parametrize(
    "body",
    [
        {"samples": 25, "p50_ms": 900, "p95_ms": 100},
        {"samples": 5, "p50_ms": 900, "p95_ms": 100},
        {"samples": 5, "p50_ms": 1, "p95_ms": 2},
        {"samples": -1},
    ],
)
def test_a_bad_path_fails(body):
    with pytest.raises(CaseFailed):
        stats(body, "found")
