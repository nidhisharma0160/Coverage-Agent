"""AWS Lambda entry point for the read API (Phase 6 public demo deployment).

Wraps api.main's exact FastAPI `app` object with Mangum — no separate app,
no duplicated routes/business logic. This module is the Lambda handler
target (`coverage_agent.api.lambda_handler.handler`) behind an API Gateway
HTTP API; it is never imported by agent.py, the CLI scripts, or the local
uvicorn dev server, so it adds zero import-time cost to any of those.
"""

from __future__ import annotations

from mangum import Mangum

from coverage_agent.api.main import app

handler = Mangum(app)
