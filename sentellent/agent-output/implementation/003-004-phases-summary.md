# Phase 3 & Phase 4 — What We Built and Why It Matters

**Releases:** v0.3.0 (Phase 3) · v0.4.0 (Phase 4)  
**Audience:** Developers and reviewers who want a clear picture of what changed after Phase 2 (Gmail, Calendar, chat).

---

## Before Phase 3 & 4 (Phase 2 baseline)

Phase 2 gave us a working chief-of-staff agent with:

- Google OAuth, Gmail read, Google Calendar
- Chat UI with conversations and basic memory extraction
- One organization per user (solo workspace)
- Email fetch **inline** during agent tool calls (slow, blocks chat)
- No durable cross-session memory contract, no user memory controls
- No API rate limits, minimal observability

Phases 3 and 4 turn that prototype into something closer to a **production multi-user product**.

---

# Phase 3 — Dynamic Long-Term Memory (v0.3.0)

## What we did

Phase 3 made the agent **remember you across sessions** with explicit ownership, user controls, and resumable agent state.

### Slice A — User-scoped durable memory

| Area | Implementation |
|------|----------------|
| **Database** | Migration `0003_phase3_memory` — added `owner_user_id`, `visibility`, lifecycle fields (`pinned_at`, `corrected_at`, `forgotten_at`), and pgvector `embedding` on `memory_items` |
| **Memory service** | User-scoped read/write filters; only you see your private memories within an org |
| **Search** | pgvector cosine similarity on PostgreSQL; hash-based fallback for SQLite tests |
| **Learning sources** | Chat messages, Gmail snippets, calendar actions — all tagged with owner and source type |
| **Tests** | Cross-session recall: teach a preference in Conversation 1 → recalled in Conversation 2 |

### Slice B — LangGraph checkpoint persistence

| Area | Implementation |
|------|----------------|
| **Checkpoints** | `PostgresSaver` (production) / in-memory (tests) wired into `ChiefOfStaffAgent` |
| **Resume** | Same conversation thread survives server restarts |
| **Cleanup** | Deleting a conversation clears its checkpoint thread |
| **Startup** | Checkpoint schema ensured at app lifespan (avoids transaction errors on first message) |

### Slice C — Memory controls (API + UI)

| Endpoint / UI | Purpose |
|---------------|---------|
| `PATCH /api/v1/memory/{id}` | Correct a wrong memory |
| `POST /api/v1/memory/{id}/forget` | Soft-delete a memory |
| `POST /api/v1/memory/{id}/pin` | Pin important facts for retrieval |
| **ChatPage sidebar** | Edit, Pin, Forget buttons on each memory item |

### Slice D — Deferred

- LLM-based memory extraction (still heuristic)
- Org-wide memory promotion / sharing
- Deeper calendar/task learning

## Benefits of Phase 3

1. **No re-teaching every session** — Preferences like *"I hate 9 AM meetings"* persist and influence scheduling in new conversations.

2. **Trust and control** — Users can correct, forget, or pin memories instead of fighting a black box.

3. **Privacy within an org** — Memories are owned by the user who created them; teammates do not see your private facts by default.

4. **Provenance** — Each memory carries source type (chat, email, calendar) so you know where a fact came from.

5. **Semantic recall** — pgvector search finds relevant memories even when wording differs from the original.

6. **Resilient conversations** — LangGraph checkpoints let long tool-heavy threads resume after restarts without losing in-flight agent state.

7. **Production-shaped schema** — Ownership, visibility, and lifecycle columns are the foundation for audit, compliance, and org-sharing later.

---

# Phase 4 — Multi-Tenancy, Async Workers, Observability (v0.4.0)

## What we did

Phase 4 extended the org-scoped foundation into **true multi-user tenancy**, **background email ingestion**, and **production hardening** using free/low-cost services first.

### Pillar 1 — Multi-tenancy

| Area | Implementation |
|------|----------------|
| **Org join on login** | Same email domain → shared org (`acme.com` → slug `acme-com`); first user is `owner`, later users are `member` |
| **Migration** | `0004_phase4_multitenancy` — `organizations.email_domain`, `background_jobs` table |
| **Org API** | `GET /api/v1/org` (org info + member count), `GET /api/v1/org/members` (owner-only) |
| **Isolation** | Conversations, messages, private memory, and jobs scoped by `organization_id` + `user_id` |

### Pillar 2 — Background email ingestion (Celery + Redis)

| Area | Implementation |
|------|----------------|
| **Job model** | `BackgroundJob` — status, type, idempotency key, payload, result, errors |
| **Worker** | Celery app + `ingest_user_inbox` task (Gmail → memory_items) |
| **API** | `POST /api/v1/workspace/ingest` (202 + job id), `GET /api/v1/jobs/{id}` |
| **Triggers** | Manual ingest, OAuth connect, optional Celery Beat heartbeat |
| **Agent tool** | `fetch_recent_emails` — async path when `EMAIL_INGEST_ASYNC_ENABLED=true`; sync fallback when `false` |
| **Docker / ECS** | `worker` + `beat` in Docker Compose; ECS worker task + CloudWatch logs in Terraform |

### Pillar 3 — Rate limiting, logging, observability

| Area | Implementation |
|------|----------------|
| **Rate limits** | Auth 10/min per IP, chat 20/min per user, ingest 5/hour per user (Redis with in-memory fallback) |
| **Structured logs** | structlog JSON middleware — `request_id`, `method`, `path`, `status`, `duration_ms`, `user_id`, `organization_id` |
| **Sentry** | Optional init when `SENTRY_DSN` is set |
| **Health** | `/api/v1/health` extended with DB ping, Redis ping, worker heartbeat (`worker:heartbeat`) |

### Pillar 4 — Deploy

| Area | Implementation |
|------|----------------|
| **Terraform** | ECS worker task definition, service, CloudWatch log group |
| **CI/CD** | GitHub Actions deploy worker on push to main |
| **Docs** | `.env.example` updated with Celery, Sentry, rate limit, async ingest settings |

## Benefits of Phase 4

1. **Real team product** — Colleagues at the same company domain share one workspace org without manual invites (v0.4 demo model).

2. **Data isolation** — Same org, different users: private conversations and memories stay separate.

3. **Non-blocking email** — Inbox sync runs in the background; chat stays responsive under Gmail API latency.

4. **Scalable ingestion path** — Celery + Redis today; upgrade path to SQS/Lambda later without rewriting task logic.

5. **Abuse protection** — Rate limits on auth, chat, and ingest reduce cost spikes and basic DoS risk.

6. **Debuggability in production** — Structured logs with request and tenant IDs flow to CloudWatch; optional Sentry for errors.

7. **Operational visibility** — Health check reports database, Redis, and worker status before users hit errors.

8. **Idempotent jobs** — One ingest per user per day key avoids duplicate Gmail pulls and quota waste.

---

# How Phase 3 and Phase 4 Work Together

```mermaid
flowchart LR
  subgraph phase3 [Phase 3 Memory]
    Chat[Chat / Email / Calendar]
    MemoryDB[(memory_items)]
    Checkpoint[(LangGraph checkpoints)]
    Chat --> MemoryDB
    Chat --> Checkpoint
  end

  subgraph phase4 [Phase 4 Platform]
    Org[Domain-based org join]
    Worker[Celery worker]
    Redis[(Redis)]
    Logs[structlog → CloudWatch]
    Org --> MemoryDB
    Worker --> Redis
    Worker --> MemoryDB
    API[FastAPI] --> Logs
  end
```

- **Phase 3** defines *what* is remembered and *who* owns it.
- **Phase 4** defines *how many users* share a workspace, *how email is ingested without blocking chat*, and *how the system is observed and protected in production*.

---

# Key configuration (Phase 4)

| Variable | Purpose | Typical local value |
|----------|---------|---------------------|
| `CELERY_BROKER_URL` | Celery message broker | Empty → uses `REDIS_URL`, or `redis://localhost:6379/0` |
| `CELERY_RESULT_BACKEND` | Task result store | Same as broker |
| `CELERY_TASK_ALWAYS_EAGER` | Run tasks inline (no worker) | `false` for real async; `true` for simple local dev |
| `SENTRY_DSN` | Error tracking | Empty locally; set in production from sentry.io |
| `EMAIL_INGEST_ASYNC_ENABLED` | Background vs sync email fetch | `false` for real inbox answers in chat; `true` + worker for async pipeline |

### Important note on inbox questions

When `EMAIL_INGEST_ASYNC_ENABLED=true`, the agent tool returns *"Processing inbox…"* instead of live Gmail data. The LLM may **hallucinate** email summaries if it answers before the worker finishes. For reliable inbox answers in chat, use:

```env
EMAIL_INGEST_ASYNC_ENABLED=false
```

Or run Redis + Celery worker and ask again after the job completes.

---

# What to run locally (full Phase 4 stack)

```bash
# Terminal 1 — Redis
docker compose up redis -d

# Terminal 2 — Backend
cd backend && source venv/bin/activate
alembic upgrade head
uvicorn app.main:app --port 8000 --reload

# Terminal 3 — Celery worker (if async ingest enabled)
celery -A app.workers.celery_app worker -l info

# Terminal 4 — Frontend
cd frontend && npm run dev
```

---

# Test coverage snapshot

After Phase 3 + 4, the backend includes tests for:

- Cross-session memory recall (`test_memory_phase3.py`)
- Checkpoint identity (`test_checkpoint.py`)
- Same-domain org join and isolation (`test_multitenancy_phase4.py`)
- Background job enqueue and ingest task (`test_phase4_worker.py`)
- Rate limits and enhanced health (`test_phase4_observability.py`)

**41 backend tests passing** at v0.4.0.

---

# Still deferred (future paid / post-deadline work)

| Item | Phase |
|------|-------|
| LLM-based memory extraction | Phase 3 Slice D |
| Org memory promotion / sharing | Phase 3 Slice D |
| SQS / Lambda ingestion | Phase 4 upgrade |
| Organization invites / SSO | Phase 4+ |
| CloudWatch dashboards and alarms | Phase 4+ |

---

# Related documents

- [Phase 3 plan](../planning/003-phase3-dynamic-long-term-memory.md)
- [Phase 4 plan](../planning/004-phase4-production-hardening.md)
- [Phase 3 critique](../critiques/003-phase3-dynamic-long-term-memory-critique.md)
