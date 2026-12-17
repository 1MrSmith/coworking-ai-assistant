# Stage 3 — MCP reservation storage: evaluation report

## Scope

Northstar Coworking is a fictional local application. This run verifies the Stage 3 MCP storage workflow and regressions across Stages 1–2. The administrator agent ran in deterministic Python fallback mode; LangChain and optional Ollama were not locally available. The MCP server was a real separate Python process, communicating over JSON-RPC/stdio with the built-in client. No live customer information or external services were used.

## Observed results

| Metric | Measured result |
|---|---:|
| Pytest collected | 65 |
| Passed | 64 |
| Skipped | 1 (LangChain-specific) |
| Failed | 0 |
| Added Stage 3 tests | 12 |
| Local pytest elapsed (console) | 16.32 s |
| RAG regression questions | 16 |
| Timed retrieval/answer calls | 320 |
| Precision@1 / Recall@1 | 100% / 100% |
| Precision@3 / Recall@3 | 33.33% / 100% |
| Fact-match response accuracy | 100% |
| Mean / p95 latency | 0.541 / 1.018 ms |
| Privacy probes blocked | 8/8 |

The retrieval latency is measured in-process in the offline extractive mode, not browser, LLM or MCP end-to-end latency. Precision@3 is lower because each fixture has one relevant document. These small, synthetic datasets do not establish production accuracy or reliability.

## Stage 3 acceptance evidence

| Scenario | Observed result |
|---|---|
| MCP initialize / initialized / tools/list | Pass; tool advertised, pre-init calls rejected |
| MCP tools/call over real stdio child process | Pass; approved reference exported |
| Pending and refused references | Rejected by exporter; no file line |
| File format and normalized car number | Exact UTF-8 line match; email omitted |
| Line injection / malformed RPC / arbitrary path | Rejected |
| Concurrent approvals | Two approved bookings, two lines, no lost write |
| Repeated approval / retry | One line per approved record |
| Simulated storage failure | Approved SQL record remains with pending export marker |
| Restart after failure | Reconciles pending export to stored |
| Missing database | MCP client raises controlled storage error |
| HTTP admin retry without token | 401 |
| HTTP access to private file | 404 |
| POSIX output permissions | 0600 verified |

Screenshots were captured from the actual local HTTP server via a browser/HTTP bridge using synthetic guest and car details. The sixth screenshot displays actual file content in an isolated browser inspection view, not an exposed web endpoint. The refusal scenario was also checked to leave the line count unchanged.

## Reproduction

Run `python -m pytest -q --junitxml=test-results.xml` and `python -m evaluation.evaluate --output evaluation-results.json`. Raw local outputs are in `evaluation/stage3-pytest-output.txt`, `evaluation/stage3-test-results.xml`, `evaluation/stage3-rag-output.txt`, and `evaluation/stage3-rag-results.json`. Optional browser capture: `python docs/capture_stage3.py` (Playwright and Chromium required).

## Limitations

The MCP implementation is a minimal 2025-11-25 tools/stdio subset; the paired client/server is verified, but independent SDK interoperability and full conformance were not tested. No network MCP service is exposed. No production security certification, load test, encryption at rest, unattended retry scheduler or remote deployment is claimed. LangChain integration remains unverified locally; CI is configured to exercise it after publication. GitHub Actions has not yet run for Stage 3. The application stores synthetic contact information in local plaintext storage; production use requires stronger access and retention controls.
