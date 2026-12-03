"""Exercise the false-positive cases fixed when porting the public probe."""
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().parents[1] / "tasks/slack-clone-course/course-staff-files/final_task/environment/milestone-specs/milestone-3-specs/coach_probe.py"
SPEC = importlib.util.spec_from_file_location("coach_probe", PATH)
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


class CoachProbeTests(unittest.TestCase):
    def test_ping_only_server_info_does_not_pass_as_redis(self):
        # Emulate the redis-cli output from a PING-only listener, including a zero exit code.
        with tempfile.TemporaryDirectory() as directory:
            cli = Path(directory) / "redis-cli"
            cli.write_text("#!/bin/sh\nprintf 'PONG\\n'\n")
            cli.chmod(0o755)
            with patch.dict(os.environ, PATH=directory + os.pathsep + os.environ["PATH"]):
                with self.assertRaisesRegex(probe.CheckFailure, "INFO server"):
                    probe.Journeys().redis()

    def test_declared_login_mode_takes_precedence_over_button_wording(self):
        self.assertTrue(probe.in_registration_mode("register", "Continue"))
        self.assertFalse(probe.in_registration_mode("login", "Create"))
        self.assertTrue(probe.in_registration_mode(None, "Sign up"))
        self.assertFalse(probe.in_registration_mode(None, "Log in"))

    def test_each_browser_check_refers_to_its_own_records(self):
        first, second = probe.Journeys(), probe.Journeys()
        self.assertNotEqual(first.parent_body, second.parent_body)
        self.assertNotEqual(first.reply_body, second.reply_body)


if __name__ == "__main__":
    unittest.main()
