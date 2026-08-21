ARG NODE_IMAGE=node@sha256:c610fcdfb1d5b4740dd70c284ed3cb16bb857e0f7166196e36a5501df7a3aa32
ARG PYTHON_IMAGE=registry.access.redhat.com/ubi9/python-312-minimal@sha256:0682a7aa239c28eaad5187914699612daaa3b1fa63abddaee7ba46f5b76c3361

# Production builds should override both base-image arguments with digests.
FROM ${NODE_IMAGE} AS frontend-build

WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts
COPY frontend/ ./
RUN npm run build

FROM ${PYTHON_IMAGE}

ARG VCS_REF=unknown
ARG BUILD_DATE=unknown

LABEL org.opencontainers.image.source="https://github.com/rhpds/GeoLux" \
      org.opencontainers.image.revision="${VCS_REF}" \
      org.opencontainers.image.created="${BUILD_DATE}"

USER 0
WORKDIR /opt/app-root/src

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY requirements-prod.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements-prod.lock

COPY pyproject.toml ./
COPY api/ api/
COPY engine/ engine/
COPY db/ db/
COPY events/ events/
COPY constraints/ constraints/
COPY scenarios/ scenarios/

COPY receipts/ receipts/
COPY alembic/ alembic/
COPY alembic.ini ./
COPY --from=frontend-build /build/dist frontend/dist/

USER 1001
EXPOSE 8091

CMD ["uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8091", "--no-server-header"]
