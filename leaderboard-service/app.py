import os
import socket

import psycopg
import redis
from flask import Flask, jsonify

DATABASE_URL = os.environ["DATABASE_URL"]
r = redis.Redis(host=os.environ.get("REDIS_HOST", "redis"), port=6379, decode_responses=True)
app = Flask(__name__)
TOP_N = 3


def from_postgres(limit=None):
    sql = ("SELECT id, first_name, last_name, best_score FROM players "
           "WHERE best_score > 0 ORDER BY best_score DESC, id")
    if limit:
        sql += f" LIMIT {int(limit)}"
    with psycopg.connect(DATABASE_URL) as conn:
        return conn.execute(sql).fetchall()


def rebuild_cache():
    """Redis is empty (e.g. it restarted): reload all scores from PostgreSQL."""
    pipe = r.pipeline()
    for pid, first, last, score in from_postgres():
        pipe.zadd("leaderboard", {str(pid): score})
        pipe.hset(f"player:{pid}", mapping={"first_name": first, "last_name": last})
    pipe.execute()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/leaderboard")
def leaderboard():
    source = "redis"
    try:
        try:
            if not r.exists("leaderboard"):
                rebuild_cache()
                source = "postgres (cache rebuilt)"
            top = []
            ranking = r.zrevrange("leaderboard", 0, TOP_N - 1, withscores=True)
            for rank, (pid, score) in enumerate(ranking, 1):
                name = r.hgetall(f"player:{pid}")
                top.append({"rank": rank,
                            "first_name": name.get("first_name", "?"),
                            "last_name": name.get("last_name", "?"),
                            "score": int(score)})
        except redis.RedisError:
            source = "postgres (redis down)"
            top = [{"rank": i, "first_name": f, "last_name": l, "score": s}
                   for i, (_, f, l, s) in enumerate(from_postgres(TOP_N), 1)]
    except psycopg.Error:
        source = "database not ready"
        top = []
    return jsonify(top=top, source=source, served_by=socket.gethostname())
