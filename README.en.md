# agent-approval-gate

*Русская версия: [README.md](README.md)*

A 67-line SHA-256 human-in-the-loop approval gate for FastAPI (`agent_approval_gate/approvals.py`) extracted from a production AI-Native CRM where autonomous agents, sync workers, and a human operator share the same PostgreSQL database.

## Four failure modes it prevents

1. **Agent spoofing approval:** `SEAL` fields (`approvedBy`, `approvedSha256`, `approvedAt`) are stripped before calling `seal()`, and `actor == "crm-ui"` is derived server-side only from the browser session cookie. If an agent sends `status="APPROVED"`, all `SEAL` fields remain `None`.
2. **Post-approval drift:** Approval binds a `SHA-256` fingerprint of `(channel, recipient, body)`. Editing any `SIGNED` field (`channel`, `recipient`, `body`, `leadId`, `filePath`) resets the draft back to `PENDING` and clears `SEAL`.
3. **Stale browser tabs:** `check_version()` and `check_move()` return `409 Conflict` if an outdated tab tries to revive a `REJECTED`/`SENT` draft or overwrite a newer approved revision.
4. **Double-click idempotency:** Re-approving the exact same fingerprint within `DOUBLE_CLICK` (10 minutes) preserves the original `approvedAt` timestamp.

## Run tests

```bash
pip install -e ".[dev]"
pytest -v
```

## Context

Extracted from the [AI-Native CRM architecture case study](https://logachev.net/journal/ai-native-crm-s-agentami/) by Pavel Logachev ([logachev.net/projects/](https://logachev.net/projects/)).

License: MIT.
