"""Zero-dependency rule-table core. Pure Python, no Pydantic AI imports.

Each rule inspects a JSON-serializable output object and returns a violation
or None. Rules are deterministic: same input -> same verdict, no LLM involved.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Optional

PASS = "PASS"
DEGRADE = "DEGRADE"
VETO = "VETO"

LIGHT_SPEED = 299_792_458.0  # m/s


@dataclass
class Violation:
    rule: str
    message: str
    severity: str          # DEGRADE | VETO
    field_path: str


@dataclass
class Verdict:
    state: str             # PASS | DEGRADE | VETO
    violations: list = field(default_factory=list)
    digest: str = ""
    timestamp: str = ""

    def to_dict(self) -> dict:
        return {
            "state": self.state,
            "violations": [vars(v) for v in self.violations],
            "digest": self.digest,
            "timestamp": self.timestamp,
        }


def _leaves(obj: Any, path: str = "$"):
    """Yield (path, value) for every scalar leaf."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from _leaves(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _leaves(v, f"{path}[{i}]")
    else:
        yield path, obj


def _dict_nodes(obj: Any, path: str = "$"):
    """Yield (path, node) for every dict node in a nested structure (incl. root)."""
    if isinstance(obj, dict):
        yield path, obj
        for k, v in obj.items():
            yield from _dict_nodes(v, f"{path}.{k}")
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            yield from _dict_nodes(v, f"{path}[{i}]")


# ---- Rule family F1: superluminal / non-physical velocity ----
def rule_superluminal(obj: Any) -> list:
    out = []
    for path, node in _dict_nodes(obj):
        for key in ("velocity", "speed", "v", "velocity_mps"):
            if key in node and isinstance(node[key], (int, float)) and not isinstance(node[key], bool):
                if math.isnan(node[key]) or math.isinf(node[key]):
                    continue  # NaN/Inf handled by F3
                if abs(node[key]) > LIGHT_SPEED:
                    out.append(Violation(
                        rule="F1.superluminal",
                        message=f"speed {node[key]} exceeds c at {path}.{key}",
                        severity="VETO",
                        field_path=f"{path}.{key}",
                    ))
    return out


# ---- Rule family F2: unit-less numeric measurements ----
_UNIT_HINTS = ("speed", "velocity", "mass", "energy", "distance", "force",
               "temperature", "power", "pressure", "acceleration")

def rule_missing_unit(obj: Any) -> list:
    out = []
    for path, node in _dict_nodes(obj):
        for key in _UNIT_HINTS:
            if key in node and isinstance(node[key], (int, float)) and not isinstance(node[key], bool):
                has_unit = any(k in node for k in ("unit", "units", key + "_unit"))
                if not has_unit:
                    out.append(Violation(
                        rule="F2.missing_unit",
                        message=f"numeric {key} without unit at {path}.{key}",
                        severity="DEGRADE",
                        field_path=f"{path}.{key}",
                    ))
    return out


# ---- Rule family F3: NaN / Inf leakage ----
def rule_nan_inf(obj: Any) -> list:
    out = []
    for path, v in _leaves(obj):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            out.append(Violation(
                rule="F3.nan_inf",
                message=f"NaN/Inf leaked at {path}",
                severity="VETO",
                field_path=path,
            ))
    return out


# ---- Rule family F4: probability bounds ----
_PROB_KEYS = ("probability", "prob", "p", "confidence", "likelihood")

def rule_probability_bounds(obj: Any) -> list:
    out = []
    for path, node in _dict_nodes(obj):
        for key in _PROB_KEYS:
            if key in node and isinstance(node[key], (int, float)) and not isinstance(node[key], bool):
                if math.isnan(node[key]) or math.isinf(node[key]):
                    continue
                if node[key] < 0.0 or node[key] > 1.0:
                    out.append(Violation(
                        rule="F4.probability_bounds",
                        message=f"probability {node[key]} outside [0,1] at {path}.{key}",
                        severity="VETO",
                        field_path=f"{path}.{key}",
                    ))
    return out


DEFAULT_RULES: tuple = (rule_superluminal, rule_missing_unit, rule_nan_inf, rule_probability_bounds)


def _normalize(obj: Any) -> Any:
    """Convert pydantic models / dataclasses to dicts for rule inspection."""
    if hasattr(obj, "model_dump") and not isinstance(obj, dict):
        try:
            return obj.model_dump()
        except Exception:
            return obj
    if isinstance(obj, (list, tuple)):
        return [_normalize(x) for x in obj]
    return obj


def check(obj: Any, rules: tuple = DEFAULT_RULES) -> Verdict:
    """Run the rule table against obj. Deterministic, audit-chained."""
    obj = _normalize(obj)
    violations: list = []
    for rule in rules:
        violations.extend(rule(obj))
    if any(v.severity == "VETO" for v in violations):
        state = VETO
    elif violations:
        state = DEGRADE
    else:
        state = PASS
    ts = datetime.now(timezone.utc).isoformat()
    payload = json.dumps({"state": state, "violations": [vars(v) for v in violations]},
                         sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(payload.encode()).hexdigest()
    return Verdict(state=state, violations=violations, digest=digest, timestamp=ts)
