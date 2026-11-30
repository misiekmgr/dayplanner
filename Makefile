IMAGE ?= dayplanner:local
SHA   := $(shell git rev-parse --short HEAD 2>/dev/null || echo local)
VENV  ?= .venv
BIN   := $(VENV)/bin
.PHONY: venv lint test build run scan k8s-render

# Narzędzia z .venv wywołujemy po ścieżce — `make test` działa bez `source .venv/bin/activate`.
# .venv powstaje (lub odświeża się) automatycznie, gdy brakuje go albo zmieni się requirements-dev.txt.
$(BIN)/pytest: requirements-dev.txt app/requirements.txt
	uv venv --allow-existing $(VENV)
	uv pip install --python $(BIN)/python -r requirements-dev.txt
	@touch $@

venv: $(BIN)/pytest  ## środowisko dev

lint: $(BIN)/pytest
	$(BIN)/ruff check .
	$(BIN)/ruff format --check .

test: $(BIN)/pytest
	$(BIN)/pytest

build:
	docker build --build-arg COMMIT_SHA=$(SHA) -t $(IMAGE) .

run: build
	docker run --rm -p 8080:8080 -e ENVIRONMENT=local $(IMAGE)

scan: build  ## lokalny skan CVE (Trivy w kontenerze, bez instalacji)
	docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:latest image --severity HIGH,CRITICAL $(IMAGE)

k8s-render:  ## podgląd tego, co Flux zastosuje
	kubectl kustomize k8s/overlays/dev
	kubectl kustomize k8s/overlays/prod
