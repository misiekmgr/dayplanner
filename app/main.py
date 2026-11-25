"""dayplanner — minimalna aplikacja Flask do nauki CI/CD i GitOps."""

import os

from flask import Flask, jsonify

app = Flask(__name__)


@app.get("/")
def index():
    return jsonify(
        status="ok",
        commit=os.getenv("COMMIT_SHA", "unknown"),
        version=os.getenv("APP_VERSION", "dev"),
        environment=os.getenv("ENVIRONMENT", "local"),
    )


@app.get("/health")
def health():
    return jsonify(status="healthy"), 200


if __name__ == "__main__":  # pragma: no cover - tylko lokalnie
    app.run(host="0.0.0.0", port=8080)
