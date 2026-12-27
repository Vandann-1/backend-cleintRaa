#!/usr/bin/env bash
set -euo pipefail

export TEST_USE_SQLITE="${TEST_USE_SQLITE:-True}"

for svc in services/identity-service services/workspace-service services/authorization-service; do
  echo "=== Checking & Testing $svc ==="
  (
    cd "$svc"
    ../../.venv/bin/python manage.py check --settings=config.settings.testing
    ../../.venv/bin/pytest
  )
done
