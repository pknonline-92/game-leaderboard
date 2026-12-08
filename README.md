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

See [Production with Docker Swarm](#production-with-docker-swarm) below.

## What I learned

- Each microservice has its own Dockerfile, image and scaling.
- Containers run as a non-root user.
- Services retry their database connection, because Swarm ignores `depends_on`.
- PostgreSQL is the source of truth; Redis is a cache that can be rebuilt.
- Images are immutable: change code → build a new image → replace the container.

## Production with Docker Swarm

Two-node cluster: **web** = manager (runs PostgreSQL and Redis), **dev** = worker.

### 1. Build and push images (on dev)

```bash
export DOCKERHUB_USER=<dockerhub-username>
docker compose build
docker compose push gateway player-service leaderboard-service
```

### 2. Create the cluster

```bash
# on web (manager) – use the PRIVATE IP
docker swarm init --advertise-addr <web-private-ip>

# on dev (worker) – paste the join command printed above
docker swarm join --token <token> <web-private-ip>:2377
```

Required ports between nodes (opened via a self-referencing security group):
2377/tcp, 7946/tcp+udp, 4789/udp.

### 3. Deploy (on web)

```bash
git clone https://github.com/pknonline-92/game-leaderboard.git game && cd game
export DOCKERHUB_USER=<dockerhub-username>
docker stack deploy -c docker-compose.yml game
docker stack services game
```

The game is available on **every** node's public IP (routing mesh), port 80.

### 4. Release a new version

```bash
# on dev
export TAG=v2
docker compose build && docker compose push gateway player-service leaderboard-service
# on web
export TAG=v2
docker stack deploy -c docker-compose.yml game   # rolling update
docker service rollback game_player-service      # if something goes wrong
```

### Useful commands

| Command | Purpose |
|---|---|
| `docker node ls` | cluster nodes and their roles |
| `docker stack services game` | services and replicas (running/desired) |
| `docker stack ps game` | every task and the node it runs on |
| `docker service logs game_<service>` | logs from all replicas |
| `docker service scale game_<service>=N` | change the number of replicas |

### Design notes

- PostgreSQL and Redis are pinned to the manager (`node.role == manager`) because their volumes are local to one node.
- Stateless services (gateway, player-service, leaderboard-service) can run on any node and scale freely.
- `served_by` in the API response shows which replica answered, which makes load balancing visible.
- Production improvements: HTTPS, Docker secrets for the DB password, backups of PostgreSQL to S3,
  CI/CD with GitHub Actions, 3 managers for high availability.
