"""Health check and mode management endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel
from sqlalchemy import text

import api.routers._shared as _shared
from api.security import AuthenticatedUser, authentication_configured, require_admin_user

router = APIRouter(tags=["health"])


class ModeUpdate(BaseModel):
    mode: str


@router.get("/health")
def health():
    return {"status": "ok", "mode": _shared.GEOLUX_MODE, "service": "geolux"}


@router.get("/livez", include_in_schema=False)
def liveness():
    """Process-only probe; dependency failures must not trigger restarts."""
    return {"status": "ok", "service": "geolux"}


@router.get("/readyz", include_in_schema=False)
def readiness():
    """Traffic-readiness probe for authentication configuration and database."""
    checks = {"authentication": authentication_configured(), "database": False}
    try:
        from db.database import get_engine

        with get_engine().connect() as connection:
            connection.execute(text("SELECT 1"))
        checks["database"] = True
    except Exception:
        pass

    ready = all(checks.values())
    payload = {"status": "ready" if ready else "not_ready", "service": "geolux", "checks": checks}
    if not ready:
        return JSONResponse(status_code=503, content=payload)
    return payload


@router.get("/mode")
def get_mode():
    return {"mode": _shared.GEOLUX_MODE, "valid_modes": list(_shared.VALID_MODES)}


@router.put("/mode")
def set_mode(
    body: ModeUpdate,
    _admin: AuthenticatedUser = Depends(require_admin_user),
):
    if body.mode not in _shared.VALID_MODES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid mode '{body.mode}'. Valid modes: {list(_shared.VALID_MODES)}",
        )
    _shared.GEOLUX_MODE = body.mode
    return {"mode": _shared.GEOLUX_MODE}


@router.get("/metrics")
def metrics():
    from api.metrics import get_metrics_response
    content, content_type = get_metrics_response()
    return Response(content=content, media_type=content_type)
