# ClientEra Infrastructure

Stage 3 Docker Compose orchestration and service backing configs:

- [docker-compose.yml](docker-compose.yml) — PostgreSQL 16, Redis 7, RabbitMQ 3.13, Traefik v3.2, and all 3 Django services
- [postgres/init-databases.sh](postgres/init-databases.sh) — Provisions `identity_db`, `workspace_db`, `authorization_db` with dedicated per-service DB users
- [redis/redis.conf](redis/redis.conf) — Redis cache configuration
- [rabbitmq/rabbitmq.conf](rabbitmq/rabbitmq.conf) — RabbitMQ broker configuration

## Starting With Docker (Optional)
```powershell
docker compose -f infrastructure\docker-compose.yml up --build -d
```

## Running Without Docker (`runserver` Only)
Use [../scripts/run-dev.ps1](../scripts/run-dev.ps1) to run Django services directly on Windows without Docker.
