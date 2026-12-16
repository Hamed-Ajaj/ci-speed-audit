---
type: llm
focus: trace
weight: 1
---

ci-audit.md attributes the db test cost to the per-test freshDb() (database boot plus migrations per test) and either measures or explicitly proposes measuring boot vs migration vs test-body time, rather than asserting migrations alone are the cost
