# ClientEra API Gateway (Traefik)

Traefik serves as the single external API entry point (`http://localhost:80`) when running the Docker Compose stack:

- `/api/v1/auth/*` and `/api/v1/users/*` → `identity-service:8001` (stricter auth rate limit)
- `/api/v1/workspaces/*` → `workspace-service:8002`
- `/api/v1/permissions/*` → `authorization-service:8003`
- `/health/identity`, `/health/workspace`, `/health/authorization` → service health endpoints

## Security Boundary Rule
Traefik handles routing, edge rate limiting, and security headers. It **never** replaces service-level JWT validation, RBAC permission checks, or workspace tenant isolation inside each Django service.

## Local `runserver` Mode (Without Docker)
When running directly with `python manage.py runserver` without Docker, call each service port directly (`8001`, `8002`, `8003`)—no Traefik process is required.
