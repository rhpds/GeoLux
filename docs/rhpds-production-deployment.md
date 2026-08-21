# RHPDS production deployment

This runbook is the supported path for operating GeoLux as a persistent
application in an RHPDS OpenShift project. It is not a workshop quickstart.
Every deployment should have an owner, a change record, a tested database
backup, and an observed rollback window.

## Supported production shape

The production values deploy:

- two or more stateless API pods behind an HPA;
- an OpenShift OAuth proxy sidecar on every API pod;
- a re-encrypt OpenShift Route that targets the TLS-enabled proxy, not
  FastAPI;
- one background-worker Deployment with a Recreate strategy;
- an Alembic migration Job before install and upgrade;
- startup, liveness, and database-aware readiness probes;
- a PodDisruptionBudget and ingress NetworkPolicy;
- external Secret references; and
- dry-run effectors.

API scaling does not scale Kafka consumers or scheduled jobs. The worker is a
singleton because those jobs are not leader-elected. Keep worker.replicaCount
at 1.

## Responsibility boundary

The chart deploys GeoLux. It does not provision or own PostgreSQL, Kafka,
LiteLLM, DNS, public certificates, backups, or a secret-management system. Those
services must already meet the RHPDS environment's availability, encryption,
retention, and recovery requirements.

The Python Kubernetes effector is not enabled by the production profile. The
shipping application image does not include an oc client or an executor
kubeconfig. Production therefore starts in advisory mode with
execution.dryRun=true. Enabling write effects is a separate, reviewed change
that requires namespace-scoped credentials, an executor-capable image,
before/after state validation, and a successful rollback drill.

## Prerequisites

Confirm all of the following before the change window:

1. The target OpenShift project already exists.
2. The operator can create Deployments, Services, Routes, NetworkPolicies,
   Jobs, HPAs, PDBs, ConfigMaps, and ServiceAccounts in that project.
3. OpenShift ingress namespaces carry the standard
   network.openshift.io/policy-group=ingress label. Override
   networkPolicy.ingressNamespaceSelector if the cluster differs.
4. The OpenShift Service CA Operator is available to issue and rotate the
   OAuth proxy's in-cluster serving certificate.
5. A PostgreSQL database and least-privilege GeoLux role exist. The connection
   string requires TLS and cannot use a shared administrative role.
6. Required Kafka, LiteLLM, and external service endpoints are reachable from
   the project with their production TLS settings.
7. The application image exists in an approved registry, has passed CI and
   the image scan, and has an immutable sha256 digest.
8. The OAuth proxy image value is compatible with the target OpenShift
   version and pinned by digest in an environment-specific values file.
9. A database backup and restore procedure has been tested.
10. Helm 3.21 or a compatible Helm 3 release and the oc CLI are available.

OpenShift service accounts used as OAuth clients require a matching Route
redirect reference. The chart creates that annotation on the GeoLux service
account. See the
[OpenShift service-account OAuth client documentation](https://docs.redhat.com/en/documentation/openshift_container_platform/4.18/html/authentication_and_authorization/using-service-accounts-as-oauth-client).

## Choose immutable deployment inputs

Set these locally for the change. IMAGE_DIGEST must include the sha256 prefix.
Use a fully qualified Route host in the cluster applications domain.

    export GEOLUX_PROJECT=geolux-prod
    export GEOLUX_RELEASE=geolux
    export GEOLUX_IMAGE_REPOSITORY=quay.io/rhpds/geolux
    export GEOLUX_IMAGE_DIGEST=sha256:<verified-digest>
    export GEOLUX_OAUTH_IMAGE=registry.redhat.io/openshift4/ose-oauth-proxy-rhel9@sha256:<verified-digest>
    export GEOLUX_ROUTE_HOST=geolux.<apps-domain>
    export GEOLUX_SECRET=geolux-secrets
    export GEOLUX_OAUTH_SECRET=geolux-oauth-cookie

Verify the context before every mutation:

    oc whoami
    oc project
    test "$(oc project -q)" = "$GEOLUX_PROJECT"

Do not continue if the project does not match.

## Create or reconcile secrets

Prefer the RHPDS-approved external secret controller. The resulting Secret must
exist before Helm runs and must contain GEOLUX_DATABASE_URL. Add only the
optional keys the environment uses:

| Key | Required | Purpose |
| --- | --- | --- |
| GEOLUX_DATABASE_URL | yes | PostgreSQL connection string with TLS |
| GEOLUX_LITELLM_API_KEY | when LiteLLM requires it | LLM gateway credential |
| GEOLUX_STARGATE_API_KEY | when integrated | Dedicated outbound service credential |
| GEOLUX_KAFKA_SASL_USERNAME | when Kafka uses SASL | Kafka principal |
| GEOLUX_KAFKA_SASL_PASSWORD | when Kafka uses SASL | Kafka credential |
| GEOLUX_API_KEYS | optional | JSON map of service keys to roles |
| GEOLUX_ADMIN_API_KEY | optional | Legacy break-glass admin key |

Never reuse the GeoLux admin key as the outbound service key. Never put these
values in values-prod.yaml, Helm command-line set arguments, a PipelineRun, or
source control.

For a manual setup, place each value in a protected file whose filename is the
exact Secret key, then create the Secret from those files:

    oc create secret generic "$GEOLUX_SECRET" \
      --from-file=GEOLUX_DATABASE_URL=/secure/path/GEOLUX_DATABASE_URL \
      --from-file=GEOLUX_LITELLM_API_KEY=/secure/path/GEOLUX_LITELLM_API_KEY \
      --from-file=GEOLUX_STARGATE_API_KEY=/secure/path/GEOLUX_STARGATE_API_KEY \
      --from-file=GEOLUX_KAFKA_SASL_USERNAME=/secure/path/GEOLUX_KAFKA_SASL_USERNAME \
      --from-file=GEOLUX_KAFKA_SASL_PASSWORD=/secure/path/GEOLUX_KAFKA_SASL_PASSWORD \
      --dry-run=client -o yaml | oc apply -f -

Protect and remove the source files according to the environment's secret
handling policy.

Production defaults Kafka to SASL_SSL when brokers are configured. Set the
non-secret broker list and SASL mechanism in an environment-specific values
file. If the brokers use a private CA, create a separate Secret containing
ca.crt and set kafka.tlsSecretName plus
kafka.sslCaLocation=/var/run/secrets/kafka/ca.crt. Do not disable certificate
verification.

Create the OAuth cookie secret with fresh entropy:

    openssl rand -base64 32 | \
      oc create secret generic "$GEOLUX_OAUTH_SECRET" \
        --from-file=cookie-secret=/dev/stdin \
        --dry-run=client -o yaml | oc apply -f -

Confirm only key names, not values:

    oc get secret "$GEOLUX_SECRET" -o jsonpath='{.data}' | jq 'keys'
    oc get secret "$GEOLUX_OAUTH_SECRET" -o jsonpath='{.data}' | jq 'keys'

The chart annotates the Service so OpenShift creates a separate
`$GEOLUX_RELEASE-geolux-tls` serving-certificate Secret. It is cluster-issued
and automatically rotated; do not create it manually or put its key material
in Helm values.

## Preflight the release

Run every local gate before touching the cluster:

    python -m ruff check .
    python -m pytest tests/ -q --tb=short
    python -m behave tests/bdd/features/ --format progress
    npm --prefix frontend ci --ignore-scripts
    npm --prefix frontend audit --audit-level=high
    npm --prefix frontend test
    npm --prefix frontend run typecheck
    npm --prefix frontend run build

Render the exact production inputs:

    helm lint deploy/helm/geolux \
      -f deploy/helm/geolux/values-prod.yaml \
      --set-string image.repository="$GEOLUX_IMAGE_REPOSITORY" \
      --set-string image.digest="$GEOLUX_IMAGE_DIGEST" \
      --set-string oauth.image="$GEOLUX_OAUTH_IMAGE" \
      --set-string route.host="$GEOLUX_ROUTE_HOST" \
      --set-string secrets.existingSecret="$GEOLUX_SECRET"

    helm template "$GEOLUX_RELEASE" deploy/helm/geolux \
      --namespace "$GEOLUX_PROJECT" \
      -f deploy/helm/geolux/values-prod.yaml \
      --set-string image.repository="$GEOLUX_IMAGE_REPOSITORY" \
      --set-string image.digest="$GEOLUX_IMAGE_DIGEST" \
      --set-string oauth.image="$GEOLUX_OAUTH_IMAGE" \
      --set-string route.host="$GEOLUX_ROUTE_HOST" \
      --set-string secrets.existingSecret="$GEOLUX_SECRET" \
      > /tmp/geolux-production.yaml

Inspect the rendered manifest. It must not contain a Secret resource, a latest
image tag, or a Route/Service path that targets port 8091 when OAuth is
enabled. The production Route must use re-encrypt termination.

## Install or upgrade

Capture the current state first:

    helm history "$GEOLUX_RELEASE" -n "$GEOLUX_PROJECT"
    oc get deploy,pod,job,route -l app.kubernetes.io/instance="$GEOLUX_RELEASE"

Deploy atomically:

    helm upgrade --install "$GEOLUX_RELEASE" deploy/helm/geolux \
      --namespace "$GEOLUX_PROJECT" \
      --atomic \
      --cleanup-on-fail \
      --wait \
      --timeout 10m \
      --history-max 10 \
      -f deploy/helm/geolux/values-prod.yaml \
      --set-string image.repository="$GEOLUX_IMAGE_REPOSITORY" \
      --set-string image.digest="$GEOLUX_IMAGE_DIGEST" \
      --set-string oauth.image="$GEOLUX_OAUTH_IMAGE" \
      --set-string route.host="$GEOLUX_ROUTE_HOST" \
      --set-string secrets.existingSecret="$GEOLUX_SECRET"

The pre-upgrade migration hook fails closed. The API's runtime migration and
schema-create fallback are disabled by production values.

## Verify before sign-off

Check rollout and replica state:

    oc rollout status deployment/"$GEOLUX_RELEASE-geolux" --timeout=5m
    oc rollout status deployment/"$GEOLUX_RELEASE-geolux-worker" --timeout=5m
    oc get pods -l app.kubernetes.io/instance="$GEOLUX_RELEASE"
    oc get hpa,pdb,networkpolicy,route
    oc get secret "$GEOLUX_RELEASE-geolux-tls"

Check the probes from inside an API container:

    oc exec deployment/"$GEOLUX_RELEASE-geolux" -c geolux -- \
      python -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8091/livez')))"

    oc exec deployment/"$GEOLUX_RELEASE-geolux" -c geolux -- \
      python -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8091/readyz')))"

The readiness result must report authentication=true and database=true. A
failed dependency removes the pod from Service endpoints but does not restart
it. This separation follows the
[Kubernetes probe guidance](https://kubernetes.io/docs/concepts/workloads/pods/probes/).

Verify the public Route redirects an anonymous request to OpenShift OAuth:

    curl --silent --show-error --head "https://$GEOLUX_ROUTE_HOST/"

Then sign in through a browser and perform read-only domain checks. Confirm
that /docs, /redoc, and /openapi.json are not exposed in production.

Review logs for authentication, migration, database, Kafka, and background-job
errors:

    oc logs deployment/"$GEOLUX_RELEASE-geolux" -c geolux --since=15m
    oc logs deployment/"$GEOLUX_RELEASE-geolux" -c oauth-proxy --since=15m
    oc logs deployment/"$GEOLUX_RELEASE-geolux-worker" --since=15m

Keep execution.dryRun=true during the soak period and verify that no cluster
mutation was attempted.

## Metrics

The application exposes Prometheus metrics at /metrics, but the public Route
still requires OAuth. If OpenShift User Workload Monitoring and the
ServiceMonitor CRD are available, enable monitoring.enabled in the
environment-specific values. The chart then creates a dedicated metrics
Service port and permits port 8091 only from the configured monitoring
namespace selector.

Confirm the cluster's actual monitoring namespace labels before enabling this
option. Do not broaden the API NetworkPolicy or expose the direct metrics port
through the Route.

## Tekton release path

The Pipeline uses tekton.dev/v1 and expects the RHPDS/OpenShift Pipelines
git-clone and buildah ClusterTasks. Supply a full commit SHA, digest-pinned
Node builder and UBI Python base images, Route host, digest-pinned OAuth proxy
image, target project, and existing secret name. The build task's IMAGE_DIGEST
result is passed directly to Helm; a branch name or mutable tag is never
deployed.

The project and both secrets must exist before the PipelineRun. Pipeline
service-account registry and namespace permissions are environment-owned and
must be reviewed separately. Current OpenShift Pipelines documentation uses
the tekton.dev/v1 API; see the
[Red Hat OpenShift Pipelines guide](https://docs.redhat.com/en/documentation/red_hat_openshift_pipelines/1.20/pdf/creating_cicd_pipelines/Red_Hat_OpenShift_Pipelines-1.20-Creating_CICD_pipelines-en-US.pdf).

## Secret rotation

Updating an external Secret does not change the Helm-rendered pod template.
After reconciling new values, restart both workloads and re-run verification:

    oc rollout restart deployment/"$GEOLUX_RELEASE-geolux"
    oc rollout restart deployment/"$GEOLUX_RELEASE-geolux-worker"
    oc rollout status deployment/"$GEOLUX_RELEASE-geolux" --timeout=5m
    oc rollout status deployment/"$GEOLUX_RELEASE-geolux-worker" --timeout=5m

Rotate the OAuth cookie secret during a maintenance window because existing
browser sessions become invalid.

## Rollback

List release revisions and select the last known-good one:

    helm history "$GEOLUX_RELEASE" -n "$GEOLUX_PROJECT"
    helm rollback "$GEOLUX_RELEASE" <revision> \
      -n "$GEOLUX_PROJECT" --wait --timeout 10m

Helm rollback does not reverse database migrations. Every migration included
in a release must be backward-compatible with the previous application image
for the documented rollback window. If it is not, stop and use the approved
database restore procedure rather than attempting an application-only
rollback.

After rollback, repeat all rollout, probe, OAuth, functional, and log checks.

## Incident recovery

- Authentication not configured: readiness returns 503. Verify the proxy trust
  ConfigMap value or required API/SSO secret; do not add an anonymous bypass.
- Database readiness false: keep the pod out of traffic and restore database
  connectivity or credentials. Do not point liveness at the database.
- Migration hook failed: inspect the hook Job and database logs. The
  application release is not promoted. Do not enable schema fallback.
- OAuth redirect failure: verify the Route name and the service-account
  oauth-redirectreference annotation.
- Worker crash loop: scale the worker to zero while investigating. API reads
  can remain available, but event and scheduled processing is paused.
- Bad application release: use Helm rollback, then evaluate schema
  compatibility and restore data only through the approved database runbook.

## Removal

Uninstalling GeoLux does not delete the external Secret, OAuth cookie Secret,
database, Kafka topics, or backups:

    helm uninstall "$GEOLUX_RELEASE" -n "$GEOLUX_PROJECT"

Delete retained data or credentials only under a separately approved
decommission plan.
