"""Practice-management write-back client interface, with retry on transient
failure. MockPMClient (Phase 5A) is a minimal in-memory stand-in; the real
HTTP client against pm_system/ with retry/backoff is full Phase 5 scope
(docs/IMPLEMENTATION_PLAN.md).
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from coverage_agent.models import CaseRecord


class PMWriteError(Exception):
    """Raised when a write ultimately fails after retries (PM system down)."""


class PMClient(ABC):
    @abstractmethod
    def write_record(self, record: CaseRecord) -> None:
        """Write a verified record to the practice-management system.

        Must retry on transient failures (e.g. HTTP 5xx) and raise PMWriteError
        only once retries are exhausted, so callers can flag "enter manually"
        without losing the already-verified record.
        """
        raise NotImplementedError


class MockPMClient(PMClient):
    """Minimal in-memory mock practice-management system for Phase 5A's
    end-to-end integration demo. Records every write so a caller can
    confirm write-back happened and inspect exactly what was written.

    This is intentionally NOT the full pm_system/ HTTP mock with simulated
    503s and retry/backoff (full Phase 5 scope) — no retry logic exists
    here because there is nothing transient to retry against yet. Phase 5
    proper replaces this with a real HTTP client against pm_system/,
    keeping the same PMClient interface so agent.py needs no changes.
    """

    def __init__(self) -> None:
        self.written: list[CaseRecord] = []

    def write_record(self, record: CaseRecord) -> None:
        self.written.append(record)
