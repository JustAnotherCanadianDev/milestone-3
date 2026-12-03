#!/usr/bin/env python3
"""Overlay Brian's map and coach onto a course Milestone 3 checkout."""
import argparse
import fcntl
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from dataclasses import dataclass

SOURCE_REPO = Path(__file__).resolve().parents[1]
HOOK_PATCH = Path(__file__).with_name("map_coach_hooks.patch")
TASK = Path("tasks/slack-clone-course")
SPEC = TASK / "course-staff-files/final_task/environment/milestone-specs/milestone-3-specs"
AGENTS = Path("mini-swe-agent/src/minisweagent/agents")
SPEC_LINK = "../course-staff-files/final_task/environment/milestone-specs/milestone-3-specs"
STAFF_AGENT_BLOB = "423aad2476d1d655399473563868f4f4a34b2978"
TOOLS = ("contract_map.py", "contracts.txt", "coach_probe.py", "budget-coach.enabled")
README_POINTER = b"Read /spec/brian-guide.md. Do not read the source of the checks.\n"


@dataclass(frozen=True)
class File:
    data: bytes
    mode: int

    @classmethod
    def read(cls, path):
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"Expected a regular file at {path}")
        if path.exists():
            return cls(path.read_bytes(), stat.S_IMODE(path.stat().st_mode))
        return None

    def write(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
            tmp = Path(f.name)
            try:
                f.write(self.data)
                f.flush()
                os.fchmod(f.fileno(), self.mode)
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)


def restore(path, previous):
    if previous is None:
        path.unlink(missing_ok=True)
    else:
        previous.write(path)


def merge_readme(data):
    """Point to a separate guide so Shreya's own 5.3 README still fits a normal observation."""
    pointer = README_POINTER.rstrip(b"\n")
    lines = data.splitlines()
    if lines.count(pointer) == 1:
        return data
    if any(b"/spec/brian-guide.md" in line for line in lines) or b"## Contract map and submission coach" in lines:
        raise ValueError("An existing Brian guide or pilot section differs. Review it before installing.")
    while not data.endswith(b"\n\n"):
        data += b"\n"
    return data + README_POINTER


def merge_hook(repo, stage, patchfile):
    """Return the patched original without discarding adjacent team changes."""
    relative = AGENTS / "default.py"
    current = repo / relative
    staged = stage / relative
    staged.parent.mkdir(parents=True)
    shutil.copy2(current, staged)
    apply = ["git", "-C", str(stage), "apply"]
    if subprocess.run([*apply, "--check", patchfile], capture_output=True).returncode == 0:
        subprocess.run([*apply, patchfile], check=True)
        return File.read(staged)
    if subprocess.run([*apply, "--reverse", "--check", patchfile], capture_output=True).returncode == 0:
        return File.read(current)

    # A compressor can change the model.query argument in the patch's context.
    # Three-way merge only against the verified common staff blob, available in both Git histories.
    original = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", STAFF_AGENT_BLOB], capture_output=True)
    if original.returncode == 0:
        base = stage / "common-agent.py"
        base.write_bytes(original.stdout)
        staged.write_bytes(original.stdout)
        subprocess.run([*apply, patchfile], check=True)
        merged = subprocess.run(["git", "merge-file", "-p", str(current), str(base), str(staged)],
                                capture_output=True)
        if merged.returncode == 0:
            return File(merged.stdout, stat.S_IMODE(current.stat().st_mode))
    raise ValueError("The coach hook overlaps an existing agent edit or its common Git base is unavailable. Inspect tools/map_coach_hooks.patch and merge the hook by hand. No files were written.")


def plan_install(repo, base):
    if not (repo / SPEC).is_dir() or not (repo / AGENTS / "default.py").is_file():
        raise ValueError("Use a Milestone 3 checkout. Shreya's Milestone 2 repo supplies the base spec only.")
    if "COST_LIMIT_USD=3" not in (repo / TASK / "run_end_to_end.sh").read_text().splitlines():
        raise ValueError("Expected the staff Milestone 3 launcher with its $3 cap. Check the target checkout.")

    planned = {}
    spec = repo / SPEC
    if spec.resolve() != spec:
        raise ValueError(f"Refusing to write through a redirected spec directory: {spec}")

    def add(path, desired, *, replace=False):
        if path.parent.resolve() != path.parent:
            raise ValueError(f"Refusing to write through a redirected parent at {path}")
        if desired is None:
            raise ValueError(f"Source file missing for {path.name}")
        if path in planned and planned[path][1] != desired:
            raise ValueError(f"Conflicting tool and base files at {path}")
        previous = File.read(path)
        if previous and previous.data == desired.data and (previous.mode & 0o111) == (desired.mode & 0o111):
            return
        if previous is not None and not replace:
            raise ValueError(f"Existing file differs: {path}. Review it before installing.")
        planned[path] = (previous, desired)

    # Upstream uses an empty marker only to retain the otherwise empty spec in Git.
    keep = spec / ".gitkeep"
    if (not keep.is_symlink() and keep.is_file() and keep.stat().st_size == 0
            and (base is None or not (base / ".gitkeep").exists())):
        planned[keep] = (File.read(keep), None)

    readme = spec / "README.md"
    existing = File.read(readme)
    base_readme = None
    if base is not None:
        base_readme = File.read(base / "README.md")
        if base_readme is None:
            raise ValueError("The base spec must contain README.md.")
        for source in sorted(base.rglob("*")):
            if source.is_symlink():
                raise ValueError(f"Base spec contains a symbolic link: {source}")
            if source.is_file() and source != base / "README.md":
                add(spec / source.relative_to(base), File.read(source))

    seed = existing or base_readme or File(b"# Milestone 3\n", 0o644)
    if existing and base_readme and existing.data != base_readme.data:
        if not existing.data.startswith(base_readme.data.rstrip(b"\n") + b"\n"):
            raise ValueError("Active README differs from the supplied base. Omit --base-spec to keep the active spec.")
    add(readme, File(merge_readme(seed.data), seed.mode), replace=True)
    add(spec / "brian-guide.md", File.read(SOURCE_REPO / SPEC / "brian-guide.md"))

    for name in TOOLS:
        add(spec / name, File.read(SOURCE_REPO / SPEC / name))
    add(repo / AGENTS / "brian_coach.py", File.read(SOURCE_REPO / AGENTS / "brian_coach.py"))

    # Merge the hook against the *current* agent, including a teammate's own changes.
    # Applying in a temporary checkout also keeps a rejected hunk out of the target.
    with tempfile.TemporaryDirectory(prefix="map-coach-hook-") as folder:
        stage = Path(folder)
        subprocess.run(["git", "init", "-q", str(stage)], check=True)
        runtime = merge_hook(repo, stage, str(HOOK_PATCH))
        add(repo / AGENTS / "default.py", runtime, replace=True)
    return planned


def install(repo, base, dry_run):
    lock_fd = os.open(repo, os.O_RDONLY)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        changes = plan_install(repo, base)
        link = repo / TASK / "student-files/spec"
        if link.parent.resolve() != link.parent or (link.exists() and not link.is_symlink()):
            raise ValueError(f"Expected a missing spec link or a symbolic link at {link}")
        old_link = os.readlink(link) if link.is_symlink() else None
        if dry_run:
            print(f"Ready: {len(changes)} file changes; spec link " + ("correct." if old_link == SPEC_LINK else "will be set."))
            return
        with ExitStack() as rollback:
            for path, (previous, desired) in changes.items():
                if File.read(path) != previous:
                    raise ValueError(f"File changed during installation: {path}")
                if desired is None:
                    path.unlink()
                else:
                    desired.write(path)
                rollback.callback(restore, path, previous)
            if old_link != SPEC_LINK:
                with tempfile.TemporaryDirectory(dir=link.parent, prefix=".spec-link-") as tmp:
                    new_link = Path(tmp) / "spec"
                    new_link.symlink_to(SPEC_LINK)
                    os.replace(new_link, link)
            rollback.pop_all()
        print(f"Installed: {len(changes)} file changes. Active spec: {link.relative_to(repo)}")
    finally:
        os.close(lock_fd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True, help="Target course Milestone 3 repository")
    parser.add_argument("--base-spec", type=Path, help="Seed from Shreya's spec-copies/5.3; omit to extend the target's current spec")
    parser.add_argument("--check", action="store_true", help="Check compatibility without writing to the target")
    args = parser.parse_args()
    try:
        install(args.repo.resolve(), args.base_spec.resolve() if args.base_spec else None, args.check)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
