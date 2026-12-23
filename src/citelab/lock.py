"""One run at a time per provider: an flock on a file in a per-user state folder.

The start-of-run sweep deletes every citelab-* document on the provider, so two runs against one
URL would delete each other's documents. The lock is keyed on the provider origin (scheme, host,
port), not on the output folder, the config name or the working directory. The file is
$XDG_STATE_HOME/citelab/locks/<hash>.lock, else ~/.local/state/citelab/locks/<hash>.lock.

The kernel drops an flock when the process ends, so a crashed run needs no stale rule and a
reused pid cannot block anyone. The file is never deleted: removing a locked path would let a
second run lock a new file. The lock covers runs on one machine. NFS and shared volumes need
a lock the provider enforces.
"""

import fcntl
import hashlib
import os
import stat
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit


class LockError(Exception):
    """The lock could not be taken. Nothing here holds a secret or document text."""


def _origin(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").rstrip(".")
    port = parts.port or (443 if parts.scheme.lower() == "https" else 80)
    return f"{parts.scheme.lower()}://{host}:{port}"


def _lock_dir() -> Path:
    state = os.environ.get("XDG_STATE_HOME")
    base = Path(state) if state and os.path.isabs(state) else Path.home() / ".local" / "state"
    return base / "citelab" / "locks"


def _private_dir(path: Path) -> None:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = path.lstat()  # lstat: a symlinked folder is not followed
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise OSError("lock folder is not a folder of this user")
    if stat.S_IMODE(info.st_mode) != 0o700:
        path.chmod(0o700)


@contextmanager
def target_lock(url: str) -> Iterator[None]:
    origin = _origin(url)
    path = _lock_dir() / (hashlib.sha256(origin.encode()).hexdigest()[:32] + ".lock")
    try:
        _private_dir(path.parent)
        fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError:
        raise LockError("cannot take the run lock: its folder or file is not usable") from None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
            raise LockError("cannot take the run lock: the lock file is not a file of this user")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise LockError(f"another run holds the lock for {origin}") from None
        except OSError:
            raise LockError("cannot take the run lock") from None
        yield
    finally:
        os.close(fd)  # closing the descriptor releases the flock
