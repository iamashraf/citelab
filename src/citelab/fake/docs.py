"""The /v1/documents routes (I2 to I8)."""

import base64
import binascii
from datetime import UTC, datetime, timedelta
from urllib.parse import unquote

from citelab.fake.auth import authorize
from citelab.fake.core import Core
from citelab.fake.errors import ApiError
from citelab.fake.records import PENDING, Record
from citelab.fake.validate import check_id, invalid, parse_put
from citelab.fake.wire import Reply, Req

PREFIX = "/v1/documents"
PAGE_SIZE = 5
STATES = ("pending", "indexed", "failed", "withdrawn")
HUGE_BODY = 1 << 30
FLOORS = {"updated_since_floor_3s": 3.0, "updated_since_floor_1500ms": 1.5}  # defects


def route(core: Core, req: Req) -> Reply:
    if not core.cfg.ingest:
        code = 403 if "ingest_off_wrong_status" in core.defects else 404
        raise ApiError(code, "forbidden" if code == 403 else "not_found")
    authorize(core, req, "ingest")
    rest = req.path.removeprefix(PREFIX)
    if rest == "" and req.method == "GET":
        return list_documents(core, req)
    doc_id = unquote(rest[1:])
    if not rest.startswith("/") or "/" in rest[1:] or not doc_id:
        raise ApiError(404, "not_found")
    if req.method == "PUT":
        return put(core, req, doc_id)
    if req.method == "DELETE":
        return delete(core, req, doc_id)
    if req.method == "GET":
        return get(core, doc_id)
    raise ApiError(404, "not_found")


def _state(core: Core, rec: Record) -> Reply:
    reply = Reply(200, rec.view(core.store.index_version))
    if rec.state == PENDING:
        reply.status = 202
        reply.headers["Retry-After"] = "1"
    return reply


def put(core: Core, req: Req, doc_id: str) -> Reply:
    d, cfg = core.defects, core.cfg
    dry = req.query.get("dry_run", "").lower() in ("true", "1")
    seen: dict[str, object] = {}  # what the audit line may show: a revision and a hash
    status = 500
    body = None
    try:
        body = req.read_json(HUGE_BODY if "no_body_limit" in d else cfg.max_ingest_body_bytes)
        if isinstance(body, dict):
            seen.update(revision=body.get("revision", 1), sha=body.get("content_sha256"))
        try:
            parsed = parse_put(doc_id, body, cfg, d)
        except ApiError:
            if "supersede_partial" in d and isinstance(body, dict):
                olds = body.get("supersedes")
                core.store.tombstone_all(olds if isinstance(olds, list) else [])
            raise
        seen.update(revision=parsed.revision, sha=parsed.content_sha256)
        if parsed.spec.keep_superseded:
            seen["withdrawn"] = _withdrawn_targets(core, parsed.spec.supersedes)
        rec = core.store.put(parsed, d, dry_run=dry and "dry_run_stores" not in d)
        if dry or rec is None:
            status = 200
            return Reply(
                200,
                {
                    "valid": True,
                    "id": doc_id,
                    "revision": parsed.revision,
                    "record_sha256": parsed.record_sha256,
                    "content_sha256": parsed.content_sha256,
                    "index_version": core.store.index_version,
                },
            )
        reply = _state(core, rec)
        status = reply.status
        return reply
    except ApiError as err:
        status = err.status
        raise
    finally:
        if not dry:
            _audit(core, "put", doc_id, seen, status, body if "log_leaks_text" in d else None)


def _withdrawn_targets(core: Core, targets: tuple[str, ...]) -> int:
    held = core.store.snapshot()
    return sum(1 for t in targets if t in held and not held[t].live)


def _audit(core: Core, op: str, doc_id: str, seen: dict, status: int, leak: object) -> None:
    extra = ""
    if "withdrawn" in seen:  # v0.4 section 10: how many retain targets were already withdrawn
        extra = f" retain_target_withdrawn={seen['withdrawn']}"
    if isinstance(leak, dict):  # the log_leaks_text defect: title and text on the audit line
        text = str(leak.get("text", ""))
        extra += f" title={text.split(chr(10), 1)[0]!r} text={text!r}"
    core.log.write(
        op, doc_id, seen.get("revision"), seen.get("sha"), core.store.index_version, status, extra
    )


def delete(core: Core, req: Req, doc_id: str) -> Reply:
    d = core.defects
    reason = req.query.get("reason", "withdrawn")
    seen: dict[str, object] = {}
    status = 500
    try:
        if reason not in ("withdrawn", "unrouted"):
            raise invalid("reason")
        check_id(doc_id, core.cfg, d)
        rec, shown = core.store.delete(doc_id, reason, d)
        seen.update(revision=rec.revision, sha=rec.content_sha256)
        view = rec.view(core.store.index_version)
        view["state"] = shown
        status = 200
        return Reply(200, view)
    except ApiError as err:
        status = err.status
        raise
    finally:
        _audit(core, "delete", doc_id, seen, status, None)


def get(core: Core, doc_id: str) -> Reply:
    rec = core.store.get(doc_id)
    if rec is None:
        raise ApiError(404, "not_found")
    return Reply(200, rec.view(core.store.index_version))  # only a PUT answers 202


def _cursor(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        return base64.b64decode(value + "=" * (-len(value) % 4), b"-_", validate=True).decode()
    except binascii.Error, ValueError:
        raise invalid("cursor") from None


def _since(value: str | None, d: frozenset[str]) -> datetime | None:
    if value is None:
        return None
    try:
        # a "+" in a query string is decoded to a space, so a client that did not escape it works
        moment = datetime.fromisoformat(value.replace(" ", "+"))
    except ValueError:
        raise invalid("updated_since") from None
    if moment.tzinfo is None:
        if "naive_updated_since_ok" not in d:
            raise invalid("updated_since")
        moment = moment.replace(tzinfo=UTC)
    return moment


def list_documents(core: Core, req: Req) -> Reply:
    d = core.defects
    state = req.query.get("state")
    if state is not None and state not in STATES:
        raise invalid("state")
    since = _since(req.query.get("updated_since"), d)
    after = _cursor(req.query.get("cursor"))
    rows = sorted(core.store.snapshot().values(), key=lambda r: r.id)
    if state is not None and "state_filter_ignored" not in d:
        rows = [r for r in rows if r.state == state]
    if since is not None and "updated_since_ignored" not in d:
        if "updated_since_compare_floored" in d:
            # artificial: the stored time is compared floored, but shown with its fraction
            rows = [r for r in rows if r.updated_at.replace(microsecond=0) >= since]
        elif "updated_since_rounded_up" in d:
            whole = since.replace(microsecond=0)
            rows = [
                r
                for r in rows
                if r.updated_at >= whole + timedelta(seconds=bool(since.microsecond))
            ]
        elif FLOORS.keys() & d:
            floor = max(FLOORS[name] for name in FLOORS.keys() & d)
            rows = [r for r in rows if r.updated_at >= since - timedelta(seconds=floor)]
        else:
            # updated_since_floor: updated_at is whole seconds and the filter loses its fraction
            cut = since.replace(microsecond=0) if core.cfg.updated_since_floor else since
            rows = [r for r in rows if r.updated_at >= cut]
    if after is not None:
        rows = [r for r in rows if (r.id >= after if "cursor_repeats" in d else r.id > after)]
    page = rows[:PAGE_SIZE]
    with core._gate:
        core.lists += 1
        count = core.lists
    if core.cfg.shared_writer:
        core.store.other_writer()
    flipped = "list_unsorted" in d or ("list_unstable" in d and count % 2 == 0)
    shown = page[::-1] if flipped else page
    version = core.store.index_version
    views = [r.view(version, with_text="list_has_text" in d) for r in shown]
    if "v4_list_no_links" in d:
        for view in views:
            view.pop("superseded_by", None)
            view.pop("valid_until", None)
    body: dict[str, object] = {"documents": views}
    if len(rows) > PAGE_SIZE:
        body["next"] = base64.urlsafe_b64encode(page[-1].id.encode()).decode().rstrip("=")
    return Reply(200, body)
