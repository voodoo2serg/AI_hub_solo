"""Only narrow native Builder methods; current native rights are authoritative."""

import json
import os
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException

from hub.builder_spec import canonical
from hub.effect_auth import signature


class NativeBuilder:
    def __init__(self, transport=None):
        self.transport = transport

    def binding(self, p):
        try:
            value = json.loads(
                Path(os.environ["HUB_BUILDER_BINDINGS_FILE"]).read_text()
            )[p.workspace]
            if value["synthetic"] is not True or p.scope not in value["source_scopes"]:
                raise ValueError()
            for service in ["signal", "voronka"]:
                s = value[service]
                u = urlsplit(s["url"])
                if (
                    u.scheme != "http"
                    or u.hostname
                    not in {
                        "127.0.0.1",
                        "localhost",
                        "signal-api",
                        "signal",
                        "voronka-api",
                        "crm-api",
                    }
                    or u.port not in {8000, 8091, 8092}
                    or u.username
                    or u.password
                    or u.path
                    or u.query
                    or u.fragment
                ):
                    raise ValueError()
                if not s["scope"] or len(s["key"]) < 32:
                    raise ValueError()
                public = urlsplit(s["public_url"])
                if (
                    public.scheme != "https"
                    or public.hostname
                    not in {
                        "signal.vodopetov.ru",
                        "crm.vodopetov.ru",
                        "crm.solo-pr.ru",
                        "voronka.vodopetov.ru",
                        "signal.test",
                        "crm.test",
                    }
                    or public.username
                    or public.password
                    or public.path
                    or public.query
                    or public.fragment
                ):
                    raise ValueError()
            return value
        except (OSError, ValueError, TypeError, KeyError):
            raise HTTPException(503, "builder_connections_required") from None

    async def call(self, p, service, operation, key, plan_hash, payload):
        config = self.binding(p)[service]
        path = "/internal/ai-hub/builder"
        body = canonical(
            {
                "workspace": p.workspace,
                "actor": p.actor,
                "scope": config["scope"],
                "operation": operation,
                "operation_key": key,
                "plan_hash": plan_hash,
                "payload": payload,
            }
        ).encode()
        stamp = str(int(time.time()))
        nonce = str(uuid.uuid4())
        headers = {
            "content-type": "application/json",
            "x-hub-builder-time": stamp,
            "x-hub-builder-nonce": nonce,
            "x-hub-builder-signature": signature(
                config["key"], stamp, nonce, path, body
            ),
        }
        try:
            async with (
                httpx.AsyncClient(
                    trust_env=False,
                    follow_redirects=False,
                    timeout=10,
                    transport=self.transport,
                ) as c,
                c.stream(
                    "POST", config["url"] + path, content=body, headers=headers
                ) as response,
            ):
                data = bytearray()
                async for part in response.aiter_bytes():
                    data.extend(part)
                    if len(data) > 32000:
                        raise HTTPException(503, "builder_receipt_limit")
                if response.status_code == 404 and operation == "lookup":
                    return None
                if response.status_code >= 400:
                    raise HTTPException(
                        409 if response.status_code == 409 else 503,
                        "native_builder_denied",
                    )
                result = json.loads(data)
            if operation not in {"capabilities"} and result.get("operation_key") != key:
                raise HTTPException(503, "invalid_native_receipt")
            return result
        except (httpx.HTTPError, ValueError):
            raise HTTPException(503, "native_builder_unavailable") from None
