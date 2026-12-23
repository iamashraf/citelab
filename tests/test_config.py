import stat
import tomllib
from pathlib import Path

import pytest

from citelab.config import _IDENTITY, _TOP, ConfigError, load_target
from support import INGEST_TOKEN, READ_TOKEN, write_target


@pytest.fixture
def target_file(tmp_path, pki, ids):
    return write_target(tmp_path / "t", pki, ids, "https://127.0.0.1:9", log=None)


def rewrite(path: Path, old: str, new: str) -> Path:
    path.write_text(path.read_text().replace(old, new))
    return path


def test_a_complete_target_loads(target_file):
    t = load_target(target_file)
    assert t.name == "fake" and t.scratch is True
    assert t.read.token == READ_TOKEN and t.ingest and t.ingest.token == INGEST_TOKEN
    assert t.other and t.other.token is None and t.log_path is None


def test_ingest_other_and_log_are_optional(tmp_path, pki, ids):
    log = tmp_path / "p.log"
    log.write_text("")
    path = write_target(tmp_path / "t", pki, ids, "https://h:1", ingest=False, other=False, log=log)
    t = load_target(path)
    assert t.ingest is None and t.other is None and t.log_path == log.resolve()


def test_the_token_never_shows_in_repr_or_in_any_error(target_file):
    t = load_target(target_file)
    assert READ_TOKEN not in repr(t) and INGEST_TOKEN not in repr(t)
    rewrite(target_file, "ca_path", "bad_key")
    with pytest.raises(ConfigError) as err:
        load_target(target_file)
    assert READ_TOKEN not in str(err.value)


def test_a_token_file_that_cannot_be_read_is_a_config_error(target_file):
    token = target_file.parent / "read.token"
    token.chmod(0)
    try:
        with pytest.raises(ConfigError, match=r"read\.token_path: file cannot be read"):
            load_target(target_file)
    finally:
        token.chmod(0o600)


def test_a_token_file_that_is_not_utf8_is_a_config_error(target_file):
    (target_file.parent / "read.token").write_bytes(b"\xff\xfe\x00\x80")
    with pytest.raises(ConfigError, match=r"read\.token_path: file cannot be read"):
        load_target(target_file)


def test_a_config_file_that_is_not_utf8_is_a_config_error(target_file):
    target_file.write_bytes(b"\xff\xfe\x00\x80")
    with pytest.raises(ConfigError, match="cannot be read"):
        load_target(target_file)


def test_relative_paths_resolve_against_the_config_dir(tmp_path, pki, ids):
    path = write_target(tmp_path / "t", pki, ids, "https://h:1")
    (path.parent / "ca.pem").write_text(Path(pki.ca).read_text())
    rewrite(path, f'ca_path = "{pki.ca}"', 'ca_path = "ca.pem"')
    assert load_target(path).ca_path == (path.parent / "ca.pem").resolve()


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        ('name = "fake"', 'name = "Bad Name"', "name"),
        ('name = "fake"', "", "name"),
        ("https://127.0.0.1:9", "http://127.0.0.1:9", "https"),
        ("https://127.0.0.1:9", "https://", "https"),
        ("https://127.0.0.1:9", "https://127.0.0.1:99999", "https"),
        ("https://127.0.0.1:9", "https://127.0.0.1:0", "https"),
        ("scratch = true", 'scratch = "yes"', "scratch"),
        ("scratch = true", "scratch = true\nsurprise = 1", "unknown key surprise"),
        ("[read]", "[read]\nextra = 1", "read: unknown key extra"),
        ("[other]", "[other]\ntoken_path = 'x'", "other: token_path is not used"),
    ],
)
def test_invalid_values_have_clear_errors(target_file, old, new, message):
    rewrite(target_file, old, new)
    with pytest.raises(ConfigError, match=message):
        load_target(target_file)


def test_the_documented_example_uses_only_keys_the_loader_accepts():
    example = Path(__file__).resolve().parent.parent / "docs" / "target.example.toml"
    data = tomllib.loads(example.read_text())
    assert set(data) <= _TOP
    assert all(set(data[k]) <= _IDENTITY for k in ("read", "ingest", "other"))


def test_missing_file_and_bad_toml(tmp_path):
    with pytest.raises(ConfigError, match="cannot be read"):
        load_target(tmp_path / "none.toml")
    bad = tmp_path / "bad.toml"
    bad.write_text("name = ")
    with pytest.raises(ConfigError, match="not valid TOML"):
        load_target(bad)


def test_read_identity_is_required(target_file):
    text = target_file.read_text().split("[read]")[0]
    target_file.write_text(text)
    with pytest.raises(ConfigError, match=r"\[read\]"):
        load_target(target_file)


def test_a_missing_path_is_named(target_file):
    rewrite(target_file, "read.token", "gone.token")
    with pytest.raises(ConfigError, match=r"read.token_path: file not found"):
        load_target(target_file)


@pytest.mark.parametrize("name", ["read.token", "ingest.token"])
def test_a_token_file_open_to_the_group_or_world_is_refused(target_file, name):
    (target_file.parent / name).chmod(0o640)
    with pytest.raises(ConfigError, match="group or world"):
        load_target(target_file)


def test_a_key_file_open_to_the_world_is_refused(target_file, ids):
    Path(ids.read.key).chmod(0o644)
    try:
        with pytest.raises(ConfigError, match="read.key_path: file is group or world"):
            load_target(target_file)
    finally:
        Path(ids.read.key).chmod(stat.S_IRUSR | stat.S_IWUSR)


def test_an_empty_token_file_is_refused(target_file):
    (target_file.parent / "read.token").write_text("\n")
    with pytest.raises(ConfigError, match="file is empty"):
        load_target(target_file)


def test_read_and_ingest_must_not_share_a_token(target_file):
    (target_file.parent / "ingest.token").write_text(READ_TOKEN)
    with pytest.raises(ConfigError, match="different tokens"):
        load_target(target_file)


def test_read_and_ingest_must_not_share_a_certificate(target_file, ids):
    rewrite(target_file, ids.ingest.crt, ids.read.crt)
    with pytest.raises(ConfigError, match="different certificates"):
        load_target(target_file)


def test_other_must_be_a_third_certificate(target_file, ids):
    rewrite(target_file, ids.other.crt, ids.ingest.crt)
    with pytest.raises(ConfigError, match="third certificate"):
        load_target(target_file)
