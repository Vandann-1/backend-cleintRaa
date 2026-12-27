#!/bin/sh
set -eu

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE USER ${IDENTITY_DB_USER:-identity_user} WITH PASSWORD '${IDENTITY_DB_PASSWORD:-identity_dev_pass}';
    CREATE DATABASE ${IDENTITY_DB_NAME:-identity_db} OWNER ${IDENTITY_DB_USER:-identity_user};
    GRANT ALL PRIVILEGES ON DATABASE ${IDENTITY_DB_NAME:-identity_db} TO ${IDENTITY_DB_USER:-identity_user};

    CREATE USER ${WORKSPACE_DB_USER:-workspace_user} WITH PASSWORD '${WORKSPACE_DB_PASSWORD:-workspace_dev_pass}';
    CREATE DATABASE ${WORKSPACE_DB_NAME:-workspace_db} OWNER ${WORKSPACE_DB_USER:-workspace_user};
    GRANT ALL PRIVILEGES ON DATABASE ${WORKSPACE_DB_NAME:-workspace_db} TO ${WORKSPACE_DB_USER:-workspace_user};

    CREATE USER ${AUTHZ_DB_USER:-authz_user} WITH PASSWORD '${AUTHZ_DB_PASSWORD:-authz_dev_pass}';
    CREATE DATABASE ${AUTHZ_DB_NAME:-authorization_db} OWNER ${AUTHZ_DB_USER:-authz_user};
    GRANT ALL PRIVILEGES ON DATABASE ${AUTHZ_DB_NAME:-authorization_db} TO ${AUTHZ_DB_USER:-authz_user};
EOSQL
