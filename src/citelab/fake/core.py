"""The state one fake shares across its request threads."""

import threading
from collections.abc import Iterable

from citelab.fake.defects import check_defects
from citelab.fake.editions import EditionStore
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
        self.lists = 0  # list calls so far, for list_unstable
        self._gate = threading.Lock()

    def set_defects(self, defects: Iterable[str]) -> None:
        self.defects = check_defects(defects)
        self.store.defects = self.defects

    def enter(self) -> bool:
        """Take a ground slot. False when max_concurrency requests are already in flight."""
        with self._gate:
            if self._inflight >= self.cfg.max_concurrency:
                return False
            self._inflight += 1
            return True

    @property
    def in_flight(self) -> int:
        return self._inflight

    def shed(self) -> None:
        with self._gate:
            self.shed_total += 1

    def leave(self) -> None:
        with self._gate:
            self._inflight -= 1
