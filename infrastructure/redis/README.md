# Redis Infrastructure

Provides fast caching and authorization lookup caching across ClientEra services.

- Port: `6379`
- Config: [redis.conf](redis.conf)

*(Note: When running locally via `runserver` without Docker/PostgreSQL, `development.py` automatically falls back to Django `LocMemCache` so no Redis process is required.)*
