"""pydantic-ai-phm-guard: deterministic rule-table boundary guard for Pydantic AI agents."""

from .rules import (
    DEFAULT_RULES,
    DEGRADE,
    PASS,
    VETO,
    Verdict,
    Violation,
    check,
    rule_missing_unit,
    rule_nan_inf,
    rule_probability_bounds,
    rule_superluminal,
)
from .capability import PhmGuardCapability, make_validator

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_RULES", "DEGRADE", "PASS", "VETO",
    "Verdict", "Violation", "check",
    "rule_missing_unit", "rule_nan_inf", "rule_probability_bounds", "rule_superluminal",
    "PhmGuardCapability", "make_validator",
    "__version__",
]
