# Microservices & Service Boundaries

## Initial Deployable Services

### 1. Identity Service (`services/identity-service`)
- **Database**: `identity_db`
- **Django Apps**: `apps.accounts` (custom `User`, authentication, JWT rotation/revocation, verification, password reset, profiles).
- **Routes**: `/api/v1/auth/*`, `/api/v1/users/*`, `/api/v1/health/`.
- **Publishes**: `user.registered`, `user.email_verified`, `user.deactivated`.

### 2. Workspace Service (`services/workspace-service`)
- **Database**: `workspace_db`
- **Django Apps**: `apps.workspaces`, `apps.memberships` (workspaces, ownership, memberships, invitations, workspace switching).
- **Routes**: `/api/v1/workspaces/*`, `/api/v1/health/`.
- **Publishes**: `workspace.created`, `workspace.member.invited`, `workspace.member.joined`, `workspace.member.removed`.

### 3. Authorization Service (`services/authorization-service`)
- **Database**: `authorization_db`
- **Django Apps**: `apps.rbac` (roles, permissions, role-permission mappings, resource access evaluation).
- **Routes**: `/api/v1/permissions/*`, `/api/v1/health/`.

---

## Evaluation: Combining Workspace & Authorization Initially vs. Separate Services

**Question:** *Should Workspace and Authorization initially be combined into one deployable Django service?*

- **Arguments for Combining Initially**:
  - Almost every workspace endpoint (updating workspace settings, inviting/removing members, switching workspaces) immediately needs a permission check.
  - Creating a workspace must atomically create the workspace, the creator's membership, and their `Owner` role assignment—otherwise partial failures across two services require compensating rollback events.
  - Two separate Django services double Gunicorn/DB connection pool overhead and add synchronous HTTP latency to permission checks.
- **Arguments for Keeping Separate Services**:
  - Clean database isolation (`workspace_db` vs `authorization_db`) and independent scaling once CRM, Projects, and Tasks also query `authorization-service` for permission decisions.
  - Explicit API contracts from Day 1, matching the target microservices topology.
- **Recommended Strategy for ClientEra**:
  - Scaffold **all 3 independent Django services** (`identity-service`, `workspace-service`, `authorization-service`) with their own `manage.py`, settings, migrations, and Dockerfiles so ownership boundaries stay clean from Stage 2.
  - Keep `authorization-service` fast via **Redis caching** + **RabbitMQ event sync** (`workspace.created`, `workspace.member.joined`), while retaining the option to co-deploy `apps.rbac` if early infrastructure footprint needs shrinking.

---

## Future Services (`services/future-services`)

Planned for Stages 10–12:
- **CRM Service** (`crm_db`)
- **Project Service** (`project_db`)
- **Task Service** (`task_db`)
- **Billing Service** (`billing_db`)
- **Notification Service** (`notification_db`)
- **Integration Service** (`integration_db`)
