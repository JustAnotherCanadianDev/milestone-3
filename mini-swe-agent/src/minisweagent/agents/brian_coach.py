"""Optional in-run evidence for a course agent. Enable with /spec/budget-coach.enabled."""
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from posixpath import normpath
import re
import shlex
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from minisweagent.agents.default import DefaultAgent

PROBE_COMMAND = "/opt/test-venv/bin/python /spec/coach_probe.py"
COURSE_SECONDS = 3000  # Harbor's external deadline when the agent has no shorter limit.
AREAS = ("boot", "redis", "identity", "channels", "messages", "roles", "files", "events", "irc", "browser")
PHASES = (
    (0.00, "boot", "Read /spec/README.md. Follow the current step in order. Run the check scripts; do not read their source."),
    (0.30, "broaden", "Run python3 /spec/contract_map.py to spot gaps relevant to your current step. Run the required step checks and use their output. Keep their source closed."),
    (0.60, "integrate", "As you reach cross-node and UI steps, exercise them against the running app."),
    (0.82, "verify", "Check remaining steps and rerun the relevant checks. Use their output, never their source. The coach's sample does not replace them."),
)


READERS = {"cat", "less", "more", "head", "tail", "sed", "awk", "grep", "egrep", "fgrep", "rg", "nl", "bat", "batcat"}
SEPARATORS = {";", ";;", "|", "|&", "||", "&", "&&", "(", ")"}


def check_source_operand(word: str, cwd: PurePosixPath, broad_search: bool) -> str | None:
    path = PurePosixPath(normpath(cwd / word))
    if not path.is_relative_to("/spec"):
        return None
    protected = ("checks" in path.parts or path.name in {"lib.sh", "regression.sh"}
                 or path.name.endswith(("_core.py", "_core.sh")))
    # A recursive search of these Run 5.3 directories also searches their checks.
    if broad_search and (path == PurePosixPath("/spec") or
                         (len(path.parts) == 3 and path.name in {"roles", "channels", "features", "cluster", "irc-ui"}) or
                         (Path(path) / "checks").is_dir()):
        protected = True
    return str(path) if protected else None


def reader_target(words: list[str], cwd: PurePosixPath, reads_stdin: bool) -> str | None:
    reader = PurePosixPath(words[0]).name
    if reader not in READERS or "--files" in words:
        return None
    search = reader in {"rg", "grep", "egrep", "fgrep"}
    recursive = reader == "rg" or (search and any(
        w in {"--recursive", "--dereference-recursive"} or re.fullmatch(r"-[a-zA-Z]*[rR][a-zA-Z]*", w)
        for w in words[1:]
    ))
    args, includes = [], []
    needs_pattern = search or reader in {"sed", "awk"}
    opts = iter(words[1:])
    for w in opts:
        if w == "<":
            reads_stdin = True
            value = next(opts, "")
            if value:
                args.append(value)
        elif w in {"<<", "<<<"}:
            reads_stdin = True
            next(opts, None)
        elif w == "-":
            reads_stdin = True
        elif w in {">", ">>", ">&"}:
            next(opts, None)
        elif w == "--":
            continue
        elif w in {"-e", "--regexp", "--expression", "-f", "--file"}:
            needs_pattern = False
            value = next(opts, "")
            if w in {"-f", "--file"}:
                args.append(value)
        elif w in {"--glob", "--iglob", "-g", "--include", "-t", "--type"} and search:
            value = next(opts, "")
            includes.append("*.md" if w in {"-t", "--type"} and value in {"md", "markdown"} else value)
        elif w.startswith(("--include=", "--glob=", "--iglob=")):
            includes.append(w.split("=", 1)[1])
        elif w in {"-tmd", "--type=md", "-tmarkdown", "--type=markdown"}:
            includes.append("*.md")
        elif w.startswith("-g") and reader == "rg":
            includes.append(w[2:])
        elif w in {"-A", "-B", "-C", "-m", "--max-count", "--context"} or (reader == "awk" and w in {"-F", "-v"}):
            next(opts, None)
        elif w.startswith(("--regexp=", "--expression=", "-e")):
            needs_pattern = False
        elif not w.startswith("-"):
            if needs_pattern:
                needs_pattern = False
            else:
                args.append(w)
    positive = [g for g in includes if not g.startswith("!")]
    markdown_only = bool(positive) and all(g.endswith((".md", ".markdown")) for g in positive)
    for arg in (args or (["."] if recursive and not reads_stdin else [])):
        target = check_source_operand(arg, cwd, recursive and not markdown_only)
        if target:
            return target
    return None


def source_read_target(command: str) -> str | None:
    """Spot explicit shell readers of checker source. Ignore quoted heredoc payloads used to write app files."""
    if "spec" not in command:
        return None
    cwd = PurePosixPath("/app")
    scopes = []
    heredocs = []
    pending = ""
    piped = False
    for line in command.replace("\\\n", "").splitlines():
        if heredocs:
            delimiter, strip_tabs = heredocs[0]
            if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                heredocs.pop(0)
            continue
        pending += line + "\n"
        lexer = shlex.shlex(pending, posix=True, punctuation_chars="|;&()<>")
        lexer.whitespace_split = True
        try:
            tokens = list(lexer)
        except ValueError:  # A quoted word may span multiple lines.
            continue
        pending = ""
        for i, t in enumerate(tokens[:-1]):
            if t == "<<":
                delimiter = tokens[i + 1]
                heredocs.append((delimiter.removeprefix("-"), delimiter.startswith("-")))
        words = []
        if not tokens:
            continue
        for t in (tokens if tokens[-1] in {"|", "|&"} else [*tokens, ";"]):
            if t not in SEPARATORS:
                words.append(t)
                continue
            while words and (words[0] in {"if", "then", "else", "do", "!", "command", "env"}
                             or re.match(r"^[a-zA-Z_][a-zA-Z_0-9]*=", words[0])):
                words.pop(0)
            if len(words) >= 2 and words[0] == "cd":
                cwd = PurePosixPath(normpath(cwd / words[-1]))
            if words:
                target = reader_target(words, cwd, piped)
                if target:
                    return target
            if t == "(":
                scopes.append(cwd)
            if t == ")" and scopes:
                cwd = scopes.pop()
            piped = t in {"|", "|&"}
            words = []
    return None


def probe_findings(output: dict) -> tuple[bool, tuple[str, ...]]:
    """Accept success only when all ten named rows, total and exit status agree."""
    lines = output.get("output", "").strip().splitlines()
    rows = [m.groups() for line in lines if (m := re.match(r"^\[coach-probe\] (PASS|FAIL) ([\w-]+):", line))]
    failures = tuple(area for status, area in rows if status == "FAIL")
    total = f"[coach-probe] {len(AREAS) - len(failures)}/{len(AREAS)}"
    if (tuple(area for _, area in rows) != AREAS or lines[-1:] != [total]
            or output.get("exception_info") or output.get("returncode") != int(bool(failures))):
        return False, ("probe did not produce a complete result",)
    return not failures, failures


@dataclass
class BudgetCoach:
    phase: int = -1
    reviews: int = 0
    last_call: int = -1
    last_findings: tuple[str, ...] = ()

    @classmethod
    def from_spec(cls, spec: Path = Path("/spec")) -> "BudgetCoach | None":
        return cls() if (spec / "budget-coach.enabled").is_file() else None

    def guard_check_source(self, agent: "DefaultAgent", message: dict) -> list[dict] | None:
        for action in message.get("extra", {}).get("actions", []):
            target = source_read_target(action.get("command", ""))
            if target:
                return agent.add_messages(agent.model.format_message(
                    role="user", content=(
                        "[budget-coach spec guard] Command not executed: it would inspect protected check source. "
                        "Read the current step's Markdown spec, run bash /spec/step.sh, and use its printed results."
                    ), extra={"budget_coach_blocked_check_read": True, "check_source_path": target},
                ))
        return None

    def resources(self, agent: "DefaultAgent") -> tuple[int, float]:
        duration = agent.config.wall_time_limit_seconds or COURSE_SECONDS
        elapsed = max(0, int(time.time() - agent._start_time))
        spend = agent.cost / agent.config.cost_limit if agent.config.cost_limit > 0 else 0.0
        return max(0, duration - elapsed), max(elapsed / duration, spend)

    def announce_phase(self, agent: "DefaultAgent") -> None:
        remaining, used = self.resources(agent)
        phase = max(i for i, (threshold, _, _) in enumerate(PHASES) if used >= threshold)
        phase = max(phase, min(agent.n_calls // 12, len(PHASES) - 1))
        if phase <= self.phase:
            return
        self.phase = phase
        _, label, advice = PHASES[phase]
        agent.add_messages(agent.model.format_message(
            role="user",
            content=(f"[budget-coach {label}] {agent.n_calls} calls, ${agent.cost:.2f} spent, "
                     f"about {remaining // 60} minutes left. {advice}"),
            extra={"budget_coach_phase": label},
        ))

    def review(self, agent: "DefaultAgent") -> list[dict] | None:
        """Return a repair observation on deferral, or let the original submission exit."""
        remaining, used = self.resources(agent)
        allowance = sum(1 - used >= threshold for threshold in (0.12, 0.25, 0.45))
        if remaining < 90 or self.reviews >= allowance:
            last = ", ".join(self.last_findings) or "no unresolved check recorded"
            agent.add_messages(agent.model.format_message(
                role="user", content=f"[budget-coach release] Review limit reached. Last result: {last}.",
                extra={"budget_coach_release": True, "probe_findings": list(self.last_findings)},
            ))
            return None

        self.reviews += 1
        output = agent.env.execute({"command": PROBE_COMMAND})
        passed, findings = probe_findings(output)
        unchanged_retry = agent.n_calls == self.last_call + 1 and findings == self.last_findings
        self.last_call, self.last_findings = agent.n_calls, findings
        release = passed or unchanged_retry or self.reviews >= 3
        if passed:
            decision = "All ten sampled journeys passed. Releasing the requested submission."
        elif release:
            decision = "Releasing the requested submission with unresolved findings: " + ", ".join(findings)
        else:
            decision = ("Submission deferred. Follow the order and checks in /spec/README.md. "
                        "Repair the observed failures, then run the probe again.")
        observed = agent.add_messages(agent.model.format_message(
            role="user",
            content=(f"[budget-coach review {self.reviews}] Ran {PROBE_COMMAND}\n"
                     f"Return code: {output.get('returncode')}\n{output.get('output', '')}\n"
                     f"{output.get('exception_info') or ''}\n{decision}"),
            extra={"budget_coach_review": self.reviews, "probe_command": PROBE_COMMAND,
                   "probe_returncode": output.get("returncode"), "probe_findings": list(findings),
                   "release_submission": release},
        ))
        return None if release else observed
