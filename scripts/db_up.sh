#!/usr/bin/env bash
# Start PostgreSQL (with pgvector) in Docker and apply the SQL migrations.
set -euo pipefail
cd "$(dirname "$0")/.."
docker compose -f infra/docker-compose.yml up -d db
echo "Waiting for PostgreSQL to become healthy..."
for _ in $(seq 1 60); do
  status=$(docker inspect --format '{{.State.Health.Status}}' "$(docker compose -f infra/docker-compose.yml ps -q db)" 2>/dev/null || echo starting)
  [ "$status" = "healthy" ] && break
  sleep 2
done
[ "$status" = "healthy" ] || { echo "PostgreSQL did not become healthy. Run: docker compose -f infra/docker-compose.yml logs db"; exit 1; }
# shellcheck disable=SC1091
source backend/.venv/bin/activate
(cd backend && python -m app.database.migrate)
