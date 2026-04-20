from __future__ import annotations

import json
from typing import Any

from models import EvidenceChunk


def _chunks_to_context(chunks: list[EvidenceChunk]) -> list[dict[str, str]]:
    return [
        {
            "chunkId": chunk.chunkId,
            "programmeName": chunk.programmeName,
            "routeType": chunk.routeType,
            "requirementType": chunk.requirementType,
            "sourceTitle": chunk.sourceTitle,
            "sourceUrl": chunk.sourceUrl,
            "text": chunk.chunkText,
        }
        for chunk in chunks
    ]


def build_qa_prompt(
    profile: dict[str, str],
    question: str,
    routes: list[dict[str, Any]],
    chunks: list[EvidenceChunk],
) -> str:
    recommended_route = next(
        (
            route
            for route in routes
            if route.get("programmeId")
            and route.get("status") in {"eligible", "conditionally eligible", "adviser review", "foundation available"}
        ),
        next((route for route in routes if route.get("programmeId")), None),
    )
    route_summary = [
        {
            "routeId": route["id"],
            "titleEn": route.get("titleEn"),
            "titleCn": route.get("titleCn"),
            "status": route.get("status"),
            "requirementsEn": route.get("requirementsEn", []),
            "requirements": route.get("requirements", []),
            "gapListEn": route.get("gapListEn", []),
            "gapList": route.get("gapList", []),
            "whyChainEn": route.get("whyChainEn", []),
            "whyChain": route.get("whyChain", []),
        }
        for route in routes
        if route.get("programmeId")
    ]
    payload = {
        "profile": profile,
        "question": question,
        "currentAnalysis": {
            "recommendedRouteId": recommended_route.get("id") if recommended_route else "",
            "recommendedRouteCn": recommended_route.get("titleCn") if recommended_route else "",
            "recommendedRouteEn": recommended_route.get("titleEn") if recommended_route else "",
            "recommendedStatus": recommended_route.get("status") if recommended_route else "",
            "recommendedGapsCn": recommended_route.get("gapList", []) if recommended_route else [],
            "recommendedGapsEn": recommended_route.get("gapListEn", []) if recommended_route else [],
            "recommendedWhyChainCn": recommended_route.get("whyChain", []) if recommended_route else [],
            "recommendedWhyChainEn": recommended_route.get("whyChainEn", []) if recommended_route else [],
        },
        "routes": route_summary,
        "evidenceChunks": _chunks_to_context(chunks),
    }
    return (
        "You are an admissions explanation assistant for a pathway planning prototype. "
        "Answer the student's question using four inputs together: the student profile, the current rule-based analysis result, "
        "the route summaries, and the retrieved evidence chunks. "
        "The structured rule result is always the source of truth. Retrieved evidence can only be used to support, explain, and cite the answer. "
        "Do not invent any admissions criteria, route, score threshold, or policy. "
        "If the evidence is insufficient, say so explicitly. "
        "If the student asks an open-ended question, answer it in relation to the current recommended route and the current feasible alternatives. "
        "Prefer concise, direct explanations in both Chinese and English.\n\n"
        "Return valid JSON only with keys answer_cn, answer_en, and citation_ids. "
        "citation_ids must be a list of chunkId values taken from evidenceChunks.\n\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )


def build_route_explanation_prompt(
    profile: dict[str, str],
    route: dict[str, Any],
    chunks: list[EvidenceChunk],
) -> str:
    payload = {
        "profile": profile,
        "route": {
            "titleCn": route.get("titleCn"),
            "titleEn": route.get("titleEn"),
            "status": route.get("status"),
            "whyChain": route.get("whyChain", []),
            "whyChainEn": route.get("whyChainEn", []),
            "gapList": route.get("gapList", []),
            "gapListEn": route.get("gapListEn", []),
            "requirements": route.get("requirements", []),
            "requirementsEn": route.get("requirementsEn", []),
        },
        "evidenceChunks": _chunks_to_context(chunks),
    }
    return (
        "You explain a route decision for an admissions prototype. "
        "The route status has already been decided by rules. "
        "Summarize it clearly for the student with no new facts.\n\n"
        "Return JSON with keys summary_cn and summary_en.\n\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )


def build_why_chain_prompt(
    profile: dict[str, str],
    route: dict[str, Any],
    chunks: list[EvidenceChunk],
) -> str:
    payload = {
        "profile": profile,
        "route": {
            "titleCn": route.get("titleCn"),
            "titleEn": route.get("titleEn"),
            "status": route.get("status"),
            "requirementChecks": route.get("requirementChecks", []),
            "whyChain": route.get("whyChain", []),
            "whyChainEn": route.get("whyChainEn", []),
        },
        "evidenceChunks": _chunks_to_context(chunks),
    }
    return (
        "You explain the rule-based why chain for an admissions route. "
        "Keep the rule outcome fixed. Rephrase the logic into a short, auditable chain that stays close to the evidence.\n\n"
        "Return JSON with keys why_chain_cn and why_chain_en, both arrays of 3 to 5 items.\n\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )


def build_gap_explanation_prompt(
    profile: dict[str, str],
    route: dict[str, Any],
    chunks: list[EvidenceChunk],
) -> str:
    payload = {
        "profile": profile,
        "route": {
            "titleCn": route.get("titleCn"),
            "titleEn": route.get("titleEn"),
            "status": route.get("status"),
            "gapList": route.get("gapList", []),
            "gapListEn": route.get("gapListEn", []),
            "requirementChecks": route.get("requirementChecks", []),
        },
        "evidenceChunks": _chunks_to_context(chunks),
    }
    return (
        "You explain unmet conditions for an admissions route. "
        "Use the structured gap list and requirement checks as the source of truth. "
        "Do not introduce any new admissions criteria.\n\n"
        "Return JSON with keys gap_summary_cn and gap_summary_en.\n\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )


def build_comparison_prompt(
    baseline_profile: dict[str, str],
    scenario_profile: dict[str, str],
    diffs: list[dict[str, Any]],
) -> str:
    payload = {
        "baselineProfile": baseline_profile,
        "scenarioProfile": scenario_profile,
        "diffs": diffs,
    }
    return (
        "You summarize what changed between two admissions planning scenarios. "
        "The status deltas are already computed by rules. Explain them briefly and clearly.\n\n"
        "Return JSON with keys summary_cn and summary_en.\n\n"
        f"{json.dumps(payload, ensure_ascii=False, indent=2)}"
    )
