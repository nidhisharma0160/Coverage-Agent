"""Typed configuration loaded from environment variables.

Matches the variable table in docs/ARCHITECTURE.md section 5 / spec section 8.
No secret values are defaulted here; absence of a required secret must fail
loudly rather than silently falling back to a placeholder.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    stedi_api_key: str | None = None
    stedi_base_url: str | None = None  # unset -> StediEligibilityClient's documented default
    stedi_timeout_seconds: float = 10.0
    stedi_max_retries: int = 2
    # Explicit, operator-set confirmation that STEDI_API_KEY is a Stedi
    # TEST-mode key and this run is talking to Stedi's mock data only.
    # Defaults False (fail closed): scripts/stedi_smoke_test.py refuses to
    # run unless this is exactly True. We cannot reliably detect test-mode
    # from the key's own format (Stedi does not document a verifiable
    # prefix), so this is a deliberate separate flag rather than a guess —
    # see the Phase 3 safety-correction report.
    stedi_test_mode: bool = False
    clinic_npi: str | None = None
    clinic_name: str | None = None
    phone_only_payers: str = ""  # comma-separated payer ids
    # Phase 4 picked Claude 3 Haiku (us.anthropic.claude-3-haiku-20240307-v1:0)
    # as the lowest-cost Converse tool-use-capable model confirmed available
    # in this account via list-foundation-models/list-inference-profiles.
    # The live Bedrock smoke test (Phase 4 AWS verification) found that
    # model's underlying version had reached end-of-life in the interim
    # (ResourceNotFoundException: "This model version has reached the end
    # of its life") despite its inference profile still showing
    # status=ACTIVE — list-inference-profiles' ACTIVE field does not, in
    # practice, guarantee the underlying model is still invocable.
    # Switched to Claude Haiku 4.5, confirmed ACTIVE (not LEGACY/EOL) via
    # the same discovery, and confirmed live-invocable: a real Converse
    # smoke-test call with this model id returned tool_use ("check_eligibility")
    # successfully (Phase 4 AWS verification).
    bedrock_model_id: str = "us.anthropic.claude-haiku-4-5-20251001-v1:0"
    # Changed from the Phase 0 placeholder "us-east-1": Polly (Phase 2) and
    # now Bedrock/DynamoDB (Phase 4) all actually run in us-west-2 in this
    # account, so a single region setting matching real usage is clearer
    # than an unused placeholder. Flagged here per CLAUDE.md's "don't
    # silently change a spec default" rule.
    aws_region: str = "us-west-2"
    # Never hardcoded into a boto3 client call — None lets boto3's own
    # default credential/profile chain decide (env AWS_PROFILE, instance
    # role, etc.); set explicitly here only for local dev convenience.
    aws_profile: str | None = None
    bedrock_timeout_seconds: float = 30.0
    bedrock_max_retries: int = 2
    bedrock_max_tokens: int = 1024
    table_name: str | None = None  # unset -> LocalJSONStore
    pm_url: str | None = None
    # Phase 5B dashboard API: where LocalJSONStore reads/writes when
    # table_name is unset. Relative to the process's cwd (normally
    # backend/), matching scripts/seed_demo_cases.py's output path.
    demo_data_path: str = "demo_data/cases.json"
    # Phase 6 public demo deployment: the Next.js origin allowed to call the
    # read API. Defaults to local dev; the Lambda deployment sets this to
    # the deployed Amplify Hosting URL via an environment variable, never
    # hardcoded here.
    cors_allowed_origin: str = "http://localhost:3000"
    # Phase 6 public demo deployment: comma-separated allowlist of appt_ids
    # the public read API will serve, enforced only when public_demo_mode
    # is True. The public Lambda deployment sets this to exactly the three
    # approved synthetic scenarios, so even if the demo table ever
    # accumulated an unexpected extra record, the public API would still
    # never serve it. Defense in depth on top of (not a replacement for)
    # using a dedicated, curated demo-only table.
    public_demo_appt_ids: str = ""
    # Gates whether public_demo_appt_ids is enforced at all. False
    # (default, local/offline dev against LocalJSONStore or the real
    # coverage-agent-cases table) means no filtering — unchanged pre-Phase-6
    # behavior. The public Lambda deployment sets this True, so an empty or
    # missing allowlist in that deployment fails closed (serves nothing)
    # rather than silently falling back to "serve everything" — a blank
    # PUBLIC_DEMO_APPT_IDS must never mean "no restriction."
    public_demo_mode: bool = False

    @property
    def phone_only_payer_ids(self) -> list[str]:
        return [p.strip() for p in self.phone_only_payers.split(",") if p.strip()]

    @property
    def public_demo_appt_id_list(self) -> list[str]:
        return [a.strip() for a in self.public_demo_appt_ids.split(",") if a.strip()]


def get_settings() -> Settings:
    return Settings()
