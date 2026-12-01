import asyncio
import json

import pytest

from pydantic_ai_phm_guard import (
    DEGRADE, PASS, VETO, PhmGuardCapability, check, make_validator,
)

GOOD = {"speed": 42.5, "unit": "m/s", "probability": 0.9}
BAD_SPEED = {"speed": 4.2e9, "unit": "m/s"}          # superluminal -> VETO
NAN_LEAK = {"mass": float("nan"), "unit": "kg"}       # NaN -> VETO
PROB_OUT = {"probability": 1.4}                        # p>1 -> VETO
NO_UNIT = {"speed": 12.0}                              # missing unit -> DEGRADE


def test_core_check_pass():
    v = check(GOOD)
    assert v.state == PASS
    assert v.violations == []
    assert len(v.digest) == 64  # sha256 hex


def test_core_check_veto_superluminal():
    v = check(BAD_SPEED)
    assert v.state == VETO
    assert v.violations[0].rule == "F1.superluminal"


def test_core_check_veto_nan():
    v = check(NAN_LEAK)
    assert v.state == VETO
    assert any(x.rule == "F3.nan_inf" for x in v.violations)


def test_core_check_veto_probability():
    v = check(PROB_OUT)
    assert v.state == VETO


def test_core_check_degrade_missing_unit():
    v = check(NO_UNIT)
    assert v.state == DEGRADE
    assert v.violations[0].rule == "F2.missing_unit"


def test_core_deterministic_digest():
    # same violation set -> same digest (timestamp excluded)
    v1, v2 = check(BAD_SPEED), check(BAD_SPEED)
    assert v1.digest == v2.digest


def test_nested_walk():
    obj = {"telemetry": [{"speed": 3e9, "unit": "m/s"}]}
    v = check(obj)
    assert v.state == VETO
    assert "telemetry[0]" in v.violations[0].field_path


def test_capability_passes_clean_output():
    cap = PhmGuardCapability(silent=True)
    assert asyncio.run(cap.after_output_process(None, output_context=None, output=GOOD)) == GOOD


def test_capability_degrade_annotates_dict():
    cap = PhmGuardCapability(silent=True)
    out = asyncio.run(cap.after_output_process(None, output_context=None, output=dict(NO_UNIT)))
    assert "phm_guard_verdict" in out
    assert out["phm_guard_verdict"]["state"] == DEGRADE


def test_capability_veto_raises():
    cap = PhmGuardCapability(silent=True)
    with pytest.raises(Exception) as exc:
        asyncio.run(cap.after_output_process(None, output_context=None, output=BAD_SPEED))
    assert "boundary guard" in str(exc.value)


def test_capability_strict_degrade():
    cap = PhmGuardCapability(silent=True, strict=True)
    with pytest.raises(Exception):
        asyncio.run(cap.after_output_process(None, output_context=None, output=NO_UNIT))


def test_make_validator():
    fn = make_validator()
    assert asyncio.run(fn(GOOD)) == GOOD
    with pytest.raises(Exception):
        asyncio.run(fn(BAD_SPEED))


def test_capability_id_stable():
    assert PhmGuardCapability().id == "phm_guard"


def test_check_accepts_pydantic_model():
    pydantic = pytest.importorskip("pydantic")

    class Telemetry(pydantic.BaseModel):
        speed: float
        unit: str
        confidence: float

    bad = Telemetry(speed=4.2e9, unit="m/s", confidence=1.4)
    v = check(bad)
    assert v.state == VETO
    assert any(x.rule == "F1.superluminal" for x in v.violations)

    good = Telemetry(speed=42.5, unit="m/s", confidence=0.9)
    assert check(good).state == PASS


def test_hook_is_coroutine_safe():
    cap = PhmGuardCapability(silent=True)
    coro = cap.after_output_process(None, output_context=None, output=GOOD)
    assert asyncio.iscoroutine(coro)
    assert asyncio.run(coro) == GOOD
