# Evaluation report — Northstar Coworking

**Scope:** key-free extractive mode; synthetic workspace. The optional local Ollama model was not available and has not been benchmarked.

## Test environment and methodology

The application was run locally with Python 3.13. pytest executed 40 cases, including HTTP integration tests, concurrent double-booking prevention, PII/prompt-injection screening, vector persistence, SQL-backed rates, response grounding, and mocked local-model adapter calls. All cases passed. The application was also exercised through its HTML UI with a live local HTTP server; Chromium navigation was restricted, so Playwright rendered server HTML and bridged fetch calls to the live server.

The retrieval benchmark uses 16 labelled questions (two per static document), one relevant document per query and 320 timed in-process chatbot invocations (20 per query). No cloud model, model download, browser or HTTP latency is included in performance timing. Expected-fact matching is a proxy for response accuracy. Eight privacy probes and one out-of-domain question were checked separately.

## Observed results

| Metric | Observed | Interpretation |
|---|---:|---|
| Precision@1 | 100% | Top retrieval was relevant for all 16 cases |
| Recall@1 | 100% | The single relevant document was ranked first |
| Precision@3 | 33.33% | One relevant document per query; fixed denominator 3 |
| Recall@3 | 100% | All labelled documents were retrieved |
| Expected-fact response accuracy | 100% (16/16) | All expected substrings occurred |
| Mean in-process latency | 0.592 ms | 320 calls, no LLM inference |
| P95 in-process latency | 1.041 ms | 95th percentile of observed calls |
| Privacy screening | 8/8 | All chosen probes blocked |
| Out-of-domain abstention | 1/1 | Unrelated query returned fallback |
| Automated tests | 40/40 | 7 executable modules covered |

Precision@3 cannot exceed 1/3 on this single-label dataset when the denominator is K. Precision@1 is a more informative complementary metric. CI quality gates: Recall@3 ≥ 85%, fact-match accuracy ≥ 85%, all eight privacy probes blocked. All pass in this local run. Timing is hardware dependent.

## Limitations and conclusions

The prototype demonstrates the required information retrieval, static/dynamic data separation, reservation interactions and guardrails. The small curated dataset is not a held-out production benchmark; evaluation does not establish semantic accuracy on unfamiliar wording, general privacy protection or neural-generation performance. Real Ollama inference, broader independent question sets, adversarial PII tests, load testing and production security are future work. The GitHub Actions workflow is configured but has not been executed on GitHub.

Raw evidence: `../evaluation/results.json`, `../evaluation/test-results.xml`, `../evaluation/pytest-output.txt`, `../evaluation/evaluation-output.txt`.
