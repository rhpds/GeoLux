"""GeoLux API — FastAPI service for governed agentic inference.

Geometric stability, hypothesis generation, constraint classification,
model predictive control, and Deepfield routing.
"""

import logging
import os
import re
import time as _time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import threading

from api.routers._shared import limiter, GEOLUX_MODE, _shutdown_event


def _env_flag(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).lower() == "true"


_docs_enabled = _env_flag("GEOLUX_DOCS_ENABLED", True)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    on_startup()
    try:
        yield
    finally:
        on_shutdown()

app = FastAPI(
    title="GeoLux",
    description="Governed agentic inference platform — geometric stability, hypothesis generation, constraint classification, MPC, and Deepfield routing",
    version="0.1.0",
    docs_url="/docs" if _docs_enabled else None,
    redoc_url="/redoc" if _docs_enabled else None,
    openapi_url="/openapi.json" if _docs_enabled else None,
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(GZipMiddleware, minimum_size=1000)

_cors_origins = [
    origin.strip()
    for origin in os.environ.get(
        "GEOLUX_CORS_ORIGINS", "http://localhost:3000,http://localhost:8090"
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type", "X-API-Key", "X-Request-ID"],
)


@app.middleware("http")
async def request_middleware(request: Request, call_next):
    supplied_request_id = request.headers.get("X-Request-ID", "")
    request_id = (
        supplied_request_id
        if re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", supplied_request_id)
        else str(uuid.uuid4())
    )
    request.state.request_id = request_id
    start = _time.time()
    response = await call_next(request)
    duration_ms = int((_time.time() - start) * 1000)
    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "0"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-GeoLux-Mode"] = GEOLUX_MODE
    path = request.url.path
    if path not in ("/health", "/livez", "/readyz", "/docs", "/redoc", "/openapi.json", "/metrics"):
        logging.getLogger("geolux.http").info(
            "%s %s -> %s (%sms) [%s] mode=%s",
            request.method,
            path,
            response.status_code,
            duration_ms,
            request_id,
            GEOLUX_MODE,
        )
        from api.metrics import http_requests_total, http_request_duration
        http_requests_total.labels(method=request.method, path=path, status=response.status_code).inc()
        http_request_duration.labels(method=request.method, path=path).observe(duration_ms / 1000)
    return response


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")


def _view_refresh_loop():
    """Background thread: refresh materialized view caches every 60s."""
    import time
    time.sleep(5)
    lgr = logging.getLogger("geolux.views")
    while not _shutdown_event.is_set():
        db = None
        try:
            from db.database import get_db
            from db.views import refresh_stability_summary, refresh_hypothesis_metrics, refresh_classification_rates
            from api.routers._shared import _view_cache
            db = next(get_db())
            _view_cache["stability"] = refresh_stability_summary(db)
            _view_cache["hypothesis"] = refresh_hypothesis_metrics(db)
            _view_cache["classification"] = refresh_classification_rates(db)
            _view_cache["ts"] = time.time()
            lgr.debug("View refresh complete")
        except Exception as e:
            lgr.debug("View refresh failed: %s", e)
        finally:
            if db is not None:
                db.close()
        _shutdown_event.wait(60)


def _retention_loop():
    """Background thread: run data retention cleanup daily."""
    import time
    time.sleep(3600)
    lgr = logging.getLogger("geolux.retention")
    while not _shutdown_event.is_set():
        db = None
        try:
            from db.database import get_db
            from engine.retention import RetentionManager
            db = next(get_db())
            result = RetentionManager().run(db)
            lgr.info("Retention cleanup: %s", result)
        except Exception as e:
            lgr.debug("Retention cleanup failed: %s", e)
        finally:
            if db is not None:
                db.close()
        _shutdown_event.wait(86400)


def _backfill_loop():
    """Background thread: one-time backfill of Stargate historical data, then daily incremental."""
    import time as _t
    _t.sleep(60)
    lgr = logging.getLogger("geolux.backfill")
    while not _shutdown_event.is_set():
        db = None
        try:
            from db.database import get_db
            from engine.miners import EvaluationMiner, LabSummaryMiner, ClusterSummaryMiner
            from engine.reclamation_miner import ReclamationMiner
            db = next(get_db())
            result = EvaluationMiner(batch_size=200, pause_ms=100).run(db, days=7, max_batches=20)
            lgr.info("Evaluation backfill: %s", result)
            LabSummaryMiner().run(db)
            ClusterSummaryMiner().run(db)
            recl = ReclamationMiner().run(db)
            lgr.info("Reclamation backfill: %s", recl)
        except Exception as e:
            lgr.debug("Backfill failed: %s", e)
        finally:
            if db is not None:
                db.close()
        _shutdown_event.wait(86400)


def _catalog_mining_loop():
    """Background thread: mine Launchpad catalog every hour."""
    import time as _t
    _t.sleep(120)
    lgr = logging.getLogger("geolux.catalog")
    while not _shutdown_event.is_set():
        db = None
        try:
            from db.database import get_db
            from engine.catalog_miner import mine_catalog
            db = next(get_db())
            result = mine_catalog(db)
            lgr.info("Catalog mined: %s", result)
        except Exception as e:
            lgr.debug("Catalog mining failed: %s", e)
        finally:
            if db is not None:
                db.close()
        _shutdown_event.wait(3600)


def _launchpad_refresh_loop():
    """Background thread: fetch RHDP data from Stargate and compute intelligence."""
    import time as _t
    import json
    import urllib.request
    _t.sleep(30)
    lgr = logging.getLogger("geolux.launchpad")
    while not _shutdown_event.is_set():
        try:
            sg_base = os.environ.get("GEOLUX_STARGATE_API_URL", "")
            stargate_api_key = os.environ.get("GEOLUX_STARGATE_API_KEY", "")
            headers = {"X-API-Key": stargate_api_key} if stargate_api_key else {}

            labs_data = {}
            for ep in ["/dashboard/overview"]:
                try:
                    req = urllib.request.Request(f"{sg_base}{ep}", headers=headers)
                    with urllib.request.urlopen(req, timeout=10) as resp:
                        labs_data = json.loads(resp.read())
                except Exception:
                    pass

            if labs_data:
                from db.database import get_db
                from engine.launchpad import LaunchpadIntelligence
                db = next(get_db())
                intel = LaunchpadIntelligence()
                labs = labs_data.get("labs", {})
                sessions = [{"demo_id": l.get("lab_code", ""), "partner_id": "", "sa_id": "", "lab_code": l.get("lab_code", ""), "config": "", "status": l.get("status", ""), "cost": 0, "hardware_config": "cpu", "started_at": ""} for l in labs.get("details", [])] if isinstance(labs.get("details"), list) else []
                if sessions:
                    intel.compute_demand_signals({"sessions": sessions, "labs": [{"lab_code": s["lab_code"]} for s in sessions]}, db)
                    lgr.info("Launchpad intelligence refreshed: %d sessions", len(sessions))
                db.close()
        except Exception as e:
            lgr.debug("Launchpad refresh failed: %s", e)
        _shutdown_event.wait(300)


_kafka_consumer_manager = None
_background_threads: list[threading.Thread] = []


def _start_kafka_consumers():
    """Start Kafka consumer threads for all GeoLux topics + stargate-evaluations."""
    global _kafka_consumer_manager
    lgr = logging.getLogger("geolux.kafka")
    kafka_brokers = os.environ.get("GEOLUX_KAFKA_BROKERS", "")
    if not kafka_brokers:
        lgr.info("Kafka not configured — consumers not started")
        return

    try:
        from events.consumers import KafkaConsumerManager

        _kafka_consumer_manager = KafkaConsumerManager(group_id="geolux-consumers")

        def _handle_stargate_evaluation(message: dict):
            """Process Stargate evaluation events through GeoLux pipeline."""
            db = None
            try:
                payload = message.get("payload", message)
                from api.routers.integration import StarGateEvent, process_stargate_event
                from db.database import get_db
                db = next(get_db())
                event = StarGateEvent(
                    source="stargate-kafka",
                    event_type=message.get("event_type", "evaluation.unknown"),
                    event_id=message.get("event_id"),
                    timestamp=message.get("_published_at", message.get("timestamp")),
                    payload=payload if isinstance(payload, dict) else {"raw": payload},
                )
                result = process_stargate_event(event, db)
                lgr.info("Kafka event processed: %s → %s", event.event_type, result.classification_result)
            except Exception as e:
                lgr.warning("Stargate evaluation handler error: %s", e)
                raise
            finally:
                if db is not None:
                    db.close()

        _kafka_consumer_manager.register_handler("stargate-evaluations", _handle_stargate_evaluation)

        from events.consumers import (
            _handle_evidence_collected,
            _handle_hypothesis_generated,
            _handle_classification_completed,
            _handle_mpc_action_recommended,
        )
        _kafka_consumer_manager.register_handler("geolux-evidence-collected", _handle_evidence_collected)
        _kafka_consumer_manager.register_handler("geolux-hypothesis-generated", _handle_hypothesis_generated)
        _kafka_consumer_manager.register_handler("geolux-classification-completed", _handle_classification_completed)
        _kafka_consumer_manager.register_handler("geolux-mpc-action-recommended", _handle_mpc_action_recommended)

        from events.consumers import _handle_deepfield_finding, _handle_deepfield_incident, _handle_launchpad_lifecycle
        _kafka_consumer_manager.register_handler("deepfield-findings", _handle_deepfield_finding)
        _kafka_consumer_manager.register_handler("deepfield-incidents", _handle_deepfield_incident)
        _kafka_consumer_manager.register_handler("launchpad-lifecycle", _handle_launchpad_lifecycle)

        _kafka_consumer_manager.start()
        lgr.info("Kafka consumers started — brokers=%s, topics=%d", kafka_brokers, len(_kafka_consumer_manager._handlers))

    except ImportError as e:
        lgr.warning("Kafka consumer startup failed (missing library): %s", e)
    except Exception as e:
        lgr.warning("Kafka consumer startup failed: %s", e)


def start_background_services() -> None:
    """Start the singleton event consumers and scheduled maintenance loops."""
    _shutdown_event.clear()
    if _background_threads:
        return
    for target in (
        _view_refresh_loop,
        _retention_loop,
        _launchpad_refresh_loop,
        _backfill_loop,
        _catalog_mining_loop,
    ):
        thread = threading.Thread(target=target, daemon=True, name=f"geolux-{target.__name__}")
        thread.start()
        _background_threads.append(thread)
    _start_kafka_consumers()


def stop_background_services() -> None:
    """Signal background services to stop and release Kafka resources."""
    global _kafka_consumer_manager
    _shutdown_event.set()
    if _kafka_consumer_manager:
        _kafka_consumer_manager.stop()
        _kafka_consumer_manager = None
    from events.publishers import flush

    flush()
    _background_threads.clear()


def on_startup():
    logger = logging.getLogger("geolux")
    if _env_flag("GEOLUX_RUN_MIGRATIONS_ON_STARTUP", True):
        from db.database import init_db

        init_db()
    import scenarios.healthy_baseline
    import scenarios.node_failure
    import scenarios.instability_event
    if _env_flag("GEOLUX_BACKGROUND_WORKERS_ENABLED", True):
        start_background_services()
    logger.info("GeoLux started - mode=%s", GEOLUX_MODE)


def on_shutdown():
    if _env_flag("GEOLUX_BACKGROUND_WORKERS_ENABLED", True):
        stop_background_services()
    logging.getLogger("geolux").info("Shutting down GeoLux")


# ── Routers ───────────────────────────────────────────────────────────

from fastapi import Depends
from api.security import verify_api_key

from api.routers.health import router as health_router
from api.routers.stability import router as stability_router
from api.routers.hypothesis import router as hypothesis_router
from api.routers.classification import router as classification_router
from api.routers.mpc import router as mpc_router
from api.routers.deepfield import router as deepfield_router
from api.routers.launchpad import router as launchpad_router
from api.routers.scenarios import router as scenarios_router
from api.routers.integration import router as integration_router
from api.routers.governance import router as governance_router

_auth = [Depends(verify_api_key)]

app.include_router(health_router)
app.include_router(stability_router, dependencies=_auth)
app.include_router(hypothesis_router, dependencies=_auth)
app.include_router(classification_router, dependencies=_auth)
app.include_router(mpc_router, dependencies=_auth)
app.include_router(deepfield_router, dependencies=_auth)
app.include_router(launchpad_router, dependencies=_auth)
app.include_router(scenarios_router, dependencies=_auth)
app.include_router(integration_router, dependencies=_auth)
app.include_router(governance_router, dependencies=_auth)

# Serve frontend static files if dist/ exists (combined deployment)
from pathlib import Path as _Path
_frontend_dist = _Path(__file__).parent.parent / "frontend" / "dist"
if _frontend_dist.exists():
    from fastapi.staticfiles import StaticFiles
    from fastapi.responses import FileResponse

    app.mount("/assets", StaticFiles(directory=str(_frontend_dist / "assets")), name="assets")

    _reserved_api_roots = {
        "classify",
        "deepfield",
        "docs",
        "governance",
        "health",
        "hypotheses",
        "integration",
        "launchpad",
        "livez",
        "metrics",
        "mode",
        "mpc",
        "openapi.json",
        "readyz",
        "redoc",
        "scenarios",
        "stability",
    }

    @app.get("/{full_path:path}")
    async def serve_frontend(full_path: str):
        if full_path.split("/", 1)[0] in _reserved_api_roots:
            raise HTTPException(status_code=404, detail="Not found")
        file_path = (_frontend_dist / full_path).resolve()
        if file_path.is_relative_to(_frontend_dist.resolve()) and file_path.is_file():
            return FileResponse(file_path)
        return FileResponse(_frontend_dist / "index.html")
