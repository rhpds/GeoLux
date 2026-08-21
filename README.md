# GeoLux -- Governed Agentic Inference Platform

GeoLux is a full-stack control plane for geometric stability analysis,
hypothesis-driven reasoning, constraint classification, model predictive
control, and Deepfield routing. It ships a FastAPI service and React frontend
for deployment on Red Hat OpenShift in the Red Hat Demo Platform (RHPDS).

## Production posture

The RHPDS deployment is production-oriented, not a workshop quickstart:

- OpenShift OAuth protects the public Route.
- API authentication fails closed; scoped API keys support service calls.
- PostgreSQL migrations run as a bounded Helm hook, never concurrently in API
  replicas.
- Scheduled jobs and Kafka consumers run in a single dedicated worker
  Deployment.
- API replicas use startup, liveness, and dependency-aware readiness probes,
  an HPA, a disruption budget, restricted ingress, and rolling updates.
- Secrets are pre-created by the operator or an external secret manager and
  are not stored in Helm values or release state.
- Production installation requires an image digest and uses an atomic Helm
  upgrade with rollback history.
- Runtime effectors remain dry-run by default. Enable them only after their
  namespace-scoped identity and rollback behavior have been validated on the
  target project.

The complete install, validation, upgrade, rollback, and recovery procedure is
in [docs/rhpds-production-deployment.md](docs/rhpds-production-deployment.md).

## Architecture

The backend is organized around hypothesis generation, classification, MPC,
Deepfield routing, stability measurement, launchpad intelligence, replay,
objectives, retention, and event processing. PostgreSQL persists records in
glx-prefixed tables; optional Kafka consumers process external evaluation
events. The bundled React/TypeScript frontend is served by the API image.

In production, horizontally scaled API pods only serve HTTP. One worker pod
runs Kafka consumers and scheduled maintenance so scaling the API does not
duplicate singleton work.

See [ARCHITECTURE.md](ARCHITECTURE.md) for component and data-flow details.

## RHPDS production deployment

The chart deliberately refuses to render the production overlay until the
operator supplies a Route host and either an image tag or digest. A real
deployment should always use the digest:

    helm upgrade --install geolux deploy/helm/geolux \
      --namespace geolux-prod \
      --atomic --cleanup-on-fail --wait --timeout 10m --history-max 10 \
      -f deploy/helm/geolux/values-prod.yaml \
      --set-string image.repository=quay.io/rhpds/geolux \
      --set-string image.digest=sha256:<digest> \
      --set-string oauth.image=registry.redhat.io/openshift4/ose-oauth-proxy-rhel9@sha256:<digest> \
      --set-string route.host=geolux.<apps-domain> \
      --set-string secrets.existingSecret=geolux-secrets

Do not use that command before completing the prerequisites and secret setup
in the production runbook.

The Tekton pipeline at deploy/tekton/pipelines/geolux-ci.yaml tests, audits,
builds, captures the resulting image digest, and deploys that digest with the
same production values. The namespace and referenced secrets must already
exist.

## Developer environment

Prerequisites: Python 3.11 or 3.12, Node 20+, and Podman Compose or Docker Compose.

    make install
    make dev
    make test

Local defaults are synthetic and dry-run. Copy .env.example to .env when you
need to override local settings.

## Project structure

    api/            FastAPI application, routers, security, health, metrics
    engine/         Inference, stability, control, routing, and effector modules
    frontend/       React 19 / TypeScript / Vite / Tailwind SPA
    db/             SQLAlchemy models, repository, and migrations
    alembic/        Database migration scripts
    events/         Kafka schemas, publishers, and consumers
    constraints/    Versioned classification constraints
    scenarios/      Synthetic and replay scenario definitions
    deploy/         OpenShift Helm charts and Tekton pipeline
    tests/          Unit, contract, integration, property, BDD, and frontend tests
    docs/           Architecture, operations, and deployment documentation

## API operations

All business endpoints require OIDC, a scoped API key, an admin key, or a
trusted OpenShift OAuth proxy identity. The operational endpoints are:

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /livez | Process liveness; never checks external dependencies |
| GET | /readyz | Authentication configuration and PostgreSQL readiness |
| GET | /health | Compatibility status response |
| GET | /metrics | Prometheus metrics |
| GET | /mode | Current mode |
| PUT | /mode | Admin-only mode change |

The main domain endpoints are exposed under /stability, /hypotheses, /classify,
/mpc, /deepfield, /launchpad, /scenarios, /integration, and /governance.

Swagger UI, ReDoc, and OpenAPI output are available in local development.
They are disabled by the production values.

## Verification

    make lint
    make test
    make helm-template-dev

    helm lint deploy/helm/geolux
    helm lint deploy/helm/geolux \
      -f deploy/helm/geolux/values-prod.yaml \
      --set route.host=geolux.apps.example.test \
      --set oauth.image=registry.redhat.io/openshift4/ose-oauth-proxy-rhel9@sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb \
      --set image.digest=sha256:aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa

CI separately runs Python dependency auditing, npm auditing, the frontend
production build, the combined container build, a high/critical image scan,
and SBOM generation.

## Documentation

| Document | Purpose |
| --- | --- |
| [docs/rhpds-production-deployment.md](docs/rhpds-production-deployment.md) | RHPDS production install, operations, and rollback |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Component and data-flow architecture |
| [SECURITY.md](SECURITY.md) | Security architecture and test guide |
| [PERSISTENCE.md](PERSISTENCE.md) | Schema and migration strategy |
| [INTEGRATION_MAP.md](INTEGRATION_MAP.md) | External integration contracts |
| [KNOWN_GAPS.md](KNOWN_GAPS.md) | Current limitations |
| [docs/SBE.md](docs/SBE.md) | Behavior scenario catalog |
