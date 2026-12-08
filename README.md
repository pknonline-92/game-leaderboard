# Click Rush – Microservices Leaderboard on AWS

A small game: players register with first and last name, click as many times as they can
in 5 seconds, and the **top 3** appear in a live ranking table.

Built to practise **Debian Linux, Docker, microservices, Docker Swarm and AWS EC2**.

## Architecture
        Players / other apps
                │
         ┌──────▼──────┐
         │   gateway   │  nginx: web page + routes /api/*
         └──┬───────┬──┘
 /api/players│       │/api/leaderboard

| Service | Responsibility |
|---|---|
| gateway | nginx reverse proxy, serves the game page |
| player-service | register players, store best scores (PostgreSQL), update Redis |
| leaderboard-service | public API: top 3 from a Redis sorted set; rebuilds the cache from PostgreSQL if Redis is empty |
| postgres | permanent storage (source of truth) |
| redis | cache for the ranking |

## Public API

`GET /api/leaderboard`

```json
{
  "top": [{"rank": 1, "first_name": "Ada", "last_name": "Lovelace", "score": 42}],
  "source": "redis",
  "served_by": "a1b2c3d4e5f6"
}
```

Other endpoints: `POST /api/players` `{"first_name","last_name"}` and
`POST /api/scores` `{"player_id","score"}`.

## Infrastructure (AWS)

- 2 × EC2, Debian, `t3.small`: **dev** (build and test) and **web** (production)
- Security group: SSH only from my IP, HTTP from anywhere, all traffic between the two instances (for Swarm)

## Run locally (dev) with Docker Compose

```bash
docker compose up -d --build
docker compose ps
curl localhost/api/leaderboard
```

## Run in production with Docker Swarm

_See the Swarm section below (to be completed)._

## What I learned

- Each microservice has its own Dockerfile, image and scaling.
- Containers run as a non-root user.
- Services retry their database connection, because Swarm ignores `depends_on`.
- PostgreSQL is the source of truth; Redis is a cache that can be rebuilt.
- Images are immutable: change code → build a new image → replace the container.
