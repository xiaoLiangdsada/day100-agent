"""Shared response protocol for JSON routes. Streaming responses pass through."""

from typing import Any
from fastapi import Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel
from app.core.log import trace


class Envelope(BaseModel):
    code: int = 0
    message: str = "success"
    data: Any
    requestId: str


def reply(status: int, message: str, data: Any = None) -> JSONResponse:
    body = Envelope(
        code=status if status >= 400 else 0, message=message, data=data, requestId=trace.get()
    )
    # Include short-circuit responses from the authentication and origin checks.
    return JSONResponse(jsonable_encoder(body), status, headers={"Cache-Control": "no-store"})


class WrappedRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def wrap(request: Request):
            result = await handler(request)
            if result.media_type == "application/json" and hasattr(result, "body"):
                import json

                response = reply(result.status_code, "success", json.loads(result.body))
                for key, val in result.raw_headers:
                    if key == b"set-cookie":
                        response.raw_headers.append((key, val))
                return response
            return result

        return wrap
