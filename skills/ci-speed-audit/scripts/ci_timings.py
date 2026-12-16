#!/usr/bin/env python3
"""Per-test-file timings from a CI log or a test runner's JSON report.

Reads any mix of:
  - raw CI logs (GitHub Actions `gh run view --log`, GitLab, local output)
    with Vitest, Jest, pytest --durations, or `go test` lines
  - Vitest / Jest JSON reports (--reporter=json / --json), which carry
    testResults[].name + startTime + endTime
  - `go test -json` output
  - JUnit XML reports (Java, .NET, RSpec, pytest --junitxml, most CI tools);
    grouped by the testcase `file` attribute, else by `classname`

Prints files sorted slowest first with share of total time, so the few files
that own most of the time are obvious. Use --json to feed shard_sim.py.

  python3 ci_timings.py run.log
  python3 ci_timings.py report.json --top 30
  python3 ci_timings.py run.log --json > timings.json

Stdlib only. Read-only.
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ElementTree
from collections import defaultdict

ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")

# Vitest: " ✓ src/a.test.ts (12 tests) 345ms", " ❯ src/b.test.ts (3 tests | 1 failed) 1.2s"
VITEST = re.compile(
    r"[✓✔❯×✗↓]\s+(?:\|[^|]+\|\s+)?(?P<file>\S+\.\w+)\s+\(\d+ tests?[^)]*\)\s+"
    r"(?P<num>\d+(?:\.\d+)?)\s*(?P<unit>ms|s)\b"
)
# Jest: "PASS src/a.test.js (5.123 s)" - Jest prints a time only for slow files.
JEST = re.compile(r"\b(?:PASS|FAIL)\s+(?P<file>\S+)\s+\((?P<num>\d+(?:\.\d+)?)\s*(?P<unit>ms|s)\)")
# pytest --durations=0: "0.52s call     tests/test_a.py::test_x"
PYTEST = re.compile(r"(?P<num>\d+(?:\.\d+)?)s\s+(?P<phase>setup|call|teardown)\s+(?P<file>[^:\s]+)::")
# go test: "ok  	example.com/pkg	1.234s"
GOTEST = re.compile(r"^(?:ok|FAIL)\s+(?P<file>\S+)\s+(?P<num>\d+(?:\.\d+)?)s\b")


def seconds(num, unit):
    value = float(num)
    return value / 1000 if unit == "ms" else value


def parse_json_report(data):
    """Vitest/Jest JSON report -> {file: seconds}."""
    totals = {}
    for result in data.get("testResults", []):
        start, end = result.get("startTime"), result.get("endTime")
        name = result.get("name") or result.get("testFilePath")
        if name and start is not None and end is not None:
            totals[name] = totals.get(name, 0.0) + (end - start) / 1000
    return totals


def parse_junit(root):
    """JUnit XML -> {file or class: seconds}."""
    totals = defaultdict(float)
    for case in root.iter("testcase"):
        key = case.get("file") or case.get("classname") or "unknown"
        try:
            totals[key] += float(case.get("time") or 0)
        except ValueError:
            pass
    return dict(totals)


def parse_lines(lines):
    """Text log -> ({file: seconds}, {file: setup_seconds} for pytest)."""
    totals = defaultdict(float)
    setup = defaultdict(float)
    go_json = defaultdict(float)
    for raw in lines:
        line = ANSI.sub("", raw.rstrip("\n"))
        stripped = line.strip()
        if stripped.startswith("{") and '"Action"' in stripped:
            try:
                event = json.loads(stripped)
            except ValueError:
                event = None
            # go test -json: package-level pass/fail events carry Elapsed and no Test.
            if event and event.get("Action") in ("pass", "fail") and not event.get("Test") and "Elapsed" in event:
                go_json[event["Package"]] = float(event["Elapsed"])
            continue
        match = PYTEST.search(line)
        if match:
            value = float(match["num"])
            totals[match["file"]] += value
            setup[match["file"]] += value if match["phase"] == "setup" else 0.0
            continue
        for pattern in (VITEST, JEST):
            match = pattern.search(line)
            if match:
                totals[match["file"]] += seconds(match["num"], match["unit"])
                break
        else:
            # go lines may sit behind a CI prefix ("job\tstep\t2026-..Z ok ...").
            tail = re.sub(r"^.*?\d{4}-\d\d-\d\dT[\d:.]+Z\s+", "", line)
            match = GOTEST.search(tail.lstrip())
            if match:
                totals[match["file"]] += float(match["num"])
    for package, elapsed in go_json.items():
        totals[package] = elapsed
    return dict(totals), dict(setup)


def load(paths):
    totals, setup = defaultdict(float), defaultdict(float)
    for path in paths:
        with (sys.stdin if path == "-" else open(path, encoding="utf-8", errors="replace")) as handle:
            text = handle.read()
        try:
            data = json.loads(text)
        except ValueError:
            data = None
        junit_root = None
        if data is None and text.lstrip().startswith("<"):
            try:
                junit_root = ElementTree.fromstring(text)
            except ElementTree.ParseError:
                junit_root = None
        if isinstance(data, dict) and "testResults" in data:
            file_totals, file_setup = parse_json_report(data), {}
        elif junit_root is not None:
            file_totals, file_setup = parse_junit(junit_root), {}
        else:
            file_totals, file_setup = parse_lines(text.splitlines())
        for name, value in file_totals.items():
            totals[name] += value
        for name, value in file_setup.items():
            setup[name] += value
    return dict(totals), dict(setup)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("inputs", nargs="+", help="log or JSON report files, '-' for stdin")
    parser.add_argument("--top", type=int, default=20, help="rows to print (default 20)")
    parser.add_argument("--json", action="store_true", help="print {file: seconds} JSON for shard_sim.py")
    args = parser.parse_args(argv)

    totals, setup = load(args.inputs)
    if not totals:
        print("No per-file timings found. Run the tests with a verbose or JSON reporter "
              "(see references/stacks.md) and pass that log or report.", file=sys.stderr)
        return 1
    if args.json:
        json.dump(dict(sorted(totals.items(), key=lambda item: -item[1])), sys.stdout, indent=1)
        print()
        return 0

    grand_total = sum(totals.values())
    ranked = sorted(totals.items(), key=lambda item: -item[1])
    print(f"{len(ranked)} files, {grand_total:.1f}s summed test time (sum across workers, not wall time)\n")
    print(f"{'seconds':>9} {'share':>6} {'cum':>6}" + (f" {'setup':>6}" if setup else "") + "  file")
    cumulative = 0.0
    for name, value in ranked[: args.top]:
        cumulative += value
        row = f"{value:9.2f} {value / grand_total:6.1%} {cumulative / grand_total:6.1%}"
        if setup:
            row += f" {setup[name] / value:6.0%}" if name in setup and value else f" {'-':>6}"
        print(f"{row}  {name}")
    if len(ranked) > args.top:
        print(f"... {len(ranked) - args.top} more files")
    # Pareto line: how few files hold half the time.
    running, count = 0.0, 0
    for _, value in ranked:
        running += value
        count += 1
        if running >= grand_total / 2:
            break
    print(f"\n{count} of {len(ranked)} files ({count / len(ranked):.0%}) account for half the test time.")
    if setup:
        pytest_total = sum(totals[name] for name in setup)
        print(f"Fixture setup is {sum(setup.values()) / pytest_total:.0%} of time in files that report setup (pytest).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
