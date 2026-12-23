"""Who may call a route: the URI SAN role (403) and the bearer token (401). The order is a setting:
the contract accepts 401 or 403 when both are wrong."""

import hmac

from citelab.fake.core import Core
from citelab.fake.errors import ApiError
from citelab.fake.wire import Req


def _roles(core: Core, req: Req) -> set[str]:
    d, cfg = core.defects, core.cfg
    if not req.has_cert:
        return {"read"} if "no_client_cert_ok" in d else set()
    if "any_cert_ok" in d:
        return {"read", "ingest"}
    roles = set()
    if cfg.read_sans & set(req.sans):
        roles.add("read")
    if cfg.ingest_sans & set(req.sans):
        roles.add("ingest")
    return roles


def authorize(core: Core, req: Req, need: str) -> None:
    """Raise 403 forbidden for the wrong identity and 401 unauthorized for a wrong token."""
    steps = (_check_identity, _check_token)
    for step in steps[::-1] if core.cfg.token_first else steps:
        step(core, req, need)


def _check_identity(core: Core, req: Req, need: str) -> None:
    d = core.defects
    allowed = {need}
    if need == "ingest" and "read_on_write_allowed" in d:
        allowed.add("read")
    if need == "read" and "write_on_read_allowed" in d:
        allowed.add("ingest")
    if not _roles(core, req) & allowed:
        raise ApiError(403, "forbidden")


def _check_token(core: Core, req: Req, need: str) -> None:
    d, cfg = core.defects, core.cfg
    accepted = [cfg.ingest_token if need == "ingest" else cfg.read_token]
    if need == "ingest" and "read_token_on_write_ok" in d:
        accepted.append(cfg.read_token)
    if need == "read" and "write_token_on_read_ok" in d:
        accepted.append(cfg.ingest_token)
    header = req.headers.get("Authorization")
    if header is None and "no_token_ok" in d:
        return
    supplied = header[7:] if header is not None and header.startswith("Bearer ") else None
    if supplied is None or not any(
        hmac.compare_digest(supplied.encode(), token.encode()) for token in accepted
    ):
        raise ApiError(401, "unauthorized")
