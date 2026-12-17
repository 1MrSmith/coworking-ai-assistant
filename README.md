# Northstar Coworking — AI Reservation Assistant

**AI Engineering: Fast Track | Stage 3 — MCP reservation storage**

A local, key-free training application for a fictional coworking business. The project includes the Stage 1 retrieval assistant, Stage 2 human approval workflow and Stage 3 local Model Context Protocol (MCP) storage server. All example records and screenshots use synthetic data. No external API key, account, payment or email server is required.

## Quick start

Python 3.11 or 3.12 is recommended. From the repository root:

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m coworking.app --require-langchain
```

Open <http://127.0.0.1:8000/> for the customer and <http://127.0.0.1:8000/admin> in another tab for the administrator. The terminal prints a randomly generated administrator access token. Copy it into the admin tab. Keep it private; this is a local credential, not an API key. To persist a strong token between restarts set `NORTHSTAR_ADMIN_TOKEN` in your local environment. Stop the application with Ctrl+C. `--port 8001` changes the HTTP port; `--data-dir ./data/runtime-stage3` selects a dedicated data directory.

**Offline fallback:** `python -m coworking.app` runs the deterministic Python workflow if LangChain is not installed. This is the mode used for the supplied local tests and screenshots. The MCP client and server themselves use the Python standard library and need no third-party package. The normal administrator agent uses `langchain-core`; CI installs it and verifies its test. Optional Ollama generation (`--ollama-model MODEL`) from Stage 1 requires an independently installed local Ollama server and has not been validated. No LLM is allowed to approve reservations.

## Demonstration

1. Ask **Is parking free?** to see a retrieved answer or **What are the prices?** for live SQL information.
2. Select Horizon Meeting Room, a future working day, 10:00–12:00, and click **Check availability & price**.
3. Enter a synthetic name, email and optional car number (e.g. `DEMO 123`). Click **Request administrator approval**. The request is pending and no booking or file entry is created. If no car is supplied, `NO CAR` is used.
4. Open the administrator tab, authenticate using the local token, load the inbox and click **Approve**. The second agent commits the approval and invokes the storage tool through MCP. The response displays `MCP storage: stored` on success or `pending` if the write failed.
5. In the customer tab click **Check decision** using the private booking reference. The approved state and storage status appear. Inspect the local file `data/runtime/private/confirmed_reservations.txt` (or your chosen data directory) using a text editor. It is intentionally not exposed by HTTP.
6. Repeat for a different available slot and click **Refuse**. There is no new file record. Repeat an approval or click **Retry MCP storage** to verify that no duplicate line is created.

![Pending request with car field](docs/stage3-screenshots/01-pending.png)

![Authenticated administrator approval and storage status](docs/stage3-screenshots/03-admin-approved.png)

![Actual synthetic file output, inspected locally](docs/stage3-screenshots/06-private-file.png)

## Architecture

```mermaid
flowchart TD
  U[Customer] --> A[Agent 1: Chatbot]
  A --> R[Static retrieval: TF-IDF vectors]
  A --> S[Dynamic SQLite data]
  A --> Q[Durable approval queue]
  Q --> B[Agent 2: LangChain tools / Python fallback]
  H[Human administrator] -->|Authenticated REST decision| B
  B -->|Refused| F[No reservation or export]
  B -->|Approved in SQL transaction| O[Durable export pending marker]
  O --> C[MCP client]
  C -->|JSON-RPC over local stdio| M[MCP server]
  M -->|Approved ledger only| P[Private UTF-8 text file]
  M -->|Success| S
  O -->|Retry / startup reconciliation| C
```

### MCP protocol and tool

`coworking.mcp_server` is a minimal, purpose-built tools server implementing the **2025-11-25** MCP handshake and tool methods using newline-delimited JSON-RPC 2.0 over stdio. This is a real separate process, not an in-process mock or a REST endpoint labeled MCP. The trusted client starts the process, waits for `initialize`, sends `notifications/initialized`, discovers `tools/list`, and invokes `tools/call`. The server also supports `ping`; it does not offer resources, prompts, sampling, or remote HTTP transport. The local client and server have been tested together; interoperability with an independent official MCP SDK/Inspector and full specification conformance have not been verified. See the [MCP stdio transport documentation](https://ts.sdk.modelcontextprotocol.io/v2/serving/stdio) and [Python client transport documentation](https://py.sdk.modelcontextprotocol.io/client/transports/).

| Tool | Arguments | Result |
|---|---|---|
| `write_confirmed_reservations` | optional `reference` (opaque approved request ID) | text content containing JSON `{"stored": count}` or an error |

A specific reference must exist and be approved. Omitting it reconciles the complete approved ledger (trusted administrator retry or startup). No tool accepts arbitrary paths, customer-controlled text, names, email, or car numbers. The server reads approved rows from the configured database. The tool is invoked only by the deterministic administrative workflow, never by an LLM or public chat input.

For developer inspection, with the application database already initialized, the server command is `python -m coworking.mcp_server --db data/runtime/coworking.db`. It expects a protocol client, not free-form terminal input. It has no listening socket; the process launcher selects its database path. The built-in client can be exercised with `python -m pytest -q tests/test_mcp_client.py tests/test_mcp_server.py`.

### Storage contract

One UTF-8 line per approved reservation, with no header:

```text
Name | Car Number | Reservation Period | Approval Time
```

Period format: `YYYY-MM-DD HH:MM-HH:MM` in the local workspace schedule; approval time is ISO 8601 UTC. Name is trimmed and cannot contain pipes or control characters; car number is normalized uppercase, restricted to ASCII letters/digits/spaces/hyphens, or `NO CAR`. Email is never written to the file. The database is the source of truth; the text file is its projection, not a separate editable ledger. Example (illustrative, not measured output):

```text
Demo Guest | DEMO 123 | 2027-02-01 10:00-12:00 | 2027-01-29T10:35:12+00:00
```

### Reliability and recovery

Approval, slot availability, price revalidation and the durable `export_status=pending` marker are committed in the same SQLite transaction. Refusal never invokes the MCP tool. After commit, the client uses bounded response waits to invoke the server. Under a SQLite write lock, the server rebuilds the approved-only projection, writes a private temporary file, flushes/fsyncs it, atomically replaces the target, fsyncs the directory on POSIX and sets `export_status=stored`. Retries are idempotent and concurrent writers serialize via SQLite. A crash between replacement and SQL status commit is recovered by rebuilding the same projection. An MCP failure does not revoke a human-approved reservation; storage stays pending until the next successful retry. The admin retry button, repeated approval and application startup trigger reconciliation. There is no background retry scheduler or exactly-once distributed transaction. `stored` indicates the last successful synchronization, not ongoing file-integrity monitoring.

Existing Stage 2 databases migrate automatically: missing car numbers become `NO CAR`; previously approved records become pending exports and are reconciled on startup. A legacy name containing a forbidden separator or control character will fail export safely and needs authorized correction in the database before retry. Use a fresh demo directory if evaluating the stages separately.

## REST API

JSON requests; admin routes require `Authorization: Bearer <local-token>`. HTTP endpoints remain loopback-only.

| Method / route | Purpose |
|---|---|
| GET `/api/rooms` | Public inventory |
| POST `/api/chat` | RAG / SQL assistant (`message`) |
| POST `/api/quote` | `room`, `day`, `start`, `end` |
| POST `/api/reserve` | Quote fields + `name`, `email`, optional `car_number` |
| POST `/api/status` | Private opaque `reference` → decision and export status, no contact details |
| GET `/api/admin/requests` | Administrator inbox |
| POST `/api/admin/decision` | `reference`, `decision` (`approve` or `refuse`) |
| POST `/api/admin/storage/retry` | `{}` → number of stored approved rows; HTTP 503 on failure |

The private file has no HTTP download route. Unauthorized admin operations return 401. Invalid booking requests return 400.

## Project structure

```text
.github/workflows/ci.yml     Python 3.11/3.12 CI
coworking/
  app.py                    HTTP API, startup reconciliation
  chatbot.py                Agent 1: retrieval and reservation handoff
  admin_agent.py            Agent 2: human decision and MCP invocation
  approval_store.py         Durable decisions and export state
  database.py               SQL inventory and bookings
  vector_store.py           Persistent TF-IDF vectors / cosine search
  generator.py              Extractive or optional Ollama generation
  guardrails.py             Rule-based privacy controls
  mcp_client.py             Local stdio client, discovery, deadlines
  mcp_server.py             MCP tool server / request validation
  reservation_export.py     Approved-only atomic text projection
  index.html, admin.html    Customer and administrator interfaces
data/knowledge.json          Public synthetic documents
docs/                        Stage 1–3 evidence, reports and slides
evaluation/                  Retrieval cases and actual test outputs
tests/                       Automated pytest test modules
requirements.txt             LangChain Core runtime dependency
requirements-dev.txt         Runtime and test dependencies
```

## Testing and evaluation

```bash
python -m pytest -q --junitxml=test-results.xml
python -m evaluation.evaluate --output evaluation-results.json
```

Stage 3 local run: **64 passed, 1 skipped, 0 failed** (65 collected). The only skip is the previously unverified LangChain-specific test. Twelve new tests cover validation, exact file format, approved-only storage, refusal, replay, concurrent export, MCP handshake, tool schema, invalid arguments, real child-process round-trip, recovery and administrative HTTP access. The three new Python modules each have at least two tests. Regression evaluation used 16 questions and 320 timed calls; Recall@3 100%, Precision@3 33.33%, fact-match accuracy 100%, 8/8 privacy probes blocked. These are small synthetic fixtures, not a production benchmark. See [Stage 3 evaluation report](docs/STAGE3_EVALUATION.md) and `evaluation/stage3-test-results.xml`.

## Continuous integration

`.github/workflows/ci.yml` runs for pushes, pull requests and manual dispatch, installs dependencies, confirms LangChain imports, runs pytest (including real MCP subprocess tests), executes the RAG evaluation, and uploads JUnit XML and evaluation JSON for Python 3.11 and 3.12. This is continuous integration, not deployment or Terraform. GitHub-hosted CI has not yet been executed for this release. Open the repository **Actions** tab after upload to verify.

## Security and operational limitations

- The HTTP application binds to loopback; the MCP child process communicates through private process pipes and opens no network listener. It trusts the operating-system account and configured database directory. There is no remote MCP authentication layer; this is not intended for untrusted local users.
- Admin endpoints require a token; the customer reference is an opaque bearer capability. The storage tool reads approved records only, restricts arguments, and returns counts rather than PII. Fixed destination and validated fields prevent user-controlled paths and line injection.
- Export directory/file permissions are restricted to owner on POSIX (0700/0600). On Windows, use an appropriately ACL-restricted user directory. The SQL database and file are not encrypted; use a private data directory, restrict all local access, and do not commit runtime databases or the export file. `.gitignore` excludes them.
- Contact data stay out of public status, LLM prompts and tool responses. Rule-based chat screening is not comprehensive DLP. Synthetic demo data only; production requires individual identities, TLS, encryption, retention, authorization review, rate limits, monitoring and backup/recovery procedures.
- The custom MCP server supports the documented subset, not every MCP capability. LangChain and Ollama paths remain locally unverified. No external service or cloud deployment is configured.

## Deliverables

- `docs/Northstar_Stage3_Presentation.pptx`: Stage 3 presentation with live screenshots and actual file inspection.
- `docs/STAGE3_EVALUATION.md`: test evidence, methodology and limitations.
- `docs/stage3-screenshots/`: five live UI screenshots and one browser view of actual local file contents, all synthetic. Reproduce with optional Playwright and Chromium via `python docs/capture_stage3.py` (set `CHROMIUM_PATH` if needed). The script bridges browser fetches to the actual local HTTP server; the inspection view is not a public application route.
- Previous Stage 1 and Stage 2 presentations, screenshots and reports are retained as historical evidence. `docs/STAGE2_README.md` documents the prior implementation. Earlier screenshot scripts are historical and not intended for the current interface.
