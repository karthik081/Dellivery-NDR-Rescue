# Architecture

TMS polling/client → FastAPI API and orchestration → local deterministic intent/safety layer → customer chat UI → idempotent TMS writes → SQLite conversation/action/timeline store → operations console.

The LLM is deliberately not required for transactional decisions in this pilot. The initial agent uses deterministic language/script and intent rules. If an LLM is added, send only masked text and use it for classification/drafting; validate its structured output and require explicit confirmation before a TMS write. PII masking is implemented in `app/agent.py`.

## Important deployment notes
- `ENABLE_EVAL_ENDPOINTS=true` enables the exact evaluator routes. Set it only on the evaluation deployment.
- `TMS_API_KEY` must be a secret environment variable, never committed.
- SQLite is suitable for a single-instance demonstration. Use managed PostgreSQL and a shared rate limiter for multi-instance production.
- Add a durable scheduled reminder worker and delivery-provider integration before claiming the reminder requirement is production-complete.
