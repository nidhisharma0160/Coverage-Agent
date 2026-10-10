"""Phase 6 public demo deployment: the Lambda handler wraps api.main's
exact app object with Mangum — no separate app, no duplicated routes.
Exercised here via Mangum's own ASGI-to-Lambda-event translation, with a
synthetic API Gateway HTTP API v2 event, never a real Lambda invocation.
"""

from __future__ import annotations

from pathlib import Path

from coverage_agent.api.lambda_handler import handler
from coverage_agent.api.main import app, get_store
from coverage_agent.store import LocalJSONStore


def _api_gateway_v2_event(path: str, method: str = "GET") -> dict[str, object]:
    return {
        "version": "2.0",
        "routeKey": f"{method} {path}",
        "rawPath": path,
        "rawQueryString": "",
        "headers": {},
        "requestContext": {
            "http": {"method": method, "path": path, "sourceIp": "127.0.0.1"},
            "stage": "$default",
        },
        "isBase64Encoded": False,
    }


class TestLambdaHandlerWrapsTheSameApp:
    def test_health_check_through_mangum(self, tmp_path: Path) -> None:
        app.dependency_overrides[get_store] = lambda: LocalJSONStore(str(tmp_path / "cases.json"))
        response = handler(_api_gateway_v2_event("/health"), {})
        app.dependency_overrides.clear()

        assert response["statusCode"] == 200
        assert "ok" in response["body"]
