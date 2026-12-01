# pydantic-ai-phm-guard

Deterministic rule-table boundary guard for [Pydantic AI](https://github.com/pydantic/pydantic-ai) agents.

Checks every agent output against a rule table of physical / regulatory bounds — no LLM in the loop, no API calls, same input always produces the same verdict. Every verdict carries a SHA-256 audit digest pinned at decision time.

## What it checks (default rule table)

| Rule | Catch | Exit |
|---|---|---|
| F1.superluminal | speed/velocity > c | VETO |
| F2.missing_unit | numeric measurement without unit | DEGRADE |
| F3.nan_inf | NaN/Inf leaked into output | VETO |
| F4.probability_bounds | probability outside [0,1] | VETO |

Three-state verdict: **PASS** (clean) / **DEGRADE** (soft violation, verdict attached to output) / **VETO** (hard violation → `ModelRetry` with the audit digest).

## Install

```bash
pip install pydantic-ai-phm-guard
```

## Usage — Capability form

```python
from pydantic_ai import Agent
from pydantic_ai_phm_guard import PhmGuardCapability

agent = Agent(
    "openai:gpt-5.2",
    capabilities=[PhmGuardCapability()],  # id='phm_guard'
)
```

## Usage — output_validator form

```python
from pydantic_ai import Agent
from pydantic_ai_phm_guard import make_validator

agent = Agent(
    "openai:gpt-5.2",
    output_validator=make_validator(),   # same rule table, lighter plumbing
)
```

## Custom rules

```python
from pydantic_ai_phm_guard import PhmGuardCapability
from pydantic_ai_phm_guard.rules import DEFAULT_RULES, Violation

def rule_no_negative_mass(obj):
    hits = []
    for path, node in PhmGuardCapability._dict_nodes(obj):
        if isinstance(node, dict) and "mass" in node and isinstance(node["mass"], (int, float)):
            if node["mass"] < 0:
                hits.append(Violation("X.negative_mass", f"mass {node['mass']} at {path}.mass", "VETO", f"{path}.mass"))
    return hits

cap = PhmGuardCapability(rule_table=DEFAULT_RULES + (rule_no_negative_mass,))
```

## Determinism & audit chain

```python
from pydantic_ai_phm_guard import check

v = check({"speed": 4.2e9, "unit": "m/s"})
v.state        # 'VETO'
v.digest       # sha256, stable for identical violation sets
v.timestamp    # UTC ISO at verdict time
```

The core checker (`pydantic_ai_phm_guard.rules`) has **zero dependencies** — usable standalone, no Pydantic AI import required.

## Notes

- `after_output_process` is **async** (Pydantic AI invokes it with `await`); `make_validator()` returns an async validator to match `Agent(output_validator=...)` expectations in pydantic-ai ≥ 2.x.
- Outputs are pydantic `BaseModel` instances in real agents — the core normalizes them via `model_dump()` before rule inspection, so rules work on both dicts and models.
- DEGRADE annotation (`phm_guard_verdict` key) applies to dict outputs; `BaseModel` outputs get the verdict on stderr instead. VETO raises `ModelRetry` in both forms.

## Tests

```bash
pip install pytest
pytest tests/ -q
# 13 passed
```

MIT — individual project by [PHM-Audit](https://github.com/PHM-Audit), not affiliated with the Pydantic AI team.
