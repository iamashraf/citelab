"""Test helpers: identities with URI SANs, and a target file that points at a fake provider."""

from dataclasses import dataclass
from pathlib import Path

from pki import Cert, Pki

READ_SAN = "spiffe://citelab.test/knowledge"
INGEST_SAN = "spiffe://citelab.test/knowledge-ingest"
OTHER_SAN = "spiffe://citelab.test/intruder"
READ_TOKEN = "read-token-0123456789"
INGEST_TOKEN = "ingest-token-9876543210"


@dataclass(frozen=True)
class Identities:
    """Three client certificates signed by the good CA, told apart only by their URI SAN."""

    read: Cert
    ingest: Cert
    other: Cert


def make_identities(pki: Pki) -> Identities:
    return Identities(
        read=pki.client_with("id-read", uri=READ_SAN),
        ingest=pki.client_with("id-ingest", uri=INGEST_SAN),
        other=pki.client_with("id-other", uri=OTHER_SAN),
    )


def secret_file(path: Path, value: str) -> Path:
    path.write_text(value + "\n")
    path.chmod(0o600)
    return path


def write_target(
    root: Path,
    pki: Pki,
    ids: Identities,
    url: str,
    *,
    name: str = "fake",
    ingest: bool = True,
    other: bool = True,
    scratch: bool = True,
    log: Path | None = None,
) -> Path:
    """Write target.toml (paths only) and the token files next to it. Returns the toml path."""
    root.mkdir(parents=True, exist_ok=True)
    read_token = secret_file(root / "read.token", READ_TOKEN)
    ingest_token = secret_file(root / "ingest.token", INGEST_TOKEN)
    lines = [
        f'name = "{name}"',
        f'url = "{url}"',
        f'ca_path = "{pki.ca}"',
        f"scratch = {'true' if scratch else 'false'}",
    ]
    if log is not None:
        lines.append(f'log_path = "{log}"')
    lines += [
        "[read]",
        f'cert_path = "{ids.read.crt}"',
        f'key_path = "{ids.read.key}"',
        f'token_path = "{read_token}"',
    ]
    if ingest:
        lines += [
            "[ingest]",
            f'cert_path = "{ids.ingest.crt}"',
            f'key_path = "{ids.ingest.key}"',
            f'token_path = "{ingest_token}"',
        ]
    if other:
        lines += ["[other]", f'cert_path = "{ids.other.crt}"', f'key_path = "{ids.other.key}"']
    target = root / "target.toml"
    target.write_text("\n".join(lines) + "\n")
    return target
