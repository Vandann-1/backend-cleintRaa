# ClientEra — Django Microservices Architecture

## System Topology

```mermaid
flowchart LR
    Client["React + Vite Frontend"] --> Gateway["Traefik API Gateway"]

    Gateway -->|"/api/v1/auth/*, /api/v1/users/*"| Identity["Identity Service (Django)"]
    Gateway -->|"/api/v1/workspaces/*"| Workspace["Workspace Service (Django)"]
    Gateway -->|"/api/v1/permissions/*"| Authz["Authorization Service (Django)"]

    Identity --> IdDB[("identity_db")]
    Workspace --> WsDB[("workspace_db")]
    Authz --> AzDB[("authorization_db")]

    Identity <-->|Celery / Events| RabbitMQ["RabbitMQ"]
    Workspace <-->|Celery / Events| RabbitMQ
    Authz <-->|Celery / Events| RabbitMQ

    Identity --> Redis[("Redis Cache")]
    Workspace --> Redis
    Authz --> Redis
```

## Core Architectural Decisions

1. **Django-Native Everywhere**: Every service is a standard Django 5.2 LTS + DRF project using Django ORM, Django migrations, DRF serializers, DRF viewsets/APIViews, `djangorestframework-simplejwt`, `drf-spectacular`, and `pytest-django`.
2. **Database-per-Service Ownership**: Each microservice owns its PostgreSQL database (`identity_db`, `workspace_db`, `authorization_db`). Cross-service queries never touch another service's tables directly.
3. **Service-Level Security (Defense in Depth)**: Traefik handles routing, TLS termination, and edge rate limiting, while every Django service validates JWT tokens and enforces authorization and tenant isolation independently.
4. **Synchronous vs. Asynchronous Communication**:
   - **REST APIs** for synchronous checks that require an immediate answer.
   - **Celery + RabbitMQ** (with transactional outbox for critical state changes) for async tasks and domain events.
5. **Versioned APIs**: All service endpoints are exposed under `/api/v1/` with OpenAPI 3.0 documentation via `drf-spectacular`.
