---
name: ci-speed-audit
description: Find out why a CI pipeline or test suite is slow and make it faster, measured from real CI runs instead of guessed. Pulls per-step and per-test-file timings from CI logs, separates fixed setup cost from test bodies, checks runner CPU/memory, simulates test sharding before changing config, and verifies the gain over several CI runs. Use this whenever someone says their CI, pipeline, build, GitHub Actions, GitLab CI or test suite is slow, takes too long, times out, got slower over time, or costs too many CI minutes; when they want to shard or parallelize tests; when a runner dies mid-test ("received a shutdown signal", OOM); or when they ask how to speed up PR checks or deploys. Works with Vitest, Jest, pytest, Go and others.
---

# CI speed audit

Slow CI taxes everyone on the team on every push, and it grows quietly: one
heavier test, one more serial step, one leaked resource at a time. The fix is
rarely where people first guess. "We have too many tests" and "the migrations
are slow" are the usual guesses, and measuring often proves both wrong. So
this skill is measurement first, changes second, and verification on CI last.

The deliverable is a short report (template at the end) plus, if the user
wants, the change itself. Don't edit CI config before the measurements say
which change pays.

## 1. Baseline: what does the team actually wait for?

Get numbers from real CI runs, not a local run. Laptops have more cores, warm
caches and no queueing, so local timings mislead.

- Wall time of a typical PR run and of a main/deploy run, ideally the median of
  the last 10 or so successful runs. One run is noise.
- Per-job and per-step durations of one representative run, to find the
  critical path: the chain of jobs and steps the wall time actually waits on.
- Runner size (vCPU, RAM). Add a `nproc; free -m` step if unsure; don't assume.
- Billed minutes, if cost matters: sum of job durations, not wall time.

For GitHub Actions the `gh` commands are in `references/github-actions.md`.
For other CI systems, use their API or UI for the same four numbers.

Check that the numbers add up before building on them: step times against the
job total, and summed test time divided by workers against the test step. A
gap is queueing, unlogged setup or a parsing mistake; say which.

Also look at recent failures that took 0 seconds or never started. A billing
or quota block looks like "CI is broken" and no code change fixes it.

## 2. Where does wall time go?

Lay out the critical path from step 1, then ask, in this order:

1. **Serial steps that don't depend on each other.** Lint, type check, unit
   tests and build often run one after another in one job only because that
   is how the file was first written. Moving them into parallel jobs is
   usually the cheapest big win.
2. **Is the test step the long pole?** If yes, go to step 3. If install or
   build dominates, see caching notes in `references/github-actions.md`.
3. **Queueing and setup per job.** Every extra job pays checkout plus install.
   Measure that overhead now; step 5 needs it.

## 3. Inside the test step: which files own the time?

Get per-file timings from the CI log or, better, from the runner's JSON
report, then rank them:

```bash
python3 scripts/ci_timings.py ci.log                 # or report.json
python3 scripts/ci_timings.py ci.log --json > timings.json
```

The script reads Vitest, Jest, pytest `--durations`, `go test` and
`go test -json` output, plus Vitest/Jest JSON reports, and prints files
slowest first with their share and a Pareto line ("12 of 400 files hold half
the time"). If it finds nothing, the log lacks per-file times; the reporter
flags for each stack are in `references/stacks.md`.

Group the heavy files by what they do (real database, browser, network, big
fixtures). A whole category being heavy points at shared infrastructure, not
at individual tests.

## 4. Why are the heavy files heavy?

Before choosing a fix, split each heavy file's time into:

- **Fixed per-file cost:** module loading, environment boot, global setup.
  Measure by running the file with every test skipped except one trivial test.
- **Per-test setup:** `beforeEach` work such as a fresh database, app boot or
  fixture load. Measure by timing one test with and without its setup.
- **Test bodies:** what's left.

This split decides the fix. In the case this skill came from, everyone assumed
re-running migrations per test was the cost. Measured, a migration took about
90 ms. Starting a fresh database took about 270 ms per test, plus a 2.6 s boot
in every file. The obvious fix (cache migrated databases, rewrite ~60 files)
would have bought about 20 percent. Sharing the booted base and sharding bought
far more. Time the pieces, then pick.

Also check:

- **Workers vs cores.** More workers than vCPUs adds contention, not speed.
  Read the runner's core count from step 1 before touching `--maxWorkers`,
  `-n` or `-p`.
- **Leaks.** Tests that open databases, servers, browsers or file handles and
  never close them grow memory until the runner is killed. The symptom is a
  run that dies with "The runner has received a shutdown signal", exit 137 or
  no failing test at all. `references/leaks.md` shows how to reproduce the
  runner's memory limit locally and find the culprit.
- **Dead weight.** Tests for removed features and integrations nobody uses.
  Deleting them is good hygiene, but measure the gain: pruning usually saves
  little time compared to fixing a shared setup cost. Don't sell it as the
  speed fix unless the numbers say so.

## 5. Pick fixes by payoff

Roughly in order of usual payoff per hour of work. Skip anything the
measurements didn't point at.

1. **Parallelize independent jobs** (step 2.1).
2. **Share expensive setup.** Boot once per worker or per run and clone or
   reset per test: template databases, snapshots, transaction rollback per
   test, one app instance per worker. One change in a shared helper can beat
   editing many test files. Stack-specific hooks are in `references/stacks.md`.
3. **Fix leaks** (step 4). This often fixes "flaky" timeouts too.
4. **Shard the test step** across parallel jobs. Simulate first:

   ```bash
   python3 scripts/shard_sim.py timings.json --max-shards 8 --overhead 90
   ```

   `--overhead` is the per-job setup measured in step 2.3. The table shows
   wall time and billed minutes per shard count. Pick the knee: past it, more
   shards add billed minutes and barely cut wall time. The slowest single file
   is a floor no split can beat; if it sets the wall time, split or speed up
   that file. To check your runner's real assignment, pass one file per shard
   listing its test paths with `--lists`.
5. **Cache dependencies and build outputs** if install or build is on the
   critical path.
6. **Skip work that can't be affected**, such as path filters for docs-only
   changes. Be careful: a filter that skips tests on a code change hides bugs.

Never make CI faster by weakening it: no silently skipped tests, lowered
coverage gates or removed checks unless the user decides that explicitly.
The point is the same safety, sooner.

## 6. Verify on CI

A change is done when CI says so, not the laptop:

- Compare the median of several runs before and after, for PR runs and
  deploy runs separately. Report the first-run number as preliminary.
- Check billed minutes too. Sharding can make CI faster but pricier; say so
  if it does.
- Watch for new flakiness: tests that passed serially can fail when sharded
  or parallel if they share state (ports, files, database rows, time).

## Report

Use this shape so the result is easy to share:

```markdown
# CI speed audit: <repo>

## Baseline
PR run p50: <min> (n=<runs>) · deploy run p50: <min> · runner: <vCPU>/<RAM> · billed: <min/run>
Critical path: <job → step → step>

## Where the time goes
<top steps with seconds; top test files or categories with share>
<setup vs body split for the heavy category, with the measurement used>

## Changes, by expected payoff
1. <change> — expected <x> min saved, because <measurement>
2. ...
Not doing: <tempting fix> — measured, only <y>.

## Result (after)
PR run p50: <min> (n=<runs>) · deploy p50: <min> · billed: <min/run>
Open risks: <flakiness, cost, anything unverified>
```

Mark every number as measured on CI, measured locally or estimated. Don't mix
them up.

For the top fix, include the concrete change (a code diff, a fixture, a YAML
job), not only its direction. A team acts on a diff faster than on advice.
