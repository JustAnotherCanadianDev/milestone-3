"""Run the coach fixture against the agent source in this checkout."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CoachIntegrationTests(unittest.TestCase):
    def test_real_course_agent_control_flow(self):
        with tempfile.TemporaryDirectory(prefix="coach-test-") as tmp:
            root = Path(tmp)
            env = dict(os.environ, PYTHONPATH=str(ROOT / "mini-swe-agent/src"),
                       MSWEA_GLOBAL_CONFIG_DIR=str(root / "config"), MSWEA_SILENT_STARTUP="1",
                       LITELLM_LOCAL_MODEL_COST_MAP="True", PYTHONDONTWRITEBYTECODE="1")
            proc = subprocess.run([sys.executable, str(ROOT / "tests/coach_harness_fixture.py")], env=env,
                                  cwd=root, capture_output=True, text=True, timeout=60)
            self.assertEqual(proc.returncode, 0, proc.stdout[-2000:] + proc.stderr[-3000:])


if __name__ == "__main__":
    unittest.main()
