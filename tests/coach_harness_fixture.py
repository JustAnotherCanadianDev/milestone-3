"""Run the genuine agent loop with a scripted model, real shell submission and deterministic probe rows."""
from pathlib import Path
import time
from minisweagent.agents.brian_coach import AREAS, PROBE_COMMAND, BudgetCoach, probe_findings, source_read_target
from minisweagent.agents.default import DefaultAgent
from minisweagent.agents.interactive import InteractiveAgent
from minisweagent.environments.local import LocalEnvironment
from minisweagent.exceptions import LimitsExceeded
from minisweagent.models.litellm_textbased_model import LitellmTextbasedModel


SUBMIT = "echo COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT"


def probe(fail=()):
    lines = [f"[coach-probe] {'FAIL' if a in fail else 'PASS'} {a}: fixture" for a in AREAS]
    lines.append(f"[coach-probe] {len(AREAS) - len(fail)}/{len(AREAS)}")
    return {"output": "\n".join(lines), "returncode": int(bool(fail)), "exception_info": ""}


class ScriptModel(LitellmTextbasedModel):
    def __init__(self, commands):
        super().__init__(model_name="offline-fixture")
        self.commands = iter(commands)

    def query(self, messages, **kwargs):
        command = next(self.commands)
        return self.format_message(role="assistant", content=command,
                                   extra={"actions": [{"command": command}], "cost": 0.0})


class Shell(LocalEnvironment):
    def __init__(self, results):
        super().__init__()
        self.results = iter(results)
        self.commands = []

    def execute(self, action, **kwargs):
        self.commands.append(action["command"])
        if action["command"] == PROBE_COMMAND:
            return next(self.results)
        if getattr(self, "fixture_spec", None):
            action = dict(action, command=action["command"].replace("/spec/", str(self.fixture_spec) + "/"))
        return super().execute(action, **kwargs)


def build(cls, commands, results=(), enabled=True):
    agent = cls(ScriptModel(commands), Shell(results), system_template="system", instance_template="task",
                mode="yolo", confirm_exit=False, cost_limit=3.0)
    agent.brian_coach = BudgetCoach.from_spec(Path("enabled" if enabled else "disabled"))
    return agent


def reviews(agent):
    return [m["extra"] for m in agent.messages if m.get("extra", {}).get("budget_coach_review")]


def check_source_guard():
    spec = Path.cwd() / "fixture-spec"
    checks = spec / "roles/checks"
    checks.mkdir(parents=True)
    (checks / "check_roles_1.sh").write_text("#!/bin/sh\necho 'STEP PASSED'\n")
    (checks / "check_roles_core.py").write_text("# private fixture content\n")
    (spec / "step.sh").write_text("#!/bin/sh\necho 'current step'\n")
    protected = "/spec/roles/checks/check_roles_core.py"
    for reader in (f"cat {protected}", f"rg failures < {protected}", f"rg < {protected} failures", "rg requirements /spec", "grep -R requirements /spec/roles",
                   "cd /spec && rg requirements", "cd /spec/roles/checks && rg failures",
                   "cd /spec && head -20 roles/checks/check_roles_core.py",
                   f"grep -n -A 4 -B 3 'state' {protected} | head", "rg 'step' /spec/roles/checks",
                   "sed -n '1,20p' /spec/regression.sh", "nl /spec/roles/lib.sh",
                   "cat /spec/roles/roles-1.md && sed -n '1,20p' /spec/roles/checks/check_roles_1.sh"):
        assert source_read_target(reader), reader
    for allowed in ("cat /app/server.py", "cat /spec/coach_probe.py /spec/contract_map.py",
                    "rg -g '*.md' requirements /spec", "rg --type md requirements /spec/roles",
                    "grep -R --include='*.md' requirements /spec/roles",
                    "rg -g '*.md' requested /spec/roles/roles-1.md",
                    "grep -n '/spec/roles/checks/file.sh' /app/server.py", "rg --files /spec/roles/checks",
                    "cd /spec/roles/checks && grep -n 'pattern' /app/server.py",
                    "bash /spec/roles/checks/check_roles_1.sh | grep 'RESULT'",
                    "cd /spec/roles/checks && bash check_roles_1.sh | rg 'RESULT'",
                    "cd /spec/roles/checks && bash check_roles_1.sh |\nrg 'RESULT'",
                    "cd /spec/roles/checks && rg RESULT < /app/server.log",
                    "cd /spec/roles/checks && rg RESULT -",
                    "cat > fixture.txt <<'EOF'\nsed -n '1p' " + protected + "\nEOF"):
        assert source_read_target(allowed) is None, allowed

    for cls in (DefaultAgent, InteractiveAgent):
        mark = Path(cls.__name__ + ".marker")
        blocked = f"echo partial > {mark}; cat {protected}"
        allowed = "/bin/bash /spec/step.sh --status | grep current && /bin/bash /spec/roles/checks/check_roles_1.sh | tail -1"
        agent = build(cls, [blocked, allowed, SUBMIT], [probe()])
        agent.env.fixture_spec = spec
        assert agent.run()["exit_status"] == "Submitted"
        guards = [m for m in agent.messages if m.get("extra", {}).get("budget_coach_blocked_check_read")]
        assert len(guards) == 1 and guards[0]["extra"]["check_source_path"] == protected
        assert not mark.exists() and blocked not in agent.env.commands
        assert agent.env.commands == [allowed, SUBMIT, PROBE_COMMAND]
        assert any("STEP PASSED" in str(m) for m in agent.messages)
        assert all("private fixture content" not in m.get("content", "") for m in agent.messages)
        off = build(cls, [blocked, SUBMIT], enabled=False)
        off.env.fixture_spec = spec
        assert off.run()["exit_status"] == "Submitted"
        assert mark.read_text() == "partial\n" and off.env.commands == [blocked, SUBMIT]
        assert any("private fixture content" in str(m) for m in off.messages)


def main():
    Path("enabled").mkdir()
    Path("disabled").mkdir()
    Path("enabled/budget-coach.enabled").touch()
    check_source_guard()
    failed, passed = probe(("browser",)), probe()

    # Replay each archived app's actual probe stdout through the submission hook.
    # The two snapshots are distinct apps; no repair by the scripted model is implied.
    verification = Path(__file__).resolve().parents[1] / "rescore/map-coach"
    r1 = {"output": (verification / "historical-probe-r1.log").read_text(), "returncode": 1}
    r2 = {"output": (verification / "historical-probe-r2.log").read_text(), "returncode": 0}
    recorded_failure = build(InteractiveAgent, [SUBMIT, SUBMIT], [r1, r1])
    assert recorded_failure.run()["exit_status"] == "Submitted"
    assert [review["release_submission"] for review in reviews(recorded_failure)] == [False, True]
    assert reviews(recorded_failure)[0]["probe_findings"] == ["browser"]
    recorded_pass = build(InteractiveAgent, [SUBMIT], [r2])
    assert recorded_pass.run()["exit_status"] == "Submitted"
    assert len(reviews(recorded_pass)) == 1 and reviews(recorded_pass)[0]["release_submission"]

    for cls in (DefaultAgent, InteractiveAgent):
        agent = build(cls, [SUBMIT, "echo repaired", SUBMIT], [failed, passed])
        assert agent.run()["exit_status"] == "Submitted"
        assert agent.env.commands == [SUBMIT, PROBE_COMMAND, "echo repaired", SUBMIT, PROBE_COMMAND]
        assert [m["release_submission"] for m in reviews(agent)] == [False, True]
        assert reviews(agent)[0]["probe_findings"] == ["browser"]
        assert reviews(agent)[0]["probe_returncode"] == 1
        assert [m["role"] for m in agent.serialize()["messages"]].count("exit") == 1

        off = build(cls, [SUBMIT], enabled=False)
        assert off.run()["exit_status"] == "Submitted" and off.env.commands == [SUBMIT]
        assert not any("budget_coach_phase" in m.get("extra", {}) for m in off.messages)

    # The course recognizes the actual marker output even if the agent uses a compound shell command.
    compound = "true && " + SUBMIT
    agent = build(InteractiveAgent, [compound, compound], [failed, failed])
    assert agent.run()["exit_status"] == "Submitted" and len(reviews(agent)) == 2
    assert reviews(agent)[-1]["release_submission"] and reviews(agent)[-1]["probe_findings"] == ["browser"]

    near = build(DefaultAgent, [SUBMIT])
    near.cost = 2.8
    assert near.run()["exit_status"] == "Submitted" and PROBE_COMMAND not in near.env.commands
    deadline = build(InteractiveAgent, [SUBMIT])
    deadline._start_time = time.time() - 2990
    assert deadline.run()["exit_status"] == "Submitted" and PROBE_COMMAND not in deadline.env.commands

    exhausted = build(DefaultAgent, [])
    exhausted.cost = exhausted.config.cost_limit
    try:
        exhausted.query()
    except LimitsExceeded:
        pass
    else:
        raise AssertionError("a coach must never bypass the staff limit")
    assert not exhausted.messages

    # A compressed transcript can drop past messages without resetting the coach's runtime state.
    agent = build(DefaultAgent, [])
    for calls in (0, 1, 12, 22, 24, 36):
        agent.n_calls = calls
        agent.brian_coach.announce_phase(agent)
    assert [m["extra"]["budget_coach_phase"] for m in agent.messages] == ["boot", "broaden", "integrate", "verify"]
    agent.messages.clear()
    agent.brian_coach.announce_phase(agent)
    assert not agent.messages

    capped = build(DefaultAgent, [SUBMIT,"echo retry",SUBMIT,"echo retry",SUBMIT], [failed]*3)
    assert capped.run()["exit_status"] == "Submitted"
    assert [r["release_submission"] for r in reviews(capped)] == [False, False, True]
    for broken in (dict(passed, returncode=1), dict(passed, exception_info="timeout"),
                   dict(passed, output="[coach-probe] PASS boot: ok\n[coach-probe] 1/1"),
                   dict(passed, output=passed["output"].replace("PASS redis:", "PASS boot:"))):
        assert not probe_findings(broken)[0]


if __name__ == "__main__":
    main()
