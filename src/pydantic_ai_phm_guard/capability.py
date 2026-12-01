"""Pydantic AI capability wrapper: PhmGuardCapability.

Subclasses pydantic_ai.capabilities.AbstractCapability and installs a
deterministic, rule-table-based output guard via the after_output_process
hook. On VETO, raises ModelRetry with the violation report; on DEGRADE,
attaches the verdict to the output when it is a mutable mapping, otherwise
logs to stderr. Every verdict is SHA-256 audit-chained.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any, Optional

try:
    from pydantic_ai.capabilities import AbstractCapability
    from pydantic_ai.exceptions import ModelRetry

    _HAS_PYDANTIC_AI = True
except ImportError:  # pragma: no cover - core works without pydantic-ai
    AbstractCapability = object
    ModelRetry = RuntimeError
    _HAS_PYDANTIC_AI = False

from .rules import DEFAULT_RULES, DEGRADE, PASS, VETO, Verdict, check


@dataclass
class PhmGuardCapability(AbstractCapability):  # type: ignore[misc,valid-type]
    """Deterministic boundary guard for Pydantic AI agent outputs.

    - rule_table: tuple of rule callables (default: F1-F4 physics bounds)
    - strict: if True, DEGRADE also triggers ModelRetry (default False)
    - silent: if True, PASS/DEGRADE verdicts are not echoed to stderr
    """

    rule_table: tuple = DEFAULT_RULES
    strict: bool = False
    silent: bool = False
    id: str = "phm_guard"
    description: str = (
        "Deterministic rule-table boundary guard: physics/regulatory bounds "
        "checked on every output, SHA-256 audit chain per verdict."
    )

    async def after_output_process(self, ctx: Any, *, output_context: Any, output: Any) -> Any:
        verdict: Verdict = check(output, rules=self.rule_table)
        if verdict.state == PASS:
            return output
        if verdict.state == DEGRADE and not self.strict:
            if not self.silent:
                print(f"[phm-guard DEGRADE] {verdict.digest[:12]} "
                      f"({len(verdict.violations)} soft violation(s))", file=sys.stderr)
            if isinstance(output, dict):
                output.setdefault("phm_guard_verdict", verdict.to_dict())
            return output
        # VETO (or DEGRADE in strict mode)
        report = "; ".join(f"{v.rule}: {v.message}" for v in verdict.violations)
        raise ModelRetry(
            f"Output rejected by deterministic boundary guard (audit {verdict.digest[:12]}): {report}. "
            "Fix the flagged fields and regenerate."
        )


def make_validator(rule_table: tuple = DEFAULT_RULES, strict: bool = False):
    """Return a plain output_validator function for Agent(output_validator=...).

    Works without the Capability machinery for users who prefer the lighter form.
    """
    async def _validator(output: Any) -> Any:
        cap = PhmGuardCapability(rule_table=rule_table, strict=strict, silent=True)
        return await cap.after_output_process(None, output_context=None, output=output)
    return _validator
