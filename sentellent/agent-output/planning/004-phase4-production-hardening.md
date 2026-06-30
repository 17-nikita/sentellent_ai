# Phase 4: Multi-Tenancy, Async Workers, and Observability (Free-First)

**Target release:** v0.4.0  
**Constraint:** Use free/low-cost services now; design upgrade paths to paid AWS managed services later.

---

## Summary

Phase 4 extends the org-scoped foundation into true multi-user tenancy, async email ingestion via Celery+Redis, and production observability with Redis rate limiting, structured logs, CloudWatch, and optional Sentry free tier.

---

## Pillar 1 — Multi-Tenancy

- Domain-based org join on OAuth login (`acme.com` → shared org slug `acme-com`)
- First user is `owner`; subsequent same-domain users join as `member`
- Org API: `GET /api/v1/org`, `GET /api/v1/org/members` (owner-only)
- Migration `0004_phase4_multitenancy.py`: `organizations.email_domain`, `background_jobs` table
- Isolation tests for conversations, memory, and cross-org denial

---

## Pillar 2 — Background Email Ingestion

- Celery + Redis worker (`ingest_user_inbox` task)
- `POST /api/v1/workspace/ingest` → 202 + job id
- `GET /api/v1/jobs/{id}` → job status
- Triggers: manual ingest, OAuth connect, Celery Beat heartbeat
- Agent `fetch_recent_emails` async path via `EMAIL_INGEST_ASYNC_ENABLED`
- Docker Compose `worker` + `beat` services; ECS worker task in Terraform

---

## Pillar 3 — Rate Limiting, Logging, Observability

- Rate limits (Redis with in-memory fallback): auth 10/min, chat 20/min, ingest 5/hour
- structlog JSON request middleware with `request_id`, `user_id`, `organization_id`
- Optional Sentry via `SENTRY_DSN`
- Enhanced `/api/v1/health` with DB, Redis, and worker heartbeat checks

---

## Pillar 4 — Deploy

- ECS worker task definition + CloudWatch log group
- GitHub Actions deploy worker service on push to main
- `.env.example` updated with Celery, Sentry, and rate limit settings

---

## Done Criteria

1. Same-domain users share org; private data isolated per user
2. Workspace ingest enqueues async Gmail → memory pipeline
3. API returns 429 on rate limit breach
4. Structured logs include request and tenant context
5. Worker runs locally (`docker compose`) and on ECS
6. Sentry optional when configured

---

## Deferred (paid tier)

- SQS / Lambda ingestion
- Organization invites / SSO
- LLM memory extraction
- CloudWatch dashboards beyond defaults
