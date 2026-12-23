import pytest

from citelab.hostkit.fakes import FakeProvider
from pki import Pki, make_pki
from support import Identities, make_identities


@pytest.fixture(scope="session")
def pki(tmp_path_factory: pytest.TempPathFactory) -> Pki:
    """A scratch PKI made once per run in a tmp dir: a good CA, a stranger CA, and certs."""
    return make_pki(tmp_path_factory.mktemp("pki"))


@pytest.fixture(scope="session")
def ids(pki: Pki) -> Identities:
    return make_identities(pki)


@pytest.fixture
def fake():
    """The copied hostkit fake (plain http on loopback), used by the copied hostkit tests."""
    with FakeProvider() as f:
        yield f


@pytest.fixture
def two():
    with FakeProvider(name="primary") as p, FakeProvider(name="second") as f:
        yield p, f
