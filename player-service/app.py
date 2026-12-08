import os
import time

import psycopg
import redis
from flask import Flask, jsonify, request

DATABASE_URL = os.environ["DATABASE_URL"]
r = redis.Redis(host=os.environ.get("REDIS_HOST", "redis"), port=6379, decode_responses=True)
app = Flask(__name__)


def db():
    return psycopg.connect(DATABASE_URL, autocommit=True)


def init_db():
    # Containers can start before PostgreSQL is ready, so retry for ~60 seconds.
    for _ in range(30):
        try:
            with db() as conn:
                conn.execute(
                    """CREATE TABLE IF NOT EXISTS players (
                           id         SERIAL PRIMARY KEY,
                           first_name TEXT NOT NULL,
                           last_name  TEXT NOT NULL,
                           best_score INTEGER NOT NULL DEFAULT 0,
                           created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                       )"""
                )
            return
        except psycopg.Error as e:
            print(f"database not ready ({e.__class__.__name__}), retrying...", flush=True)
            time.sleep(2)
    raise SystemExit("database never became ready")


init_db()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/api/players")
def register():
    data = request.get_json(silent=True) or {}
    first = str(data.get("first_name", "")).strip()[:50]
    last = str(data.get("last_name", "")).strip()[:50]
    if not first or not last:
        return jsonify(error="first_name and last_name are required"), 400
    with db() as conn:
        pid = conn.execute(
            "INSERT INTO players (first_name, last_name) VALUES (%s, %s) RETURNING id",
            (first, last),
        ).fetchone()[0]
    try:
        r.hset(f"player:{pid}", mapping={"first_name": first, "last_name": last})
    except redis.RedisError:
        pass  # Redis is only a cache; PostgreSQL has the data
    return jsonify(id=pid, first_name=first, last_name=last), 201


@app.post("/api/scores")
def submit_score():
    data = request.get_json(silent=True) or {}
    try:
        pid = int(data["player_id"])
        score = int(data["score"])
    except (KeyError, TypeError, ValueError):
        return jsonify(error="player_id and score must be integers"), 400
    if not 0 <= score <= 1000:
        return jsonify(error="score out of range"), 400
    with db() as conn:
        row = conn.execute(
            "UPDATE players SET best_score = GREATEST(best_score, %s) "
            "WHERE id = %s RETURNING best_score",
            (score, pid),
        ).fetchone()
    if row is None:
        return jsonify(error="unknown player"), 404
    try:
        r.zadd("leaderboard", {str(pid): row[0]}, gt=True)
    except redis.RedisError:
        pass
    return jsonify(player_id=pid, best_score=row[0])
