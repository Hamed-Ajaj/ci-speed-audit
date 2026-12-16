# Stack notes: timings, sharding and shared setup

For each stack: how to get per-file timings `ci_timings.py` can read, how to
shard, and where expensive setup can be shared.

## Contents
- Vitest
- Jest
- pytest
- Go
- Playwright
- JUnit XML (Java, .NET, RSpec and others)

## Vitest

- **Timings:** the default reporter prints `✓ file (N tests) 1234ms` per file,
  which `ci_timings.py` reads straight from the CI log. Most precise:
  `--reporter=default --reporter=json --outputFile=report.json`.
- **Shard:** `vitest run --shard=i/N`. To merge results, use
  `--reporter=blob` per shard, then `vitest --merge-reports`.
- **Workers:** `--maxWorkers`. Keep it at or below the runner's vCPUs.
- **Shared setup:**
  - `globalSetup` runs once per run. Pass values to tests with
    `provide` / `inject`.
  - `setupFiles` run before every test file.
  - With the default `isolate: true`, modules are re-evaluated for every test
    file. A "global" cache at module level is therefore per file, not per
    worker, and an expensive boot in a shared helper is paid once per file.
    Put the expensive part in `globalSetup` or in a cache on disk that a
    worker can reuse across files.
  - `isolate: false` shares module state across files but can leak state
    between tests. Use it only if the suite is clean.
- **Leaks:** close per-test resources in `afterEach`, or register cleanup
  inside the shared helper with `onTestFinished` so no test file can forget.

## Jest

- **Timings:** Jest prints a file time only for slow files. Use
  `--json --outputFile=report.json`, whose `testResults[].startTime/endTime`
  `ci_timings.py` reads.
- **Shard:** `--shard=i/N` (Jest 28+).
- **Workers:** `--maxWorkers`. `--runInBand` is serial.
- **Shared setup:** `globalSetup` / `globalTeardown` run once per run. Each
  test file gets a fresh module registry, so module-level caches are per
  file.

## pytest

- **Timings:** `pytest --durations=0 --durations-min=0` lists setup, call and
  teardown per test. `ci_timings.py` sums them per file and shows the setup
  share, which directly answers "is it fixtures or tests?".
  `--junitxml=report.xml` also works.
- **Parallel:** `pytest-xdist` (`-n auto`).
- **Shard:** `pytest-split`. First record durations with `--store-durations`,
  then run `--splits N --group i` per job; it balances by measured time.
- **Shared setup:**
  - Widen fixture scope (`session`, `module`) for expensive read-only setup.
  - For databases, use one schema per session plus a transaction rolled back
    per test (e.g. pytest-django `--reuse-db`).
  - Under xdist, a `session` fixture runs once per worker. For once per run,
    use the file-lock pattern from the xdist docs.

## Go

- **Timings:** `go test ./...` prints `ok pkg 1.234s` per package.
  `go test -json ./...` gives `Elapsed` per package. Cached packages show
  `(cached)` and are skipped. Use `-count=1` to measure real time.
- **Parallel:** packages run in parallel up to `-p` (default GOMAXPROCS).
  Tests within a package run in parallel only with `t.Parallel()`.
- **Shard:** split `go list ./...` across jobs. Use
  `shard_sim.py timings.json --shards N --show` to get a balanced package
  list per job.
- **Shared setup:** `TestMain(m *testing.M)` runs once per package. Release
  resources with `t.Cleanup`.

## Playwright

- **Timings:** `ci_timings.py` does not parse Playwright output. Use the
  HTML or JSON report durations, or `--reporter=junit` and feed the XML to
  `ci_timings.py`.
- **Shard:** `--shard=i/N`. Use `--reporter=blob` per shard, then
  `npx playwright merge-reports`.
- **Shared setup:** log in once in a setup project, save `storageState`, and
  reuse it.

## JUnit XML (Java, .NET, RSpec and others)

Most runners and CI plugins can write JUnit XML (Maven Surefire, Gradle,
`dotnet test --logger junit`, `rspec_junit_formatter`, `pytest --junitxml`).
`ci_timings.py report.xml` groups the `testcase` times by the `file`
attribute, or by `classname` when `file` is missing.
