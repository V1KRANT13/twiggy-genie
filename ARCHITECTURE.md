# Architecture

```mermaid
flowchart LR
  UI[React web app] -->|/api/chat| A[Genie agent]
  A --> L[LLM on Groq]
  A -->|MCP + bearer token| M[MCP server /mcp]
  C[Claude, Cursor, Inspector] -->|MCP + bearer token| M
  UI -->|REST: cart, search, tracking| R[Commerce API]
  M --> K[core.py rules]
  R --> K
  K --> DB[(SQLite)]
  K --> J[(Dataset JSON in memory)]
```

## Data model
- users(id, email, scrypt password hash, SHA-256 token hash, profile)
- carts(uid, items and extra restrictions)
- confirms(id, uid, cart hash, expiry, used)
- orders(id, uid, items and total, created, cancelled)

## Key decisions
- All rules live in core.py, so REST and MCP cannot differ.
- Confirmation id: bound to the user and exact cart, single use, expires in 5 minutes. A prompt cannot bypass it.
- Genie also blocks place_order unless the preview came in an earlier turn and the user then said yes.
- Ask or act: vague requests get one clarifying question (prompt); ordering always needs a yes (code).
- Injection: restaurant descriptions are never returned to the model.
- Order status is derived from elapsed time, so no background worker is needed.

## Trade-offs
- SQLite is simple but not durable on free hosting; Postgres is the next step.
- React without a build step (htm from a CDN): one deployable service, no JSX tooling.
- A hand-written agent loop instead of a framework keeps the confirmation gate explicit.
