# CEL-505a — official MCP stdio protocol prototype

Scope: one operator, one local research session per subprocess. This is not a ChatGPT-installed MCP connection, a remote multi-user service, a strict production gateway, or a 5.0 release. Existing Native plugin stays usable; this branch is a draft.

## Local setup

Python 3.11+; install the optional SDK dependency (no paid model API):
```bash
python -m pip install -r requirements-mcp.txt
python -m runtime.public_research --db cel-research.db --contact https://github.com/Gay-wushuang/Creative-Exploration-Lab start "visual perception"
```
Use the returned session ID in the following command, run from the repository root (the MCP client must launch the process, not type requests into its terminal):
```bash
python -m runtime.mcp_stdio --db cel-research.db --contact https://github.com/Gay-wushuang/Creative-Exploration-Lab --session SESSION
```
Use absolute paths for a client's working directory and database on Windows. Store the database outside Git working trees. The server communicates only over stdio. No listening network port, credentials, browser session or OpenAI API key required.

## Advertised capabilities

- `cel_evidence_status()`: read current session evidence summary; no network call.
- `cel_collect_knowledge()`: fetch a public search result's introductory extract based on the operator-approved keywords.
- `cel_collect_serendipity()`: programmatically freeze a random public catalog draw and fetch the selected extract; retry only the same committed draw.

Each tool has zero caller-controlled parameters, including no session ID, path, URL or search phrase. The operator starts the session before launch; the trusted host binds it by CLI. Evidence is persisted and reverified by the existing ResearchStore. The model receives summaries, source URLs, hashes and seed, not arbitrary raw DB access. External content remains untrusted. Failures are recorded, and after three failures on a path a single bridge process stops retrying it. Calls are serialized in-process. This is not a distributed quota; a trusted operator can directly use ResearchStore or launch multiple processes.

No selection, grant, revoke, produce, image generation, general code execution or receipt-writing tool is advertised. Every result explicitly keeps strict_exploration_pass=false and production_authorized=false. The previous mock authorization runtime remains isolated. The tool annotation is not an access-control guarantee.

## Tests

```bash
python -m unittest discover -s tests -v
python -m unittest discover -s tests_mcp -p "test_*.py" -v
python -m tests_mcp.live_smoke
```

The protocol suite actually initializes an official SDK client and subprocess, lists tools and calls tools. Synthetic provider data is always marked fixture; separate live smoke test calls Wikimedia with a generic public query. Test logs must not print private briefs, keys or full article content. Network failure is a failure, not a pass.

## ChatGPT connection (not completed)

Follow official instructions: https://developers.openai.com/plugins/deploy/connect-chatgpt . Use Secure MCP Tunnel if available and supported by the account/workspace; the tunnel can reach a configured stdio service. The operator must establish the actual connection, inspect the tool list, test direct and indirect calls in a fresh conversation, and verify authorization and privacy boundaries. Do not expose this prototype to public HTTP, share it across accounts, or add a dummy URL to the plugin manifest. A public/multi-user deployment needs proper authenticated HTTP transport, user identity and session ownership, quotas, timeout/security review, and explicit user-event authorization. Native image generation remains outside backend control.

## Next acceptance gates

1. Confirm account supports custom MCP or secure tunnel and connect the single-owner local server.
2. Verify tool calls from ChatGPT using a new conversation and inspect real backend records.
3. Integrate source receipts and candidate publication policy without promoting incomplete research to pass. Implement multi-source catalog sampling and safe experiment execution before claiming full CEL exploration.
4. Test native image output, scope and reverse-translation QA in an independently started session; do not infer that passing protocol fixtures means model behavior is reliable.
