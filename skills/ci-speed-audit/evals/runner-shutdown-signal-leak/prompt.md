---
tags: [ci-speed-audit]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

CI keeps dying with 'The runner has received a shutdown signal' halfway through vitest, no test actually fails. reruns sometimes pass. we bumped max-old-space-size and nothing changed. log tail, notes and a couple of test files attached. what's going on and how do we fix it for good? write it up in ci-audit.md

Input files: ci-tail.log, db-helper.ts, ledger.test.ts, notes.txt, orders.test.ts
