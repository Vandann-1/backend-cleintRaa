# Deployment & Infrastructure Guide

## 1. Local Development Without Docker (`runserver` Only)

When running on Windows without Docker, each Django service automatically falls back to its own local SQLite database (`db.sqlite3`) and `LocMemCache` whenever `DATABASE_URL` is not configured:

```powershell
# Run all 3 services (ports 8001, 8002, 8003)
powershell -ExecutionPolicy Bypass -File .\scripts\run-dev.ps1

# Or run a single service with auto-reload
powershell -ExecutionPolicy Bypass -File .\scripts\run-dev.ps1 -Service identity
```

## 2. Docker Compose Stack (PostgreSQL + RabbitMQ + Redis + Traefik)

When Docker Desktop is available, start the full infrastructure from the repository root:

```powershell
# Build and start all backing services and Django containers
docker compose -f infrastructure\docker-compose.yml up --build -d

# Check container health
docker compose -f infrastructure\docker-compose.yml ps

# Stop containers (keep DB volumes)
docker compose -f infrastructure\docker-compose.yml down
```

### Exposed Ports (Docker Mode)
- **Traefik Gateway**: `http://localhost:80` (dashboard: `http://localhost:8080`)
- **Identity Service**: `http://localhost:8001`
- **Workspace Service**: `http://localhost:8002`
- **Authorization Service**: `http://localhost:8003`
- **PostgreSQL**: `localhost:5432` (`identity_db`, `workspace_db`, `authorization_db`)
- **RabbitMQ**: `5672` (AMQP), `http://localhost:15672` (Management UI)
- **Redis**: `localhost:6379`

## 3. Production Readiness Reminders
- Local Compose defaults (`DEBUG=True`, `runserver`, Traefik insecure dashboard `:8080`) are for **development only**.
- In production, run with `DJANGO_SETTINGS_MODULE=config.settings.production`, `gunicorn`, TLS termination at Traefik (`:443`), strong unique database passwords, and non-default RabbitMQ credentials.
- Automated PostgreSQL backup procedures should run `pg_dump` separately for `identity_db`, `workspace_db`, and `authorization_db`.
