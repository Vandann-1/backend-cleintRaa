# Database Architecture

## Ownership & Isolation

Each Django microservice owns an independent PostgreSQL database:

| Service | Database | Primary Entities (Planned Stages 4–6) |
| :--- | :--- | :--- |
| Identity Service | `identity_db` | `User`, `VerificationToken`, `PasswordResetToken`, JWT blacklist |
| Workspace Service | `workspace_db` | `Workspace`, `WorkspaceMembership`, `WorkspaceInvitation` |
| Authorization Service | `authorization_db` | `Role`, `Permission`, `RolePermission`, `WorkspaceRoleAssignment` |

## Mandatory Rules

1. **No Cross-Database Foreign Keys**: Services store external IDs (e.g., `owner_user_id = models.UUIDField(db_index=True)`, `workspace_id = models.UUIDField(db_index=True)`) rather than SQL `ForeignKey` constraints across service boundaries.
2. **UUID Primary Keys**: All domain models inherit a base abstract model with `UUIDField(primary_key=True, default=uuid.uuid4, editable=False)` and `created_at` / `updated_at` timestamps.
3. **Django Migrations per Service**: Each service runs `python manage.py makemigrations` and `python manage.py migrate` strictly against its own database.
4. **Transactions & Consistency**: Multi-step mutations inside a service use `@transaction.atomic`; cross-service workflows use the transactional outbox pattern + idempotent RabbitMQ consumers.
