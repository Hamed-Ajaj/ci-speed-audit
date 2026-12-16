# GitHub Actions: measuring and changing the pipeline

All commands use the `gh` CLI, authenticated, run inside the repo. Replace
`ci.yml` with the workflow file name.

## Baseline numbers

Recent successful runs, with wall time in minutes (created → last update,
so it includes queueing):

```bash
gh run list --workflow ci.yml --status success --limit 20 \
  --json databaseId,event,headBranch,createdAt,updatedAt \
  -q '.[] | [.databaseId, .event, .headBranch,
             (((.updatedAt|fromdate) - (.createdAt|fromdate))/60|floor)] | @tsv'
```

Median of those (PR runs only):

```bash
gh run list --workflow ci.yml --status success --event pull_request --limit 20 \
  --json createdAt,updatedAt \
  -q '[.[] | ((.updatedAt|fromdate) - (.createdAt|fromdate))] | sort | .[length/2|floor] / 60'
```

Jobs and steps of one run, in seconds, to find the critical path:

```bash
gh api "repos/{owner}/{repo}/actions/runs/RUN_ID/jobs" --paginate -q '
  .jobs[] | "\(.name)\t\(((.completed_at|fromdate) - (.started_at|fromdate)))s",
  (.steps[] | select(.completed_at) |
   "    \(.name)\t\(((.completed_at|fromdate) - (.started_at|fromdate)))s")'
```

Billed minutes per run are roughly the sum of the job durations (each job
rounds up to the next minute). Larger runners and macOS/Windows bill at a
multiplier.

Full log of a run or a single job, for `ci_timings.py`:

```bash
gh run view RUN_ID --log > ci.log
gh run view RUN_ID --job JOB_ID --log > test-job.log
```

Runs that fail in 0 seconds or with an annotation about payments or spending
limits are a billing problem, not a code problem:

```bash
gh run list --limit 10 --json databaseId,conclusion,createdAt,updatedAt
gh run view RUN_ID   # read the annotations
```

## Runner size

GitHub-hosted standard Linux runners have had more cores on public repos than
on private ones (4 vCPU vs 2 vCPU in GitHub's docs at the time of writing).
Check instead of assuming, with a step:

```yaml
- run: nproc && free -m
```

## Parallel jobs instead of serial steps

```yaml
jobs:
  lint:
    runs-on: ubuntu-latest
    steps: [ ... checkout, install, run lint ... ]
  typecheck:
    runs-on: ubuntu-latest
    steps: [ ... ]
  test:
    runs-on: ubuntu-latest
    steps: [ ... ]
```

Each job pays its own checkout and install, so this trades billed minutes for
wall time. Keep that overhead small with dependency caching.

## Sharded tests

```yaml
  test:
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false          # let every shard report, not just the first failure
      matrix:
        shard: [1, 2, 3, 4]
    steps:
      - uses: actions/checkout@v4
      # ... install ...
      - run: npx vitest run --shard=${{ matrix.shard }}/${{ strategy.job-total }}
```

Branch protection needs stable check names. Add one job that waits for all
shards and make that the required check:

```yaml
  tests-passed:
    if: always()
    needs: [test]
    runs-on: ubuntu-latest
    steps:
      - run: test "${{ needs.test.result }}" = "success"
```

If the test job also uploads coverage, merge it in a later job. Each shard
only sees its own files, so a per-shard coverage threshold will fail.

## Caching

- `actions/setup-node`, `actions/setup-python`, `actions/setup-go` and
  `actions/setup-java` have a built-in `cache:` option for dependency
  downloads.
- `actions/cache` for anything else (build outputs, browser binaries). Key it
  on the lockfile hash.
- Measure the restore time. A cache that takes longer to restore than to
  rebuild is a net loss.
