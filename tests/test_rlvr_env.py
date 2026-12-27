
from nutra_forensics.adapters.rlvr_env import RLVRTaskEnv
from nutra_forensics.verifier import verify_task


def test_reset_is_deterministic_for_a_seed():
    env = RLVRTaskEnv(family="T3")
    first = env.reset(12345)
    second = RLVRTaskEnv(family="T3").reset(12345)
    assert first == second
    assert first["family"] == "T3"


def test_step_returns_one_on_canonical_answer():
    import json

    env = RLVRTaskEnv(family="T1")
    env.reset(999)
    canonical = "<verdict>" + json.dumps(env.task["expected"]) + "</verdict>"
    reward, info = env.step(canonical)
    assert reward == 1.0
    assert info["reward"] == 1.0
    assert info["family"] == "T1"


def test_step_returns_zero_on_wrong_answer():
    env = RLVRTaskEnv(family="T5")
    env.reset("T5:4242")
    reward, info = env.step("<verdict>{\"verdict\": \"HUMAN_RCT\"}</verdict>")
    assert reward in (0.0, 1.0)
    if env.task["expected"]["verdict"] != "HUMAN_RCT":
        assert reward == 0.0


def test_step_before_reset_raises():
    env = RLVRTaskEnv(family="T2")
    try:
        env.step("x")
        raise AssertionError("step() must require reset()")
    except RuntimeError:
        pass


def test_env_covers_all_families():
    env = RLVRTaskEnv()
    assert env.families() == ["T1", "T2", "T3", "T4", "T5"]
    for family in env.families():
        state = env.reset(f"{family}:7")
        assert state["family"] == family
        reward, _ = env.step("<verdict>{}</verdict>")
        assert reward == 0.0
