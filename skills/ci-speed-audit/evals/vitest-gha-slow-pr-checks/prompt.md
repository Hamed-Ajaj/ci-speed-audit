---
tags: [ci-speed-audit]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

our PR checks take like 30 min now and the team is complaining. it's a next.js app with vitest on github actions. I pulled the log of a recent run and the step timings, plus the workflow and our db test helper. Can you figure out where the time goes and what we should change? write your findings to ci-audit.md. don't guess pls, I want numbers

Input files: ci.log, ci.yml, db-helper.ts, invoices.test.excerpt.ts, jobs.txt
