"""One run at a time per scratch target: a pid file in the output folder."""

import os
import subprocess
import sys

import pytest

from citelab.lock import STALE_AFTER_S, LockError, target_lock


def test_a_second_run_on_the_same_target_is_refused(tmp_path):
    with (
        target_lock(tmp_path, "t"),
        pytest.raises(LockError, match="another run"),
        target_lock(tmp_path, "t"),
    ):
        pass


def test_another_target_does_not_conflict(tmp_path):
    with target_lock(tmp_path, "a"), target_lock(tmp_path, "b"):
        pass


def test_the_lock_is_released_when_the_run_ends_or_fails(tmp_path):
    with target_lock(tmp_path, "t"):
        pass
    with pytest.raises(RuntimeError), target_lock(tmp_path, "t"):
        raise RuntimeError
    with target_lock(tmp_path, "t"):
        pass
    assert list(tmp_path.iterdir()) == []


def test_a_lock_of_a_dead_process_is_taken_over(tmp_path):
    done = subprocess.run([sys.executable, "-c", "import os;print(os.getpid())"],
                          capture_output=True, text=True, check=True)  # fmt: skip
    (tmp_path / ".lock-t").write_text(done.stdout.strip())
    with target_lock(tmp_path, "t"):
        assert (tmp_path / ".lock-t").read_text() == str(os.getpid())


def test_an_old_lock_is_taken_over_even_if_the_pid_lives(tmp_path):
    (tmp_path / ".lock-t").write_text(str(os.getpid()))
    later = (tmp_path / ".lock-t").stat().st_mtime + STALE_AFTER_S + 1
    with target_lock(tmp_path, "t", now=lambda: later):
        pass


def test_a_fresh_lock_with_unreadable_content_is_respected(tmp_path):
    (tmp_path / ".lock-t").write_text("")  # a run that is just starting
    with pytest.raises(LockError, match="another run"), target_lock(tmp_path, "t"):
        pass


def test_a_folder_that_cannot_be_made_is_a_clear_error(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    with pytest.raises(LockError, match="cannot create"), target_lock(blocker / "runs", "t"):
        pass
