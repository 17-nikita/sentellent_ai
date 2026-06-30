---
ID: 003
Origin: 003
UUID: 4e29b7a1
Status: Active
---

# Plan 003: Phase 3 Dynamic Long-Term Memory and LangGraph Persistence

**Target Release:** v0.3.0
**Epic Alignment:** Durable cross-session agent memory that learns from chat, email history, and actions using LangGraph persistence
**Status:** Active

## Changelog

| Date | Change | Rationale |
| --- | --- | --- |
| 2026-06-17 | Created Phase 3 implementation plan | Define the memory release that makes the agent remember who the user is without repeated reminders |
| 2026-06-17 | Revised Phase 3 implementation plan | Tighten scope, memory ownership, and LangGraph persistence assumptions for current code base |
| 2026-06-17 | Revised Phase 3 implementation plan again | Define storage-level ownership and checkpoint lifecycle so implementation can start |
| 2026-06-17 | Finalized implementation contracts | Add ownership matrix, checkpoint identity format, pgvector migration path, and Slice A/B/C/D ordering |

## Value Statement and Business Objective

As a returning user, I want the agent to restore my identity, preferences, and active work context across sessions, so that I can resume work without re-teaching it every time.

## Current Code Base Context

The current code base already has:

- tenant-scoped PostgreSQL tables for organizations, users, conversations, messages, tasks, and memory_items
- chat, Gmail, and Google Calendar integration surfaces
- a memory service that extracts simple facts from chat and email and stores org-scoped memory rows
- an agent graph that builds memory context per request but does not yet persist long-term agent state

Phase 3 does not replace that foundation. It upgrades it into durable long-term memory with explicit ownership, lineage, and recovery behavior.

## Implementation Slices

Phase 3 is delivered in ordered slices. **Slice A is the first implementation gate** and proves the core challenge requirement on its own.

### Slice A — user-scoped durable memory (implement first)

- Alembic migration: ownership/lifecycle columns + pgvector `embedding` column on `memory_items`
- `MemoryService` user-scoped filters, soft forget, correction update, conflict deduplication
- pgvector cosine search on PostgreSQL; JSON cosine fallback on SQLite (tests)
- Set `owner_user_id` on all memory creates (chat, email, calendar paths)
- Integration test: user teaches preference in conversation 1 → new conversation 2 recalls it

### Slice B — LangGraph checkpoint resume

- `langgraph-checkpoint-postgres` dependency; `PostgresSaver` in production, `InMemorySaver` in SQLite tests
- Checkpoint config wired into `ChiefOfStaffAgent.run()`
- Delete conversation clears checkpoint thread
- Test: checkpoint config and thread identity are stable per conversation

### Slice C — memory controls and UI

- API: `PATCH /memory/{id}`, `POST /memory/{id}/forget`, `POST /memory/{id}/pin`
- Minimal frontend panel: correct, forget, pin on [`frontend/src/pages/ChatPage.tsx`](../../frontend/src/pages/ChatPage.tsx)

### Slice D — defer post-deadline if needed

- LLM-based extraction replacing heuristics
- Calendar/task style learning enhancements
- Organization promotion flow

### Full release gate

Phase 3 ships when Slice A–C work together:

- a fresh session restores identity, one preference, and one active context item
- memory learned from chat and email persists and recalls in the next session
- the user can correct or forget a learned memory item and see that change affect later retrieval
- LangGraph checkpoints resume the same conversation thread after a restart
- tenant boundaries remain intact for durable memory and checkpointed state

Organization-visible sharing remains a controlled promotion path after the private-memory baseline (Slice D).

**Transcript vs checkpoint:** the `messages` table is the source of truth for conversation transcripts. LangGraph checkpoints store resumable graph execution state (tool rounds, in-flight agent state), not durable long-term memory.

## Objective

Deliver a production-grade dynamic long-term memory layer that:

- learns from chat, email history, calendar/task actions, and agent outputs
- persists durable agent state through LangGraph persistence and durable memory through PostgreSQL
- restores identity, preferences, and active context in a fresh session without user reminders
- keeps memory tenant-scoped, ownership-aware, auditable, and user-correctable
- preserves safe retention, deletion, and replay behavior for production use

Phase 3 is successful when a fresh session can recover at least one identity fact, one preference, and one active context item for the signed-in user, without the user having to restate them.

## Design Decisions and Trade-offs

- Use LangGraph persistence for resumable agent state and PostgreSQL for the durable memory record.
- Keep shared PostgreSQL with `organization_id` scoping rather than splitting databases per tenant, because the current architecture already depends on tenant-scoped relational data and the operational overhead of per-tenant databases is not justified in Phase 3.
- Model memory as hybrid by default: user-private for identity and personal preferences, organization-visible only when explicitly promoted by the user or when the memory is clearly shared context.
- Keep explicit memory records, provenance, and correction history as the source of truth. Semantic retrieval is an assistive layer, not the memory contract itself.
- Treat automatic learning as governed ingestion. Every learned item must carry source lineage, ownership, confidence, and visibility.

## Storage Contract

The current `memory_items` table is the base record. Phase 3 extends it with explicit ownership and lifecycle fields so implementation stays deterministic:

- `owner_user_id` for user-private memory ownership and permission checks
- `visibility` with values `private`, `organization`, and `promoted`
- `source_kind` with values like `chat`, `email`, `calendar`, `task`, `manual`
- `confidence_score` for retrieval ranking and candidate promotion
- `pinned_at`, `corrected_at`, and `forgotten_at` for user control and auditability
- `source_ref` and `source_excerpt` for provenance
- `checkpoint_namespace` and `checkpoint_thread_id` in a separate LangGraph checkpoint table

This keeps the durable memory record separate from the LangGraph resume state, which avoids conflating replay checkpoints with user-facing memory.

### Ownership Rules

- `private` memories belong to one user within one organization and are only visible to that user and trusted system components running on their behalf.
- `organization` memories belong to the organization and are visible to members of that organization.
- `promoted` memories begin as private but may be elevated to organization-visible only after explicit user action or a rule that marks the memory as shared by nature.
- `owner_user_id` is required for `private` and `promoted` records; it is null only for organization-owned records.
- default visibility for all learned memory is `private` unless explicitly promoted.
- delete, forget, and correction actions must always be constrained by the owner and visibility state.

### Ownership Enforcement Matrix

| Visibility | owner_user_id | Who can read | Who can write/update | Who can forget/delete |
| --- | --- | --- | --- | --- |
| `private` | required | owner only | owner + system ingestion on owner's behalf | owner only |
| `organization` | null | any org member | system ingestion only (no user edit in v0.3.0) | deferred (org admin) |
| `promoted` | required (original owner) | any org member | owner can demote back to private | owner only |

**Service-layer read filter (every list/search path):**

```sql
WHERE organization_id = :org_id
  AND forgotten_at IS NULL
  AND (
    owner_user_id = :user_id
    OR visibility IN ('organization', 'promoted')
  )
```

**Default on create:** `visibility='private'`, `owner_user_id=current_user.id`, `source_kind` from caller, `confidence_score=1.0`.

**Correction:** PATCH sets new `content`, re-embeds vector, sets `corrected_at=now()`, keeps same row `id`.

**Forget:** soft-delete only — set `forgotten_at=now()`; exclude from all retrieval; hard delete only via retention job.

**Conflict resolution:** same `memory_type` + embedding cosine similarity > 0.92 → update existing row content/confidence instead of inserting duplicate.

**Deferred in v0.3.0:** promotion endpoints and org-sharing UI (Slice D).

## Checkpoint Contract

LangGraph checkpoints are not the memory store. They are resumable execution state.

**Dependency:** `langgraph-checkpoint-postgres` — use `PostgresSaver.from_conn_string(settings.database_url)` in production; `InMemorySaver` for SQLite tests.

**Exact checkpoint config** (implemented in `app/agent/checkpoint.py`):

```python
def build_checkpoint_config(*, organization_id: UUID, user_id: UUID, conversation_id: UUID) -> dict:
    return {
        "configurable": {
            "thread_id": str(conversation_id),
            "checkpoint_ns": f"org/{organization_id}/user/{user_id}",
        }
    }
```

| Event | Behavior |
| --- | --- |
| Send message in existing conversation | Reuse `thread_id = conversation_id` |
| Create new conversation | New `conversation_id` → new thread; durable memory still loaded from `memory_items` |
| Reopen conversation after server restart | Resume checkpoint + reload messages from DB (messages table is transcript source of truth) |
| Delete conversation | Delete conversation row + messages + delete checkpoint thread for that `thread_id` |
| Forget memory | Does **not** delete checkpoints |
| Full session purge (future) | Explicit opt-in deletes both |

- reopening an existing conversation reuses the same checkpoint thread ID until the conversation is explicitly closed or archived
- checkpoint deletion and memory deletion are separate operations unless the user explicitly requests both
- deleting a checkpoint clears resumable state but must not erase durable memory records unless the user requested a full session purge
- a checkpoint may reference memory IDs, but it does not own them

### pgvector Migration Path

1. Add column `embedding vector(384)` on PostgreSQL (match `pgvector_embedding_dimensions`)
2. Backfill from existing `embedding_vector` JSON where present
3. Add HNSW index: `CREATE INDEX ... ON memory_items USING hnsw (embedding vector_cosine_ops)`
4. Keep `embedding_vector` JSON temporarily for SQLite test fallback and rollback safety

## Assumptions

- Phase 1 and Phase 2 are complete in the current code base, including authentication, organization management, chat workflows, task tracking, Gmail/Calendar OAuth connectivity, and agent tools for reading/summarizing email and viewing/creating calendar events.
- Shared PostgreSQL with tenant scoping, audit fields, 30-day conversation retention, and tenant-level deletion already exist and will be extended, not replaced.
- The current memory_items schema stores embeddings as a JSON stub and uses Python similarity search; Phase 3 will replace that path with pgvector-backed retrieval and indexed lookup.
- LangGraph persistence will use a PostgreSQL-backed checkpoint store keyed by organization, user, and conversation/session identity.
- Users should be able to inspect, correct, pin, and forget learned memory entries.
- Long-term memory should persist until the user deletes it or policy requires archival, while conversation transcripts continue to follow their existing retention policy.
- Redis remains transient session and caching infrastructure, not the source of truth for memory.

## Plan

1. Define the memory contract and lifecycle.
   - Classify memory into governed categories: identity facts, preferences, active context, commitments, communication style, and task state.
   - Define the ownership model for each category: user-private, organization-visible, or explicit promotion from private to shared.
   - Define which sources can create or update each category: chat, email history, calendar events, task actions, and explicit user corrections.
   - Set policies for confidence, conflict resolution, source lineage, retention, deletion, pinning, and user-visible correction.
   - Owns: Backend + AI/Agent.
   - Depends on: Existing tenant-scoped schema and Phase 2 integrations.

2. Add LangGraph persistence for agentic state.
   - Persist the active agent graph state so the agent can resume conversations and recover context after restarts or new sessions.
   - Use a PostgreSQL-backed LangGraph checkpoint store keyed by `organization_id`, `user_id`, and a stable session thread key derived from the active conversation.
   - Separate short-lived conversational state from durable long-term memory so the agent can recover context without treating every checkpoint as permanent truth.
   - Keep checkpoint records and memory records distinct so replay and deletion can be handled independently.
   - Owns: AI/Agent + Backend.
   - Depends on: Memory contract and PostgreSQL persistence layer.

3. Extend the durable memory store.
   - Extend the relational model to capture ownership, provenance, freshness, confidence, source references, pinning, and retrieval hints for long-term recall.
   - Replace the current JSON-based embedding stub with pgvector-backed semantic retrieval and the indexes required for common lookup paths.
   - Preserve the current tenant-scoped storage model and audit trail requirements.
   - Owns: Backend + Data.
   - Depends on: Memory contract and persistence design.

4. Build automatic memory ingestion from live interactions.
   - After chat turns, extract durable facts, preferences, and context updates when the user signals something meaningful.
   - After email reads, convert the content into memory candidates and persist the durable result automatically when it is relevant to the user’s ongoing work.
   - After calendar and task actions, capture communication style, scheduling habits, and execution patterns that improve future behavior.
   - When the source is ambiguous or the confidence is low, create a candidate memory for review instead of silently committing it as fact.
   - Owns: AI/Agent.
   - Depends on: LangGraph persistence and the memory lifecycle contract.

5. Build retrieval and context assembly for fresh sessions.
   - Compose the agent’s active context from durable memory, recent conversation state, open tasks, and recent source evidence.
   - Rank context by relevance, recency, confidence, and tenant/user ownership so the agent returns the right memory without flooding the prompt.
   - Ensure the agent can explain why a memory item was recalled when the user asks.
   - Owns: AI/Agent + Backend.
   - Depends on: Durable memory store and ingestion pipeline.

6. Add memory controls and transparency surfaces.
   - Expose user-facing controls to review learned memory, pin important items, correct wrong items, and forget stale items.
   - Surface the current active context so the user can see what the agent believes about them.
   - Keep the frontend scope minimal and focused on trust, inspection, and recovery.
   - Owns: Frontend + Backend.
   - Depends on: Retrieval layer and memory lifecycle contract.

7. Validate tenant safety, session recovery, and rollback behavior.
   - Verify that memory never crosses organization boundaries.
   - Verify that private memories stay private and shared memories only appear when the ownership model allows them.
   - Verify that the agent resumes from a fresh session with the expected identity, preferences, and active context.
   - Verify that memory deletion and correction alter future retrieval behavior.
   - Verify that the memory persistence path supports release rollback and data recovery procedures before production rollout.
   - Verify that checkpoint deletion and memory deletion behave separately unless the user requests a full session purge.
   - Owns: Backend + DevOps.
   - Depends on: All prior milestones.

8. Update version and release artifacts.
   - Align release metadata, changelog entries, and any project version markers with the Phase 3 target release.
   - Make the new memory capabilities visible to downstream agents and contributors so they can track what landed in v0.3.0.
   - Owns: DevOps + Roadmap.
   - Depends on: Finalized Phase 3 scope.

## Testing Strategy

The implementation should be validated with a layered approach:

- unit coverage for memory classification, ownership rules, conflict resolution, confidence scoring, and context ranking
- integration coverage for LangGraph persistence, PostgreSQL-backed memory storage, pgvector retrieval, and tenant scoping
- integration coverage for chat, email, calendar, and task-driven ingestion paths
- end-to-end coverage for session recovery, remembered preferences, memory correction, and memory deletion flows
- deployment validation for schema migration, rollback, and backup readiness before production release

## Validation

Phase 3 is successful when a returning user can open a fresh session and the agent still knows:

- who the user is
- their communication and scheduling preferences
- what is currently active in their work context
- which memories came from chat, email history, or actions

Operational checks should confirm:

- memory updates are persisted durably and recovered after restart
- active context is reconstructed without the user repeating prior preferences
- memory can be inspected, corrected, pinned, or deleted by the user
- tenant boundaries are preserved across all memory reads and writes
- private and shared memory visibility matches the ownership model
- the retention and archival behavior remains aligned with the current production policy
- the checkpoint store can restore a prior session thread without rebuilding context from scratch
- checkpoint deletion does not unexpectedly erase long-term memory unless explicitly requested

Implementation-ready release gate:

- Phase 3 may ship when private memory persistence, checkpoint resume, and memory correction all work end to end for one user session
- organization-sharing and memory promotion may follow after the private-memory baseline is stable

## Risks

- Automatic learning can produce false memories if confidence and conflict handling are too weak.
- Over-recalling stale data can make the assistant feel inconsistent or intrusive.
- Poor tenant scoping in memory reads or embeddings could leak context across organizations.
- Tight coupling between ingestion, retrieval, and action execution could make future memory changes expensive.
- Retrieval latency can grow if semantic recall is added without careful indexing and freshness rules.
- Over-sharing private memories into organization-visible context could create trust and privacy failures.
- A weak checkpoint identity scheme could make LangGraph persistence look correct while silently restoring the wrong session.

## Deliverables

- LangGraph persistence-backed memory state for durable session recovery
- Tenant-scoped, ownership-aware long-term memory model for identity, preferences, and active context
- LangGraph checkpoint namespace and thread identity contract
- Automatic ingestion from chat, email history, calendar, and task actions
- pgvector-backed retrieval and context assembly for fresh sessions
- Memory transparency and correction surfaces in the product UI
- Migration and release updates for the Phase 3 memory release

## Notes for Handoff

This plan intentionally keeps Phase 3 focused on memory intelligence, not new integrations. The value is in making the agent remember, recover, and explain its context across sessions without turning the system into an uncontrolled archive.