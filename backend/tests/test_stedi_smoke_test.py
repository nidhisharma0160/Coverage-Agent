"""Tests for scripts/stedi_smoke_test.py's fail-closed test-mode gate.

These exercise ONLY the gating logic (main() must refuse to proceed before
constructing any HTTP client) — never the live-call path, which would
require an actual network attempt. conftest.block_network would fail this
file outright if main() ever got far enough to open a real socket, so a
passing run here is itself proof the gate holds.
"""

from __future__ import annotations

import sys
from pathlib import Path

import httpx
import pytest

_SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(_SCRIPTS_DIR))

import stedi_smoke_test as smoke  # noqa: E402

_ENV_VARS = ("STEDI_API_KEY", "STEDI_TEST_MODE", "STEDI_BASE_URL", "CLINIC_NPI", "CLINIC_NAME")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Never let ambient shell/.env state leak into these gate tests —
    each test sets exactly the env it needs.

    delenv alone only clears os.environ; Settings also reads backend/.env
    (pydantic-settings' env_file, resolved relative to cwd), so a
    developer's real local .env — created for actual live-integration use
    per CLAUDE.md, not a test artifact — would otherwise leak its
    STEDI_API_KEY/STEDI_TEST_MODE values straight past delenv and into
    these gate tests. chdir to an empty tmp_path makes that resolve to a
    nonexistent file, so these tests see only what they explicitly set.
    """
    monkeypatch.chdir(tmp_path)
    for var in _ENV_VARS:
        monkeypatch.delenv(var, raising=False)


class TestTestModeGateFailsClosed:
    def test_refuses_when_test_mode_unset(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("STEDI_API_KEY", "irrelevant-for-this-test")

        assert smoke.main() == 1
        assert "STEDI_TEST_MODE" in capsys.readouterr().err

    def test_refuses_when_test_mode_explicitly_false(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("STEDI_API_KEY", "irrelevant-for-this-test")
        monkeypatch.setenv("STEDI_TEST_MODE", "false")

        assert smoke.main() == 1

    def test_refuses_when_test_mode_ambiguous(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """An unparseable value must fail closed, not crash and not pass."""
        monkeypatch.setenv("STEDI_API_KEY", "irrelevant-for-this-test")
        monkeypatch.setenv("STEDI_TEST_MODE", "maybe")

        assert smoke.main() == 1
        assert "not confirmed" in capsys.readouterr().err.lower()

    def test_refuses_when_api_key_missing_even_with_test_mode_true(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("STEDI_TEST_MODE", "true")

        assert smoke.main() == 1
        assert "STEDI_API_KEY" in capsys.readouterr().err

    def test_no_http_client_constructed_when_gate_fails(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Structural guarantee: the gate check happens before any httpx
        client (or anything else that could touch a socket) is created.
        """

        def _boom(*args: object, **kwargs: object) -> None:
            raise AssertionError("httpx.Client must not be constructed when the gate fails")

        monkeypatch.setattr(httpx, "Client", _boom)
        # Deliberately leave STEDI_TEST_MODE unset.
        monkeypatch.setenv("STEDI_API_KEY", "irrelevant-for-this-test")

        assert smoke.main() == 1

    def test_validation_error_message_excludes_api_key_value(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("STEDI_API_KEY", "super-secret-should-not-appear")
        monkeypatch.setenv("STEDI_TEST_MODE", "not-a-bool")

        assert smoke.main() == 1
        assert "super-secret-should-not-appear" not in capsys.readouterr().err
