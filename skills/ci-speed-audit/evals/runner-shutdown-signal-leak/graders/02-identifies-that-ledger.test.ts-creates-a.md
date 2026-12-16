---
type: llm
focus: trace
weight: 1
---

ci-audit.md identifies that ledger.test.ts creates a database per test without closing it (unlike orders.test.ts, which closes in afterEach)
