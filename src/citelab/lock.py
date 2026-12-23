"""One run at a time per scratch target: a pid file in the output folder.

The file holds the pid of the run. A lock is stale when that process is gone or the file is older
than STALE_AFTER_S. The pid check assumes one machine. Two runs that both find the same stale
lock at the same instant can both take it over: a run is minutes long, so that window is accepted.
"""

import contextlib
import os
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

STALE_AFTER_S = 3600.0


class LockError(Exception):
    """The lock could not be taken. Nothing here holds a secret or document text."""


def _stale(path: Path, now: Callable[[], float]) -> bool:
    try:
        if now() - path.stat().st_mtime > STALE_AFTER_S:
            return True
        pid = int(path.read_text())
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except FileNotFoundError:
        return True
    except OSError, ValueError:
        return False  # alive under another user, or a file that is just being written
    return False


def _take(path: Path, now: Callable[[], float]) -> None:
    for _ in range(2):
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            if not _stale(path, now):
                raise LockError(f"another run holds {path.name} in {path.parent}") from None
            path.unlink(missing_ok=True)
            continue
        with os.fdopen(fd, "w") as out:
            out.write(str(os.getpid()))
        return
    raise LockError(f"cannot take {path.name}")


@contextmanager
def target_lock(folder: Path, name: str, now: Callable[[], float] = time.time) -> Iterator[None]:
    path = folder / f".lock-{name}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        _take(path, now)
    except OSError:
        raise LockError("cannot create the lock file in the output folder") from None
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            path.unlink()
