# PostgreSQL Multi-Database Initialization

`init-databases.sh` runs automatically on first PostgreSQL container startup and provisions three isolated databases and least-privilege roles:

- `identity_db` (owner: `identity_user`)
- `workspace_db` (owner: `workspace_user`)
- `authorization_db` (owner: `authz_user`)

No service shares credentials or tables with another service's database.
