# Northstar — Stage 4 evaluation report

## Scope and environment

The Stage 3 archive was extended in place. Tested locally using Python 3.13, temporary SQLite databases, the standard-library threaded HTTP server bound to loopback, and a real MCP subprocess. `pip install langgraph` could not resolve a distribution in this environment; LangChain Core was also unavailable. The measurements below are explicitly **Python fallback** for both agent and graph. The real LangGraph implementation is included and required by the normal CLI and CI load run, but was not executed here. No API keys, real customers, or external LLM were used.

## Regression and integration tests

`python -m pytest -q --junitxml=evaluation/stage4-test-results.xml`: **71 passed, 2 skipped, 0 failed** (73 collected; 16.17 seconds). The skips are dependency-specific tests for LangChain and LangGraph. Eight new cases exercise the workflow routes, submit-to-approval-to-MCP path, refusal without MCP, durable restart and retry, unknown events, strict backend and measurement helpers. The strict test is collected but skipped here; CI imports dependencies first so the real integration is expected to execute. The earlier 65 tests remain included. The two new modules have six and two tests respectively.

Integration evidence: approval commits only after an administrator decision; refusal has no file record; replay and recovery are idempotent; competing approvals, unauthorized HTTP, privacy and subprocess protocol behavior remain covered by regression tests. Screenshots were obtained against a running server (not mockups). File inspection is a browser view of actual UTF-8 output, not an HTTP endpoint.

## Load method and observed results

`python -m evaluation.load_test --output evaluation/stage4-load-results.json`: four concurrent workers, fixed synthetic inputs, four sequential phases. Each timed job is one four-question script, decision HTTP call, direct MCP export, or complete submit/approve/status HTTP sequence. Latency is client-observed wall time; p95 is nearest rank; throughput is completed jobs / elapsed phase time. Administrator decision latency includes storage for approvals. MCP timing includes child-process initialization, discovery, export and exit. Different future slots avoid intentional conflicts; conflict handling is covered by pytest.

| Phase | Jobs | Success | Mean ms | p95 ms | Jobs/s |
|---|---:|---:|---:|---:|---:|
| Chat (4 independent turns; 80 HTTP calls) | 20 | 20 | 25.55 | 40.75 | 152.05 |
| Admin decision (12 approvals, 12 refusals) | 24 | 24 | 436.44 | 907.65 | 9.05 |
| MCP export (12 approved rows) | 12 | 12 | 852.79 | 925.82 | 4.68 |
| End-to-end submit / approve / status | 12 | 12 | 936.81 | 1073.42 | 4.13 |

**68/68 measured jobs succeeded**; final integrity: 24 SQL bookings, 24 text lines, 12 refused requests, no unexpected rows. The runner exits nonzero for any failed job or incorrect final counts. Timings are local, finite-sample and hardware-dependent; no human thinking time or WAN latency included. Chat dialogue script exercises independent turns, not conversational memory. This is not a stress/saturation or production capacity claim. CI reruns this load scenario with actual LangGraph and LangChain (`--require-langgraph`).

## RAG regression

16 fixed questions, 320 timed calls, Recall@3 = 100%, Precision@3 = 33.33%, fact-match accuracy = 100%, mean latency 1.161 ms, p95 1.636 ms, 8/8 privacy probes blocked. One relevant item per query limits Precision@3. These are extractive-mode, small synthetic fixtures, not a general evaluation of LLM quality. Raw JSON and console logs are included.

## Limitations and follow-up

Real LangGraph / LangChain runtime, GitHub-hosted CI, optional Ollama generation, independent MCP SDK interoperability and production deployment/security remain unverified. Human approval is persisted in SQLite between separate event-driven graph invocations, not a LangGraph checkpoint/interrupt. No PII in screenshots beyond synthetic examples; runtime data are private and excluded from Git. SQLite and the exported file are unencrypted. Load tests do not establish an SLA, and human decisions are simulated by authenticated test clients rather than real staff. Before claiming full framework verification, run CI and inspect both matrix jobs, including the strict integration test and load JSON.
