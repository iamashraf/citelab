"""One run at a time per provider URL: a flock on a file in a per-user state folder."""

import os
import signal
import stat
import subprocess
import sys

import pytest

from citelab.lock import LockError, target_lock

URL = "https://provider.example:8443"
HOLDER = (
    "import sys,time;from citelab.lock import target_lock\n"
    "with target_lock(sys.argv[1]):\n print('ready',flush=True);time.sleep(60)"
)


def lock_dir(state):
    return state / "citelab" / "locks"


def test_a_second_run_on_the_same_url_is_refused():
    with (
        target_lock(URL),
        pytest.raises(LockError, match="another run"),
        target_lock(URL),
    ):
        pass


def test_the_url_is_normalised():
    with (
        target_lock("HTTPS://Provider.Example.:8443/path?q=1"),
        pytest.raises(LockError, match="another run"),
        target_lock("https://provider.example:8443"),
    ):
        pass
    with (
        target_lock("https://provider.example"),
        pytest.raises(LockError, match="another run"),
        target_lock("https://provider.example:443/"),
    ):
        pass


def test_another_url_does_not_conflict():
    with target_lock(URL), target_lock("https://provider.example:8444"):
        pass
    with target_lock("https://a.example"), target_lock("https://b.example"):
        pass


def test_the_lock_is_released_when_the_run_ends_or_fails():
    with target_lock(URL):
        pass
    with pytest.raises(RuntimeError), target_lock(URL):
        raise RuntimeError
    with target_lock(URL):
        pass


def test_the_lock_does_not_depend_on_the_working_directory(tmp_path, monkeypatch):
    other = tmp_path / "elsewhere"
    other.mkdir()
    with target_lock(URL):
        monkeypatch.chdir(other)
        with pytest.raises(LockError, match="another run"), target_lock(URL):
            pass
    assert list(other.iterdir()) == []


def test_the_folder_is_private_and_the_file_is_owner_only(state_home):
    with target_lock(URL):
        pass
    folder = lock_dir(state_home)
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    (file,) = folder.iterdir()
    assert stat.S_IMODE(file.stat().st_mode) == 0o600
    assert "provider" not in file.name  # a hash, not the host name


def test_a_lock_held_by_another_process_is_refused_and_a_crashed_one_is_taken_over(state_home):
    env = {**os.environ, "XDG_STATE_HOME": str(state_home)}
    child = subprocess.Popen([sys.executable, "-c", HOLDER, URL], env=env,
                             stdout=subprocess.PIPE, text=True)  # fmt: skip
    stdout = child.stdout
    assert stdout is not None
    try:
        assert stdout.readline().strip() == "ready"
        with pytest.raises(LockError, match="another run"), target_lock(URL):
            pass
        child.send_signal(signal.SIGKILL)  # no cleanup runs: the file stays behind
        child.wait()
        assert any(lock_dir(state_home).iterdir())
        with target_lock(URL):
            pass
    finally:
        child.kill()
        child.wait()
        stdout.close()


def test_a_symlink_at_the_lock_path_is_refused(state_home, tmp_path):
    with target_lock(URL):
        pass
    (file,) = lock_dir(state_home).iterdir()
    victim = tmp_path / "victim"
    victim.write_text("keep")
    file.unlink()
    file.symlink_to(victim)
    with pytest.raises(LockError, match="cannot take"), target_lock(URL):
        pass
    assert victim.read_text() == "keep"


def test_a_symlinked_lock_folder_is_refused(state_home, tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    lock_dir(state_home).parent.mkdir(parents=True)
    lock_dir(state_home).symlink_to(real)
    with pytest.raises(LockError, match="cannot take"), target_lock(URL):
        pass
    assert list(real.iterdir()) == []


def test_a_state_folder_that_cannot_be_made_is_a_clear_error(state_home):
    state_home.parent.mkdir(parents=True, exist_ok=True)
    state_home.write_text("x")  # a file where the folder must go
    with pytest.raises(LockError, match="cannot take"), target_lock(URL):
        pass


def test_the_default_state_folder_is_under_the_home_folder(monkeypatch, tmp_path):
    monkeypatch.delenv("XDG_STATE_HOME")
    monkeypatch.setenv("HOME", str(tmp_path))
    with target_lock(URL):
        pass
    assert any((tmp_path / ".local" / "state" / "citelab" / "locks").iterdir())
