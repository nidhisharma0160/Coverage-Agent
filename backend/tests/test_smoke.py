"""Phase 0 smoke tests: confirm the package skeleton imports, config loads,
and the FastAPI health endpoint responds. No business logic is exercised here
on purpose — that starts in Phase 1 (docs/IMPLEMENTATION_PLAN.md).
"""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

MODULES = [
    "coverage_agent",
    "coverage_agent.models",
    "coverage_agent.config",
    "coverage_agent.payer_client",
    "coverage_agent.validator",
    "coverage_agent.calculator",
    "coverage_agent.planner",
    "coverage_agent.agent",
    "coverage_agent.followup",
    "coverage_agent.store",
    "coverage_agent.pm_client",
    "coverage_agent.phone.simulated_line",
    "coverage_agent.phone.connect_line",
    "coverage_agent.phone.extraction",
    "coverage_agent.phone.verifier",
    "coverage_agent.api.main",
]


@pytest.mark.parametrize("module_name", MODULES)
def test_module_imports(module_name: str) -> None:
    importlib.import_module(module_name)


def test_settings_load_with_defaults(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    # chdir so a developer's real local backend/.env (created for actual
    # live-integration use per CLAUDE.md) can't leak its values past
    # delenv — pydantic-settings' env_file is a second source delenv alone
    # doesn't touch.
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("STEDI_API_KEY", raising=False)
    from coverage_agent.config import get_settings

    settings = get_settings()
    assert settings.aws_region == "us-west-2"
    assert settings.stedi_api_key is None
    assert settings.phone_only_payer_ids == []


def test_phone_only_payer_ids_parses_csv(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHONE_ONLY_PAYERS", "DELTA, GUARDIAN ,  ")
    from coverage_agent.config import Settings

    settings = Settings()
    assert settings.phone_only_payer_ids == ["DELTA", "GUARDIAN"]


def test_health_endpoint() -> None:
    from coverage_agent.api.main import app

    client = TestClient(app)
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_model_brief_excludes_phi() -> None:
    """Structural safety check: ModelBrief must never gain PHI fields back."""
    from coverage_agent.models import ModelBrief

    forbidden = {"patient_name", "patient_dob", "member_id"}
    assert forbidden.isdisjoint(ModelBrief.model_fields.keys())


def test_write_record_tool_never_carries_an_amount() -> None:
    """Structural safety check: nothing in the tool contract space currently
    defines a model-supplied dollar amount. Guards against regressions where a
    convenience change reintroduces one (CLAUDE.md rule 1).
    """
    from coverage_agent.models import BenefitReading

    amount_like = {name for name in BenefitReading.model_fields if "amount" in name.lower()}
    assert amount_like == set()
