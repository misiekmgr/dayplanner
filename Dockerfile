# syntax=docker/dockerfile:1
FROM python:3.12-slim AS builder
WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
COPY app/requirements.txt .
# pip niepotrzebny w runtime (i bywa źródłem CVE) — usuwamy go z venv po instalacji zależności
RUN pip install --no-cache-dir -r requirements.txt && pip uninstall -y pip

FROM python:3.12.0-slim   # TEST: stara baza z poprawionymi CVE HIGH — nie mergować
# Metadane builda wstrzykiwane przez CI (docker/build-push-action build-args).
ARG COMMIT_SHA=unknown
ARG APP_VERSION=dev
ENV COMMIT_SHA=${COMMIT_SHA} \
    APP_VERSION=${APP_VERSION} \
    PATH=/opt/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
# Poprawki bezpieczeństwa Debiana nowsze niż obraz bazowy, bez systemowego pip,
# numeryczny UID — wymagany, żeby kubelet mógł zweryfikować runAsNonRoot.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip uninstall -y pip \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin app
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app
COPY app/main.py .
USER 10001
EXPOSE 8080
# --worker-tmp-dir: rootfs jest read-only w K8s, heartbeat workerów idzie do /tmp (emptyDir)
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:8080", "--worker-tmp-dir", "/tmp", "main:app"]
