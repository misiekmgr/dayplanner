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


# TEST quality gate (nie mergować): kod bez testów obniża pokrycie nowego kodu poniżej 80%.
def plan_day(tasks, start_hour=8, end_hour=18):
    """Rozkłada zadania (nazwa, minuty) na kolejne godziny dnia."""
    if start_hour >= end_hour:
        raise ValueError("start_hour musi być mniejsze niż end_hour")
    schedule = []
    minute = start_hour * 60
    for name, duration in tasks:
        if duration <= 0:
            continue
        if minute + duration > end_hour * 60:
            schedule.append({"task": name, "status": "nie mieści się"})
            continue
        schedule.append(
            {
                "task": name,
                "start": f"{minute // 60:02d}:{minute % 60:02d}",
                "end": f"{(minute + duration) // 60:02d}:{(minute + duration) % 60:02d}",
            }
        )
        minute += duration
    return schedule


@app.get("/plan")
def plan():
    return jsonify(plan=plan_day([("poczta", 30), ("spotkanie", 60), ("kod", 120)]))


if __name__ == "__main__":  # pragma: no cover - tylko lokalnie
    app.run(host="0.0.0.0", port=8080)
