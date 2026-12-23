"""I1: which refusals count, on a provider that answers in either order."""

import pytest

from citelab.clients import Reply
from citelab.suites.base import CaseFailed
from citelab.suites.contract_roles import _expect_refused
from suites.checks_roles_validate import CHECKS
from suites.harness import Check, assert_broken, assert_good

TOKEN_FIRST = {"token_first": True}
ORDER_CASES = ["I1.1", "I1.2", "I1.3", "I1.4", "I1.5", "I1.7"]


@pytest.mark.parametrize("case_id", ORDER_CASES)
def test_a_provider_that_checks_the_token_first_still_passes(case_id, tmp_path, pki, ids):
    assert_good(case_id, Check(CHECKS[case_id].defect, TOKEN_FIRST), tmp_path, pki, ids)


@pytest.mark.parametrize("case_id", ["I1.1", "I1.2"])
def test_a_token_first_provider_with_the_defect_still_fails(case_id, tmp_path, pki, ids):
    assert_broken(case_id, Check(CHECKS[case_id].defect, TOKEN_FIRST), tmp_path, pki, ids)


@pytest.mark.parametrize("reply", [Reply(401), Reply(403)])
def test_either_status_is_a_refusal_when_both_factors_are_wrong(reply):
    _expect_refused({"put": reply}, (401, 403))


@pytest.mark.parametrize(
    "reply", [Reply(200), Reply(202), Reply(500), Reply(404), Reply(0, failure="timeout")]
)
def test_anything_else_is_not_a_refusal(reply):
    with pytest.raises(CaseFailed):
        _expect_refused({"put": reply}, (401, 403), closed=True)


@pytest.mark.parametrize("failure", ["tls", "transport"])
def test_a_closed_connection_is_a_refusal_only_where_the_case_allows_it(failure):
    _expect_refused({"ground": Reply(0, failure=failure)}, (403,), closed=True)
    with pytest.raises(CaseFailed, match=failure):
        _expect_refused({"ground": Reply(0, failure=failure)}, (403,))


def test_a_third_identity_answered_401_is_not_a_refusal():
    with pytest.raises(CaseFailed, match="got 401"):
        _expect_refused({"ground": Reply(401)}, (403,), closed=True)
