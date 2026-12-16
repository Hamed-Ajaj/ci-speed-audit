# ci-speed-audit

An agent skill that finds out why your CI is slow and what to change,
measured from real CI runs, not guessed.

I built it from the process I used to take a real pipeline from 26 minutes
per pull request to 5.5. The obvious fix there would have been the wrong one:
everyone thought migrations were the slow part, and they took 90 ms. The real
cost was booting a fresh test database for every test. Measuring first found
that in an afternoon. This skill makes your agent work the same way.

## What it does

When you tell your agent "our CI is slow" (or "the runner keeps dying", or
"should we shard the tests?"), the skill walks it through:

1. **Baseline.** Median PR and deploy run time over recent runs, the critical
   path through jobs and steps, runner size and billed minutes.
2. **Where wall time goes.** Serial steps that could run in parallel, and
   whether the test step is the long pole.
3. **Which test files own the time.** Per-file timings straight from the CI
   log, ranked, with a Pareto line ("7 of 118 files hold half the time").
4. **Why they're heavy.** Fixed per-file cost vs per-test setup vs test
   bodies, workers vs cores, and resource leaks that kill runners.
5. **Fixes ranked by payoff.**
   - Run independent jobs in parallel.
   - Share expensive setup.
   - Fix leaks.
   - Shard the tests, simulated first, with per-job overhead and billed
     minutes included.
   - Cache.
   - Skip work no change can affect.
6. **Verification on CI.** Compare medians before and after, check that
   billed minutes didn't go up, and watch for new flakiness.

It ends with a short report you can paste into a PR or send to your team.

It never makes CI faster by weakening it. Skipping tests and lowering gates
are off the table unless you decide otherwise.

## Install

With the [skills CLI](https://skills.sh):

```bash
npx skills add Hamed-Ajaj/ci-speed-audit
```

Or by hand, for Claude Code:

```bash
git clone https://github.com/Hamed-Ajaj/ci-speed-audit
cp -r ci-speed-audit/skills/ci-speed-audit ~/.claude/skills/
```

Other agents that read `SKILL.md` folders (Codex, Cursor, and others) work
the same way: copy `skills/ci-speed-audit` into their skills directory.

## Use

Just describe the problem:

> our PR checks take 30 min now, it's vitest on github actions, here's the log

> pytest takes 18 minutes on GitLab, my lead wants to add more runners, is that the right call?

> CI dies with "The runner has received a shutdown signal" halfway through the tests

## The scripts

Both are plain Python 3 with no dependencies. You can use them without an
agent.

**`ci_timings.py`** ranks per-file test time from a CI log or report:

```bash
gh run view RUN_ID --log > ci.log
python3 skills/ci-speed-audit/scripts/ci_timings.py ci.log
```

```
118 files, 2737.3s summed test time (sum across workers, not wall time)

  seconds  share    cum  file
   264.58   9.7%   9.7%  src/db/visits.test.ts
   235.71   8.6%  18.3%  src/db/labs.test.ts
   ...
7 of 118 files (6%) account for half the test time.
```

It reads these formats:
- Vitest output and JSON reports
- Jest JSON reports, and Jest output for files slow enough that Jest prints
  their time
- `pytest --durations` (it also shows the fixture setup share)
- `go test` and `go test -json`
- JUnit XML (Java, .NET, RSpec, and most CI tools)

**`shard_sim.py`** shows what sharding would buy before you change the config:

```bash
python3 skills/ci-speed-audit/scripts/ci_timings.py ci.log --json > timings.json
python3 skills/ci-speed-audit/scripts/shard_sim.py timings.json --max-shards 8 --overhead 90
```

For each shard count it prints wall time, balance, and billed minutes. More
shards cut wall time but every shard pays checkout and install again, so you
can see where adding shards stops paying. It also prints the floor: no split
beats the slowest single file.

## Background reading

The skill builds on well-known CI practice:

- Martin Fowler, [Continuous Integration](https://martinfowler.com/articles/continuousIntegration.html)
- GitLab, [A quick guide to GitLab CI/CD pipelines](https://about.gitlab.com/blog/guide-to-ci-cd-pipelines/)
- Opensource.com, [8 CI/CD best practices](https://opensource.com/article/20/5/cicd-best-practices)

## Develop

```bash
python3 -m unittest discover tests
```

The test cases the skill was evaluated on are in
`skills/ci-speed-audit/evals/`. They use the `claude plugin eval` layout, so
you can rerun them with Claude Code.

Issues and PRs are welcome, especially parsers for more test runners and
notes for other CI systems.

## License

MIT
