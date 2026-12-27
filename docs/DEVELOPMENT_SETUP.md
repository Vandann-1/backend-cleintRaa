# Development Setup (Windows + PowerShell)

## Option A: Run Directly With `runserver` (No Docker Required)

If you prefer running locally without Docker, each service automatically uses its own local SQLite file (`db.sqlite3`) and in-memory cache (`LocMemCache`) when `DATABASE_URL` is not set.

### Run All 3 Services Together
```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\run-dev.ps1
```

### Run One Service Manually (Auto-Reload)
```powershell
# Identity Service (port 8001)
.\.venv\Scripts\python.exe services\identity-service\manage.py migrate
.\.venv\Scripts\python.exe services\identity-service\manage.py runserver 8001

# Workspace Service (port 8002)
.\.venv\Scripts\python.exe services\workspace-service\manage.py migrate
.\.venv\Scripts\python.exe services\workspace-service\manage.py runserver 8002

# Authorization Service (port 8003)
.\.venv\Scripts\python.exe services\authorization-service\manage.py migrate
.\.venv\Scripts\python.exe services\authorization-service\manage.py runserver 8003
```

Open Swagger UI for any running service:
- Identity: `http://127.0.0.1:8001/api/v1/docs/`
- Workspace: `http://127.0.0.1:8002/api/v1/docs/`
- Authorization: `http://127.0.0.1:8003/api/v1/docs/`

---

## Option B: Docker Compose (PostgreSQL + RabbitMQ + Redis + Traefik)

See [DEPLOYMENT.md](DEPLOYMENT.md) for Docker Compose commands.

---

## Running Linter & Automated Tests

```powershell
.\.venv\Scripts\ruff.exe check .
powershell -ExecutionPolicy Bypass -File .\scripts\test-all.ps1
```
