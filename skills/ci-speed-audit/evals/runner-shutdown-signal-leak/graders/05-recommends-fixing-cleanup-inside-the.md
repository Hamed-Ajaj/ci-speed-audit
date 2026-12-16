---
type: llm
focus: trace
weight: 1
---

ci-audit.md recommends fixing cleanup inside the shared freshDb helper (e.g. onTestFinished or an equivalent) rather than only patching ledger.test.ts
