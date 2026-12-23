"""S-limits-pattern: the published id pattern is judged, never run."""

from types import SimpleNamespace

import pytest

from citelab.suites.base import CaseFailed, CaseSkipped
from citelab.suites.context import CONTRACT_ID_PATTERN
from citelab.suites.contract_limits import id_pattern_published


def pattern_ctx(**limits):
    return SimpleNamespace(limits=limits)


def test_the_contract_pattern_passes_and_an_absent_one_skips():
    id_pattern_published(pattern_ctx(document_id_pattern=CONTRACT_ID_PATTERN))
    with pytest.raises(CaseSkipped):
        id_pattern_published(pattern_ctx())


def test_a_pattern_without_anchors_fails_with_fixed_words():
    with pytest.raises(CaseFailed, match="has no start or end anchors"):
        id_pattern_published(pattern_ctx(document_id_pattern=CONTRACT_ID_PATTERN[1:-1]))


@pytest.mark.parametrize("published", ["[a-z]+", 5, "(a|a)*" * 20 + "b", None])
def test_any_other_pattern_fails_without_echoing_it(published):
    with pytest.raises(CaseFailed) as err:
        id_pattern_published(pattern_ctx(document_id_pattern=published))
    assert str(err.value) == "document_id_pattern differs from the contract pattern"
