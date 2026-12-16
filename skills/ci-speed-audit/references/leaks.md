# Finding resource leaks that kill CI runners

## Symptoms

- The job dies with "The runner has received a shutdown signal", exit code
  137, or "Killed", and no test failed.
- It fails only on CI, or only when many files run in one process.
- Local runs make the machine swap or freeze.
- Memory grows across the run instead of staying flat.

Typical cause: tests that open something per test (an in-memory database, a
server, a browser, a worker thread, a file handle) and never close it. Memory
outside the language heap (WASM, native addons, child processes) is not
capped by heap flags such as Node's `--max-old-space-size`, so raising those
does not help.

## Reproduce the runner's memory limit locally

Run the suite under the same memory cap as the CI runner so a leak fails fast
instead of freezing the machine, and read the real peak.

Linux with systemd (cgroups v2):

```bash
systemd-run --user --wait --pipe \
  -p MemoryMax=7G -p MemorySwapMax=0 \
  -- npx vitest run path/to/heavy.test.ts
# recent systemd prints "Memory peak: ..." when it finishes
```

Docker (any OS):

```bash
docker run --rm --memory=7g --memory-swap=7g -v "$PWD":/app -w /app node:22 \
  npx vitest run path/to/heavy.test.ts
```

Use the runner's real RAM and worker count, which you checked in step 1.

## Find the culprit

1. Run each heavy file alone under the cap and record its peak. A file whose
   peak grows with its number of tests is leaking per test.
2. In that file, find what is created per test (`beforeEach`, fixtures, helper
   calls) and check that every create has a matching close.
3. Fix it once where everyone goes through: make the shared helper register
   its own cleanup. Use `onTestFinished` in Vitest, a `yield` fixture in
   pytest, or `t.Cleanup` in Go. Patching each test file leaves the next new
   file free to leak again.
4. Keep it fixed: add a cheap CI check that fails on the raw constructor
   being used outside the helper, for example:

   ```bash
   ! git grep -n "new HeavyDb(" -- '*.test.*' ':!test/helpers/'
   ```

Re-measure after the fix. Some libraries' `close()` does not hand memory
back to the OS right away (WASM memories and some native pools only grow), so
a fix that looks right in code can still peak high. The peak under the cap is
the proof, not the diff.

## Report it with numbers

Give the peak memory per file before and after under the same cap. "0 files
over the limit (was 11), worst file 2.5 GB" is something the team can check.
