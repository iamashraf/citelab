"""Every defect has a case, and no case names a defect that does not exist."""

from citelab.fake import DEFECTS
from fake import test_fake_defects_auth as auth
from fake import test_fake_defects_docs as docs
from fake import test_fake_defects_more as more
from fake import test_fake_defects_read as read

TABLES = [read.CASES, auth.CASES, docs.CASES, more.CASES]


def test_every_defect_has_exactly_one_case():
    names = [name for table in TABLES for name in table]
    assert sorted(names) == sorted(set(names))
    assert set(names) == set(DEFECTS)
