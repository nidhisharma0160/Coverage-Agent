"""Phase 6 public demo deployment: a read-only dashboard over a dedicated,
curated DynamoDB table — never the real `coverage-agent-cases` table the
live agent writes to, and never anything that can invoke Bedrock, Stedi,
Polly, or a financial write-back.

Resources:
  - DynamoDB table (`appt_id` partition key, on-demand billing) holding
    only the three approved synthetic demo scenarios.
  - Lambda function running api.main's exact FastAPI app (via
    api/lambda_handler.py's Mangum wrapper) — no separate app, no
    duplicated routes/business logic.
  - API Gateway HTTP API exposing exactly three GET routes
    (/health, /cases, /cases/{appt_id}) — no ANY-method catch-all proxy,
    so API Gateway itself refuses anything else before it ever reaches
    the Lambda.
  - Amplify Hosting app for the static Next.js frontend, configured for
    manual (zip) deployment — no GitHub connection, no CI build pipeline,
    since the static export is built locally (see infra/README.md).

Deliberately NOT included (out of scope for this read-only public demo):
  ECS Fargate, EventBridge Scheduler, Secrets Manager — those belong to
  the full live-agent worker deployment (docs/ARCHITECTURE.md section
  2.3 / IMPLEMENTATION_PLAN.md Phase 6's original ECS sketch), which this
  stack does not stand up. Nothing here runs the agent loop; it only
  serves CaseRecords that were already written by local/offline runs.
"""

from __future__ import annotations

from pathlib import Path

from aws_cdk import CfnOutput, Duration, RemovalPolicy, Stack
from aws_cdk import aws_amplify as amplify
from aws_cdk import aws_apigatewayv2 as apigwv2
from aws_cdk import aws_apigatewayv2_integrations as apigwv2_integrations
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_lambda as lambda_
from constructs import Construct

_LAMBDA_BUILD_DIR = Path(__file__).resolve().parent.parent / ".lambda_build"

# The three scenarios approved for public exposure (scripts/seed_demo_cases.py).
# Baked into the stack, not just the application default, so the allowlist
# holds even if a future code change forgets to pass it explicitly.
APPROVED_DEMO_APPT_IDS = "DEMO-A-SUCCESS,DEMO-B-REFUSAL,DEMO-C-CONFLICT"


class CoverageAgentDashboardStack(Stack):
    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        *,
        cors_allowed_origin: str = "https://CHANGE-ME.amplifyapp.com",
        **kwargs: object,
    ) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]

        # --- DynamoDB: curated demo-only table, never the live agent's table ---
        demo_table = dynamodb.Table(
            self,
            "DemoTable",
            table_name="coverage-agent-demo-public",
            partition_key=dynamodb.Attribute(
                name="appt_id", type=dynamodb.AttributeType.STRING
            ),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            # Demo data only (seeded by scripts/seed_demo_public_table.py),
            # never the live agent's real case history — safe to destroy
            # along with the rest of this stack on cleanup.
            removal_policy=RemovalPolicy.DESTROY,
        )

        # --- Lambda: the exact same FastAPI app, via Mangum ---
        if not _LAMBDA_BUILD_DIR.exists():
            raise RuntimeError(
                f"{_LAMBDA_BUILD_DIR} does not exist — run infra/build_lambda.sh "
                "before `cdk synth`/`cdk deploy`."
            )

        read_api_fn = lambda_.Function(
            self,
            "ReadApiFunction",
            runtime=lambda_.Runtime.PYTHON_3_12,
            architecture=lambda_.Architecture.X86_64,
            handler="coverage_agent.api.lambda_handler.handler",
            code=lambda_.Code.from_asset(str(_LAMBDA_BUILD_DIR)),
            memory_size=256,
            timeout=Duration.seconds(10),
            environment={
                "TABLE_NAME": demo_table.table_name,
                "CORS_ALLOWED_ORIGIN": cors_allowed_origin,
                "PUBLIC_DEMO_MODE": "true",
                "PUBLIC_DEMO_APPT_IDS": APPROVED_DEMO_APPT_IDS,
                # STEDI_API_KEY / STEDI_TEST_MODE / AWS_PROFILE: deliberately
                # absent. api/main.py's module graph never imports
                # payer_client.py, planner.py, phone/*, pm_client.py, or
                # agent.py — only config, models, store — so there is no
                # code path here that could even construct a StediClient,
                # BedrockPlanner, or PhoneClient, configured or not.
            },
        )
        # Least-privilege: grants exactly GetItem/BatchGetItem/Scan/Query/
        # DescribeTable on this one table's ARN — no Put/Update/Delete, no
        # wildcard resource. This Lambda never writes.
        demo_table.grant_read_data(read_api_fn)

        # --- API Gateway HTTP API: exactly three GET routes, nothing else ---
        http_api = apigwv2.HttpApi(
            self,
            "ReadApi",
            cors_preflight=apigwv2.CorsPreflightOptions(
                allow_origins=[cors_allowed_origin],
                allow_methods=[apigwv2.CorsHttpMethod.GET],
                allow_headers=["content-type"],
            ),
        )
        integration = apigwv2_integrations.HttpLambdaIntegration(
            "ReadApiIntegration", read_api_fn
        )
        for path in ("/health", "/cases", "/cases/{appt_id}"):
            http_api.add_routes(
                path=path,
                methods=[apigwv2.HttpMethod.GET],
                integration=integration,
            )

        # --- Amplify Hosting: static frontend, manual (zip) deploy ---
        # No `repository` set — intentionally not GitHub-connected. The
        # static export is built locally (`npm run build` with
        # NEXT_PUBLIC_API_BASE_URL pointed at this stack's API URL) and
        # uploaded via `aws amplify create-deployment` / `start-deployment`
        # (see infra/README.md) — Amplify never runs a build for this app.
        amplify_app = amplify.CfnApp(
            self,
            "DashboardApp",
            name="coverage-agent-dashboard",
            platform="WEB",
        )
        amplify_branch = amplify.CfnBranch(
            self,
            "DashboardBranch",
            app_id=amplify_app.attr_app_id,
            branch_name="main",
            enable_auto_build=False,
        )

        CfnOutput(self, "ApiUrl", value=http_api.url or "")
        CfnOutput(self, "DemoTableName", value=demo_table.table_name)
        CfnOutput(self, "AmplifyAppId", value=amplify_app.attr_app_id)
        CfnOutput(
            self,
            "AmplifyDefaultDomain",
            value=f"https://{amplify_branch.branch_name}.{amplify_app.attr_default_domain}",
        )
