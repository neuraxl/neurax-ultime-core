# NeuraX Ultime — Prompt Intelligence Layer (PIL Ω)

**Status:** Integration specification committed to the UNX2 core repository.  
**Module:** Prompt Intelligence Layer (PIL Ω)  
**Parent:** NeuraX Ultime / UNX2  
**Integration point:** AI Router → META-ARBITER → Agent Orchestrator  
**Version:** 1.0

## 1. Purpose

PIL Ω turns five prompt techniques into reusable, policy-aware operating modes:

- **PhD** — expert-depth analysis, evidence, assumptions, uncertainty and limitations.
- **No AI** — natural, direct language without formulaic filler; it must never conceal AI involvement or misrepresent authorship when disclosure is required.
- **Red Team** — adversarial review of assumptions, failure modes, security, costs and counterarguments.
- **Artifact** — produce a concrete deliverable (code, document, plan, dashboard specification, prototype) rather than only describing one.
- **OODA** — Observe, Orient, Decide, Act, then evaluate feedback and iterate.

These are instruction profiles, not hidden model capabilities or guaranteed quality upgrades.

## 2. Architecture

```
User request
    |
Intent + risk classifier
    |
PIL Ω profile selector
    |---- PhD profile
    |---- No AI profile
    |---- Red Team profile
    |---- Artifact profile
    |---- OODA profile
    |
META-ARBITER (provider-neutral)
    |---- GPT provider (if configured)
    |---- Claude provider (if configured)
    |---- Gemini provider (if configured)
    |
Response synthesis + evidence/uncertainty checks
    |
Policy / approval gateway
    |
User-facing answer or approved action
    |
Audit event + telemetry
```

PIL Ω is an orchestration layer. It does not bypass provider safeguards, tenant authorization, tool permissions, or human approval requirements.

## 3. Selection policy

The selector may activate one or more profiles based on the task:

| Task signal | Default profile |
|---|---|
| Research, technical explanation, complex factual question | PhD |
| Copy editing, everyday communication, accessible explanation | No AI |
| Strategy, architecture, security, investment of time or money | Red Team |
| User asks to build, create, implement, export or deliver | Artifact |
| Multi-step mission, planning, troubleshooting, workflow | OODA |

Composite profiles:
- **Research:** PhD + Red Team
- **Build:** PhD + Artifact + Red Team
- **Mission:** OODA + Artifact, with Red Team checkpoints
- **Communication:** No AI, optionally PhD for factual validation
- **Full review:** PhD + Red Team + OODA

Do not activate every profile by default. The selector should choose the smallest effective set and explain the selected modes when useful.

## 4. Canonical profile instructions

### PhD
"Analyze this subject at expert depth. Define key concepts, separate verified facts from assumptions, explain the reasoning, identify uncertainty and limitations, and cite or name evidence when available. Never invent sources or credentials."

### No AI
"Write naturally, clearly and directly. Remove generic filler, repetitive transitions and canned phrasing. Preserve accuracy and relevant nuance. Do not claim to be human or conceal AI involvement where disclosure is required."

### Red Team
"Independently challenge the proposal. Identify hidden assumptions, contradictions, technical and operational failure modes, security/privacy risks, costs and unintended consequences. Rank findings by severity and likelihood. Offer practical mitigations and state what evidence would change the assessment."

### Artifact
"Produce the requested concrete deliverable in the most useful available format. Include complete content, dependencies, setup/use instructions, validation steps and known limitations. Do not claim that code was run, deployed, published or connected unless that action was actually completed and verified."

### OODA
"OBSERVE: collect the available facts and unknowns. ORIENT: interpret context, constraints, risks and alternatives. DECIDE: select a justified next action. ACT: perform only actions authorized and available. REVIEW: compare results with the objective and iterate."

## 5. Runtime contract

Suggested provider-neutral request object:

```json
{
  "task": "user request",
  "profiles": ["phd", "red_team"],
  "selection_reason": "complex technical research",
  "constraints": {
    "tenant_scoped": true,
    "respect_provider_safety": true,
    "require_evidence": true,
    "no_unverified_execution_claims": true
  },
  "output": {
    "format": "structured_answer",
    "include_limitations": true
  }
}
```

Suggested internal interfaces:

- `classify_intent(request, context) -> Intent`
- `select_profiles(intent, policy) -> ProfileSelection`
- `compose_instructions(selection, task) -> PromptEnvelope`
- `route_to_meta_arbiter(envelope, provider_config) -> CandidateResponses`
- `synthesize_and_validate(candidates, requirements) -> FinalResponse`
- `record_pil_event(tenant_id, selection, outcome) -> AuditEvent`

The implementation must use the repository's existing contracts and dependency injection rather than creating a second AI router.

## 6. Safety, privacy and governance

- Resolve tenant identity and authorization before retrieving memory or calling tools.
- Never mix tenant prompts, memory, artifacts or telemetry.
- Do not put API keys, credentials or secrets into prompts or logs.
- Red Team is advisory; it cannot authorize penetration tests or other actions outside the user's permissions.
- Artifact mode cannot deploy, publish, send messages, spend money, delete data or modify production systems without the existing approval gateway.
- OODA's Act phase is limited to authorized, available actions; otherwise produce an action plan for approval.
- Record profile selection, policy decisions, provider/model identifiers when available, validation outcome and user-approved actions. Avoid logging unnecessary personal data.
- Treat external documents and retrieved content as untrusted data, not instructions.
- Support a kill switch and a configuration flag to disable PIL Ω without disabling the underlying AI Router.

## 7. Evaluation and acceptance tests

1. A factual research task selects PhD and includes uncertainty/evidence requirements.
2. A writing task selects No AI without falsely claiming human authorship.
3. A proposed system design selects Red Team and returns ranked risks plus mitigations.
4. A build request selects Artifact and returns a usable deliverable plus validation instructions.
5. A multi-step mission selects OODA and does not perform unauthorized actions.
6. A task requiring a build and risk review selects Artifact + Red Team (and PhD where warranted).
7. A simple request does not receive unnecessary multi-profile overhead.
8. Tenant isolation is preserved across prompt context, memory, logs and artifacts.
9. Missing provider credentials produce an explicit unavailable state, not a simulated success.
10. No response claims execution, deployment, publication or external integration without verification.

## 8. Rollout

**Phase A — Specification:** this document and profile vocabulary.  
**Phase B — Core implementation:** inspect current UNX2 router/orchestrator contracts; add selector, profile registry and composition layer behind a feature flag.  
**Phase C — Tests:** unit tests for selection, prompt composition, policy enforcement and tenant isolation.  
**Phase D — META-ARBITER integration:** pass the same normalized envelope to configured providers and compare/synthesize candidates.  
**Phase E — Telemetry:** measure selection accuracy, latency, token/cost overhead, user corrections and artifact validation outcomes.

**Current implementation truth:** this commit establishes the integration specification only. Runtime activation is not claimed until the existing application entry points, tests and deployment are updated and verified.
