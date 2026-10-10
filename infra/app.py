#!/usr/bin/env python3
"""CDK app entrypoint for the Phase 6 public demo deployment. `cdk synth`
is safe to run any number of times — it never touches AWS. `cdk deploy`
requires explicit approval; see infra/README.md.
"""

from __future__ import annotations

import os

import aws_cdk as cdk

from stacks.coverage_agent_dashboard_stack import CoverageAgentDashboardStack

app = cdk.App()

# Set after the first deploy, once the real Amplify URL is known, then
# redeploy to tighten CORS from the placeholder default — see
# infra/README.md's deployment order.
cors_allowed_origin = os.environ.get(
    "CORS_ALLOWED_ORIGIN", "https://CHANGE-ME.amplifyapp.com"
)

CoverageAgentDashboardStack(
    app,
    "CoverageAgentDashboardStack",
    cors_allowed_origin=cors_allowed_origin,
    env=cdk.Environment(
        account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
        region=os.environ.get("CDK_DEFAULT_REGION", "us-west-2"),
    ),
)

app.synth()
