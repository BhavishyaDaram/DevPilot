#!/usr/bin/env bash
# Build the locked-down Docker image in which repository tests are executed.
set -euo pipefail
cd "$(dirname "$0")/.."
docker info >/dev/null 2>&1 || { echo "Docker is not running. Start Docker Desktop first."; exit 1; }
docker build -t devpilot-python-sandbox:3.11 -f infra/docker/python-sandbox.Dockerfile infra/docker
docker image inspect devpilot-python-sandbox:3.11 --format 'built image {{.Id}}'
