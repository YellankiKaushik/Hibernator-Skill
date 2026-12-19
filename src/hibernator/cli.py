from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
import sysconfig
from pathlib import Path

from . import RULE_PACK_VERSION, __version__
from .approval import confirm_exact_stage
from .cleaner import apply_production
from .discovery import scan
from .errors import ApplyRefused, HibernatorError, InvalidPlan
from .plans import load_plan, make_plan, save_plan, validate_current
from .reports import load_report, load_report_file, render_report, report_directory, write_scan_report
from .restore import restore_preview
from .retirement import PairWriteError, retire, verify as verify_retirement
from .retirement_reports import load_retirement_report, render_retirement
from .rules import RULES
from .staging import load_manifest, stage_plan, transaction_status, undo_transaction, verify_transaction


EXIT = {"ok": 0, "input": 2, "incomplete": 3, "plan": 4, "approval": 5, "partial": 6, "critical": 7, "internal": 8}


def _add_format(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--format", choices=("text", "json"), default="text")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hibernator", description="Inspect projects and reversibly stage approved regenerable artifacts.")
    parser.add_argument("--version", action="version", version=f"Hibernator {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    retire_cmd = commands.add_parser("retire", help="Create read-only retirement reports")
    retire_cmd.add_argument("--project", required=True, metavar="PATH")
    retire_cmd.add_argument("--output", metavar="DIRECTORY", help="Private directory outside the project")
    retire_cmd.add_argument("--deep", action="store_true", help="Hash eligible file contents")
    retire_cmd.add_argument("--min-size-mib", default="0", metavar="N")
    retire_cmd.add_argument("--exclude", action="append", default=[], metavar="RELATIVE_PATH")
    retire_cmd.add_argument("--show-paths", action="store_true", help="Display local absolute paths")
    _add_format(retire_cmd)

    scan_cmd = commands.add_parser("scan", help="Read-only project inventory and classification")
    scan_cmd.add_argument("--project", required=True, metavar="PATH")
    scan_cmd.add_argument("--save-report", action="store_true")
    scan_cmd.add_argument("--show-paths", action="store_true", help="Include absolute project paths in local output")
    _add_format(scan_cmd)

    plan_cmd = commands.add_parser("plan", help="Create an immutable plan for reversible staging")
    plan_cmd.add_argument("--project", required=True, metavar="PATH")
    plan_cmd.add_argument("--exclude", action="append", default=[], metavar="RELATIVE_PATH")
    plan_cmd.add_argument("--output", type=Path)
    _add_format(plan_cmd)

    stage_cmd = commands.add_parser("stage", help="Move an exactly approved plan into HIBERNATOR_REVIEW")
    stage_cmd.add_argument("--plan", "--report", dest="plan", required=True, type=Path, help="Saved plan from hibernator plan")
    _add_format(stage_cmd)

    status_cmd = commands.add_parser("status", help="Show saved staging transactions for one project")
    status_cmd.add_argument("--project", required=True, metavar="PATH")
    _add_format(status_cmd)

    undo_cmd = commands.add_parser("undo", help="Restore staged files without overwriting existing paths")
    undo_cmd.add_argument("--report", required=True, type=Path, help="Private transaction manifest")
    _add_format(undo_cmd)

    verify_cmd = commands.add_parser("verify", help="Verify a staging transaction or read-only retirement report")
    verify_cmd.add_argument("--report", required=True, type=Path, metavar="FILE")
    _add_format(verify_cmd)

    apply_cmd = commands.add_parser("apply", help="Refuse permanent deletion; use reversible staging instead")
    apply_cmd.add_argument("--plan", required=True, type=Path)
    _add_format(apply_cmd)

    report_cmd = commands.add_parser("report", help="Display a saved scan or retirement report")
    report_source = report_cmd.add_mutually_exclusive_group(required=True)
    report_source.add_argument("--id", help="Load a scan report from the local report store")
    report_source.add_argument("--file", type=Path, help="Load a scan report JSON file")
    report_source.add_argument("--retirement-file", type=Path, help="Read a private retirement report")
    _add_format(report_cmd)

    restore_cmd = commands.add_parser("restore", help="Show non-mutating dependency reconstruction guidance")
    restore_cmd.add_argument("--project", required=True, metavar="PATH")
    restore_cmd.add_argument("--dry-run", action="store_true", required=True)
    restore_cmd.add_argument("--show-paths", action="store_true", help="Include the absolute project path in local output")
    _add_format(restore_cmd)

    doctor_cmd = commands.add_parser("doctor", help="Check local runtime capabilities")
    _add_format(doctor_cmd)
    rules_cmd = commands.add_parser("rules", help="Inspect the versioned artifact rules")
    rules_sub = rules_cmd.add_subparsers(dest="rules_command", required=True)
    list_cmd = rules_sub.add_parser("list", help="List artifact recognition rules")
    _add_format(list_cmd)
    return parser


def _print_json(value) -> None:
    print(json.dumps(value, indent=2, ensure_ascii=True))


def _progress(message: str) -> None:
    print(f"Hibernator: {message}", file=sys.stderr, flush=True)


def _print_retirement_summary(summary: dict) -> None:
    print(f"{summary['status']} · {summary['mode']} · {summary['report_id']}")
    totals = summary["totals"]
    print(f"Observed {totals['observed_logical_bytes']:,} logical bytes. "
          f"Offered {totals['offered_logical_bytes']:,} logical bytes across {totals['offered_count']} paths.")
    print(f"Preserved {totals['review_count']} review and {totals['blocked_count']} blocked items.")
    for item in summary["candidates"]:
        print(f"  {json.dumps(item['path'], ensure_ascii=True)} · {item['logical_bytes']:,} bytes")
    for reason in summary["incomplete_reasons"]:
        print(f"Incomplete: {reason}")
    if "root" in summary:
        print(f"Project {json.dumps(summary['root'], ensure_ascii=True)}")
    print(f"Reports in {json.dumps(summary['report_store'], ensure_ascii=True)}")
    for kind, path in summary["reports"].items():
        print(f"  {kind} {json.dumps(path, ensure_ascii=True)}")
    print(summary["message"])


def _render_scan(report: dict) -> str:
    lines = [f"Project: {report['root']}", f"Technologies: {', '.join(report['technologies']) or 'not detected'}",
             f"Total logical size: {report['total_logical_bytes']} bytes", "", "CLASSIFICATION"]
    for item in report["items"]:
        size = f"{item['logical_bytes']} bytes" if item["logical_bytes"] else "size unavailable/zero"
        rule = f" | {item['rule_id']}" if item["rule_id"] else ""
        lines.append(f"{item['decision']:<12} {item['path']} | {item['category']} | {size}{rule}")
        lines.append(f"  {item['reason']}")
        for warning in item.get("warnings", []):
            lines.append(f"  Review: {warning}")
        if item["decision"] == "REGENERABLE":
            lines.append(f"  Restore: {item['restore_hint']}")
    lines.extend(report.get("errors", []))
    lines.append("No files were changed by this scan.")
    return "\n".join(lines)


def _default_plan_path(plan: dict) -> Path:
    directory = report_directory()
    root = Path(plan["root"]).resolve(strict=True)
    try:
        directory.resolve(strict=False).relative_to(root)
    except ValueError:
        pass
    else:
        directory = root.parent / ".hibernator-state" / "plans"
    return directory / f"plan-{plan['plan_id']}.json"


def _verify(path: Path, output_format: str) -> tuple[dict, bool]:
    """Dispatch safely between the versioned staging journal and legacy retirement reports."""
    try:
        load_manifest(path)
    except InvalidPlan:
        value = load_retirement_report(path)
        result = verify_retirement(path)
        return result, True
    return verify_transaction(path, progress=_progress), False


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    output_format = getattr(args, "format", "text")
    try:
        if args.command == "retire":
            summary = retire(args.project, output=args.output, deep=args.deep, minimum=args.min_size_mib,
                             excludes=args.exclude, show_paths=args.show_paths, progress=_progress)
            if output_format == "json":
                _print_json(summary)
            else:
                _print_retirement_summary(summary)
            return EXIT["incomplete"] if summary["status"] == "INCOMPLETE" else EXIT["ok"]

        if args.command == "scan":
            value = scan(args.project, progress=_progress).to_dict()
            if args.save_report:
                value["saved_report"] = str(write_scan_report(args.project, value))
            if not args.show_paths:
                value["root"] = "."
                value["git_root"] = "."
                value["root_redacted"] = True
            if output_format == "json":
                _print_json(value)
            else:
                print(_render_scan(value))
                if args.save_report:
                    print(f"Saved report: {value['saved_report']}")
            return EXIT["incomplete"] if value["errors"] else EXIT["ok"]

        if args.command == "plan":
            value = make_plan(args.project, args.exclude, progress=_progress)
            target = args.output or _default_plan_path(value)
            save_plan(value, target)
            display = {**value, "saved_plan": str(target)}
            if output_format == "json":
                _print_json(display)
            else:
                print(f"Project root: {value['root']}\nPlan digest: {value['digest']}")
                print(f"Eligible candidates: {len(value['candidates'])}; estimated logical bytes: {value['estimated_logical_bytes']}")
                for candidate in value["candidates"]:
                    print(f"  {candidate['path']} ({candidate['logical_bytes']} bytes) - {candidate['reason']}")
                    for warning in candidate.get("warnings", []):
                        print(f"    Review: {warning}")
                print(f"Saved plan: {target}")
                print("Review the entire list. Staging requires direct terminal approval and never deletes files.")
            return EXIT["ok"]

        if args.command == "stage":
            plan = load_plan(args.plan)
            if not plan["candidates"]:
                raise ApplyRefused("The saved plan has no staging candidates.")
            _progress("Revalidating the saved plan against the current project before approval.")
            validate_current(plan, progress=_progress)
            approval = confirm_exact_stage(plan, input_fn=input, output=sys.stderr if output_format == "json" else sys.stdout)
            value = stage_plan(plan, approved_digest=approval, progress=_progress)
            if output_format == "json":
                _print_json(value)
            else:
                print(f"Staging status: {value['state']}\nReview folder: {value.get('run_path', 'not created')}")
                print(f"Staged logical bytes: {value.get('staged_logical_bytes', 0)}\nBytes reclaimed by staging: 0")
                print(f"Private recovery record: {value['manifest_path']}")
                if value.get("error"):
                    print(f"Transaction note: {value['error']}")
                if value["state"] == "STAGED":
                    print("Inspect the folder manually. Use hibernator verify --report <manifest> to verify, or hibernator undo --report <manifest> to restore.")
                    print("Hibernator will not delete the staged contents.")
            return EXIT["partial"] if value["state"] in {"PARTIAL", "ROLLING_BACK", "ROLLED_BACK"} else EXIT["ok"]

        if args.command == "status":
            value = transaction_status(args.project)
            if output_format == "json":
                _print_json(value)
            else:
                print(f"Project: {value['project']}")
                if not value["transactions"]:
                    print("No Hibernator staging transactions found.")
                for transaction in value["transactions"]:
                    print(f"{transaction['run_id']}  {transaction['state']}  {transaction.get('staged_logical_bytes', 0)} staged bytes  {transaction.get('manifest_path', '')}")
            return EXIT["ok"]

        if args.command == "verify":
            value, retirement = _verify(args.report, output_format)
            if output_format == "json":
                _print_json(value)
            elif retirement:
                for item in value["observations"]:
                    print(f"{item['observation']} {json.dumps(item['path'], ensure_ascii=True)}")
                print("Git index/HEAD metadata changed." if value["git_metadata_changed"] else "Git index/HEAD metadata matches.")
                print(value["limitations"])
                print(value["message"])
            else:
                print(f"Transaction: {value['run_id']}\nStatus: {value['state']}\nStaged logical bytes: {value['staged_logical_bytes']}\nBytes reclaimed: 0")
                for item in value["candidates"]:
                    print(f"  {item['status']:<18} {item['path']} - {item['reason']}")
            if retirement:
                return EXIT["incomplete"] if any(item["observation"] == "UNKNOWN" for item in value["observations"]) else EXIT["ok"]
            return EXIT["ok"] if value["state"] != "NEEDS_REVIEW" else EXIT["partial"]

        if args.command == "undo":
            value = undo_transaction(args.report, progress=_progress)
            if output_format == "json":
                _print_json(value)
            else:
                print(f"Undo status: {value['state']}\nTransaction: {value['run_id']}")
                for item in value["candidates"]:
                    print(f"  {item['status']:<18} {item['path']}")
                if value.get("warning"):
                    print(f"Warning: {value['warning']}")
            return EXIT["partial"] if value["state"] == "NEEDS_REVIEW" else EXIT["ok"]

        if args.command == "apply":
            try:
                apply_production({}, interactive=False)
            except ApplyRefused as exc:
                if output_format == "json":
                    _print_json({"status": "APPLY_UNSUPPORTED", "message": str(exc), "removed_logical_bytes": 0})
                else:
                    print(str(exc), file=sys.stderr)
                return EXIT["approval"]

        if args.command == "report":
            if args.retirement_file:
                value = load_retirement_report(args.retirement_file)
                if output_format == "json":
                    _print_json({key: item for key, item in value.items() if key not in {"root", "root_stamp"}})
                else:
                    print(render_retirement(value))
                return EXIT["ok"]
            try:
                value = load_report(args.id) if args.id else load_report_file(args.file)
            except (OSError, json.JSONDecodeError, ValueError) as exc:
                raise InvalidPlan(f"Cannot read report: {exc}") from exc
            if output_format == "json":
                _print_json(value)
            else:
                print(render_report(value))
            return EXIT["ok"]

        if args.command == "restore":
            value = restore_preview(args.project)
            if not args.show_paths:
                value["root"] = "."
                value["root_redacted"] = True
            if output_format == "json":
                _print_json(value)
            else:
                print(f"Restore status: {value['status']}\nProject: {value['root']}\n")
                for command in value["commands"]:
                    print(f"  {command}")
                for warning in value["warnings"]:
                    print(f"Warning: {warning}")
            return EXIT["ok"] if value["commands"] else EXIT["incomplete"]

        if args.command == "doctor":
            scripts = Path(sysconfig.get_path("scripts"))
            console_script = scripts / ("hibernator.exe" if sys.platform == "win32" else "hibernator")
            value = {
                "version": __version__, "python": platform.python_version(), "minimum_python": "3.10",
                "python_executable": sys.executable, "package_path": str(Path(__file__).resolve().parent),
                "console_script": str(console_script), "console_script_installed": console_script.is_file(),
                "git_available": shutil.which("git") is not None, "platform": platform.platform(),
                "permanent_deletion": "unavailable by product policy", "actual_bytes_reclaimed_by_staging": 0,
                "reports_directory": str(report_directory()),
            }
            if output_format == "json":
                _print_json(value)
            else:
                for key, item in value.items():
                    print(f"{key.replace('_', ' ').title()}: {item}")
            return EXIT["ok"] if value["git_available"] else EXIT["input"]

        if args.command == "rules":
            value = {"rule_pack_version": RULE_PACK_VERSION, "rules": RULES}
            if output_format == "json":
                _print_json(value)
            else:
                print(f"Rule pack {RULE_PACK_VERSION}")
                for rule in RULES:
                    required = f"; required={', '.join(rule['requires'])}" if rule.get("requires") else ""
                    print(f"{rule['id']}: {rule['kind']} paths={', '.join(rule['paths'])}{required}; any-context={', '.join(rule['context'])}")
            return EXIT["ok"]

    except KeyboardInterrupt:
        print("Hibernator interrupted.", file=sys.stderr)
        if output_format == "json":
            _print_json({"status": "INCOMPLETE", "code": "INTERRUPTED"})
        return 130
    except PairWriteError as exc:
        if output_format == "json":
            _print_json({"status": "INCOMPLETE", "code": "REPORT_PAIR_WRITE_FAILED", "report_id": exc.report_id,
                         "message": str(exc), "cause": exc.diagnostic})
        else:
            print(str(exc), file=sys.stderr)
        return EXIT["internal"]
    except ApplyRefused as exc:
        if output_format == "json":
            _print_json({"error": str(exc), "code": "APPLY_REFUSED"})
        else:
            print(f"Operation refused: {exc}", file=sys.stderr)
        return EXIT["approval"]
    except InvalidPlan as exc:
        if output_format == "json":
            _print_json({"error": str(exc), "code": "INVALID_PLAN"})
        else:
            print(f"Invalid plan/report: {exc}", file=sys.stderr)
        return EXIT["plan"]
    except HibernatorError as exc:
        if output_format == "json":
            _print_json({"error": str(exc), "code": getattr(exc, "code", "HIBERNATOR_ERROR"),
                         **({"status": "FAILED"} if args.command == "retire" else {})})
        else:
            print(f"Hibernator: {exc}", file=sys.stderr)
        return EXIT["input"]
    except OSError as exc:
        message = "Local inspection encountered an unexpected I/O error." if args.command in {"retire", "verify"} else str(exc)
        if output_format == "json":
            _print_json({"error": message, "code": "IO_ERROR",
                         **({"status": "FAILED"} if args.command == "retire" else {})})
        else:
            print(f"I/O error: {message}", file=sys.stderr)
        return EXIT["internal"]
    return EXIT["internal"]


if __name__ == "__main__":
    raise SystemExit(main())
