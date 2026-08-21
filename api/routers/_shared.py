"""Shared state, configuration, and dependencies for GeoLux routers."""

import hashlib
import os
import threading
import time

from slowapi import Limiter
from slowapi.util import get_remote_address

# ── Configuration ─────────────────────────────────────────────────────

GEOLUX_MODE = os.environ.get("GEOLUX_MODE", "live")
VALID_MODES = ("live", "synthetic", "replay")

HYPOTHESIS_ENABLED = os.environ.get("GEOLUX_HYPOTHESIS_ENABLED", "true").lower() == "true"
MPC_ENABLED = os.environ.get("GEOLUX_MPC_ENABLED", "true").lower() == "true"

STABILITY_THRESHOLD = float(os.environ.get("GEOLUX_STABILITY_THRESHOLD", "0.7"))
STABILITY_METHOD = os.environ.get("GEOLUX_STABILITY_METHOD", "token_probability")
STABILITY_THRESHOLDS = {
    "hypothesis_generation": float(os.environ.get("GEOLUX_STABILITY_THRESHOLD_HYPOTHESIS", str(STABILITY_THRESHOLD))),
    "semantic_classification": float(os.environ.get("GEOLUX_STABILITY_THRESHOLD_CLASSIFICATION", str(STABILITY_THRESHOLD))),
    "mpc_prediction": float(os.environ.get("GEOLUX_STABILITY_THRESHOLD_MPC", str(STABILITY_THRESHOLD))),
    "mpc_optimization": float(os.environ.get("GEOLUX_STABILITY_THRESHOLD_MPC", str(STABILITY_THRESHOLD))),
    "deepfield_classification": float(os.environ.get("GEOLUX_STABILITY_THRESHOLD_DEEPFIELD", str(STABILITY_THRESHOLD))),
}

MPC_DEFAULT_HORIZON = int(os.environ.get("GEOLUX_MPC_HORIZON", "2"))
MPC_MAX_HORIZON = int(os.environ.get("GEOLUX_MPC_MAX_HORIZON", "5"))
MPC_MIN_HISTORY_WEEKS = int(os.environ.get("GEOLUX_MPC_MIN_HISTORY_WEEKS", "4"))

CONFIDENCE_THRESHOLD = float(os.environ.get("GEOLUX_CONFIDENCE_THRESHOLD", "0.7"))

LITELLM_URL = os.environ.get("GEOLUX_LITELLM_URL", "")
LITELLM_API_KEY = os.environ.get("GEOLUX_LITELLM_API_KEY", "")
LLM_MODEL = os.environ.get("GEOLUX_LLM_MODEL", "granite-3-2-8b-instruct")

GAUDI_URL = os.environ.get("GEOLUX_GAUDI_URL", "")
XEON6_URL = os.environ.get("GEOLUX_XEON6_URL", "")

# ── Rate Limiter ──────────────────────────────────────────────────────

TRUST_PROXY_AUTH = os.environ.get("GEOLUX_TRUST_PROXY_AUTH", "false").lower() == "true"
TRUSTED_PROXY_HOSTS = {
    host.strip()
    for host in os.environ.get("GEOLUX_TRUSTED_PROXY_HOSTS", "127.0.0.1,::1").split(",")
    if host.strip()
}


def _rate_limit_key(request) -> str:
    """Use a stable identity without exposing credentials in limiter storage."""
    client_host = getattr(getattr(request, "client", None), "host", None)
    if TRUST_PROXY_AUTH and client_host in TRUSTED_PROXY_HOSTS:
        proxy_user = request.headers.get("X-Forwarded-User", "")
        if proxy_user:
            digest = hashlib.sha256(proxy_user.encode("utf-8")).hexdigest()[:24]
            return f"proxy:{digest}"

    credential = request.headers.get("X-API-Key", "")
    if not credential:
        authorization = request.headers.get("Authorization", "")
        if authorization.lower().startswith("bearer "):
            credential = authorization[7:]
    if credential:
        digest = hashlib.sha256(credential.encode("utf-8")).hexdigest()[:24]
        return f"credential:{digest}"

    return get_remote_address(request)


limiter = Limiter(key_func=_rate_limit_key)


# ── Shutdown Event ────────────────────────────────────────────────────

_shutdown_event = threading.Event()

# ── TTL Cache ─────────────────────────────────────────────────────────

_constraint_cache: dict = {"data": None, "ts": 0.0}
CONSTRAINT_CACHE_TTL = 300

_view_cache: dict = {"stability": {}, "hypothesis": {}, "classification": {}, "ts": 0.0}
VIEW_CACHE_TTL = 60


def get_cached_constraints(db):
    """Get constraint definitions with TTL cache."""
    now = time.time()
    if _constraint_cache["data"] is not None and now - _constraint_cache["ts"] < CONSTRAINT_CACHE_TTL:
        return _constraint_cache["data"]
    from db import repository
    data = repository.get_constraint_definitions(db)
    _constraint_cache["data"] = data
    _constraint_cache["ts"] = now
    return data


def invalidate_constraint_cache():
    _constraint_cache["data"] = None
    _constraint_cache["ts"] = 0.0
