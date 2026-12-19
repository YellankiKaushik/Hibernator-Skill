from __future__ import annotations

import base64
import csv
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
import venv
from pathlib import Path

from hibernator.discovery import scan
from hibernator.plans import make_plan
from tests.helpers import GitFixture


def _add_record(fixture: GitFixture, site: str, files: dict[str, str | bytes], dist_info: str) -> int:
    rows = []
    for relative, content in files.items():
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        installed_relative = Path(relative).as_posix()
        value = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode("ascii").rstrip("=")
        rows.append((installed_relative, f"sha256={value}", str(len(data))))
    rows.append((f"{dist_info}/RECORD", "", ""))
    output = io.StringIO(newline="")
    csv.writer(output, lineterminator="\n").writerows(rows)
    record_text = output.getvalue()
    fixture.write(f"{site}/{dist_info}/RECORD", record_text)
    return len(record_text.encode("utf-8"))


class RealisticDependencyTreeTests(unittest.TestCase):
    def test_node_modules_safe_fixture_measures_eligible_bytes(self):
        fixture = GitFixture()
        sentinel = fixture.root.parent / "external-sentinel.txt"
        sentinel.write_bytes(b"synthetic external sentinel\n")
        sentinel_before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
        try:
            fixture.write("package.json", '{"dependencies":{"react":"18.0.0"}}\n')
            fixture.write("package-lock.json", json.dumps({"lockfileVersion": 3, "packages": {
                "node_modules/react": {"version": "18.0.0"},
                "node_modules/@scope/runtime": {"version": "1.0.0"},
            }}) + "\n")
            fixture.commit("package.json", "package-lock.json")
            files = {
                "node_modules/react/package.json": '{"name":"react","version":"18.0.0"}\n',
                "node_modules/react/index.js": "module.exports = {};\n",
                "node_modules/@scope/runtime/package.json": '{"name":"@scope/runtime","version":"1.0.0"}\n',
                "node_modules/@scope/runtime/dist/index.js": "export const ready = true;\n",
                "node_modules/@scope/runtime/README.md": "synthetic package documentation\n",
            }
            for path, content in files.items():
                fixture.write(path, content)
            expected_bytes = sum(len(content if isinstance(content, bytes) else content.encode("utf-8")) for content in files.values())
            report = scan(fixture.root)
            item = next(entry for entry in report.items if entry.path == "node_modules")
            plan = make_plan(fixture.root)

            self.assertEqual("REGENERABLE", item.decision)
            self.assertEqual(expected_bytes, item.logical_bytes)
            self.assertEqual(expected_bytes, plan["estimated_logical_bytes"])
            self.assertEqual(["node_modules"], [entry["path"] for entry in plan["candidates"]])
            self.assertEqual(sentinel_before, hashlib.sha256(sentinel.read_bytes()).hexdigest())
        finally:
            fixture.close()

    def test_node_modules_common_package_data_directory_is_reported_as_false_block(self):
        fixture = GitFixture()
        sentinel = fixture.root.parent / "external-sentinel.txt"
        sentinel.write_bytes(b"synthetic external sentinel\n")
        sentinel_before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
        try:
            fixture.write("package.json", '{"dependencies":{"geo-data":"synthetic"}}\n')
            fixture.write("package-lock.json", '{"lockfileVersion":3,"packages":{}}\n')
            fixture.commit("package.json", "package-lock.json")
            fixture.write("node_modules/geo-data/package.json", '{"name":"geo-data"}\n')
            fixture.write("node_modules/geo-data/data/countries.json", '{"US":"United States"}\n')

            report = scan(fixture.root)
            item = next(entry for entry in report.items if entry.path == "node_modules")
            plan = make_plan(fixture.root)

            self.assertEqual("BLOCKED", item.decision)
            self.assertIn("user-data directory", item.reason)
            self.assertEqual(0, plan["estimated_logical_bytes"])
            self.assertEqual([], plan["candidates"])
            self.assertEqual(sentinel_before, hashlib.sha256(sentinel.read_bytes()).hexdigest())
        finally:
            fixture.close()

    def test_npm_installed_version_mismatch_with_lockfile_is_blocked(self):
        fixture = GitFixture()
        try:
            fixture.write("package.json", '{"dependencies":{"pkg":"1.0.0"}}\n')
            fixture.write("package-lock.json", json.dumps({"lockfileVersion": 3, "packages": {
                "node_modules/pkg": {"version": "1.0.0"},
            }}) + "\n")
            fixture.commit("package.json", "package-lock.json")
            fixture.write("node_modules/pkg/package.json", '{"name":"pkg","version":"1.1.0"}\n')
            fixture.write("node_modules/pkg/index.js", "module.exports = true;\n")
            report = scan(fixture.root)
            item = next(entry for entry in report.items if entry.path == "node_modules")
            self.assertEqual("BLOCKED", item.decision)
            self.assertIn("version differs from package-lock.json", item.reason)
            self.assertEqual([], make_plan(fixture.root)["candidates"])
        finally:
            fixture.close()


    def test_npm_hidden_lock_must_agree_with_project_lock(self):
        fixture = GitFixture()
        try:
            fixture.write("package.json", '{"dependencies":{"pkg":"1.0.0"}}\n')
            project_lock = {"lockfileVersion": 3, "packages": {"node_modules/pkg": {"version": "1.0.0", "resolved": "https://registry.example.invalid/pkg.tgz", "integrity": "sha512-synthetic"}}}
            fixture.write("package-lock.json", json.dumps(project_lock) + "\n")
            fixture.commit("package.json", "package-lock.json")
            fixture.write("node_modules/pkg/package.json", '{"name":"pkg","version":"1.0.0"}\n')
            hidden = {"lockfileVersion": 3, "packages": {"node_modules/pkg": {"name": "pkg", "version": "1.0.0", "resolved": "https://registry.example.invalid/pkg.tgz", "integrity": "sha512-synthetic"}}}
            fixture.write("node_modules/.package-lock.json", json.dumps(hidden) + "\n")
            item = next(entry for entry in scan(fixture.root).items if entry.path == "node_modules")
            self.assertEqual("REGENERABLE", item.decision)

            hidden["packages"]["node_modules/pkg"]["integrity"] = "sha512-other"
            fixture.write("node_modules/.package-lock.json", json.dumps(hidden) + "\n")
            item = next(entry for entry in scan(fixture.root).items if entry.path == "node_modules")
            self.assertEqual("BLOCKED", item.decision)
            self.assertIn("hidden installed lock disagrees", item.reason)
        finally:
            fixture.close()

    def test_npm_shrinkwrap_has_precedence_over_package_lock(self):
        fixture = GitFixture()
        try:
            fixture.write("package.json", '{"dependencies":{"pkg":"2.0.0"}}\n')
            fixture.write("package-lock.json", json.dumps({"lockfileVersion": 3, "packages": {"node_modules/pkg": {"version": "1.0.0"}}}) + "\n")
            fixture.write("npm-shrinkwrap.json", json.dumps({"lockfileVersion": 3, "packages": {"node_modules/pkg": {"version": "2.0.0"}}}) + "\n")
            fixture.commit("package.json", "package-lock.json", "npm-shrinkwrap.json")
            fixture.write("node_modules/pkg/package.json", '{"name":"pkg","version":"2.0.0"}\n')
            item = next(entry for entry in scan(fixture.root).items if entry.path == "node_modules")
            self.assertEqual("REGENERABLE", item.decision)
        finally:
            fixture.close()



    def test_ordinary_windows_npm_layout_with_bin_wrappers_and_hidden_lock_is_supported(self):
        fixture = GitFixture()
        try:
            fixture.write("package.json", '{"dependencies":{"pkg":"1.0.0"}}\n')
            lock_entry = {"version": "1.0.0", "resolved": "https://registry.example.invalid/pkg.tgz", "integrity": "sha512-synthetic"}
            lock = {"lockfileVersion": 3, "packages": {"node_modules/pkg": lock_entry}}
            fixture.write("package-lock.json", json.dumps(lock) + "\n")
            fixture.commit("package.json", "package-lock.json")
            fixture.write("node_modules/pkg/package.json", '{"name":"pkg","version":"1.0.0"}\n')
            fixture.write("node_modules/pkg/index.js", "module.exports = true;\n")
            fixture.write("node_modules/.bin/pkg.cmd", "@echo off\r\nnode %~dp0..\\pkg\\index.js %*\r\n")
            hidden = {"lockfileVersion": 3, "packages": {"node_modules/pkg": {"name": "pkg", **lock_entry}}}
            fixture.write("node_modules/.package-lock.json", json.dumps(hidden) + "\n")
            item = next(entry for entry in scan(fixture.root).items if entry.path == "node_modules")
            self.assertEqual("REGENERABLE", item.decision, item.reason)
        finally:
            fixture.close()


    def test_python_venv_safe_fixture_measures_eligible_bytes(self):
        fixture = GitFixture()
        sentinel = fixture.root.parent / "external-sentinel.txt"
        sentinel.write_bytes(b"synthetic external sentinel\n")
        sentinel_before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
        try:
            fixture.write("pyproject.toml", "[project]\nname = 'fixture'\n")
            fixture.commit("pyproject.toml")
            if os.name == "nt":
                site = ".venv/Lib/site-packages"
                interpreter = ".venv/Scripts/python.exe"
            else:
                site = f".venv/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
                interpreter = ".venv/bin/python"
            files = {
                ".venv/pyvenv.cfg": "home = synthetic-runtime\ninclude-system-site-packages = false\n",
                interpreter: b"synthetic interpreter placeholder\n",
                f"{site}/sample_pkg/__init__.py": "VALUE = 1\n",
                f"{site}/sample_pkg-1.0.dist-info/METADATA": "Name: sample-pkg\nVersion: 1.0\n",
            }
            for path, content in files.items():
                fixture.write(path, content)
            expected_bytes = sum(
                len(content if isinstance(content, bytes) else content.encode("utf-8"))
                for content in files.values()
            )
            expected_bytes += _add_record(
                fixture,
                site,
                {path.removeprefix(site + "/"): content for path, content in files.items() if path.startswith(site + "/")},
                "sample_pkg-1.0.dist-info",
            )

            report = scan(fixture.root)
            item = next(entry for entry in report.items if entry.path == ".venv")
            plan = make_plan(fixture.root)

            self.assertEqual("REGENERABLE", item.decision)
            self.assertEqual(expected_bytes, item.logical_bytes)
            self.assertEqual(expected_bytes, plan["estimated_logical_bytes"])
            self.assertEqual([".venv"], [entry["path"] for entry in plan["candidates"]])
            self.assertEqual(sentinel_before, hashlib.sha256(sentinel.read_bytes()).hexdigest())
        finally:
            fixture.close()

    def test_python_venv_editable_install_pth_is_reported_as_false_block(self):
        fixture = GitFixture()
        sentinel = fixture.root.parent / "external-sentinel.txt"
        sentinel.write_bytes(b"synthetic external sentinel\n")
        sentinel_before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
        try:
            fixture.write("pyproject.toml", "[project]\nname = 'fixture'\n")
            fixture.commit("pyproject.toml")
            site = (
                ".venv/Lib/site-packages"
                if os.name == "nt"
                else f".venv/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
            )
            fixture.write(".venv/pyvenv.cfg", "home = synthetic-runtime\n")
            interpreter = ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"
            fixture.write(interpreter, b"synthetic interpreter placeholder\n")
            fixture.write(f"{site}/__editable__.fixture.pth", "synthetic source path\n")

            report = scan(fixture.root)
            item = next(entry for entry in report.items if entry.path == ".venv")
            plan = make_plan(fixture.root)

            self.assertEqual("BLOCKED", item.decision)
            self.assertTrue("Python site-packages" in item.reason or "Python path configuration" in item.reason)
            self.assertEqual(0, plan["estimated_logical_bytes"])
            self.assertEqual([], plan["candidates"])
            self.assertEqual(sentinel_before, hashlib.sha256(sentinel.read_bytes()).hexdigest())
        finally:
            fixture.close()

    def test_python_venv_local_editable_install_is_blocked_for_review(self):
        fixture = GitFixture()
        sentinel = fixture.root.parent / "external-sentinel.txt"
        sentinel.write_bytes(b"synthetic external sentinel\n")
        sentinel_before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
        try:
            fixture.write("pyproject.toml", "[project]\nname = 'fixture'\n")
            fixture.commit("pyproject.toml")
            site = (
                ".venv/Lib/site-packages"
                if os.name == "nt"
                else f".venv/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
            )
            interpreter = ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"
            pth = f"{site}/__editable__.fixture-1.0.pth"
            finder = f"{site}/__editable___fixture_1_0_finder.py"
            metadata = f"{site}/fixture-1.0.dist-info"
            files = {
                ".venv/pyvenv.cfg": "home = synthetic-runtime\n",
                interpreter: b"synthetic interpreter placeholder\n",
                pth: "import __editable___fixture_1_0_finder; __editable___fixture_1_0_finder.install()\n",
                finder: "MAPPING = {}\n",
                f"{metadata}/METADATA": "Name: fixture\nVersion: 1.0\n",
                f"{metadata}/direct_url.json": json.dumps({"url": fixture.root.as_uri(), "dir_info": {"editable": True}}) + "\n",
            }
            for path, content in files.items():
                fixture.write(path, content)
            expected_bytes = sum(len(content if isinstance(content, bytes) else content.encode("utf-8")) for content in files.values())
            expected_bytes += _add_record(
                fixture,
                site,
                {path.removeprefix(site + "/"): content for path, content in files.items() if path.startswith(site + "/")},
                "fixture-1.0.dist-info",
            )

            report = scan(fixture.root)
            item = next(entry for entry in report.items if entry.path == ".venv")
            plan = make_plan(fixture.root)

            self.assertEqual("BLOCKED", item.decision)
            self.assertIn("editable installation", item.reason)
            self.assertEqual(expected_bytes, item.logical_bytes)
            self.assertEqual([], plan["candidates"])
            self.assertEqual(0, plan["estimated_logical_bytes"])
            self.assertEqual(sentinel_before, hashlib.sha256(sentinel.read_bytes()).hexdigest())
        finally:
            fixture.close()

    def test_python_venv_editable_install_pth_pointing_outside_root_stays_blocked(self):
        fixture = GitFixture()
        with tempfile.TemporaryDirectory(prefix="hibernator-external-editable-") as external:
            external_source = Path(external)
            (external_source / "pyproject.toml").write_text("[project]\nname='external'\n", encoding="utf-8")
            sentinel = external_source / "sentinel.txt"
            sentinel.write_bytes(b"outside source sentinel\n")
            sentinel_before = hashlib.sha256(sentinel.read_bytes()).hexdigest()
            try:
                fixture.write("pyproject.toml", "[project]\nname = 'fixture'\n")
                fixture.commit("pyproject.toml")
                site = ".venv/Lib/site-packages" if os.name == "nt" else f".venv/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
                metadata = f"{site}/fixture-1.0.dist-info"
                interpreter = ".venv/Scripts/python.exe" if os.name == "nt" else ".venv/bin/python"
                files = {
                    ".venv/pyvenv.cfg": "home = synthetic-runtime\n",
                    interpreter: b"synthetic interpreter placeholder\n",
                    f"{site}/__editable__.fixture.pth": "import __editable___fixture_1_0_finder; __editable___fixture_1_0_finder.install()\n",
                    f"{site}/__editable___fixture_1_0_finder.py": "MAPPING = {}\n",
                    f"{metadata}/METADATA": "Name: fixture\nVersion: 1.0\n",
                    f"{metadata}/direct_url.json": json.dumps({"url": external_source.as_uri(), "dir_info": {"editable": True}}) + "\n",
                }
                for relative, content in files.items():
                    fixture.write(relative, content)
                _add_record(fixture, site, {path.removeprefix(site + "/"): content for path, content in files.items() if path.startswith(site + "/")}, "fixture-1.0.dist-info")

                item = next(entry for entry in scan(fixture.root).items if entry.path == ".venv")
                self.assertEqual("BLOCKED", item.decision)
                self.assertIn("outside the project", item.reason)
                self.assertEqual(sentinel_before, hashlib.sha256(sentinel.read_bytes()).hexdigest())
            finally:
                fixture.close()

    def test_python_venv_requires_pyvenv_configuration_and_interpreter(self):
        fixture = GitFixture()
        try:
            fixture.write("pyproject.toml", "[project]\nname = 'fixture'\n")
            fixture.commit("pyproject.toml")
            site = ".venv/Lib/site-packages" if os.name == "nt" else f".venv/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
            fixture.write(f"{site}/sample_pkg/__init__.py", "VALUE = 1\n")
            item = next(entry for entry in scan(fixture.root).items if entry.path == ".venv")
            self.assertEqual("BLOCKED", item.decision)
            self.assertIn("pyvenv.cfg", item.reason)
            self.assertEqual([], make_plan(fixture.root)["candidates"])
        finally:
            fixture.close()


    def test_real_standard_venv_with_bundled_pip_is_classified_from_its_metadata(self):
        fixture = GitFixture()
        try:
            fixture.write("pyproject.toml", "[project]\nname = 'fixture'\n")
            fixture.commit("pyproject.toml")
            venv.EnvBuilder(with_pip=True, symlinks=False).create(fixture.root / ".venv")
            item = next(entry for entry in scan(fixture.root).items if entry.path == ".venv")
            lib64 = fixture.root / ".venv" / "lib64"
            if lib64.is_symlink():
                self.assertEqual("BLOCKED", item.decision, item.reason)
                self.assertIn("symlink or reparse point", item.reason)
                lib64.unlink()
                item = next(entry for entry in scan(fixture.root).items if entry.path == ".venv")
            environment = fixture.root / ".venv"
            site_directories = [environment / "Lib" / "site-packages"]
            site_directories.extend(environment.glob("lib/python*/site-packages"))
            bundled_test_archive = next(
                (site / "pkg_resources/tests/data/my-test-package-zip/my-test-package.zip"
                 for site in site_directories
                 if (site / "pkg_resources/tests/data/my-test-package-zip/my-test-package.zip").is_file()),
                None,
            )
            if bundled_test_archive is not None:
                self.assertEqual("BLOCKED", item.decision, item.reason)
                self.assertIn("Contains local data or an unverified download", item.reason)
                candidate_paths = {candidate["path"] for candidate in make_plan(fixture.root)["candidates"]}
                self.assertNotIn(".venv", candidate_paths)
                self.assertNotIn(bundled_test_archive.relative_to(fixture.root).as_posix(), candidate_paths)
                return
            self.assertEqual("REGENERABLE", item.decision, item.reason)
            self.assertIn("RECORD hashes match", item.reason)
            self.assertGreater(item.logical_bytes, 0)
        finally:
            fixture.close()


    def test_python_record_detects_modified_installed_package_file(self):
        fixture = GitFixture()
        try:
            fixture.write("pyproject.toml", "[project]\nname = 'fixture'\n")
            fixture.commit("pyproject.toml")
            if os.name == "nt":
                site = ".venv/Lib/site-packages"
                interpreter = ".venv/Scripts/python.exe"
            else:
                site = f".venv/lib/python{sys.version_info.major}.{sys.version_info.minor}/site-packages"
                interpreter = ".venv/bin/python"
            files = {
                ".venv/pyvenv.cfg": "home = synthetic-runtime\ninclude-system-site-packages = false\n",
                interpreter: b"synthetic interpreter placeholder\n",
                f"{site}/sample_pkg/__init__.py": "VALUE = 1\n",
                f"{site}/sample_pkg-1.0.dist-info/METADATA": "Name: sample-pkg\nVersion: 1.0\n",
            }
            for path, content in files.items():
                fixture.write(path, content)
            _add_record(fixture, site, {path.removeprefix(site + "/"): content for path, content in files.items() if path.startswith(site + "/")}, "sample_pkg-1.0.dist-info")
            fixture.write(f"{site}/sample_pkg/__init__.py", "VALUE = 2\n")
            item = next(entry for entry in scan(fixture.root).items if entry.path == ".venv")
            self.assertEqual("BLOCKED", item.decision)
            self.assertIn("integrity differs from RECORD", item.reason)
            self.assertEqual([], make_plan(fixture.root)["candidates"])
        finally:
            fixture.close()



if __name__ == "__main__":
    unittest.main()
