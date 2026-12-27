# ClientEra — Django Microservices Backend

Multi-tenant SaaS business management backend built with **Django 5.2 LTS**, **Django REST Framework**, **PostgreSQL**, **Celery**, **RabbitMQ**, **Redis**, and **Traefik API Gateway**.

## Repository Structure

```text
clientEra/
├── services/
│   ├── identity-service/        # Users, Argon2, JWT, verification, profiles (identity_db)
│   ├── workspace-service/       # Workspaces, memberships, invitations (workspace_db)
│   ├── authorization-service/   # Roles, permissions, tenant access rules (authorization_db)
│   └── future-services/         # Planned: CRM, Projects, Tasks, Billing, Notifications, Integrations
├── gateway/                     # Traefik API Gateway configuration (Stage 3)
├── infrastructure/              # Docker Compose, PostgreSQL, RabbitMQ, Redis (Stage 3)
├── docs/                        # Architecture, service boundaries, DB, and dev setup guides
├── scripts/                     # Windows PowerShell & Linux/macOS helper scripts
└── legacy_django/               # Preserved initial single-project Django prototype
```

## Current Progress

- **Stage 1 — Architecture & Service Boundaries**: Completed ([docs/MICROSERVICES.md](docs/MICROSERVICES.md))
- **Stage 2 — Repository Structure & Django Environments**: Completed (`development`, `testing`, `staging`, `production` settings, `common/`, health & OpenAPI endpoints, `pytest-django` checks)
- **Stage 3 — PostgreSQL & Docker Infrastructure**: Completed ([infrastructure/docker-compose.yml](infrastructure/docker-compose.yml), PostgreSQL multi-DB init, RabbitMQ, Redis, Traefik gateway + local no-Docker `scripts/run-dev.ps1`)
- **Stage 4 — Identity Service**: Completed ([apps/accounts](services/identity-service/apps/accounts/models.py): UUID `User`, Argon2, JWT rotation/revocation, email verification, password reset, profile, deactivation — see [docs/AUTHENTICATION.md](docs/AUTHENTICATION.md))
- **Next**: Stage 5 — Workspace Service (`workspace_db`: workspaces, ownership, memberships, invitations, workspace switching)

See [docs/DEVELOPMENT_SETUP.md](docs/DEVELOPMENT_SETUP.md) for Windows PowerShell `runserver` commands (without Docker), [docs/API_DEVELOPMENT_GUIDE.md](docs/API_DEVELOPMENT_GUIDE.md) for which file is what and how to build new Django APIs, [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) for Register/Login endpoints and React examples, and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for Docker Compose.
