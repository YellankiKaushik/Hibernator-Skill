from __future__ import annotations

import subprocess
import unittest
import os
from pathlib import Path
from unittest.mock import patch

from hibernator.errors import ScanFailure
from hibernator.git_state import GitReader
from tests.helpers import GitFixture


class GitReaderTests(unittest.TestCase):
    def setUp(self):
        self.fixture = GitFixture()

    def tearDown(self):
        self.fixture.close()

    def test_git_runs_with_verified_project_as_cwd_without_dash_c(self):
        real_run = subprocess.run
        with patch("hibernator.git_state.subprocess.run", wraps=real_run) as run:
            output = GitReader(self.fixture.root).run("rev-parse", "--show-toplevel")
        self.assertEqual(self.fixture.root.resolve(), Path(os.fsdecode(output.rstrip(b"\r\n"))).resolve())
        args, options = run.call_args
        self.assertNotIn("-C", args[0])
        self.assertEqual(str(self.fixture.root), options["cwd"])
        self.assertFalse(options["shell"])
        self.assertEqual(subprocess.DEVNULL, options["stdin"])

    def test_git_failure_diagnostic_is_actionable_and_does_not_leak_paths(self):
        leaked_path = str(self.fixture.root)
        failure = subprocess.CalledProcessError(
            128,
            "git",
            stderr=f"fatal: detected dubious ownership in repository at '{leaked_path}'\n".encode(),
        )
        with patch("hibernator.git_state.subprocess.run", side_effect=failure):
            with self.assertRaises(ScanFailure) as caught:
                GitReader(self.fixture.root).run("status")
        message = str(caught.exception)
        self.assertIn("ownership is not trusted", message)
        self.assertIn("safe.directory", message)
        self.assertIn("exit code 128", message)
        self.assertEqual("GIT_REPOSITORY_OWNERSHIP", caught.exception.code)
        self.assertNotIn(leaked_path, message)

    def test_git_metadata_permission_failure_is_distinct_and_sanitized(self):
        leaked_path = str(self.fixture.root / ".git" / "index")
        failure = subprocess.CalledProcessError(
            128,
            "git",
            stderr=f"fatal: could not read '{leaked_path}': Permission denied\n".encode(),
        )
        with patch("hibernator.git_state.subprocess.run", side_effect=failure):
            with self.assertRaises(ScanFailure) as caught:
                GitReader(self.fixture.root).run("status")
        self.assertEqual("GIT_PERMISSION_DENIED", caught.exception.code)
        self.assertIn("read permissions", str(caught.exception))
        self.assertNotIn(leaked_path, str(caught.exception))

    def test_git_launch_permission_failure_does_not_leak_executable_path(self):
        leaked_path = str(self.fixture.root / "git.exe")
        with patch("hibernator.git_state.subprocess.run", side_effect=PermissionError(13, "denied", leaked_path)):
            with self.assertRaises(ScanFailure) as caught:
                GitReader(self.fixture.root).run("status")
        self.assertIn("PermissionError", str(caught.exception))
        self.assertIn("permissions", str(caught.exception))
        self.assertNotIn(leaked_path, str(caught.exception))
        self.assertEqual("GIT_EXEC_PERMISSION_DENIED", caught.exception.code)

    def test_missing_git_executable_is_actionable_and_machine_readable(self):
        with patch("hibernator.git_state.shutil.which", return_value=None):
            with self.assertRaises(ScanFailure) as caught:
                GitReader(self.fixture.root)
        self.assertIn("available on PATH", str(caught.exception))
        self.assertEqual("GIT_EXEC_MISSING", caught.exception.code)

    def test_git_timeout_has_a_distinct_machine_readable_code(self):
        timeout = subprocess.TimeoutExpired("git", 30)
        with patch("hibernator.git_state.subprocess.run", side_effect=timeout):
            with self.assertRaises(ScanFailure) as caught:
                GitReader(self.fixture.root).run("status")
        self.assertIn("timed out", str(caught.exception))
        self.assertEqual("GIT_TIMEOUT", caught.exception.code)
