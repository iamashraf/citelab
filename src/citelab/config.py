"""The runner's target file: TOML of paths only. No token or key is ever a value in it."""

import hmac
import re
import stat
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

NAME_RE = re.compile(r"[a-z][a-z0-9_-]{0,31}")
_TOP = {"name", "url", "ca_path", "scratch", "log_path", "read", "ingest", "other"}
_IDENTITY = {"cert_path", "key_path", "token_path"}


class ConfigError(Exception):
    """A clear, secret-free reason the target file cannot be used."""


@dataclass(frozen=True)
class Identity:
    cert_path: Path
    key_path: Path
    token_path: Path | None
    token: str | None = field(default=None, repr=False)  # in memory only, never logged


@dataclass(frozen=True)
class Target:
    name: str
    url: str
    ca_path: Path
    read: Identity
    ingest: Identity | None
    other: Identity | None
    scratch: bool
    log_path: Path | None


def _table(raw: dict, key: str, allowed: set[str]) -> dict:
    value = raw.get(key)
    if not isinstance(value, dict):
        raise ConfigError(f"{key} must be a table")
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ConfigError(f"{key}: unknown key {unknown[0]}")
    return value


def _path(base: Path, value: object, where: str, secret: bool = False) -> Path:
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{where} must be a path string")
    path = Path(value)
    path = (path if path.is_absolute() else base / path).resolve()
    if not path.is_file():
        raise ConfigError(f"{where}: file not found")
    if secret and stat.S_IMODE(path.stat().st_mode) & 0o077:
        raise ConfigError(f"{where}: file is group or world accessible, run chmod 600")
    return path


def _identity(base: Path, raw: dict, key: str, with_token: bool) -> Identity:
    table = _table(raw, key, _IDENTITY)
    cert = _path(base, table.get("cert_path"), f"{key}.cert_path")
    private = _path(base, table.get("key_path"), f"{key}.key_path", secret=True)
    if not with_token and "token_path" in table:
        raise ConfigError(f"{key}: token_path is not used for this identity")
    if not with_token:
        return Identity(cert, private, None)
    token_path = _path(base, table.get("token_path"), f"{key}.token_path", secret=True)
    try:
        token = token_path.read_text(encoding="utf-8").strip()
    except OSError, UnicodeDecodeError:
        raise ConfigError(f"{key}.token_path: file cannot be read as text") from None
    if not token:
        raise ConfigError(f"{key}.token_path: file is empty")
    return Identity(cert, private, token_path, token)


def _same_secret(a: str | None, b: str | None) -> bool:
    return a is not None and b is not None and hmac.compare_digest(a.encode(), b.encode())


def _check_separation(read: Identity, ingest: Identity | None, other: Identity | None) -> None:
    if ingest is not None:
        if read.cert_path == ingest.cert_path or read.key_path == ingest.key_path:
            raise ConfigError("read and ingest must use different certificates")
        if _same_secret(read.token, ingest.token):
            raise ConfigError("read and ingest must use different tokens")
    if other is not None and other.cert_path in (
        read.cert_path,
        ingest.cert_path if ingest else None,
    ):
        raise ConfigError("other must be a third certificate")


def load_target(path: Path) -> Target:
    """Read and check a target file. Any problem raises ConfigError before a request is sent."""
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError, UnicodeDecodeError:
        raise ConfigError("config file cannot be read") from None
    except tomllib.TOMLDecodeError as err:
        raise ConfigError(f"config is not valid TOML: {err}") from None
    base = path.resolve().parent
    unknown = sorted(set(raw) - _TOP)
    if unknown:
        raise ConfigError(f"unknown key {unknown[0]}")
    name = raw.get("name")
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise ConfigError("name must match [a-z][a-z0-9_-]{0,31}")
    url = str(raw.get("url", ""))
    parts = urlsplit(url)
    try:
        port_ok = parts.port is None or parts.port > 0
    except ValueError:
        port_ok = False
    if parts.scheme != "https" or not parts.hostname or not port_ok:
        raise ConfigError("url must be https://host[:port]: mutual TLS only")
    if "read" not in raw:
        raise ConfigError("[read] identity is required")
    read = _identity(base, raw, "read", with_token=True)
    ingest = _identity(base, raw, "ingest", with_token=True) if "ingest" in raw else None
    other = _identity(base, raw, "other", with_token=False) if "other" in raw else None
    _check_separation(read, ingest, other)
    scratch = raw.get("scratch", False)
    if not isinstance(scratch, bool):
        raise ConfigError("scratch must be true or false")
    log = raw.get("log_path")
    return Target(
        name=name,
        url=url,
        ca_path=_path(base, raw.get("ca_path"), "ca_path"),
        read=read,
        ingest=ingest,
        other=other,
        scratch=scratch,
        log_path=_path(base, log, "log_path") if log is not None else None,
    )
