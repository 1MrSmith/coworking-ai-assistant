# Northstar Coworking — Human-in-the-Loop Reservation Assistant

**AI Engineering: Fast Track | Stage 2**

A local, key-free training application extending the Stage 1 retrieval assistant with a second, administrator-facing agent and a human approval gate. Northstar is fictional. All demo data are synthetic. No real payment, email or external messenger is used.

## Quick start

Python 3.11 or 3.12 is recommended. From the repository root:

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m coworking.app --require-langchain
```

Open <http://127.0.0.1:8000/> for the customer assistant and <http://127.0.0.1:8000/admin> in another tab for the administrator. The terminal prints a random administrator access token and backend name; copy the token into the administrator page. It is not a third-party API key. Keep it private. Optionally set `NORTHSTAR_ADMIN_TOKEN` in your local shell to persist a strong token between restarts. Stop with Ctrl+C. Use `--port 8001` or `--data-dir ./data/runtime-stage2` to isolate the server or database.

**Offline fallback:** if the LangChain package cannot be installed, run `python -m coworking.app` without `--require-langchain`. The same deterministic Python tools run without LangChain and the administrator page reports `python-fallback`. This is the mode verified in the supplied screenshots and local test report. The normal mode requires `langchain-core`; CI installs it and explicitly checks the framework path. No external API key or Ollama model is necessary. Optional Stage 1 local model generation is available via `--ollama-model MODEL` with an independently installed local Ollama server; not validated here.

## Demonstration

1. In the customer tab ask **Is parking free?** or **What are the prices?**. Stage 1 retrieval, SQL routing and guardrails remain active.
2. Select Horizon Meeting Room, a future working day, 10:00–12:00. Click **Check availability & price**. Enter a fictional contact name and email and click **Request administrator approval**. The response is `pending`, not confirmed. Keep the opaque booking reference private.
3. In the administrator tab enter the token and click **Load / refresh inbox**. Agent 2 generates the approval request summary from the durable SQLite queue. Click **Approve** or **Refuse**; the system records the human's explicit decision.
4. Return to the customer tab and click **Check decision** using the request reference. The assistant shows the final status. Repeat with a different slot and choose Refuse to exercise the other branch.
5. Try sending a second request for the same slot before either is approved. Pending requests do not reserve inventory. Only one can be approved; the other remains pending and can be refused. A changed price also requires refusal and resubmission.

![Customer request is pending](docs/stage2-screenshots/01-pending.png)

![Administrator inbox](docs/stage2-screenshots/02-admin-inbox.png)

![Approved customer status](docs/stage2-screenshots/04-customer-approved.png)

![Refused customer status](docs/stage2-screenshots/05-customer-refused.png)

## Architecture

```mermaid
flowchart LR
    C[Customer browser] --> A[Agent 1: Chatbot]
    A --> R[Static vector retrieval / public SQL]
    A --> Q[(Durable approval queue)]
    A --> B[Agent 2: AdministratorAgent]
    Q <--> B
    B <--> H[Human administrator via REST inbox]
    B --> T[Atomic decision transaction]
    T --> Q
    T --> D[(Confirmed reservations)]
    A -->|Status lookup| B
    A --> C
```

Agent 1 collects the structured form, validates availability and contact fields, persists a pending request, invokes Agent 2's notification tool, and returns a reference. Agent 2 is a deterministic tool-using workflow implemented with LangChain Core `StructuredTool` and `RunnableLambda` (see `coworking/admin_agent.py`). Its four tools generate a notification, retrieve the inbox, apply a human decision, and return a request status. The agent uses explicit routing, not autonomous LLM planning: it cannot invent or infer an administrator decision. LangChain is an installed dependency in the normal mode; fallback is explicitly labeled. See [StructuredTool reference](https://reference.langchain.com/python/langchain-core/tools/) and [RunnableLambda reference](https://reference.langchain.com/python/langchain-core/runnables/).

The REST inbox is a pull-based communication channel: pending records survive restart, and administrators refresh the inbox to receive them. There is no email, messenger, push notification, or external deployment. A customer retrieves the response using the high-entropy private reference. No direct booking HTTP endpoint bypasses this approval gate.

### State model

```mermaid
stateDiagram-v2
    [*] --> pending: validated submission
    pending --> approved: authenticated approve + atomic slot and price recheck
    pending --> refused: authenticated refuse
    pending --> pending: conflict or price change
    approved --> approved: identical retry
    refused --> refused: identical retry
```

An approved request and the corresponding confirmed reservation are committed in the same SQLite transaction (`BEGIN IMMEDIATE`). Conflicting approvals serialize. Final decisions cannot be reversed through the API. Old confirmed Stage 1 bookings remain valid and block overlapping approvals. Pending requests are not expiring automatically; stale requests can be refused by the administrator. No data migration is needed for an existing Stage 1 database; the new table is created on startup.

## REST API

All POST requests use `Content-Type: application/json`. Administrator endpoints require `Authorization: Bearer <local-token>`. The status reference acts as a private capability; it is generated from 128 random bits. Public responses and admin summaries omit contact data.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/` | Customer UI |
| GET | `/admin` | Administrator UI (token required for data) |
| GET | `/api/rooms` | Public workspace list |
| POST | `/api/chat` | `{"message":"Is parking free?"}` |
| POST | `/api/quote` | `room`, `day`, `start`, `end` |
| POST | `/api/reserve` | Quote fields + `name`, `email`; returns pending request |
| GET | `/api/admin/requests` | Authenticated pending inbox and backend |
| POST | `/api/admin/decision` | `reference`, `decision` (`approve` or `refuse`) |
| POST | `/api/status` | `reference`; returns pending/approved/refused |

Example submission body (replace the date with a future working day):

```json
{"room":"horizon","day":"2027-02-01","start":"10:00","end":"12:00","name":"Demo Guest","email":"demo@example.com"}
```

Example decision body: `{"reference":"<reference-from-submission>","decision":"approve"}`. Invalid input and unavailable slots return HTTP 400; missing/wrong administrator token returns HTTP 401. On conflict the pending request remains reviewable. Identical final-decision retries return the existing outcome without duplicating reservations.

## Project structure

```text
.github/workflows/ci.yml     Python 3.11/3.12 verification
coworking/
  app.py                     HTTP routes and configuration
  chatbot.py                 Agent 1; RAG and reservation handoff
  admin_agent.py             Agent 2; LangChain tool workflow
  approval_store.py          Durable approval state and transaction
  database.py                Stage 1 SQL inventory and booking data
  vector_store.py            Persistent TF-IDF vectors and cosine search
  generator.py               Extractive or optional Ollama response
  guardrails.py              Privacy rules and output redaction
  index.html                 Customer UI
  admin.html                 Administrator UI
data/knowledge.json          Public demo documents
docs/                        Stage 1 evidence + Stage 2 report, deck, screenshots
evaluation/                  Retrieval cases and measured results
tests/                       Automated pytest test modules
requirements.txt             Runtime LangChain dependency
requirements-dev.txt         Runtime + test dependencies
```

## Tests and evaluation

```bash
python -m pytest -q --junitxml=test-results.xml
python -m evaluation.evaluate --output evaluation-results.json
```

The supplied local run: **52 passed, 1 skipped** (the LangChain-specific test; package installation was unavailable). The other tests exercised the actual fallback agent, HTTP handoff, authorization, duplicate decision handling, persistence, refusal, price change, and concurrent conflict handling; the original Stage 1 tests are retained. The suite contains at least two tests for each functional Python module. With LangChain installed, the framework-specific test must run; CI checks the import before pytest. GitHub-hosted CI has not yet been executed for this release.

The Stage 2 retrieval regression evaluation used 16 questions and 320 timed calls in offline extractive mode: Recall@3 100%, Precision@3 33.33%, fact-match accuracy 100%, 8/8 privacy probes blocked. These are small synthetic fixtures, not a production benchmark. See [Stage 2 evaluation report](docs/STAGE2_EVALUATION.md), `evaluation/stage2-test-results.xml` and `evaluation/stage2-rag-results.json`.

## CI automation

`.github/workflows/ci.yml` runs for pushes, pull requests and manual dispatch, installs the dependencies, verifies LangChain is available, runs all tests and the retrieval evaluation on Python 3.11 and 3.12, then uploads JUnit XML and evaluation JSON. This is continuous integration, not deployment or Terraform. In GitHub, open **Actions** to inspect actual runs after uploading the repository.

## Security and limitations

- Local development server binds only to loopback. Do not expose it to the Internet; production needs TLS, individual administrator identities, authorization, rate limiting, database encryption and retention policy.
- Contact fields stay in SQLite and are excluded from chat prompts, the public status response and administrator summary. The demo does not encrypt stored contact data. Rule-based chat screening is not comprehensive DLP.
- The administrator token is randomly generated on start unless set in the environment. It is never committed, and the UI stores it only in memory. Treat the private request reference like a credential.
- Pending requests do not hold slots; an approval can fail due to a conflicting booking, elapsed time or changed price. No payment, push notification or automated expiration is implemented.
- Normal Agent 2 is deterministic LangChain Core orchestration, not a model-driven autonomous agent. The real framework path was not locally exercised because the package could not be installed; CI is configured to exercise it. Optional Ollama generation is also untested.

## Evidence and deliverables

- `docs/Northstar_Stage2_Presentation.pptx` — presentation and five live screenshots.
- `docs/STAGE2_EVALUATION.md` — verification and limitations.
- `docs/stage2-screenshots/` — live server screenshots captured with a browser and an HTTP bridge (`docs/capture_stage2.py`, optional Playwright and Chromium).
- `docs/Northstar_Coworking_Presentation.pptx`, `docs/EVALUATION.md`, `docs/screenshots/`, and original evaluation outputs are historical Stage 1 evidence. They describe the earlier immediate-booking workflow, not the current approval gate. The original Stage 1 screenshot script is historical and is not intended for the Stage 2 UI.
