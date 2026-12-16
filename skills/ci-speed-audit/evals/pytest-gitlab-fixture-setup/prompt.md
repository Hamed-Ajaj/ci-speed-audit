---
tags: [ci-speed-audit]
max_turns: 30
timeout_seconds: 900
allowed_tools: [Read, Glob, Grep, Skill, Write, Edit, Bash]
---

Our pytest suite on GitLab takes ~18 minutes, 742 tests. My lead thinks we should just split the tests across more runners. Before we do that, can you look at the durations output and our conftest and tell me if that's the right call? Put the answer in ci-audit.md.

Input files: .gitlab-ci.yml, conftest.py, durations.log
