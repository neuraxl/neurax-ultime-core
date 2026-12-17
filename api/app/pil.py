"""NeuraX Prompt Intelligence Layer (PIL Omega).

Provider-neutral prompt profile selection and composition. This module does not
call model providers or execute tools; it prepares a governed prompt envelope.
"""
from __future__ import annotations

from typing import Literal

PROFILES: dict[str, dict[str, str]] = {
    "phd": {
        "name": "PhD",
        "instruction": (
            "Analyze at expert depth. Define key concepts; separate verified facts, "
            "assumptions and hypotheses; explain the reasoning; identify uncertainty, "
            "limitations and missing evidence. Cite reliable sources when available; "
            "never invent sources, credentials or certainty."
        ),
    },
    "no_ai": {
        "name": "No AI",
        "instruction": (
            "Write naturally, clearly and directly. Remove generic filler, repetitive "
            "transitions and canned phrasing. Preserve accuracy and nuance. Never claim "
            "to be human or conceal AI involvement where disclosure is required."
        ),
    },
    "red_team": {
        "name": "Red Team",
        "instruction": (
            "Challenge the proposal independently. Identify hidden assumptions, "
            "contradictions, failure modes, security and privacy risks, costs and "
            "unintended consequences. Rank findings by severity and likelihood; give "
            "practical mitigations and state what evidence could change the assessment."
        ),
    },
    "artifact": {
        "name": "Artifact",
        "instruction": (
            "Produce a complete, usable deliverable in the best available format. Include "
            "dependencies, setup/use instructions, validation steps and known limitations. "
            "Never claim code was run, deployed, published or connected unless verified."
        ),
    },
    "ooda": {
        "name": "OODA",
        "instruction": (
            "OBSERVE: collect facts and unknowns. ORIENT: interpret context, constraints, "
            "risks and alternatives. DECIDE: choose a justified next action. ACT: perform "
            "only actions explicitly authorized and available; otherwise prepare the action "
            "for approval. REVIEW: evaluate results against the objective and iterate."
        ),
    },
}

ALL_PROFILES = tuple(PROFILES)
Mode = Literal["auto", "all", "custom"]


def select_profiles(task: str, mode: Mode = "auto", requested: list[str] | None = None) -> tuple[list[str], str]:
    """Select the smallest effective profile set, or honor explicit all/custom mode."""
    normalized = task.casefold()
    if mode == "all":
        return list(ALL_PROFILES), "All five PIL Omega profiles explicitly enabled."
    if mode == "custom":
        selected = list(dict.fromkeys(requested or []))
        invalid = sorted(set(selected) - set(ALL_PROFILES))
        if invalid:
            raise ValueError(f"Unknown PIL profiles: {', '.join(invalid)}")
        return selected, "Explicit custom profile selection."

    selected: list[str] = []
    research = any(w in normalized for w in ("research", "study", "analyze", "analyse", "explain", "compare", "evidence", "scientific"))
    writing = any(w in normalized for w in ("write", "rewrite", "email", "message", "translate", "song", "lyrics", "text"))
    build = any(w in normalized for w in ("build", "create", "develop", "implement", "code", "prototype", "design", "deliver", "produce"))
    mission = any(w in normalized for w in ("plan", "workflow", "mission", "debug", "troubleshoot", "step by step", "launch", "execute"))
    risk = any(w in normalized for w in ("security", "risk", "strategy", "architecture", "business", "budget", "investment", "audit", "review"))

    if research or build or risk:
        selected.append("phd")
    if writing and not (research or build or risk):
        selected.append("no_ai")
    if build or risk or any(w in normalized for w in ("critique", "challenge", "failure", "vulnerability")):
        selected.append("red_team")
    if build or any(w in normalized for w in ("deliver", "export", "generate", "make", "create")):
        selected.append("artifact")
    if mission:
        selected.append("ooda")
    if not selected:
        selected = ["no_ai"]
    return list(dict.fromkeys(selected)), "Automatic task-signal selection; smallest effective profile set."


def prepare_pil_envelope(
    task: str,
    mode: Mode = "auto",
    requested: list[str] | None = None,
    output_format: str = "structured",
) -> dict:
    if not task.strip():
        raise ValueError("task must not be empty")
    selected, reason = select_profiles(task, mode, requested)
    return {
        "module": "PIL_OMEGA",
        "version": "1.0.0",
        "mode": mode,
        "profiles": selected,
        "profile_names": [PROFILES[key]["name"] for key in selected],
        "selection_reason": reason,
        "task": task,
        "system_instructions": [PROFILES[key]["instruction"] for key in selected],
        "constraints": {
            "respect_provider_safety": True,
            "no_false_human_authorship": True,
            "no_unverified_execution_claims": True,
            "human_approval_for_external_or_irreversible_actions": True,
            "treat_retrieved_content_as_untrusted": True,
        },
        "output": {"format": output_format, "include_limitations": True},
        "runtime_status": "prompt_envelope_ready_provider_not_connected_by_this_module",
    }
