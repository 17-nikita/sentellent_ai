---
ID: 003
Origin: 003
UUID: 4e29b7a1
Status: OPEN
---

# Critique: Plan 003 Phase 3 Dynamic Long-Term Memory and LangGraph Persistence

**Artifact Path:** [agent-output/planning/003-phase3-dynamic-long-term-memory.md](/home/delll/Downloads/sentellent/agent-output/planning/003-phase3-dynamic-long-term-memory.md)
**Date:** 2026-06-17
**Status:** OPEN
**Review Type:** Pre-implementation plan review

## Changelog

| Date | Handoff | Request | Summary |
| --- | --- | --- | --- |
| 2026-06-17 | Critic | Re-review Phase 3 plan after revision | Revised plan is closer, but still not implementation-ready because ownership and checkpoint assumptions are not yet concrete enough |

## Value Statement Assessment

The value statement remains strong and aligned with the product direction: returning users should regain identity, preferences, and active context without re-teaching the assistant. The issue is not the intent; it is that the plan still does not translate that intent into a concrete storage and lifecycle contract that the current backend can implement without inventing policy during coding.

## Overview

The revision improved the plan by separating durable memory from checkpoint state and by calling out provenance, retention, and correction behavior. That makes the target architecture clearer, but it is still not implementation-ready for this code base.

The current backend has organization-scoped memory rows, no user-private/shared ownership fields, no checkpoint store, and only simple org-scoped memory search and extraction. The plan still leaves the key enforcement rules implicit, which means Implementer would have to decide policy while coding instead of executing a defined contract.

## Architectural Alignment

Current backend reality: [MemoryItem](../../backend/app/models/memory_item.py#L15) is still organization-scoped only, [MemoryService](../../backend/app/services/memory.py#L13) reads and writes only by `organization_id`, and the graph builds state in memory without persistence. The plan’s ownership model therefore cannot be inferred from the existing schema, and the checkpoint story cannot be inferred from the current graph implementation.

The choice of PostgreSQL for durable memory and LangGraph persistence for resumable state fits the stack. What is still missing is the contract between them: whether checkpoints are ephemeral execution state, how they are keyed when a conversation is reopened, and how deletion/replay behaves when durable memory remains but a checkpoint is cleared.

## Scope Assessment

The scope is better bounded than before, but the minimum shippable slice is still too broad for the current code base. It now includes durable memory, checkpoint persistence, memory correction, user controls, and fresh-session recovery. That is a valid release goal, but not yet a narrow implementation slice.

The residual scope risk is that several phrases still imply a rule without spelling out the operational contract. Examples are “user-private,” “organization-visible,” “explicit promotion,” “checkpoint records and memory records distinct,” and “fresh session restores identity, one preference, and one active context item.” Those are enforcement rules, not just product labels.

## Technical Debt Risks

The largest debt risk is allowing the code base to grow a second, implicit ownership model on top of the current organization-scoped tables. If the new plan is implemented by adding visibility flags without a first-class ownership contract, later deletion, correction, and recall logic will be brittle.

The second debt risk is treating checkpoint identity as an internal detail. If the thread key is not anchored to a stable product identity rule, the system can appear to resume correctly while actually restoring the wrong conversation state, which would be hard to diagnose after release.

## Findings

### 1. Memory ownership model is still not implementation-specific enough
- **Severity:** HIGH
- **Status:** OPEN
- **Location:** [agent-output/planning/003-phase3-dynamic-long-term-memory.md](../planning/003-phase3-dynamic-long-term-memory.md#L69), [backend/app/models/memory_item.py](../../backend/app/models/memory_item.py#L15), [backend/app/services/memory.py](../../backend/app/services/memory.py#L13)
- **Description:** The plan introduces `owner_user_id`, `visibility`, `source_kind`, and correction fields, but it still does not define the enforcement contract the backend needs. The current schema and service layer are organization-scoped only, so the implementation still has no answer for default ownership, who can read each visibility state, how promotion changes ownership, or how corrections and forgetting affect retrieval and deletion.
- **Impact:** Implementer would have to invent policy while coding, which risks inconsistent behavior across ingestion, retrieval, inspection, and deletion. That is the highest-risk place for privacy leakage and accidental cross-user recall.
- **Recommendation:** Define the storage-level ownership rules in the plan: default owner, allowed visibility states, promotion transition, read permissions, and deletion/correction semantics per state.

### 2. LangGraph checkpoint assumptions are not concrete enough
- **Severity:** HIGH
- **Status:** OPEN
- **Location:** [agent-output/planning/003-phase3-dynamic-long-term-memory.md](../planning/003-phase3-dynamic-long-term-memory.md#L83), [agent-output/planning/003-phase3-dynamic-long-term-memory.md](../planning/003-phase3-dynamic-long-term-memory.md#L37), [backend/app/agent/graph.py](../../backend/app/agent/graph.py#L35)
- **Description:** The plan says checkpoints are separate from durable memory and should be keyed by organization, user, and session identity, but it still does not define the stable identity rule. There is no checkpoint implementation in the current graph code, no established resume token, and no explicit rule for whether a reopened conversation reuses a conversation ID, a session ID, or a new thread key.
- **Impact:** Without a concrete checkpoint identity and lifecycle contract, the implementation can conflate replay state, conversation history, and durable memory. That creates a real risk of resuming the wrong session state after restart or deleting the wrong artifact during cleanup.
- **Recommendation:** Specify the exact checkpoint thread key source, the reopen/resume rule, and the separate deletion/replay behavior relative to durable memory.

### 3. Minimum shippable slice is still too broad for the current backend
- **Severity:** MEDIUM
- **Status:** OPEN
- **Location:** [agent-output/planning/003-phase3-dynamic-long-term-memory.md](../planning/003-phase3-dynamic-long-term-memory.md#L37), [agent-output/planning/003-phase3-dynamic-long-term-memory.md](../planning/003-phase3-dynamic-long-term-memory.md#L103)
- **Description:** The minimum shippable slice still bundles durable memory, checkpoint resume, correction controls, ingestion from multiple sources, tenant-safety validation, and frontend transparency. The current code base only has a simple org-scoped memory service and a stateless agent graph, so the slice is not yet cut into a first implementation increment the team can ship in order.
- **Impact:** Implementer may overbuild the release or stall trying to land every surface simultaneously. That increases schedule risk and makes it harder to verify the core contract of "remember across sessions" before layering in the rest.
- **Recommendation:** Narrow the first slice to the smallest end-to-end path that proves ownership and resume behavior, then mark the remaining ingestion and UI controls as follow-on hardening.

## Questions

There are no explicit `OPEN QUESTION` markers in the revised plan, but these still block implementation clarity:

- What is the exact storage contract for user-private versus organization-visible memory in the current schema and service layer?
- What is the checkpoint thread key, and is it stable across conversation reopen, resume, and deletion flows?
- Are checkpoints meant to survive memory deletion, or must they be cleared together with durable memory for a user/session?

## Risk Assessment

Medium-to-high risk remains. The plan is directionally sound and closer to the current backend, but the two governing contracts that matter most for implementation are still abstract: memory ownership and checkpoint identity. Until those are explicit, the implementation team will still be making architecture decisions inside code.

## Recommendations

1. Add a storage-level ownership contract for memory before implementation starts.
2. Define the LangGraph checkpoint identity and lifecycle rules in the plan, not in code comments.
3. Cut the minimum shippable slice down to the smallest end-to-end contract that proves ownership and resume behavior.
4. Add explicit deletion/replay semantics for memory versus checkpoint state.

## Revision History

- 2026-06-17: Initial critique created from revised plan 003.
- 2026-06-17: Re-review after latest plan revision; findings sharpened around ownership, checkpoint identity, and slice readiness.