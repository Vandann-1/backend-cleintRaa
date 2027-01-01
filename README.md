# ClientEra API

Multi-tenant (multi-company) business management backend built as a **Django + DRF modular monolith** with **PostgreSQL**, **Celery + Redis**, **SimpleJWT**, and **drf-spectacular** OpenAPI/Swagger documentation.

## Project Structure

```text
clientera/
├── config/
│   ├── settings/
│   │   ├── base.py
│   │   ├── dev.py
│   │   ├── prod.py
│   │   └── test.py
│   ├── celery.py
│   └── urls.py
├── apps/
│   ├── core/          # Base models, permissions, pagination, standard errors, health check
│   ├── accounts/      # Custom User model, JWT auth, email verification, password reset, sessions
│   ├── access/        # System & custom roles, permission codes, RBAC checks
│   └── workspaces/    # Workspaces, memberships, invitations
├── tests/             # Cross-app and tenant isolation tests
├── docker-compose.yml
└── .env.example
```

## Phase 1 Endpoints (`/api/v1/`)

- **System & Docs**: `/api/v1/health/`, `/api/v1/schema/`, `/api/v1/docs/`, `/api/v1/redoc/`
- **Auth & Account**: `/auth/register/`, `/auth/login/`, `/auth/refresh/`, `/auth/logout/`, `/auth/verify-email/`, `/auth/resend-verification/`, `/auth/forgot-password/`, `/auth/reset-password/`, `/auth/change-password/`, `/me/`, `/me/sessions/`, `/me/sessions/{id}/`
- **Workspaces & Members**: `/workspaces/`, `/workspaces/{id}/`, `/members/`, `/members/{id}/`, `/invitations/`, `/invitations/{id}/`, `/invitations/accept/`, `/invitations/reject/`
- **Roles & Permissions**: `/roles/`, `/roles/{id}/`, `/roles/{id}/permissions/`, `/permissions/`, `/me/permissions/`

## Local Development

### With Docker Compose

```bash
cp .env.example .env
docker compose up --build
```

### Local Python (without Docker, SQLite dev fallback)

```powershell
$env:DEV_USE_SQLITE="True"
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver
```

### Running Tests & Linter

```powershell
.\.venv\Scripts\pytest.exe
.\.venv\Scripts\ruff.exe check .
```
