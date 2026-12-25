"""FakeProvider: a conformant cite grounding provider (contract v0.3) with switchable defects."""

import threading
from collections.abc import Iterable, Mapping
from pathlib import Path
from types import MappingProxyType

from citelab.fake.core import Core
from citelab.fake.records import Record
from citelab.fake.server import TlsServer
from citelab.fake.settings import (
    DEFAULT_INGEST_SAN,
    DEFAULT_INGEST_TOKEN,
    DEFAULT_LABELS,
    DEFAULT_READ_SAN,
    DEFAULT_READ_TOKEN,
    ServerTls,
    Settings,
)


class FakeProvider:
    """Serves https://127.0.0.1:<port> with mutual TLS (1.3 minimum) from construction until stop().

    Evidence sha256 is a plain UTF-8 hash of the text, without the contract's normalisation.
    A supports flag set True through supports_overrides is reported and the field is accepted,
    but the fake does not act on it.
    """

    def __init__(
        self,
        tls: ServerTls,
        *,
        read_token: str = DEFAULT_READ_TOKEN,
        ingest_token: str = DEFAULT_INGEST_TOKEN,
        defects: Iterable[str] = (),
        ingest: bool = True,
        ingest_async: bool = False,
        commit_fifo: bool = False,
        updated_since_floor: bool = False,
        clock_offset_s: float = 0.0,
        clock_tick_s: float = 0.0,
        shared_writer: bool = False,
        ingest_labels: tuple[str, ...] | None = DEFAULT_LABELS,
        max_document_bytes: int = 4096,
        max_documents: int = 20,
        max_concurrency: int = 4,
        max_deadline_ms: int = 10_000,
        max_items: int = 5,
        max_query_chars: int = 500,
        service_delay_s: float = 0.0,
        log_path: Path | None = None,
        name: str = "fake",
        provider_version: str = "0.1",
        read_sans: Iterable[str] = (DEFAULT_READ_SAN,),
        ingest_sans: Iterable[str] = (DEFAULT_INGEST_SAN,),
        supports_overrides: Mapping[str, bool] | None = None,
        reserved_ids: tuple[str, ...] = ("admin", "index"),
        token_first: bool = False,
        v04: bool = False,
        contract: str = "",
        supersedes_mode: str = "retain",
        score_gated: bool = False,
        evidence_budget: bool = False,
        contract_v06: bool = False,
        queue_max: int = 0,
        canned: Mapping[str, str] | None = None,
        canned_labels: Mapping[str, tuple[str, ...]] | None = None,
    ):
        cfg = Settings(
            read_token=read_token,
            ingest_token=ingest_token,
            ingest=ingest,
            ingest_async=ingest_async,
            commit_fifo=commit_fifo,
            updated_since_floor=updated_since_floor,
            clock_offset_s=clock_offset_s,
            clock_tick_s=clock_tick_s,
            shared_writer=shared_writer,
            ingest_labels=ingest_labels,
            max_document_bytes=max_document_bytes,
            max_documents=max_documents,
            max_concurrency=max_concurrency,
            max_deadline_ms=max_deadline_ms,
            max_items=max_items,
            max_query_chars=max_query_chars,
            service_delay_s=service_delay_s,
            log_path=log_path,
            name=name,
            provider_version=provider_version,
            read_sans=frozenset(read_sans),
            ingest_sans=frozenset(ingest_sans),
            supports_overrides=dict(supports_overrides or {}),
            reserved_ids=reserved_ids,
            token_first=token_first,
            v04=v04 or evidence_budget or contract_v06,  # 0.5 adds to 0.4, 0.6 to 0.5
            contract=contract,
            supersedes_mode=supersedes_mode,
            score_gated=score_gated,
            evidence_budget=evidence_budget or contract_v06,
            contract_v06=contract_v06,
            queue_max=queue_max,
            canned=dict(canned or {}),
            canned_labels=dict(canned_labels or {}),
        )
        self._core = Core(cfg, defects)
        self._server = TlsServer(self._core, tls)
        self._stopped = False
        self._thread = threading.Thread(
            target=self._server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        self._thread.start()

    @property
    def url(self) -> str:
        return f"https://127.0.0.1:{self._server.server_address[1]}"

    @property
    def index_version(self) -> str:
        return self._core.store.index_version

    @property
    def documents(self) -> Mapping[str, Record]:
        """A read-only snapshot of every record, tombstones included."""
        return MappingProxyType(self._core.store.snapshot())

    def set_defects(self, defects: Iterable[str]) -> None:
        self._core.set_defects(defects)

    def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        self._core.stopping.set()
        self._core.store.close()
        self._server.shutdown()
        self._server.server_close()

    def __enter__(self) -> FakeProvider:
        return self

    def __exit__(self, *exc: object) -> None:
        self.stop()
