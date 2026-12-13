#!/bin/bash
# Copies the project to a Docker host over SSH and rebuilds it there.
# Set these in the environment or in an untracked .env.deploy file:
#   DEPLOY_HOST     user@host (required)
#   DEPLOY_DIR      folder on the host (default: survivor-tracker in the home directory)
#   DEPLOY_SSH_KEY  private key to use (optional)
set -euo pipefail
cd "$(dirname "$0")"
if [ -f .env.deploy ]; then . ./.env.deploy; fi
: "${DEPLOY_HOST:?Set DEPLOY_HOST, for example user@docker-host}"
DEPLOY_DIR="${DEPLOY_DIR:-survivor-tracker}"
SSH=(ssh)
if [ -n "${DEPLOY_SSH_KEY:-}" ]; then SSH+=(-i "$DEPLOY_SSH_KEY"); fi
"${SSH[@]}" "$DEPLOY_HOST" "mkdir -p $DEPLOY_DIR"
tar czf - --exclude=.git --exclude=.venv --exclude=node_modules --exclude=frontend/dist \
  --exclude=data --exclude=e2e-data --exclude=__pycache__ --exclude=.pytest_cache \
  --exclude=test-results --exclude=mcp/.venv --exclude=.env.deploy . | "${SSH[@]}" "$DEPLOY_HOST" "tar xzf - -C $DEPLOY_DIR"
"${SSH[@]}" "$DEPLOY_HOST" "cd $DEPLOY_DIR && docker compose up -d --build"
