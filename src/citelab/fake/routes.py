"""The route table. Open routes first, then read routes, then the document routes."""

from citelab.fake import docs, ground
from citelab.fake.auth import authorize
from citelab.fake.caps import capabilities
from citelab.fake.core import Core
from citelab.fake.errors import ApiError
from citelab.fake.wire import Reply, Req


def route(core: Core, req: Req) -> Reply:
    path = req.path
    if req.method == "GET" and path in ("/healthz", "/readyz"):
        return Reply(200, {"status": "ok"})
    if req.method == "GET" and path == "/v1/capabilities":
        authorize(core, req, "read")
        return capabilities(core)
    if req.method == "POST" and path == "/v1/ground":
        authorize(core, req, "read")
        return ground.handle(core, req)
    if path == docs.PREFIX or path.startswith(docs.PREFIX + "/"):
        return docs.route(core, req)
    raise ApiError(404, "not_found")
