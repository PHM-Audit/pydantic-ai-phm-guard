"""E2E against a REAL Pydantic AI Agent (TestModel, no LLM call).
Expected output:
  VETO-case: VETO -> UnexpectedModelBehavior: Exceeded maximum output retries (1)
  PASS-case: PASSED GUARD -> speed=42.5 confidence=0.9
(TestModel always replays the same violating args, so the ModelRetry retry
budget is exhausted; a real model would see the audit-digested retry message
and regenerate.)
"""
from pydantic_ai import Agent
from pydantic_ai.models.test import TestModel
from pydantic import BaseModel

from pydantic_ai_phm_guard import PhmGuardCapability


class Telemetry(BaseModel):
    speed: float
    unit: str
    confidence: float


def run_case(name, speed, confidence):
    agent = Agent(
        TestModel(call_tools=[], custom_output_args={"speed": speed, "unit": "m/s", "confidence": confidence}),
        output_type=Telemetry,
        capabilities=[PhmGuardCapability(silent=True)],
    )
    try:
        r = agent.run_sync("produce telemetry")
        out = r.output
        print(f"{name}: PASSED GUARD -> speed={out.speed} confidence={out.confidence}")
    except Exception as e:
        print(f"{name}: VETO -> {type(e).__name__}: {str(e)[:140]}")


run_case("VETO-case", 4.2e9, 1.4)
run_case("PASS-case", 42.5, 0.9)
