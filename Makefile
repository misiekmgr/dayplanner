IMAGE ?= dayplanner:local
SHA   := $(shell git rev-parse --short HEAD 2>/dev/null || echo local)
.PHONY: venv lint test build run scan k8s-render

venv:        ## środowisko dev
	uv venv && uv pip install -r requirements-dev.txt

lint:
	ruff check . && ruff format --check .

test:
	pytest

build:
	docker build --build-arg COMMIT_SHA=$(SHA) -t $(IMAGE) .

run: build
	docker run --rm -p 8080:8080 -e ENVIRONMENT=local $(IMAGE)

scan: build  ## lokalny skan CVE (Trivy w kontenerze, bez instalacji)
	docker run --rm -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:latest image --severity HIGH,CRITICAL $(IMAGE)

k8s-render:  ## podgląd tego, co Flux zastosuje
	kubectl kustomize k8s/overlays/dev
	kubectl kustomize k8s/overlays/prod
