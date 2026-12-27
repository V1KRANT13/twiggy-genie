# Twiggy Genie

Food ordering for AI assistants: a commerce API, a remote MCP server and a web agent that uses the same MCP tools.

**Live:** ADD_LIVE_LINK
**MCP endpoint:** ADD_LIVE_LINK/mcp (Streamable HTTP, bearer token)

## Test logins
`veg@demo.com` and `nonveg@demo.com`, password `demo12345` (Bengaluru).

## Setup
```
python -m venv venv
venv\Scripts\pip install -r requirements.txt
copy .env.example .env      # add your LLM key
venv\Scripts\uvicorn server:app --env-file .env
```
Tests: `python test_core.py`. Evals (server running): `python eval.py`.

## Get a test token
```
POST /api/eval/token
{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}
```
Use the returned token as `Authorization: Bearer <token>` on `/mcp`.

Tools: search_restaurants, get_menu, add_to_cart, view_cart, preview_order, place_order, track_order, cancel_order.

## Feature status
| Item | Status |
|---|---|
| M1 Auth and profile | Done |
| M2 Commerce API and order simulator | Done, one status step per minute |
| M3 MCP server | Done |
| M4 Genie agent | Done |
| M5 Guardrails in code | Done |
| M6 Evals | Script included, results below |
| G1 Streaming and tool trace | Partial: tool events stream, replies do not stream word by word |
| G2 Preference memory | Not built |
| G3 Live tracking | Done (SSE) |

## Known limits
- SQLite on a free host is reset on restart; demo logins are recreated.
- The second confirmation above ₹2000 needs a separate user message in Genie; external MCP clients pass a `confirm_high_value` flag.
- Chat history is kept in memory.

## Eval results
PASTE_eval_results.md_HERE

## AI usage log
- Claude (Anthropic) generated the code (backend, MCP server, agent, React UI, eval script, tests) and drafts of these documents.
- I set up and ran the project, tested it, reported bugs and directed the UI changes.
- At runtime the agent uses `openai/gpt-oss-120b` on Groq.
