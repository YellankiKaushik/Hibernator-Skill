from __future__ import annotations

import sys
from typing import TextIO

from .errors import ApplyRefused


def confirm_exact_plan(plan: dict, input_fn=input, output: TextIO | None = None) -> None:
    """Request a direct typed confirmation in a trusted interactive terminal."""
    output = output or sys.stdout
    if not sys.stdin.isatty():
        raise ApplyRefused("Apply requires a human-operated interactive terminal; no TTY approval is available.")
    print(f"Project root: {plan['root']}", file=output)
    print(f"Plan digest: {plan['digest']}", file=output)
    print(f"Candidates: {len(plan['candidates'])}; estimated logical bytes: {plan['estimated_logical_bytes']}", file=output)
    print("Permanent deletion is unavailable in Hibernator; use the reversible staging workflow.", file=output)
    for item in plan["candidates"]:
        print(f"  {item['path']} ({item['logical_bytes']} bytes) - {item['reason']}", file=output)
        for warning in item.get("warnings", []):
            print(f"    Review: {warning}", file=output)
    review_items = plan.get("review_items", [])
    print(f"Protected, blocked, and review items: {len(review_items)}", file=output)
    for item in review_items:
        print(f"  {item['decision']:<12} {item['path']} ({item['logical_bytes']} bytes) - {item['reason']}", file=output)
    expected = f"DELETE {plan['digest']}"
    print(f"Type {expected} to approve this exact plan: ", end="", file=output, flush=True)
    try:
        response = input_fn()
    except EOFError as exc:
        raise ApplyRefused("Approval input ended before exact confirmation; no files were changed.") from exc
    if response.strip() != expected:
        raise ApplyRefused("Approval was not an exact match; no files were changed.")


def confirm_exact_stage(plan: dict, input_fn=input, output: TextIO | None = None) -> str:
    """Request direct terminal approval for this exact reversible move plan."""
    output = output or sys.stdout
    if not sys.stdin.isatty():
        raise ApplyRefused("Staging requires an owner-operated interactive terminal; no TTY approval is available.")
    print(f"Project root: {plan['root']}", file=output)
    print(f"Plan fingerprint: {plan['digest']}", file=output)
    print(f"Exact candidates: {len(plan['candidates'])}; estimated logical bytes: {plan['estimated_logical_bytes']}", file=output)
    print("Approved candidates will be moved to HIBERNATOR_REVIEW/<run-id> with their relative paths preserved.", file=output)
    print("Staging is reversible and reclaims 0 bytes. Hibernator never deletes staged content.", file=output)
    for item in plan["candidates"]:
        print(f"  {item['path']} ({item['logical_bytes']} bytes) - {item['reason']}", file=output)
        for warning in item.get("warnings", []):
            print(f"    Review: {warning}", file=output)
    expected = f"STAGE {plan['digest']}"
    print(f"Type {expected} to approve these exact moves: ", end="", file=output, flush=True)
    try:
        response = input_fn()
    except EOFError as exc:
        raise ApplyRefused("Approval input ended before exact confirmation; nothing was moved.") from exc
    if response.strip() != expected:
        raise ApplyRefused("Approval was not an exact match; nothing was moved.")
    return plan["digest"]
