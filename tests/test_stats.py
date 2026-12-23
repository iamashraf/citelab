"""wilson: the 95% interval on a rate, hand checked at three points."""

import pytest

from citelab.stats import wilson


def pct(k: int, n: int) -> tuple[float, float]:
    low, high = wilson(k, n)
    return round(low * 100, 1), round(high * 100, 1)


def test_known_values_checked_by_hand():
    assert pct(0, 10) == (0.0, 27.8)
    assert pct(10, 10) == (72.2, 100.0)
    assert pct(5, 10) == (23.7, 76.3)


def test_no_trials_is_the_whole_range():
    assert wilson(0, 0) == (0.0, 1.0)


def test_the_interval_holds_the_rate_and_stays_in_zero_to_one():
    for n in range(1, 40):
        for k in range(n + 1):
            low, high = wilson(k, n)
            assert 0.0 <= low <= k / n <= high <= 1.0


def test_zero_successes_never_gives_a_negative_zero():
    assert str(wilson(0, 7)[0]) == "0.0"


@pytest.mark.parametrize(("k", "n"), [(-1, 5), (6, 5), (1, 0)])
def test_k_outside_zero_to_n_is_an_error(k, n):
    with pytest.raises(ValueError):
        wilson(k, n)
