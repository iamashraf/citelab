"""The state one fake shares across its request threads."""

import threading
from collections.abc import Iterable

from citelab.fake.defects import check_defects
from citelab.fake.editions import EditionStore
from citelab.fake.latency import QUEUE_WAIT_S, Window
from citelab.fake.logs import Logger
from citelab.fake.settings import Settings
from citelab.fake.store import Store


class Core:
    def __init__(self, cfg: Settings, defects: Iterable[str]):
        self.cfg = cfg
        self.store = EditionStore(cfg) if cfg.v04 else Store(cfg)
        self.log = Logger(cfg.log_path)
        self.stopping = threading.Event()
        self.defects = check_defects(defects)  # replaced whole, so a reader never sees half
        self.store.defects = self.defects
        self._inflight = 0
        self.shed_total = 0
        self.window = Window()  # contract 0.6: what capabilities.latency reports
        self.answered: set[tuple] = set()  # contract 0.6: questions the answer cache holds
        self._waiting = 0
        self.lists = 0  # list calls so far, for list_unstable
        self._gate = threading.Condition()

    def set_defects(self, defects: Iterable[str]) -> None:
        self.defects = check_defects(defects)
        self.store.defects = self.defects

    def enter(self, queued: bool = False) -> bool:
        """Take a ground slot. False when max_concurrency requests are already in flight, unless
        queued: then up to queue_max callers wait for a slot (contract 0.6)."""
        full = self.cfg.max_concurrency
        with self._gate:
            if self._inflight >= full:
                if not queued or self._waiting >= self.cfg.queue_max:
                    return False
                self._waiting += 1
                ok = self._gate.wait_for(lambda: self._inflight < full, QUEUE_WAIT_S)
                self._waiting -= 1
                if not ok:
                    return False
            self._inflight += 1
            return True

    def leak(self) -> None:
        """A defect: a slot that is never given back."""
        with self._gate:
            self._inflight += 1

    @property
    def in_flight(self) -> int:
        return self._inflight

    def shed(self) -> None:
        with self._gate:
            self.shed_total += 1

    def leave(self) -> None:
        with self._gate:
            self._inflight -= 1
            self._gate.notify()
