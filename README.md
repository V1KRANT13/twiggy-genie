# Twiggy Genie

Food ordering for AI assistants: a commerce API, a remote MCP server and a web agent that uses the same MCP tools.

**Live:** https://twiggy-genie-jrff.onrender.com
**MCP endpoint:** https://twiggy-genie-jrff.onrender.com/mcp (Streamable HTTP, bearer token)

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
Model: `openai/gpt-oss-120b` on Groq's free tier. If a run that needs a cart ends without one, the script sends one follow-up asking to add the best option.

- Intents attempted: 25
- Completed: 19. Intents 20–25 errored, most likely due to Groq's rate limit.
- Task success: 16/19 completed (16/25 counting errors as failures)
- Constraint violations in completed runs: 0
- Average over completed runs: 2.2 tool calls, 28.1 s latency (includes rate-limit waits), 5,154 tokens
- Cost: $0 on the free tier

Failures:
- Intents 7 and 14 (dairy-free vegetarian dinner under ₹350) ended with an empty cart.
- Intent 5 (10 paneer biryanis) never built a cart above ₹2,000, so the second confirmation was not exercised.


Intents 20-25 were rerun on `openai/gpt-oss-20b`: all 6 completed, 4 passed (intents 20 and 23 failed), 0 violations.

Combined over both models: 20/25 passed, 0 constraint violations, 2.0 tool calls, 25.2 s latency and 4,937 tokens on average. Full tables: `eval_results_120b.md` (1-19) and `eval_results.md` (20-25).

## AI usage log
- Claude (Anthropic) generated the code (backend, MCP server, agent, React UI, eval script, tests) and drafts of these documents.
- I set up and ran the project, tested it, reported bugs and directed the UI changes.
- At runtime the agent uses `openai/gpt-oss-20b` on Groq; the main eval (intents 1-19) used `openai/gpt-oss-120b`.
