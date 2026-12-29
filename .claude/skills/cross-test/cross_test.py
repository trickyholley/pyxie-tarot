#!/usr/bin/env python3
"""Runs this branch's changed tests against the base branch's source, to show the new ones fail there.

Usage: python3 .claude/skills/cross-test/cross_test.py [base-ref]   (default: origin/main)

Uncommitted and untracked changes are included. The working tree is never modified: the old source lives in a
temporary git worktree, removed on exit.
"""

import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ElementTree
from pathlib import Path

SUITES = {
    "backend": {
        "support": re.compile(r"^backend/tests/"),
        "test": re.compile(r"^backend/tests/(.*/)?test_[^/]+\.py$"),
        "command": ["uv", "run", "pytest", "-q", "--continue-on-collection-errors", "--junitxml={report}"],
    },
    "frontend": {
        "support": re.compile(
            r"^frontend/((apps|packages)/[^/]+/tests/|vitest\.setup\.ts$|packages/providers/src/testUtils\.ts$)"
        ),
        "test": re.compile(r"^frontend/(apps|packages)/[^/]+/tests/.*\.test\.tsx?$"),
        "command": ["pnpm", "exec", "vitest", "run", "--reporter=junit", "--outputFile={report}"],
    },
}


def git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def changed_files(root: Path, base: str) -> list[str]:
    tracked = git("diff", "--name-only", "--no-renames", base, cwd=root)
    untracked = git("ls-files", "--others", "--exclude-standard", cwd=root)
    return sorted({*tracked.splitlines(), *untracked.splitlines()})


def failure_reason(problem: ElementTree.Element | None) -> str:
    if problem is None:
        return ""
    message, text = (problem.get("message") or "").strip(), (problem.text or "").strip()
    if message == "collection failure" and text:
        return text.splitlines()[-1].removeprefix("E").strip()
    return (message or text).split("\n")[0]


def run_tests(tree: Path, suite: str, files: list[str], report: Path) -> dict[str, tuple[str, str]]:
    """Maps each test's id to (outcome, short failure reason)."""
    present = [file.removeprefix(f"{suite}/") for file in files if (tree / file).exists()]
    if not present:
        return {}
    command = [part.format(report=report) for part in SUITES[suite]["command"]]
    result = subprocess.run([*command, *present], cwd=tree / suite, capture_output=True, text=True)
    if not report.exists():
        sys.exit(f"{suite} tests produced no report in {tree}:\n{result.stdout[-2000:]}{result.stderr[-2000:]}")

    outcomes = {}
    for case in ElementTree.parse(report).iter("testcase"):
        problem = next((child for child in case if child.tag in ("failure", "error", "skipped")), None)
        outcome = "passed" if problem is None else "skipped" if problem.tag == "skipped" else "failed"
        outcomes[f"{case.get('classname')} > {case.get('name')}"] = (outcome, failure_reason(problem)[:160])
    return outcomes


def prepare_old_tree(root: Path, old: Path, suites: list[str]) -> None:
    if "backend" in suites and (root / "backend/.env").exists():
        # Without it every DB-backed test skips. Linked, not copied, so no second copy of the secrets exists.
        (old / "backend/.env").symlink_to(root / "backend/.env")
    if "frontend" in suites:
        install = ["pnpm", "install", "--frozen-lockfile", "--prefer-offline"]
        subprocess.run(install, cwd=old / "frontend", check=True, capture_output=True)


def overlay_tests(root: Path, old: Path, files: list[str]) -> None:
    for file in files:
        if (root / file).exists():
            (old / file).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / file, old / file)
        else:
            (old / file).unlink(missing_ok=True)


def print_group(title: str, lines: list[str]) -> None:
    if lines:
        print(f"\n{title} ({len(lines)})", *(f"  {line}" for line in lines), sep="\n")


def cross_test(root: Path, old: Path, reports: Path, suite: str, changed: list[str]) -> bool:
    """Prints one suite's result; True when every new test passes here and fails on the old source."""
    support = [file for file in changed if SUITES[suite]["support"].search(file)]
    tests = [file for file in support if SUITES[suite]["test"].search(file)]

    before = run_tests(old, suite, tests, reports / f"{suite}-before.xml")
    overlay_tests(root, old, support)
    on_old = run_tests(old, suite, tests, reports / f"{suite}-old.xml")
    on_new = run_tests(root, suite, tests, reports / f"{suite}-new.xml")

    new_ids = [test_id for test_id in on_new if test_id not in before]
    groups: dict[str, list[str]] = {"failed": [], "passed": [], "skipped": [], "missing": []}
    for test_id in new_ids:
        outcome, message = on_old.get(test_id, ("missing", ""))
        groups[outcome].append(f"{test_id}  [{message}]" if message else test_id)
    broken = [f"{test_id}  [{message}]" for test_id, (outcome, message) in on_new.items() if outcome != "passed"]
    load_errors = [f"{test_id}  [{on_old[test_id][1]}]" for test_id in on_old if test_id not in on_new]

    unchanged_result = [
        test_id for test_id in on_new if test_id in before and on_old.get(test_id, ("missing", ""))[0] == "passed"
    ]

    print(f"\n=== {suite}: {len(new_ids)} new tests in {len(tests)} changed files ===")
    print_group("OK - fails on old code", groups["failed"])
    print_group("OK, WEAK - file does not load on old code", groups["missing"])
    print_group("  load errors", load_errors)
    print_group("CHECK - passes on old code", groups["passed"])
    print_group("CHECK - skipped, proves nothing", groups["skipped"])
    print_group("BROKEN - does not pass on this branch", broken)
    print_group("INFO - existing tests that still pass on old code, edited or not", unchanged_result)
    if not new_ids:
        print("\nCHECK - no new tests, so nothing was proven")
    return bool(new_ids) and not (groups["passed"] or groups["skipped"] or broken)


def main() -> None:
    root = Path(git("rev-parse", "--show-toplevel"))
    base = git("merge-base", sys.argv[1] if len(sys.argv) > 1 else "origin/main", "HEAD", cwd=root)
    changed = changed_files(root, base)
    suites = [name for name, suite in SUITES.items() if any(suite["test"].search(file) for file in changed)]
    if not suites:
        sys.exit("No changed backend or frontend unit test files.")

    print(f"Old code: {git('log', '-1', '--format=%h %s', base, cwd=root)}")
    with tempfile.TemporaryDirectory(prefix="cross-test-") as temporary:
        old, reports = Path(temporary) / "old", Path(temporary)
        git("worktree", "add", "--detach", str(old), base, cwd=root)
        try:
            prepare_old_tree(root, old, suites)
            results = [cross_test(root, old, reports, suite, changed) for suite in suites]
        finally:
            git("worktree", "remove", "--force", str(old), cwd=root)
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()
