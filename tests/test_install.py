"""Regression checks for adding the tools to an already edited team checkout."""
import importlib.util
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "tools/install_map_coach.py"
module_spec = importlib.util.spec_from_file_location("team_map_installer", INSTALLER)
installer = importlib.util.module_from_spec(module_spec)
sys.modules[module_spec.name] = installer
module_spec.loader.exec_module(installer)


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / "target"
        self.active = self.root / installer.SPEC
        self.active.mkdir(parents=True)
        self.runtime = self.root / installer.AGENTS / "default.py"
        self.runtime.parent.mkdir(parents=True)
        shutil.copy2(ROOT / installer.AGENTS / "default.py", self.runtime)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        self.common = subprocess.run(["git", "-C", str(ROOT), "cat-file", "blob", installer.STAFF_AGENT_BLOB],
                                     capture_output=True)
        if self.common.returncode == 0:
            self.runtime.write_bytes(self.common.stdout)
        else:
            # A source archive has no Git history. Recover the same staff file
            # from the integrated agent and the checked-in patch.
            subprocess.run(["git", "-C", str(self.root), "apply", "--reverse", str(installer.HOOK_PATCH)],
                           check=True)
        self.base_runtime = self.runtime.read_bytes()
        stored = subprocess.check_output(["git", "-C", str(self.root), "hash-object", "-w", "--stdin"],
                                         input=self.base_runtime)
        self.assertEqual(stored.decode().strip(), installer.STAFF_AGENT_BLOB)
        (self.root / installer.TASK / "student-files").mkdir()
        (self.root / installer.TASK / "run_end_to_end.sh").write_text("COST_LIMIT_USD=3\n")
        self.base = Path(temp.name).resolve() / "base"
        self.base.mkdir()
        (self.base / "README.md").write_bytes(b"# Team steps\nUse step.sh in order.\n")
        (self.base / "step.sh").write_bytes(b"#!/bin/sh\nexit 0\n")
        (self.base / "step.sh").chmod(0o755)

    def run_cli(self, *options):
        return subprocess.run([sys.executable, str(INSTALLER), "--repo", str(self.root),
                               *map(str, options)], capture_output=True, text=True)

    def test_replay_preserves_team_changes_and_executable_steps(self):
        (self.active / ".gitkeep").touch()
        with self.runtime.open("a") as f:
            f.write("\n# Independent teammate edit\n")
        first = self.run_cli("--base-spec", self.base)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertFalse((self.active / ".gitkeep").exists())
        self.assertEqual((self.active / "step.sh").stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.root / installer.TASK / "student-files/spec").resolve(), self.active)
        self.assertIn("Independent teammate edit", self.runtime.read_text())
        readme = self.active / "README.md"
        with readme.open("a") as f:
            f.write("\n## Context compression\nTeammate notes.\n")
        before = (self.runtime.read_bytes(), readme.read_bytes())
        for args in [("--check",), ("--base-spec", self.base), ()]:
            again = self.run_cli(*args)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertIn("0 file changes", again.stdout)
        self.assertEqual((self.runtime.read_bytes(), readme.read_bytes()), before)

    def test_merge_adjacent_to_compressed_model_input(self):
        base_data = self.base_runtime
        model_call = b"message = self.model.query(self.messages)"
        compressed = b"message = self.model.query(self.compress_context(self.messages))"
        self.assertEqual(base_data.count(model_call), 1)
        self.runtime.write_bytes(base_data.replace(model_call, compressed))
        first = self.run_cli("--base-spec", self.base)
        self.assertEqual(first.returncode, 0, first.stderr)
        merged = self.runtime.read_bytes()
        self.assertIn(compressed, merged)
        self.assertEqual(merged.count(b"self.brian_coach.announce_phase(self)"), 1)
        self.assertEqual(self.run_cli().returncode, 0)
        self.assertEqual(self.runtime.read_bytes(), merged)

    def test_conflicting_hook_leaves_base_and_teammate_code_untouched(self):
        self.runtime.write_bytes(b"# A different runtime\n")
        result = self.run_cli("--base-spec", self.base)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(list(self.active.iterdir()), [])
        self.assertEqual(self.runtime.read_bytes(), b"# A different runtime\n")
        self.assertFalse((self.runtime.parent / "brian_coach.py").exists())


if __name__ == "__main__":
    unittest.main()
