"""Placeholder for a real telephony adapter (e.g. Amazon Connect).

Deliberately unimplemented. Per spec section 15 (go/no-go spike) and
docs/RISKS.md section 3, real telephony is out of scope until an explicit
go-ahead; this module exists only so phone/verifier.py has a concrete seam
to target later without a redesign.
"""

from __future__ import annotations

from coverage_agent.phone.simulated_line import InsurerLine


class ConnectLine(InsurerLine):
    """Not implemented. Placeholder only — do not wire into agent.py."""

    def dial(self, payer_id: str) -> None:
        raise NotImplementedError("Real telephony is not implemented (not yet scoped)")

    def navigate_menu(self) -> bool:
        raise NotImplementedError("Real telephony is not implemented (not yet scoped)")

    def wait_on_hold(self) -> int:
        raise NotImplementedError("Real telephony is not implemented (not yet scoped)")

    def disclose_automated_assistant(self) -> bool:
        raise NotImplementedError("Real telephony is not implemented (not yet scoped)")

    def ask_question(self, field: str, question_text: str) -> str:
        raise NotImplementedError("Real telephony is not implemented (not yet scoped)")

    def read_back(self, field: str, spoken_value: str) -> bool:
        raise NotImplementedError("Real telephony is not implemented (not yet scoped)")

    def get_call_reference_number(self) -> str | None:
        raise NotImplementedError("Real telephony is not implemented (not yet scoped)")
