# Known Gaps and Future Work

Spec deliverable #7. This document tracks capabilities that are specified but not yet implemented, areas requiring additional research, and planned future phases.

---

## Distribution and ownership

The public repository does not currently contain a LICENSE file. Repository
owners must select and approve a license before treating public source access
as permission to redistribute or build derivative deployments. The deployment
hardening work does not make that legal decision on the owners' behalf.

---

## Critical Path — Execution Layer

GeoLux contains an `oc` subprocess wrapper and action executor for
namespace-scoped reads, scaling, pod deletion, rollout restart, state capture,
and rollback. That source path is not enabled in the supported RHPDS
production profile: the shipping image has no `oc` binary or executor
kubeconfig, and production values force dry-run mode.

**Caution:** Treat the RHPDS deployment as an advisory control plane. Do not
claim that it executed a cluster change until a separate executor image,
identity, integration test, and rollback drill have been approved for the
target project.

### Action Effectors

**Status:** Implemented in source, disabled and not production-validated.

The gate harness in `engine/action_executor.py` applies mode, dry-run, and
confidence gates before calling `engine/k8s_client.py`. The remaining work is
deployment engineering and validation: package a compatible `oc` client,
mount projected namespace-scoped credentials, remove unsafe force-bypass use
from non-test paths, exercise failure modes, and prove rollback against an
isolated OpenShift project.

### Before/After State Capture

**Status:** Reads cluster state when a valid executor kubeconfig is present;
otherwise records an explicit parameter-only fallback.

The production gap is validation, not source wiring. State capture and apply
must be tested against the exact OpenShift resources and RBAC delivered for an
executor before the rollback result can be treated as an operational guarantee.

### Go Kubernetes Operator

**Status:** No Go code exists.

The target architecture has a Go-based Kubernetes operator watching `mpc.action.recommended` events on Kafka and executing them as cluster operations. The Python `action_executor.py` is the interim path. The operator spec (CRD definitions, reconciliation logic, RBAC) is documented in `contracts/` but no Go code has been written. Intentionally deferred until the OpenShift deployment phase when cluster-level permissions and operator lifecycle management can be validated in situ.

---

## Fidelity Gaps — Real but Degraded

### Activation Variance Measurement

**Status:** Running on proxy methods, not the headline method.

The primary "geometric stability" measurement is activation variance — measuring variance of internal model activations across token positions. This requires Gaudi/Xeon6 vLLM access to read model internals. The live code falls back to token-probability variance, logit entropy, and perplexity (measurable from standard API responses). The `StabilityMethod.ACTIVATION_VARIANCE` enum and database column exist; the method activates when vLLM hardware is available.

### Stability Threshold Calibration

**Status:** Default 0.7, unvalidated.

The threshold gates every LLM decision (hypothesis generation, classification, MPC prediction). Chosen as a "reasonable start," never calibrated against production workloads. Likely needs per-endpoint thresholds. See "Requires Additional Research" below.

### MPC Objective Functions

**Status:** Optimization is real, targets are unspecified.

The MPC controller optimizes candidate actions against an objective the caller supplies. No validated per-cluster objective functions exist, and weights aren't learned from history. The optimization machinery works; what it optimizes toward is unspecified.

---

## Performance / Deferred — Not Blockers

### Rust Nano Agents

**Status:** Interface defined, Python implementation in place.

The nano tier (`engine/deepfield.py`) routes deterministic boolean-check workloads to CPU. The spec defines a Rust implementation for sub-millisecond evaluation latency. The Python `DeepfieldRouter` and rule-based classification are functionally complete. The Rust agent interface is defined in `contracts/` but no Rust code exists yet. Pure latency optimization.

### Agentic Coding Extension

**Status:** Promotion gate spec in runbook, no code.

The runbooks (`runbooks/`) define a promotion gate workflow where agentic coding tools must pass GeoLux's constraint classification before code changes are promoted. The gate spec defines the API contract, required constraints, and escalation path. No extension code, IDE plugin, or CI integration exists yet.

---

## Requires Additional Research

### Geometric Stability Calibration

**Open question:** What threshold values work best in practice?

The current default threshold is 0.7 (`GEOLUX_STABILITY_THRESHOLD`). This value was chosen as a reasonable starting point but has not been validated against production workloads. Research needed:

- What stability scores does Granite 3.1 8B produce under normal inference on infrastructure evidence?
- Does the optimal threshold vary by endpoint (hypothesis generation vs. semantic classification vs. MPC prediction)?
- Should per-endpoint thresholds replace the single global threshold?
- How does threshold interact with temperature and max_tokens settings?

### MPC Objective Function Definition

**Open question:** Per-cluster calibration methodology.

The MPC controller (`engine/mpc.py`) optimizes candidate actions against an objective, but the objective function itself is passed in by the caller. Research needed:

- What objective functions produce good outcomes across different cluster types (dev, staging, production)?
- How should objectives be calibrated per-cluster based on operational history?
- Should objective weights be learned from historical MPC cycle outcomes?
- What is the right balance between resource efficiency and stability preservation?

### Cross-Cluster Pattern Detection

**Open question:** Macro tier use case.

The Deepfield router sends complex reasoning tasks to the macro tier (Gaudi). One planned macro-tier use case is cross-cluster pattern detection: identifying correlated failures, cascading issues, or systemic patterns across multiple clusters. Research needed:

- What context length is required to represent multi-cluster state simultaneously?
- Can cross-cluster patterns be detected incrementally (per-cluster summary then aggregation) or does it require full joint context?
- What patterns are actually actionable vs. merely interesting?
- How does cross-cluster detection interact with the MPC controller's per-cluster planning?

---

## Future Phases

### PatternFly 6 Migration

**Current state:** Tailwind CSS matching Stargate visual style.

The frontend (`frontend/`) uses React + TypeScript + Tailwind CSS to match the existing Stargate dashboard aesthetic. The target state is PatternFly 6 (Red Hat's design system) for full visual and behavioral consistency with other Red Hat internal tools. This migration is deferred because PatternFly 6 was not yet stable when development began. Migration path: replace Tailwind utility classes with PatternFly components, adopt PatternFly layout patterns, integrate PatternFly charts for dashboard visualizations.

### Multi-Region Deployment

**Current state:** Single-region OpenShift deployment.

The architecture assumes a single OpenShift cluster. Future work includes:

- Multi-region Kafka topic replication for cross-region event propagation
- Region-aware Deepfield routing (route to nearest available substrate)
- Cross-region MPC coordination (how do per-cluster controllers interact across regions?)
- Launchpad intelligence aggregation across regions

### Blue-Green Deployments

**Current state:** Rolling updates via Helm.

The deployment configuration (`deploy/`, `podman-compose.yaml`) supports rolling updates. Blue-green deployment would enable:

- Zero-downtime schema migrations (Alembic migrations against the inactive database)
- Canary validation of new constraint definitions before full rollout
- Safe rollback if MPC behavior degrades after an update
- A/B testing of stability threshold changes

### HA PostgreSQL

**Current state:** Single PostgreSQL instance, separate credentials.

All GeoLux tables (`glx_*`) live in the shared Stargate PostgreSQL instance. Credentials are now isolated (`GEOLUX_DATABASE_URL`), but both services use the same superuser role. Future work:

- Streaming replication for read replicas (dashboard queries against replica)
- Automatic failover for the primary instance
- Connection pooling (PgBouncer) for high-concurrency MPC and classification workloads
- Evaluate whether audit events (`glx_audit_events`, 365-day retention) should move to a separate instance to avoid bloating the primary

---

## Security Hardening (applied 2026-06-19)

### Cross-Platform Credential Isolation

All `STARGATE_*` environment variable fallbacks have been removed. GeoLux previously fell back to StarGate's admin API key, database URL, LiteLLM credentials, Kafka brokers, and CORS origins — meaning one leaked key was admin on both platforms, and a bad GeoLux migration could reach StarGate's live-cluster executor. Each platform now requires its own `GEOLUX_*` environment variables with no cross-product secret chain.

### Stability Threshold Endpoint Authentication

`PUT /stability/thresholds` now requires admin authentication. Previously unauthenticated — anyone could set the threshold to 0.0 and disable stability gating on all LLM calls (hypothesis generation, classification, MPC), or to 1.0 to suspend all operations.

### Internal Hostname Exposure

All hardcoded `.infra.demo.redhat.com` URLs removed from source code, docs, and rubrics. The live deployment URL was in README.md, ARCHITECTURE.md, INTEGRATION_MAP.md, and engine/catalog_miner.py.

### Remaining Security Items

- **Optional SSL verification bypass** — `GEOLUX_SSL_VERIFY=false` disables
  certificate verification for catalog mining. Production must leave the
  default enabled and install the internal CA chain instead.
- **Authorization granularity** — scoped API keys carry roles, but most
  authenticated read/write endpoints still share a broad authenticated-user
  boundary. Continue applying admin dependencies to configuration and
  execution-sensitive mutations.
- **Shared PostgreSQL** — GeoLux `glx_*` tables still coexist with StarGate tables in the same database instance. Credentials are now separate, but a non-superuser DB role per service would further contain blast radius.

---

## Resolved Gaps

The following were identified as gaps during development and have been closed:

| Gap | Resolution |
|-----|-----------|
| AsyncAPI specs | 9 AsyncAPI 2.6 specs in `contracts/asyncapi/` |
| Kafka consumers | Consumer framework in `events/consumers.py` |
| Action execution layer | `engine/action_executor.py` with gates and audit |
| Kafka replay engine | Full implementation in `engine/replay.py` |
| Circuit breaker | `CircuitBreaker` class in `api/stability/wrapper.py` |
| Prometheus metrics | 12 metrics in `api/metrics.py`, endpoint at `/metrics` |
| Data retention job | `engine/retention.py` with per-table policies |
| MPC objectives | Versioned per-cluster objectives in `engine/objectives.py` |
| NanoObs → THE feedback | Drift detection feeds hypothesis generation |
| SBE documentation | `docs/SBE.md` with concrete examples |
| Pre-commit hooks | `.pre-commit-config.yaml` with secret detection |
| Playwright config | `frontend/playwright.config.ts` |
| SQLAlchemy enum fix | `values_callable` on all Enum columns for PostgreSQL compatibility |
| Cross-platform secret fallbacks | All `STARGATE_*` fallbacks removed; each platform owns its credentials |
| Stability threshold auth | `PUT /stability/thresholds` requires admin authentication |
| Internal hostname exposure | All `.infra.demo.redhat.com` URLs replaced with env var references |
| MPC auto-planning disabled | Kept disabled until Go operator and remediation actions exist |
