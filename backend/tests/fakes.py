"""Test doubles for exercising CaseAgent's guards and loop.

These are deliberately NOT production implementations — they exist only so
tests can drive agent.py against planners and tools that behave in precisely
controlled (including deliberately unsafe) ways, without AWS, Stedi, or real
telephony. CLAUDE.md requires guard tests to use a misbehaving fake planner,
not just the well-behaved OfflinePlanner; this module is where those fakes
live.
"""

from __future__ import annotations

from collections.abc import Callable

from coverage_agent.models import CaseRecord, ModelBrief
from coverage_agent.phone.verifier import PhoneCheckResult, PhoneClient
from coverage_agent.planner import CaseContext, PlannedToolCall, Planner
from coverage_agent.pm_client import PMClient


class ScriptedPlanner(Planner):
    """Returns PlannedToolCall values from a fixed script, one per call. Once
    the script is exhausted, repeats the last entry by default — useful for
    "planner never terminates" tests — or raises IndexError if repeat_last is
    False, surfacing a test-authoring mistake instead of looping silently.
    """

    def __init__(self, script: list[PlannedToolCall], repeat_last: bool = True):
        self._script = script
        self._repeat_last = repeat_last
        self._index = 0

    def next_action(self, context: CaseContext) -> PlannedToolCall:
        if self._index < len(self._script):
            call = self._script[self._index]
            self._index += 1
            return call
        if self._repeat_last and self._script:
            return self._script[-1]
        raise IndexError("ScriptedPlanner script exhausted")


class RaisingPlanner(Planner):
    """Always raises, simulating a planner-level crash (CLAUDE.md rule 10)."""

    def __init__(self, exc: BaseException | None = None):
        self._exc = exc or RuntimeError("simulated planner crash")

    def next_action(self, context: CaseContext) -> PlannedToolCall:
        raise self._exc


class CallableScriptedPlanner(Planner):
    """Delegates to an arbitrary function for adversarial tests whose next
    action depends on context (e.g. turn count, prior history) rather than a
    fixed position in a script.
    """

    def __init__(self, fn: Callable[[CaseContext], PlannedToolCall]):
        self._fn = fn

    def next_action(self, context: CaseContext) -> PlannedToolCall:
        return self._fn(context)


class FakePhoneClient(PhoneClient):
    """Returns one canned PhoneCheckResult regardless of input. Tracks call
    count so guard tests can assert the phone was never actually dialed when
    it should have been blocked.
    """

    def __init__(self, result: PhoneCheckResult):
        self._result = result
        self.calls = 0

    def verify(self, brief: ModelBrief) -> PhoneCheckResult:
        self.calls += 1
        return self._result


class InMemoryPMClient(PMClient):
    """Records writes in memory. Stands in for pm_client.MockPMClient (the
    real mock-practice-management HTTP client), which stays unimplemented
    until Phase 5 — agent.py only needs the PMClient interface satisfied.
    """

    def __init__(self) -> None:
        self.written: list[CaseRecord] = []

    def write_record(self, record: CaseRecord) -> None:
        self.written.append(record)


class AlwaysFailingPMClient(PMClient):
    """Simulates a practice-management system that is down (Phase 5's
    pm_system-down scenario), for forward-compatible guard testing.
    """

    def __init__(self, exc: BaseException | None = None):
        self._exc = exc or RuntimeError("simulated PM system outage")

    def write_record(self, record: CaseRecord) -> None:
        raise self._exc
