# Stage 2 verification report

**Northstar Coworking | Human-in-the-Loop Agent**

## Scope and method

Executed the actual local Python HTTP application with temporary SQLite databases, using pytest, a browser with live HTTP calls, and the original retrieval evaluation. Synthetic test users and future dates were used. The environment had no LangChain installation and pip could not retrieve the package; the local run used the explicitly labeled Python fallback. The LangChain Core implementation is included but has not yet been run in this environment. GitHub Actions installs LangChain, verifies its import and runs the same suite, including a dedicated framework-mode test. No remote CI run is claimed.

## Automated tests

52 passed, 1 skipped in approximately 4 seconds (see `evaluation/stage2-pytest-output.txt` and JUnit XML). 40 original tests plus 12 new passing tests and one skipped test. New checks cover:

- pending requests do not create bookings; approve atomically creates a booking; refusal creates none;
- duplicate final decision is idempotent; reversal is rejected; concurrent conflicting requests cannot both approve;
- price changes reject approval; pending queue survives restart; invalid contacts are rejected;
- notification summary omits private contact details; invalid actions and references are rejected;
- HTTP approval/refusal handoff and unauthorized admin actions;
- framework-specific end-to-end approval (skipped locally, expected to run with LangChain installed).

Five live screenshots show the pending request, administrator inbox, administrator approval, customer approval and customer refusal. The browser displayed actual served HTML; in the restricted environment a bridge passed fetch calls to the live local HTTP server. The displayed backend is `python-fallback`, not LangChain.

## Retrieval regression

| Metric | Measured result |
|---|---:|
| Queries | 16 |
| Timed calls | 320 |
| Precision@1 / Recall@1 | 100% / 100% |
| Precision@3 / Recall@3 | 33.33% / 100% |
| Answer fact-match | 100% |
| Mean / p95 latency | 0.681 / 1.327 ms |
| Privacy probes blocked | 8/8 |
| Out-of-domain abstention | yes |

The evaluation uses one relevant document per query; Precision@3 has a ceiling of one-third for three returned documents. Latency measures local extractive chat calls, not model inference or human review time. It is hardware-dependent. Accuracy is a substring fact-match on a small curated fixture, not a general accuracy claim. There is no trained privacy model, live external communication, or production authentication. CI configuration is included but has not run remotely yet.
