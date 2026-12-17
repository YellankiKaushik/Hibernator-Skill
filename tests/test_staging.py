from __future__ import annotations

import io
import json
import os
import ctypes
import errno
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from hibernator.cli import main
from hibernator.errors import ApplyRefused, InvalidPlan
from hibernator.discovery import scan
from hibernator.plans import make_plan, save_plan
from hibernator.restore import restore_preview
from hibernator.staging import _ensure_staged_parent, _manifest_digest, _rename_no_replace, _validate_relative, stage_plan, transaction_status, undo_transaction, verify_transaction
from tests.helpers import GitFixture, node_fixture, temporary_directory


class StagingTests(unittest.TestCase):
    def setUp(self):
        self.fixture = node_fixture()
        self.temp = temporary_directory(prefix="hibernator-stage-test-")
        self.state = Path(self.temp.name) / "private-state"

    def tearDown(self):
        self.fixture.close()
        self.temp.cleanup()

    def state_store(self):
        return patch("hibernator.staging.report_directory", return_value=self.state / "reports")

    def test_stage_moves_only_exact_candidate_and_preserves_relative_path(self):
        plan = make_plan(self.fixture.root)
        original = self.fixture.root / "node_modules"
        before = (original / "pkg" / "index.js").read_bytes()
        with self.state_store():
            manifest = stage_plan(plan, approved_digest=plan["digest"])
            run = self.fixture.root / "HIBERNATOR_REVIEW" / manifest["run_id"]
            staged = run / "node_modules"
            self.assertEqual("STAGED", manifest["state"])
            self.assertFalse(original.exists())
            self.assertEqual(before, (staged / "pkg" / "index.js").read_bytes())
            self.assertTrue(Path(manifest["manifest_path"]).is_file())
            self.assertFalse(Path(manifest["manifest_path"]).is_relative_to(self.fixture.root))
            self.assertEqual(0, manifest["reclaimed_bytes"])
            verification = verify_transaction(Path(manifest["manifest_path"]))
            self.assertEqual("STAGED", verification["state"])
            self.assertEqual("STAGED_INTACT", verification["candidates"][0]["status"])


    def test_windows_reserved_device_names_are_rejected_in_transaction_paths(self):
        if os.name != "nt":
            self.skipTest("Win32 reserved-name validation applies on Windows")
        for value in ("node_modules/CON", "node_modules/NUL.txt", "node_modules/trailing.", "node_modules/name:stream"):
            with self.subTest(path=value), self.assertRaises(InvalidPlan):
                _validate_relative(value, "test path")

    def test_unicode_and_space_parent_paths_stage_and_undo(self):
        self.fixture.write("packages/app space/package.json", '{"name":"nested","dependencies":{"pkg":"1.0.0"}}\n')
        self.fixture.write("packages/app space/package-lock.json", '{"lockfileVersion":3,"packages":{"node_modules/pkg":{"version":"1.0.0"}}}\n')
        self.fixture.write("packages/app space/node_modules/pkg/package.json", '{"name":"pkg","version":"1.0.0"}\n')
        self.fixture.write("packages/app space/node_modules/pkg/üñîcode.js", "synthetic\n")
        self.fixture.commit("packages/app space/package.json", "packages/app space/package-lock.json")
        plan = make_plan(self.fixture.root, ["node_modules"])
        self.assertEqual(["packages/app space/node_modules"], [item["path"] for item in plan["candidates"]])
        with self.state_store():
            manifest = stage_plan(plan, approved_digest=plan["digest"])
            self.assertTrue((self.fixture.root / "HIBERNATOR_REVIEW" / manifest["run_id"] / "packages/app space/node_modules").is_dir())
            self.assertEqual("UNDONE", undo_transaction(Path(manifest["manifest_path"]))["state"])

    @unittest.skipUnless(os.name == "nt", "Windows sharing-mode lock test")
    def test_open_windows_file_causes_safe_stage_outcome_and_recovery(self):
        from ctypes import wintypes

        target = self.fixture.root / "node_modules/pkg/index.js"
        kernel32 = ctypes.WinDLL("Kernel32.dll", use_last_error=True)
        create_file = kernel32.CreateFileW
        create_file.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
        create_file.restype = wintypes.HANDLE
        close_handle = kernel32.CloseHandle
        close_handle.argtypes = (wintypes.HANDLE,)
        close_handle.restype = wintypes.BOOL
        handle = create_file(str(target), 0x80000000, 0x00000001 | 0x00000002, None, 3, 0x00000080, None)
        invalid = ctypes.c_void_p(-1).value
        if handle == invalid:
            self.skipTest(f"CreateFileW could not open the synthetic lock target (WinError {ctypes.get_last_error()})")
        try:
            plan = make_plan(self.fixture.root)
            with self.state_store():
                outcome = stage_plan(plan, approved_digest=plan["digest"])
            self.assertIn(outcome["state"], {"STAGED", "ROLLED_BACK", "PARTIAL"})
            self.assertTrue(Path(outcome["manifest_path"]).is_file())
            if outcome["state"] == "STAGED":
                self.assertTrue((self.fixture.root / "HIBERNATOR_REVIEW" / outcome["run_id"] / "node_modules").is_dir())
            else:
                self.assertTrue((self.fixture.root / "node_modules").is_dir())
        finally:
            close_handle(handle)
        if outcome["state"] == "STAGED":
            with self.state_store():
                self.assertEqual("UNDONE", undo_transaction(Path(outcome["manifest_path"]))["state"])
        self.assertTrue((self.fixture.root / "node_modules/pkg/index.js").is_file())



    def test_destination_collision_is_never_overwritten(self):
        collision_id = "a" * 32
        collision = self.fixture.root / "HIBERNATOR_REVIEW" / collision_id
        collision.mkdir(parents=True)
        sentinel = collision / "owner-file.txt"
        sentinel.write_text("preserve collision", encoding="utf-8")
        plan = make_plan(self.fixture.root)
        with self.state_store():
            with patch("hibernator.staging.uuid.uuid4") as fake_uuid:
                fake_uuid.return_value.hex = collision_id
                outcome = stage_plan(plan, approved_digest=plan["digest"])
        self.assertEqual("PARTIAL", outcome["state"])
        self.assertTrue((self.fixture.root / "node_modules").is_dir())
        self.assertEqual("preserve collision", sentinel.read_text(encoding="utf-8"))

    def test_cross_volume_move_error_is_journaled_without_copy_fallback(self):
        plan = make_plan(self.fixture.root)
        with self.state_store(), patch("hibernator.staging._rename_no_replace", side_effect=OSError(errno.EXDEV, "synthetic cross-volume refusal")):
            outcome = stage_plan(plan, approved_digest=plan["digest"])
        self.assertEqual("ROLLED_BACK", outcome["state"])
        self.assertTrue((self.fixture.root / "node_modules").is_dir())
        self.assertFalse(any((self.fixture.root / "HIBERNATOR_REVIEW").rglob("index.js")))
        self.assertTrue(Path(outcome["manifest_path"]).is_file())

    def test_long_nested_dependency_path_round_trips_when_windows_supports_it(self):
        nested = self.fixture.root / "node_modules/pkg"
        for index in range(22):
            nested = nested / f"segment-{index:02d}"
        try:
            nested.mkdir(parents=True)
            (nested / "long-path-file.js").write_text("synthetic long path\n", encoding="utf-8")
        except OSError as exc:
            if os.name == "nt" and getattr(exc, "winerror", None) in {206, 3}:
                self.skipTest(f"Windows long-path creation is unavailable (WinError {exc.winerror})")
            raise
        plan = make_plan(self.fixture.root)
        with self.state_store():
            outcome = stage_plan(plan, approved_digest=plan["digest"])
            self.assertEqual("STAGED", outcome["state"])
            self.assertEqual("UNDONE", undo_transaction(Path(outcome["manifest_path"]))["state"])
        self.assertTrue((self.fixture.root / "node_modules/pkg" / Path(*nested.relative_to(self.fixture.root / "node_modules/pkg").parts) / "long-path-file.js").is_file())



    def test_no_replace_rename_refuses_existing_destination(self):
        source = Path(self.temp.name) / "source"
        destination = Path(self.temp.name) / "destination"
        source.mkdir()
        destination.mkdir()
        (source / "source.txt").write_text("source", encoding="utf-8")
        (destination / "owner.txt").write_text("owner", encoding="utf-8")
        with self.assertRaises(OSError):
            _rename_no_replace(source, destination)
        self.assertEqual("source", (source / "source.txt").read_text(encoding="utf-8"))
        self.assertEqual("owner", (destination / "owner.txt").read_text(encoding="utf-8"))

    def test_staged_parent_builder_rejects_reparse_components(self):
        review = self.fixture.root / "HIBERNATOR_REVIEW"
        review.mkdir()
        run = review / ("a" * 32)
        run.mkdir()
        from hibernator.staging import _directory_identity

        with patch("hibernator.staging.is_reparse_point", return_value=True):
            with self.assertRaises(ApplyRefused):
                _ensure_staged_parent(
                    self.fixture.root,
                    f"HIBERNATOR_REVIEW/{run.name}/node_modules",
                    _directory_identity(review),
                    _directory_identity(run),
                )
        self.assertFalse((run / "node_modules").exists())

    def test_altered_journal_path_is_rejected_even_with_recomputed_digest(self):
        import hibernator.staging as staging

        plan = make_plan(self.fixture.root)
        with self.state_store():
            manifest = stage_plan(plan, approved_digest=plan["digest"])
            record = Path(manifest["manifest_path"])
            changed = json.loads(record.read_text(encoding="utf-8"))
            changed["candidates"][0]["original_path"] = "../outside"
            changed["manifest_digest"] = _manifest_digest(changed)
            record.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaises(InvalidPlan):
                staging.load_manifest(record)
            self.assertTrue((self.fixture.root / "HIBERNATOR_REVIEW" / manifest["run_id"] / "node_modules").is_dir())


    def test_review_folder_is_excluded_from_future_inventory_and_restore_scan(self):
        before = scan(self.fixture.root).total_logical_bytes
        review = self.fixture.root / "HIBERNATOR_REVIEW"
        (review / "old-run" / "large").mkdir(parents=True)
        (review / "old-run" / "large" / "payload.bin").write_bytes(b"x" * 4096)
        report = scan(self.fixture.root)
        self.assertEqual(before, report.total_logical_bytes)
        self.assertEqual("KEEP", next(item for item in report.items if item.path == "HIBERNATOR_REVIEW").decision)
        self.assertNotIn("HIBERNATOR_REVIEW", " ".join(restore_preview(self.fixture.root)["commands"]))

    def test_digest_mismatch_and_stale_plan_move_nothing(self):
        plan = make_plan(self.fixture.root)
        with self.state_store():
            with self.assertRaises(ApplyRefused):
                stage_plan(plan, approved_digest="0" * 64)
            self.assertTrue((self.fixture.root / "node_modules").is_dir())
            self.assertFalse((self.fixture.root / "HIBERNATOR_REVIEW").exists())
            (self.fixture.root / "node_modules" / "pkg" / "new.js").write_text("changed after plan", encoding="utf-8")
            with self.assertRaises(InvalidPlan):
                stage_plan(plan, approved_digest=plan["digest"])
            self.assertTrue((self.fixture.root / "node_modules" / "pkg" / "new.js").is_file())

    def test_existing_unowned_review_folder_is_never_reused_or_modified(self):
        review = self.fixture.root / "HIBERNATOR_REVIEW"
        review.mkdir()
        sentinel = review / "owner-data.txt"
        sentinel.write_text("preserve this", encoding="utf-8")
        plan = make_plan(self.fixture.root)
        with self.state_store():
            manifest = stage_plan(plan, approved_digest=plan["digest"])
            self.assertEqual("PARTIAL", manifest["state"])
            self.assertIn("no matching Hibernator transaction record", manifest["error"])
            self.assertTrue(Path(manifest["manifest_path"]).is_file())
        self.assertEqual("preserve this", sentinel.read_text(encoding="utf-8"))
        self.assertTrue((self.fixture.root / "node_modules").is_dir())
        self.assertEqual([sentinel], list(review.iterdir()))

    def test_undo_restores_all_candidates_and_never_overwrites_a_collision(self):
        plan = make_plan(self.fixture.root)
        with self.state_store():
            manifest = stage_plan(plan, approved_digest=plan["digest"])
            original = self.fixture.root / "node_modules"
            original.mkdir()
            (original / "keep.txt").write_text("owner data", encoding="utf-8")
            staged_bytes = (self.fixture.root / "HIBERNATOR_REVIEW" / manifest["run_id"] / "node_modules" / "pkg" / "index.js").read_bytes()
            with self.assertRaises(ApplyRefused):
                undo_transaction(Path(manifest["manifest_path"]))
            self.assertEqual("owner data", (original / "keep.txt").read_text(encoding="utf-8"))
            self.assertEqual(staged_bytes, (self.fixture.root / "HIBERNATOR_REVIEW" / manifest["run_id"] / "node_modules" / "pkg" / "index.js").read_bytes())
            (original / "keep.txt").unlink()
            original.rmdir()
            result = undo_transaction(Path(manifest["manifest_path"]))
            self.assertEqual("UNDONE", result["state"])
            self.assertEqual(staged_bytes, (original / "pkg" / "index.js").read_bytes())
            self.assertEqual(0, result["staged_logical_bytes"])

    def test_manual_removal_leaves_private_recovery_record_and_verify_reports_missing(self):
        from tests.fixture_deletion import simulate_test_owner_delete_staged_run

        self.fixture.mark_test_owned()
        plan = make_plan(self.fixture.root)
        with self.state_store():
            manifest = stage_plan(plan, approved_digest=plan["digest"])
            manifest_path = Path(manifest["manifest_path"])
            simulated = simulate_test_owner_delete_staged_run(self.fixture.root, manifest_path)
            self.assertEqual("SIMULATED_OWNER_DELETE", simulated["status"])
            self.assertTrue(manifest_path.is_file())
            verified = verify_transaction(manifest_path)
            self.assertEqual("NEEDS_REVIEW", verified["state"])
            self.assertEqual("MISSING", verified["candidates"][0]["status"])
            self.assertTrue(verified["recovery_guidance"]["after_manual_deletion"].startswith("Use hibernator restore"))

    def test_stage_failure_rolls_back_prior_moves_and_journals_result(self):
        self.fixture.write("next.config.js", "module.exports = {};\n")
        self.fixture.write(".next/cache/fetch-cache", b"synthetic cache")
        plan = make_plan(self.fixture.root)
        self.assertGreaterEqual(len(plan["candidates"]), 2)
        import hibernator.staging as staging
        real_rename = staging._rename_no_replace
        calls = 0

        def fail_second(source: Path, destination: Path) -> None:
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("synthetic interruption before second move")
            real_rename(source, destination)

        with self.state_store(), patch("hibernator.staging._rename_no_replace", side_effect=fail_second):
            manifest = stage_plan(plan, approved_digest=plan["digest"])
        self.assertEqual("ROLLED_BACK", manifest["state"])
        for candidate in plan["candidates"]:
            self.assertTrue((self.fixture.root / candidate["path"]).is_dir())

    def test_exception_immediately_after_rename_is_detected_and_rolled_back(self):
        self.fixture.write("next.config.js", "module.exports = {};\n")
        self.fixture.write(".next/cache/fetch-cache", b"synthetic cache")
        plan = make_plan(self.fixture.root)
        import hibernator.staging as staging
        real_rename = staging._rename_no_replace
        calls = 0

        def move_then_raise(source: Path, destination: Path) -> None:
            nonlocal calls
            calls += 1
            real_rename(source, destination)
            if calls == 2:
                raise OSError("synthetic interruption after second rename")

        with self.state_store(), patch("hibernator.staging._rename_no_replace", side_effect=move_then_raise):
            manifest = stage_plan(plan, approved_digest=plan["digest"])
            verification = verify_transaction(Path(manifest["manifest_path"]))
        self.assertEqual("ROLLED_BACK", manifest["state"])
        self.assertEqual(0, manifest["staged_logical_bytes"])
        for candidate in plan["candidates"]:
            self.assertTrue((self.fixture.root / candidate["path"]).is_dir())
        self.assertEqual("ROLLED_BACK", verification["state"])
        self.assertTrue(all(item["status"] == "RESTORED" for item in verification["candidates"]))

    def test_undo_recreates_missing_real_parent_directories(self):
        (self.fixture.root / "package-lock.json").unlink()
        self.fixture.write("pnpm-lock.yaml", "lockfileVersion: '9.0'\n")
        self.fixture.write("packages/app/node_modules/pkg/index.js", "synthetic nested dependency\n")
        plan = make_plan(self.fixture.root, ["node_modules"])
        self.assertEqual(["packages/app/node_modules"], [item["path"] for item in plan["candidates"]])
        with self.state_store():
            manifest = stage_plan(plan, approved_digest=plan["digest"])
            (self.fixture.root / "packages" / "app").rmdir()
            (self.fixture.root / "packages").rmdir()
            result = undo_transaction(Path(manifest["manifest_path"]))
        self.assertEqual("UNDONE", result["state"])
        self.assertEqual(
            "synthetic nested dependency\n",
            (self.fixture.root / "packages/app/node_modules/pkg/index.js").read_text(encoding="utf-8"),
        )

    def test_status_without_transactions_does_not_create_state_directory(self):
        with self.state_store():
            result = transaction_status(self.fixture.root)
        self.assertEqual([], result["transactions"])
        self.assertFalse(self.state.exists())

    def test_cli_requires_exact_interactive_approval_and_stages(self):
        plan = make_plan(self.fixture.root)
        plan_path = Path(self.temp.name) / "plan.json"
        save_plan(plan, plan_path)
        output = io.StringIO()
        with self.state_store(), patch("sys.stdin.isatty", return_value=True), patch("hibernator.cli.input", create=True, return_value=f"STAGE {plan['digest']}"):
            with redirect_stdout(output), redirect_stderr(io.StringIO()):
                code = main(["stage", "--plan", str(plan_path), "--format", "json"])
        self.assertEqual(0, code)
        self.assertFalse((self.fixture.root / "node_modules").exists())

    def test_cli_refuses_cleanly_when_approval_input_ends(self):
        plan = make_plan(self.fixture.root)
        plan_path = Path(self.temp.name) / "plan-eof.json"
        save_plan(plan, plan_path)
        output = io.StringIO()
        with self.state_store(), patch("sys.stdin.isatty", return_value=True), patch(
            "hibernator.cli.input", create=True, side_effect=EOFError
        ):
            with redirect_stdout(output), redirect_stderr(io.StringIO()):
                code = main(["stage", "--plan", str(plan_path), "--format", "json"])
        self.assertEqual(5, code)
        self.assertIn("Approval input ended before exact confirmation", json.loads(output.getvalue())["error"])
        self.assertTrue((self.fixture.root / "node_modules").is_dir())
        self.assertEqual([], transaction_status(self.fixture.root)["transactions"])

    def test_end_to_end_cli_retire_stage_verify_status_and_undo(self):
        plan_path = Path(self.temp.name) / "e2e-plan.json"
        progress = io.StringIO()
        with self.state_store():
            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(progress):
                self.assertEqual(0, main(["plan", "--project", str(self.fixture.root), "--output", str(plan_path), "--format", "json"]))
            plan = json.loads(output.getvalue())
            self.assertEqual(["node_modules"], [item["path"] for item in plan["candidates"]])
            output = io.StringIO()
            with patch("sys.stdin.isatty", return_value=True), patch("hibernator.cli.input", create=True, return_value=f"STAGE {plan['digest']}"):
                with redirect_stdout(output), redirect_stderr(progress):
                    self.assertEqual(0, main(["stage", "--plan", str(plan_path), "--format", "json"]))
            staged = json.loads(output.getvalue())
            manifest_path = staged["manifest_path"]
            self.assertTrue((self.fixture.root / "HIBERNATOR_REVIEW" / staged["run_id"] / "node_modules").is_dir())

            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(progress):
                self.assertEqual(0, main(["verify", "--report", manifest_path, "--format", "json"]))
            self.assertEqual("STAGED", json.loads(output.getvalue())["state"])

            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(progress):
                self.assertEqual(0, main(["status", "--project", str(self.fixture.root), "--format", "json"]))
            self.assertEqual("STAGED", json.loads(output.getvalue())["transactions"][0]["state"])

            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(progress):
                self.assertEqual(0, main(["undo", "--report", manifest_path, "--format", "json"]))
            restored = json.loads(output.getvalue())
        self.assertEqual("UNDONE", restored["state"])
        self.assertTrue((self.fixture.root / "node_modules/pkg/index.js").is_file())
        self.assertTrue((self.fixture.root / "src/app.js").is_file())
        self.assertEqual(0, restored["reclaimed_bytes"])
        self.assertIn("Measuring project contents", progress.getvalue())
        self.assertIn("Restoring candidate", progress.getvalue())


if __name__ == "__main__":
    unittest.main()
