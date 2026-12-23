from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from citelab.fake import FakeProvider
from fake.fake_client import Client, server_tls
from pki import Pki
from support import INGEST_TOKEN, READ_TOKEN, Identities


@dataclass
class Env:
    """One running fake and a client for each identity that matters."""

    p: FakeProvider
    read: Client  # read certificate, read token
    write: Client  # ingest certificate, ingest token
    other: Client  # third certificate, read token
    anon: Client  # no certificate, read token
    log_path: Path | None = None


@pytest.fixture
def provider_factory(pki: Pki) -> Iterator[Callable[..., FakeProvider]]:
    made: list[FakeProvider] = []

    def make(**kw: object) -> FakeProvider:
        p = FakeProvider(server_tls(pki), **kw)  # type: ignore[arg-type]
        made.append(p)
        return p

    yield make
    for p in made:
        p.stop()


@pytest.fixture
def make_env(
    provider_factory: Callable[..., FakeProvider], pki: Pki, ids: Identities
) -> Callable[..., Env]:
    def make(**kw: object) -> Env:
        p = provider_factory(**kw)
        return Env(
            p,
            read=Client(p.url, pki.ca, ids.read, READ_TOKEN),
            write=Client(p.url, pki.ca, ids.ingest, INGEST_TOKEN),
            other=Client(p.url, pki.ca, ids.other, READ_TOKEN),
            anon=Client(p.url, pki.ca, None, READ_TOKEN),
            log_path=kw.get("log_path"),  # type: ignore[arg-type]
        )

    return make


@pytest.fixture
def env(make_env: Callable[..., Env]) -> Env:
    return make_env()
