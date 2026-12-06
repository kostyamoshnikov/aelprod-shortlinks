"""HTTP API Gateway v2 adapter for the Starlette application."""

import asyncio
import base64
import os
from functools import lru_cache
from urllib.parse import unquote

from service import app, configuration


@lru_cache(maxsize=1)
def cloud_config():
    from ydb_store import YdbStore

    config = configuration()
    config["store"] = YdbStore(os.environ["YDB_ENDPOINT"], os.environ["YDB_DATABASE"])
    return config


async def dispatch(event):
    body = event.get("body") or ""
    payload = base64.b64decode(body) if event.get("isBase64Encoded") else body.encode()
    raw_path = event["rawPath"]
    method = event["requestContext"]["http"]["method"]
    request_headers = [(key.lower().encode("ascii"), value.encode("latin-1"))
                       for key, value in (event.get("headers") or {}).items()]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": unquote(raw_path),
        "raw_path": raw_path.encode("utf-8"),
        "query_string": (event.get("rawQueryString") or "").encode("utf-8"),
        "headers": request_headers,
    }

    received = False

    async def receive():
        nonlocal received
        if received:
            await asyncio.Event().wait()
        received = True
        return {"type": "http.request", "body": payload, "more_body": False}

    result = {}
    chunks = []

    async def send(message):
        if message["type"] == "http.response.start":
            result["statusCode"] = message["status"]
            result["headers"] = {key.decode("ascii"): value.decode("latin-1")
                                 for key, value in message["headers"]}
        elif message["type"] == "http.response.body" and method != "HEAD":
            chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    response = b"".join(chunks)
    result["body"] = base64.b64encode(response).decode("ascii")
    result["isBase64Encoded"] = True
    return result


def handler(event, context):
    app.state.config = cloud_config()
    return asyncio.run(dispatch(event))
