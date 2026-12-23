"""Fixtures of the copied hostkit tests."""

import pytest

from citelab.hostkit.fakes import FakeProvider


@pytest.fixture
def fake():
    with FakeProvider() as f:
        yield f


@pytest.fixture
def two():
    with FakeProvider(name="primary") as p, FakeProvider(name="second") as f:
        yield p, f
