"""Regression coverage for the dispatch and UI patterns in Shreya's app snapshots."""

from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from textwrap import dedent
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tasks/slack-clone-course/course-staff-files/final_task/environment/milestone-specs/milestone-3-specs"))
import contract_map


class ContractMapTests(unittest.TestCase):
    def scan(self, python="", javascript="", extra=None):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "server.py").write_text(dedent(python))
            (root / "app.js").write_text(javascript)
            if extra:
                for filename, text in extra.items():
                    (root / filename).write_text(text)
            routes, hooks, probable, skipped = contract_map.scan(root)
            self.assertEqual(skipped, {})
            return routes, hooks, probable

    def test_nested_length_slice_index_and_enumerated_suffix(self):
        routes, _, probable = self.scan("""
            class Handler:
                def do_POST(self):
                    parsed = urlparse(self.path)
                    path = parsed.path
                    parts = path.strip('/').split('/')
                    if len(parts) == 4 and parts[:2] == ['api', 'channels']:
                        if parts[3] in ('join', 'leave'):
                            return ok()
                def do_GET(self):
                    path = urlparse(self.path).path.strip('/').split('/')
                    if len(path) >= 3 and path[0:2] == ['api', 'users']:
                        return user(path[2])
        """)
        self.assertEqual(routes, {("POST", "/api/channels/{}/join"), ("POST", "/api/channels/{}/leave")})
        self.assertIn(("GET", "/api/users/{}"), probable)
        self.assertNotIn(("POST", "/api/users/{}"), probable)

    def test_same_class_route_helper_and_reachable_post_fallback(self):
        routes, _, probable = self.scan("""
            class Handler:
                def route(self):
                    return urlsplit(self.path).path.strip('/').split('/')
                def do_GET(self):
                    p = self.route()
                    with db():
                        if p == ['api', 'health']:
                            return ok()
                        if p[:3] == ['api', 'auth', 'me']:
                            return me()
                def do_POST(self):
                    return self.do_POST_OLD()
                def do_POST_OLD(self):
                    p = self.route()
                    try:
                        if p == ['api', 'auth', 'login']:
                            return login()
                    finally:
                        close()
                def unused(self):
                    p = self.route()
                    if p == ['api', 'auth', 'register']:
                        return register()
        """)
        self.assertEqual(routes, {("GET", "/api/health"), ("POST", "/api/auth/login")})
        self.assertIn(("GET", "/api/auth/me"), probable)

    def test_wrong_method_unrelated_lists_and_literal_id(self):
        routes, _, probable = self.scan("""
            class Handler:
                def do_GET(self):
                    parts = urlparse(self.path).path.rstrip('/').split('/')
                    if parts == ['api', 'health']:
                        return ok()
                    parts = urlparse(self.path).path.strip('/').split('/')
                    if self.command == 'POST' and parts == ['api', 'health']:
                        return ok()
                    if len(parts) == 3 and parts[:2] == ['api', 'users'] and parts[2] == 'tester':
                        return ok()
                    if parts[:2] == ['api', 'channels'] and parts[3] == 'join':
                        return ok()
                    parts = arbitrary_list
                    if parts == ['api', 'auth', 'me']:
                        return me()
        """)
        self.assertFalse(routes)
        self.assertFalse(probable)

    def test_nested_file_download_and_fixed_cardinalities(self):
        routes, _, _ = self.scan("""
            class Handler:
                def do_GET(self):
                    p = urlsplit(self.path).path.lstrip('/').split('/')
                    if len(p) in (3,4) and p[:2] == ['api','files']:
                        if len(p) == 4 and p[3] == 'download':
                            return payload()
                        return metadata()
        """)
        self.assertEqual(routes, {("GET", "/api/files/{}"), ("GET", "/api/files/{}/download")})

    def test_existing_framework_support_and_ui_evidence(self):
        routes, hooks, _ = self.scan("""
            @app.get('/api/users/<int:user_id>')
            def user():
                pass
        """, """row.setAttribute('data-testid', 'message-body');
                button.dataset.testid = 'open-thread-btn';
                document.querySelector('[data-testid="channel-member-row"]');""",
                {"smoke_test.py": "@app.post('/api/files')\ndef sample(): pass\n"})
        self.assertEqual(routes, {("GET", "/api/users/{}")})
        self.assertEqual(hooks, {"message-body", "open-thread-btn"})


if __name__ == "__main__":
    unittest.main()
