#!/usr/bin/env bash
# Builds the Lambda deployment package for the read API without requiring
# Docker-based CDK asset bundling: plain `pip install --target`, run
# locally, so `cdk synth`/`cdk deploy` can reference a plain directory via
# Code.from_asset(). Safe to re-run any number of times (wipes and rebuilds
# .lambda_build/ each time). Installs only the read API's own runtime deps
# (fastapi, mangum, pydantic, pydantic-settings, boto3) — not httpx,
# tenacity, or python-dotenv, which only the Stedi client / planner /
# local-.env loading need, none of which the Lambda handler imports (see
# api/main.py: only config, models, store).
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_SRC="$SCRIPT_DIR/../backend/src"
BUILD_DIR="$SCRIPT_DIR/.lambda_build"

rm -rf "$BUILD_DIR"
mkdir -p "$BUILD_DIR"

pip install \
    --target "$BUILD_DIR" \
    --platform manylinux2014_x86_64 \
    --python-version 3.12 \
    --only-binary=:all: \
    "fastapi>=0.115" "mangum>=0.17" "pydantic>=2.9" "pydantic-settings>=2.6" "boto3>=1.35"

cp -r "$BACKEND_SRC/coverage_agent" "$BUILD_DIR/"

echo "Lambda build ready at $BUILD_DIR"
