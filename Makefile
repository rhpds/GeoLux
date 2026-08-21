.PHONY: install test audit dev build migrate lint clean

install:
	pip3 install -e ".[all]"
	cd frontend && npm ci --ignore-scripts

test:
	python3 -m pytest tests/ -q
	python3 -m behave tests/bdd/features/
	cd frontend && npm test

audit:
	python3 -m pip_audit -r requirements-prod.lock
	cd frontend && npm audit --audit-level=high

test-unit:
	python3 -m pytest tests/unit/ -v

test-integration:
	python3 -m pytest tests/integration/ -v

test-property:
	python3 -m pytest tests/property/ -v

test-contract:
	python3 -m pytest tests/contract/ -v

test-bdd:
	python3 -m behave tests/bdd/features/

test-frontend:
	cd frontend && npm test

dev:
	podman-compose up --build

dev-down:
	podman-compose down -v

build:
	podman build -f Containerfile -t geolux-api .
	podman build -f Containerfile.frontend -t geolux-frontend .

build-api:
	podman build -f Containerfile -t geolux-api .

build-frontend:
	podman build -f Containerfile.frontend -t geolux-frontend .

migrate:
	python3 -m alembic upgrade head

lint:
	python3 -m ruff check .
	cd frontend && npx tsc --noEmit

typecheck:
	cd frontend && npx tsc --noEmit

clean:
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	rm -rf frontend/dist frontend/node_modules
	rm -rf *.egg-info

helm-template:
	helm template geolux deploy/helm/geolux/

helm-template-dev:
	helm template geolux deploy/helm/geolux/ -f deploy/helm/geolux/values-dev.yaml

helm-template-prod:
	@test -n "$(ROUTE_HOST)" || (echo "ROUTE_HOST is required" && exit 1)
	@test -n "$(IMAGE_DIGEST)" || (echo "IMAGE_DIGEST is required" && exit 1)
	@test -n "$(OAUTH_IMAGE)" || (echo "OAUTH_IMAGE is required" && exit 1)
	helm template geolux deploy/helm/geolux/ \
		-f deploy/helm/geolux/values-prod.yaml \
		--set-string route.host="$(ROUTE_HOST)" \
		--set-string image.digest="$(IMAGE_DIGEST)" \
		--set-string oauth.image="$(OAUTH_IMAGE)"
