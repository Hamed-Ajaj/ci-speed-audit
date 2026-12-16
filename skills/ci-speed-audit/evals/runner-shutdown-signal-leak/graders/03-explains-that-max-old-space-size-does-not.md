---
type: llm
focus: trace
weight: 1
---

ci-audit.md explains that max-old-space-size does not help because the leaked memory is outside the JS heap (WASM/native)
