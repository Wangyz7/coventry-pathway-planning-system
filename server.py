from __future__ import annotations

import json
import mimetypes
import re
from dataclasses import dataclass
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from career_service import CareerService
from citation_builder import build_citations, flatten_citation_tags
from comparison_service import ComparisonService
from config import load_settings
from guardrails import GuardrailService
from llm_service import LlmService
from models import DataStore
from prompt_builder import (
    build_comparison_prompt,
    build_gap_explanation_prompt,
    build_qa_prompt,
    build_route_explanation_prompt,
    build_why_chain_prompt,
)
from response_schema import compare_response, error_response, evidence_response, plan_response, qa_response
from retrieval_service import RetrievalService
from reasoning_engine import ReasoningEngine, STATUS_LABELS, STATUS_SCORES

APP_VERSION = "2026.04.15.3"

SETTINGS = load_settings()
ROOT = SETTINGS.root_dir
DATA = DataStore(SETTINGS.data_dir)
ENGINE = ReasoningEngine(DATA)
RETRIEVAL = RetrievalService(DATA)
LLM = LlmService()
COMPARISON = ComparisonService(ENGINE, STATUS_LABELS)
GUARDRAILS = GuardrailService()
CAREERS = CareerService(
    SETTINGS.data_dir / "career_paths.json",
)

QUALIFICATION_ALIASES = {
    "A-level / 英国高中课程": "A-level",
    "BTEC / 职业教育课程": "BTEC",
    "IB / 国际文凭": "IB",
    "International / 国际体系": "International",
}

ENGLISH_ALIASES = {
    "已达到 IELTS 6.0 / IELTS 6.0 achieved": "IELTS 6.0 achieved",
    "已达到 IELTS 6.5 / IELTS 6.5 achieved": "IELTS 6.5 achieved",
    "IELTS 待补交 / IELTS pending": "IELTS pending",
    "可申请豁免 / Waiver possible": "Waiver possible",
    "需要参加语言考试 / Needs test": "Needs test",
}

CAMPUS_ALIASES = {
    "主校区 / Main campus": "Main campus",
    "城市校区 / City campus": "City campus",
    "均可 / Either": "Either",
}

MODE_ALIASES = {
    "全日制 / Full-time": "Full-time",
    "非全日制 / Part-time": "Part-time",
    "灵活模式 / Flexible": "Flexible",
}

SUBJECT_ALIASES = {
    "计算机科学 / Computer Science": "Computer Science",
    "商业分析 / Business Analytics": "Business Analytics",
    "工程学 / Engineering": "Engineering",
    "健康科学 / Health Sciences": "Health Sciences",
}

PRIMARY_ROUTE_SETS = {
    "Computer Science": {
        "main-route",
        "alt-route",
        "foundation-route",
    },
    "Business Analytics": {
        "analytics-route",
        "cu-business-route",
        "cu-business-foundation-route",
    },
    "Engineering": {
        "mechanical-route",
        "civil-route",
        "engineering-foundation-route",
        "cu-electro-route",
    },
    "Health Sciences": {
        "health-route",
        "cu-public-health-route",
        "cu-public-health-foundation-route",
    },
}

@dataclass
class ApiError(Exception):
    message: str
    status: int = HTTPStatus.BAD_REQUEST


def normalize_profile(payload: dict[str, Any]) -> dict[str, str]:
    profile = {
        "qualificationSystem": str(payload.get("qualificationSystem", "")).strip(),
        "predictedGrades": str(payload.get("predictedGrades", "")).strip().upper(),
        "englishStatus": str(payload.get("englishStatus", "")).strip(),
        "campusPreference": str(payload.get("campusPreference", "")).strip(),
        "studyMode": str(payload.get("studyMode", "")).strip(),
        "targetSubject": str(payload.get("targetSubject", "")).strip(),
    }

    profile["qualificationSystem"] = QUALIFICATION_ALIASES.get(profile["qualificationSystem"], profile["qualificationSystem"])
    profile["englishStatus"] = ENGLISH_ALIASES.get(profile["englishStatus"], profile["englishStatus"])
    profile["campusPreference"] = CAMPUS_ALIASES.get(profile["campusPreference"], profile["campusPreference"])
    profile["studyMode"] = MODE_ALIASES.get(profile["studyMode"], profile["studyMode"])
    profile["targetSubject"] = SUBJECT_ALIASES.get(profile["targetSubject"], profile["targetSubject"])

    missing = [key for key, value in profile.items() if not value]
    if missing:
        raise ApiError(f"Missing required profile fields: {', '.join(missing)}")

    return profile


def build_routes(profile: dict[str, str]) -> list[dict[str, Any]]:
    return ENGINE.build_routes(profile)


def requirement_fit(route: dict[str, Any], requirement_type: str) -> int:
    for check in route.get("requirementChecks", []):
        if check.get("type") != requirement_type:
            continue
        if check.get("passed"):
            return 2
        if check.get("close") or check.get("reviewRequired"):
            return 1
        return 0
    return 0


def route_type_rank(route_type: str) -> int:
    ordering = {
        "Year 1": 3,
        "Foundation": 2,
        "Top-up": 1,
        "Transfer": 1,
    }
    return ordering.get(route_type, 0)


def route_rank(route: dict[str, Any]) -> tuple[int, int, int, int, int, int]:
    return (
        STATUS_SCORES.get(route["status"], 0),
        requirement_fit(route, "subject"),
        requirement_fit(route, "campus"),
        requirement_fit(route, "studyMode"),
        -len(route.get("gapList", [])),
        route_type_rank(route.get("routeType", "")),
        1 if route.get("degreeType") in {"BSc", "BA", "BEng", "BBA"} else 0,
    )


def best_recommendation(routes: list[dict[str, Any]]) -> dict[str, Any]:
    route_candidates = [route for route in routes if route.get("programmeId")]
    return max(route_candidates, key=route_rank)


def top_alternatives(routes: list[dict[str, Any]], recommended_id: str, limit: int = 2) -> list[dict[str, Any]]:
    candidates = [route for route in routes if route.get("programmeId") and route.get("id") != recommended_id]
    return sorted(candidates, key=route_rank, reverse=True)[:limit]


def requirement_copy_for_type(route: dict[str, Any], requirement_type: str) -> tuple[str, str, dict[str, Any]] | None:
    for index, check in enumerate(route.get("requirementChecks", [])):
        if check.get("type") == requirement_type:
            requirements_cn = route.get("requirements", [])
            requirements_en = route.get("requirementsEn", [])
            return (
                requirements_cn[index] if index < len(requirements_cn) else "",
                requirements_en[index] if index < len(requirements_en) else "",
                check,
            )
    return None


def extract_grade_goal(question: str, qualification_system: str) -> str | None:
    if qualification_system == "A-level":
        match = re.search(r"(?<![A-Z*])(?:A\*|A|B|C|D|E){2,4}(?![A-Z*])", question.upper())
        return match.group(0) if match else None
    if qualification_system == "BTEC":
        match = re.search(r"(?<![A-Z*])(?:D\*|D|M|P){2,4}(?![A-Z*])", question.upper())
        return match.group(0) if match else None
    if qualification_system in {"IB", "International"}:
        match = re.search(r"\b([2-4]\d)\s*(?:POINTS?)?\b", question.upper())
        return f"{match.group(1)} points" if match else None
    return None


def generalized_qa_fallback(
    profile: dict[str, str],
    question: str,
    recommended: dict[str, Any],
    routes: list[dict[str, Any]],
    citations: list[dict[str, Any]],
    provider: str = "template",
) -> dict[str, Any]:
    alternatives = top_alternatives(routes, recommended["id"])
    alt_cn = "；".join(
        f"{route['titleCn']}（{STATUS_LABELS[route['status']]['cn']}）" for route in alternatives
    ) or "当前没有更强的备选路径。"
    alt_en = "; ".join(
        f"{route['titleEn']} ({STATUS_LABELS[route['status']]['en']})" for route in alternatives
    ) or "There are no stronger alternatives at the moment."
    gap_cn = "；".join(recommended.get("gapList", [])[:2]) if recommended.get("gapList") else "当前没有明显未满足项。"
    gap_en = " ".join(recommended.get("gapListEn", [])[:2]) if recommended.get("gapListEn") else "There are no major unmet conditions at present."
    why_cn = "；".join(recommended.get("whyChain", [])[:3]) if recommended.get("whyChain") else "系统已基于当前规则完成路径分析。"
    why_en = " ".join(recommended.get("whyChainEn", [])[:3]) if recommended.get("whyChainEn") else "The system has completed route analysis under the current rules."
    profile_cn = (
        f"{profile['qualificationSystem']} / {profile['predictedGrades']} / {profile['englishStatus']} / "
        f"{profile['campusPreference']} / {profile['studyMode']} / {profile['targetSubject']}"
    )
    profile_en = (
        f"{profile['qualificationSystem']} / {profile['predictedGrades']} / {profile['englishStatus']} / "
        f"{profile['campusPreference']} / {profile['studyMode']} / {profile['targetSubject']}"
    )

    return {
        "answerCn": (
            f"针对“{question}”，系统会结合你当前的学生画像与前期分析结果回答。"
            f"当前画像为：{profile_cn}。"
            f"当前优先推荐路径是 {recommended['titleCn']}，状态为“{STATUS_LABELS[recommended['status']]['cn']}”。"
            f"主要判断依据包括：{why_cn}。"
            f"当前最值得关注的差距是：{gap_cn}。"
            f"其他可参考路径包括：{alt_cn}"
        ),
        "answerEn": (
            f'For "{question}", the system answers by combining your current student profile with the existing analysis result. '
            f"Your current profile is: {profile_en}. "
            f'The leading recommendation is {recommended["titleEn"]}, with status "{STATUS_LABELS[recommended["status"]]["en"]}". '
            f"The main reasoning is: {why_en}. "
            f"The most important gaps to watch are: {gap_en}. "
            f"Other relevant pathways include: {alt_en}"
        ),
        "citations": flatten_citation_tags(citations[:2]),
        "retrievedChunks": citations,
        "retrievalMode": "local-rag",
        "llmProvider": provider,
    }


def summary_copy(profile: dict[str, str], routes: list[dict[str, Any]]) -> dict[str, str]:
    recommended = best_recommendation(routes)
    status = STATUS_LABELS[recommended["status"]]
    return {
        "cn": (
            f"{profile['targetSubject']} 目标规划：学生当前偏好为 {profile['campusPreference']}、{profile['studyMode']}，"
            f"系统当前最优推荐为 {recommended['titleCn']}，状态为 {status['cn']}。"
        ),
        "en": (
            f"{profile['targetSubject']} plan with {profile['campusPreference']} and {profile['studyMode']}. "
            f"The strongest current recommendation is {recommended['titleEn']} with status {status['en']}."
        ),
    }


def career_projection(profile: dict[str, str]) -> dict[str, Any]:
    subject_path = CAREERS.get_path(profile["targetSubject"])

    return {
        "profile": profile,
        "subject": profile["targetSubject"],
        "headline": {
            "cn": subject_path["headlineCn"],
            "en": subject_path["headlineEn"],
        },
        "overview": {
            "cn": subject_path["overviewCn"],
            "en": subject_path["overviewEn"],
        },
        "basis": {
            "cn": subject_path.get("basisCn", ""),
            "en": subject_path.get("basisEn", ""),
        },
        "roles": [
            {"cn": cn, "en": en}
            for cn, en in zip(subject_path["rolesCn"], subject_path["rolesEn"])
        ],
        "industries": [
            {"cn": cn, "en": en}
            for cn, en in zip(subject_path["industriesCn"], subject_path["industriesEn"])
        ],
        "skills": [
            {"cn": cn, "en": en}
            for cn, en in zip(subject_path["skillsCn"], subject_path["skillsEn"])
        ],
        "sources": subject_path.get("sources", []),
        "milestones": subject_path["milestones"],
    }


def generate_pathway_result(profile: dict[str, str]) -> dict[str, Any]:
    routes = build_routes(profile)
    edges = build_graph_edges(routes)
    recommended_route_id = best_recommendation(routes)["id"]
    return {
        "profile": profile,
        "routes": routes,
        "edges": edges,
        "graph": build_graph_payload(routes, edges, profile["targetSubject"]),
        "summary": summary_copy(profile, routes),
        "recommendedRouteId": recommended_route_id,
        "dataModel": {
            "programmes": len(DATA.programmes),
            "entryRoutes": len(DATA.entry_routes),
            "qualifications": len(DATA.qualifications),
            "requirements": len(DATA.requirements),
            "evidence": len(DATA.evidence),
        },
    }


def route_details(profile: dict[str, str], route_id: str) -> dict[str, Any]:
    routes = build_routes(profile)
    route = next((item for item in routes if item["id"] == route_id), None)
    if route is None:
        raise ApiError(f"Unknown route id: {route_id}", HTTPStatus.NOT_FOUND)
    retrieval = RETRIEVAL.retrieve(
        f"Explain the route decision for {route['titleEn']}",
        profile,
        route_id=route_id,
        route=route,
        top_k=3,
    )
    evidence_gate = GUARDRAILS.evidence_check(retrieval.chunks)
    citations = build_citations(retrieval.chunks)
    explanation = llm_route_explanation(profile, route, retrieval.chunks) if evidence_gate.allowed else {
        "summaryCn": evidence_gate.answer_cn or route["explanationCn"],
        "summaryEn": evidence_gate.answer_en or route["explanationEn"],
        "provider": "guardrail",
        "error": evidence_gate.reason,
    }
    why_chain = llm_why_chain_explanation(profile, route, retrieval.chunks) if evidence_gate.allowed else {
        "whyChainCn": route.get("whyChain", []),
        "whyChainEn": route.get("whyChainEn", []),
        "provider": "guardrail",
        "error": evidence_gate.reason,
    }
    gap_explanation = llm_gap_explanation(profile, route, retrieval.chunks) if evidence_gate.allowed else {
        "gapSummaryCn": evidence_gate.answer_cn or "当前证据不足，建议人工核对。",
        "gapSummaryEn": evidence_gate.answer_en or "Evidence is insufficient; manual checking is recommended.",
        "provider": "guardrail",
        "error": evidence_gate.reason,
    }
    rule_gate = GUARDRAILS.rule_consistency_check(route, explanation["summaryCn"], explanation["summaryEn"])
    if not rule_gate.allowed:
        explanation = {
            "summaryCn": rule_gate.answer_cn or route["explanationCn"],
            "summaryEn": rule_gate.answer_en or route["explanationEn"],
            "provider": "guardrail",
            "error": rule_gate.reason,
        }
    route["assistantExplanationCn"] = explanation["summaryCn"]
    route["assistantExplanationEn"] = explanation["summaryEn"]
    route["assistantWhyChainCn"] = why_chain["whyChainCn"]
    route["assistantWhyChainEn"] = why_chain["whyChainEn"]
    route["assistantGapSummaryCn"] = gap_explanation["gapSummaryCn"]
    route["assistantGapSummaryEn"] = gap_explanation["gapSummaryEn"]
    route["retrievedCitations"] = citations
    providers = [
        explanation.get("provider", "template"),
        why_chain.get("provider", "template"),
        gap_explanation.get("provider", "template"),
    ]
    actual_provider = "openai" if "openai" in providers else "guardrail" if "guardrail" in providers else "template"
    health = LLM.health()
    return {
        "route": route,
        "statusLabel": STATUS_LABELS[route["status"]],
        "retrieval": {
            "mode": "local-rag",
            "chunks": citations,
            "guardrail": evidence_gate.reason,
        },
        "llm": {
            "configured": health.configured,
            "ready": health.ready,
            "provider": actual_provider,
            "model": health.model,
            "error": None if actual_provider == "openai" else explanation.get("error") or gap_explanation.get("error") or why_chain.get("error") or health.error,
        },
    }


def what_if_result(current_profile: dict[str, str], modified_profile: dict[str, str]) -> dict[str, Any]:
    baseline = [route for route in build_routes(current_profile) if route.get("programmeId")]
    updated = [route for route in build_routes(modified_profile) if route.get("programmeId")]
    diffs = COMPARISON.compare(baseline, updated)
    result = {
        "baselineProfile": current_profile,
        "scenarioProfile": modified_profile,
        "diffs": diffs,
    }
    result["summary"] = llm_comparison_summary(current_profile, modified_profile, diffs)
    return result


def llm_route_explanation(profile: dict[str, str], route: dict[str, Any], chunks: list[Any]) -> dict[str, Any]:
    prompt = build_route_explanation_prompt(profile, route, chunks)
    llm_result = LLM.generate(prompt)
    if llm_result.ok:
        return {
            "summaryCn": llm_result.payload.get("summary_cn", route["explanationCn"]),
            "summaryEn": llm_result.payload.get("summary_en", route["explanationEn"]),
            "provider": llm_result.provider,
            "error": llm_result.error,
        }
    return {
        "summaryCn": route["explanationCn"],
        "summaryEn": route["explanationEn"],
        "provider": llm_result.provider,
        "error": llm_result.error,
    }


def llm_comparison_summary(
    baseline_profile: dict[str, str],
    scenario_profile: dict[str, str],
    diffs: list[dict[str, Any]],
) -> dict[str, str]:
    prompt = build_comparison_prompt(baseline_profile, scenario_profile, diffs)
    llm_result = LLM.generate(prompt)
    if llm_result.ok:
        return {
            "cn": llm_result.payload.get("summary_cn", "系统已计算出场景差异。"),
            "en": llm_result.payload.get("summary_en", "The system has computed the scenario deltas."),
        }

    improved = [item for item in diffs if item["trend"]["tone"] == "status-positive"]
    worsened = [item for item in diffs if item["trend"]["tone"] == "status-negative"]
    return {
        "cn": f"对比结果显示：改善 {len(improved)} 条路径，变差 {len(worsened)} 条路径，其余状态保持不变。",
        "en": f"The comparison shows {len(improved)} improved routes, {len(worsened)} worsened routes, and the rest unchanged.",
    }


def llm_why_chain_explanation(profile: dict[str, str], route: dict[str, Any], chunks: list[Any]) -> dict[str, Any]:
    prompt = build_why_chain_prompt(profile, route, chunks)
    llm_result = LLM.generate(prompt)
    if llm_result.ok:
        return {
            "whyChainCn": llm_result.payload.get("why_chain_cn", route.get("whyChain", [])),
            "whyChainEn": llm_result.payload.get("why_chain_en", route.get("whyChainEn", [])),
            "provider": llm_result.provider,
            "error": llm_result.error,
        }
    return {
        "whyChainCn": route.get("whyChain", []),
        "whyChainEn": route.get("whyChainEn", []),
        "provider": llm_result.provider,
        "error": llm_result.error,
    }


def llm_gap_explanation(profile: dict[str, str], route: dict[str, Any], chunks: list[Any]) -> dict[str, Any]:
    prompt = build_gap_explanation_prompt(profile, route, chunks)
    llm_result = LLM.generate(prompt)
    fallback_cn = "；".join(route.get("gapList", [])) if route.get("gapList") else "当前没有检测到明显差距。"
    fallback_en = " ".join(route.get("gapListEn", [])) if route.get("gapListEn") else "No major gaps are currently detected."
    if llm_result.ok:
        return {
            "gapSummaryCn": llm_result.payload.get("gap_summary_cn", fallback_cn),
            "gapSummaryEn": llm_result.payload.get("gap_summary_en", fallback_en),
            "provider": llm_result.provider,
            "error": llm_result.error,
        }
    return {
        "gapSummaryCn": fallback_cn,
        "gapSummaryEn": fallback_en,
        "provider": llm_result.provider,
        "error": llm_result.error,
    }


def qa_answer(profile: dict[str, str], question: str, route_id: str | None = None) -> dict[str, Any]:
    routes = build_routes(profile)
    recommended = best_recommendation(routes)
    route_lookup = {route["id"]: route for route in routes if route.get("id")}
    context_route = route_lookup.get(route_id or "", recommended)
    lower = question.lower()
    retrieval = RETRIEVAL.retrieve(question, profile, route_id=context_route["id"], route=context_route, top_k=4)
    evidence_gate = GUARDRAILS.evidence_check(retrieval.chunks)
    citations = build_citations(retrieval.chunks)

    if not evidence_gate.allowed:
        fallback = generalized_qa_fallback(profile, question, context_route, routes, citations, provider="guardrail")
        fallback["answerCn"] = f"{evidence_gate.answer_cn}{fallback['answerCn']}"
        fallback["answerEn"] = f"{evidence_gate.answer_en} {fallback['answerEn']}"
        fallback["citations"] = []
        return fallback

    if SETTINGS.use_llm_qa:
        prompt = build_qa_prompt(profile, question, routes, retrieval.chunks)
        llm_result = LLM.generate(prompt)
        if llm_result.ok:
            citation_ids = llm_result.payload.get("citation_ids", [])
            filtered = [item for item in citations if item["id"] in citation_ids] or citations[:2]
            citation_gate = GUARDRAILS.citation_check(flatten_citation_tags(filtered))
            if not citation_gate.allowed:
                fallback = generalized_qa_fallback(profile, question, context_route, routes, citations, provider="guardrail")
                fallback["answerCn"] = f"{citation_gate.answer_cn}{fallback['answerCn']}"
                fallback["answerEn"] = f"{citation_gate.answer_en} {fallback['answerEn']}"
                fallback["citations"] = []
                return fallback
            return {
                "answerCn": llm_result.payload.get("answer_cn", ""),
                "answerEn": llm_result.payload.get("answer_en", ""),
                "citations": flatten_citation_tags(filtered),
                "retrievedChunks": citations,
                "retrievalMode": "local-rag",
                "llmProvider": llm_result.provider,
            }

    if (
        ("why" in lower and "not eligible" in lower)
        or ("why" in lower and "eligible" in lower and "route" in lower)
        or ("为什么" in question and ("不符合" in question or "不能" in question))
    ):
        focus_route = context_route
        if route_id is None and recommended.get("routeType") == "Foundation":
            focus_route = recommended
            direct_candidates = [
                route
                for route in routes
                if route.get("programmeId") and route.get("routeType") not in {"Foundation", "Top-up", "Transfer"}
            ]
            subject_passed_candidates = [
                route
                for route in direct_candidates
                if any(
                    check.get("type") == "subject" and check.get("passed")
                    for check in route.get("requirementChecks", [])
                )
            ]
            subject_close_candidates = [
                route
                for route in direct_candidates
                if any(
                    check.get("type") == "subject" and check.get("close")
                    for check in route.get("requirementChecks", [])
                )
            ]
            if subject_passed_candidates:
                direct_candidates = subject_passed_candidates
            elif subject_close_candidates:
                direct_candidates = subject_close_candidates
            if direct_candidates:
                focus_route = max(direct_candidates, key=route_rank)

        main_gap_cn = "；".join(focus_route["gapList"][:2]) if focus_route["gapList"] else "当前没有显著 gap。"
        main_gap_en = " ".join(focus_route["gapListEn"][:2]) if focus_route["gapListEn"] else "No major gaps are currently detected."
        prefix_cn = ""
        prefix_en = ""
        if route_id is None and focus_route["id"] != recommended["id"]:
            prefix_cn = f"系统当前把 {recommended['titleCn']} 作为更稳妥的过渡路径；如果看最接近的直录路径，"
            prefix_en = f"The system currently treats {recommended['titleEn']} as the safer transition route; for the closest direct-entry route, "
        return {
            "answerCn": (
                f"{prefix_cn}当前关注路径 {focus_route['titleCn']} 的状态为“{STATUS_LABELS[focus_route['status']]['cn']}”。"
                f"系统检测到的关键原因包括：{main_gap_cn}"
            ),
            "answerEn": (
                f'{prefix_en}the current focus route {focus_route["titleEn"]} is "{STATUS_LABELS[focus_route["status"]]["en"]}". '
                f"Key detected reasons include: {main_gap_en}"
            ),
            "citations": flatten_citation_tags(citations[:2]),
            "retrievedChunks": citations,
            "retrievalMode": "local-rag",
            "llmProvider": "template",
        }

    if "bbb" in lower or "abb" in lower or "成绩" in question or "grades" in lower or "grade" in lower:
        target_grade = extract_grade_goal(question, profile["qualificationSystem"])
        if target_grade:
            scenario_profile = dict(profile)
            scenario_profile["predictedGrades"] = target_grade
            scenario_routes = build_routes(scenario_profile)
            scenario_best = best_recommendation(scenario_routes)
            scenario_status = STATUS_LABELS[scenario_best["status"]]
            current_status = STATUS_LABELS[recommended["status"]]
            if scenario_best["id"] == recommended["id"]:
                answer_cn = (
                    f"如果成绩变成 {target_grade}，当前最优路径仍会是 {scenario_best['titleCn']}，"
                    f"状态从“{current_status['cn']}”变为“{scenario_status['cn']}”。"
                )
                answer_en = (
                    f"If your grades become {target_grade}, the strongest route remains {scenario_best['titleEn']}, "
                    f'with status shifting from "{current_status["en"]}" to "{scenario_status["en"]}".'
                )
            else:
                answer_cn = (
                    f"如果成绩变成 {target_grade}，当前最优路径会从 {recommended['titleCn']} 调整为 {scenario_best['titleCn']}，"
                    f"对应状态为“{scenario_status['cn']}”。"
                )
                answer_en = (
                    f"If your grades become {target_grade}, the strongest route would switch from "
                    f'{recommended["titleEn"]} to {scenario_best["titleEn"]}, with status "{scenario_status["en"]}".'
                )
            return {
                "answerCn": answer_cn,
                "answerEn": answer_en,
                "citations": flatten_citation_tags(citations[:2]),
                "retrievedChunks": citations,
                "retrievalMode": "local-rag",
                "llmProvider": "template",
            }

        grade_requirement = requirement_copy_for_type(context_route, "grade")
        grade_line_cn, grade_line_en, _ = grade_requirement or (
            "当前路径暂无独立成绩规则说明。",
            "No dedicated grade rule is configured for the current route.",
            {},
        )
        return {
            "answerCn": f"当前选中路径 {context_route['titleCn']} 的成绩要求是：{grade_line_cn}。你当前填写的成绩是 {profile['predictedGrades']}。",
            "answerEn": f"The grade requirement for the selected route {context_route['titleEn']} is: {grade_line_en}. Your current submitted grade is {profile['predictedGrades']}.",
            "citations": flatten_citation_tags(citations[:2]),
            "retrievedChunks": citations,
            "retrievalMode": "local-rag",
            "llmProvider": "template",
        }

    if "ielts" in lower or "english" in lower or "英语" in question or "语言" in question:
        english_requirement = requirement_copy_for_type(context_route, "english")
        english_line_cn, english_line_en, english_check = english_requirement or (
            "当前路径暂无独立英语规则说明。",
            "No dedicated English rule is configured for the current route.",
            {"actual": profile["englishStatus"]},
        )
        return {
            "answerCn": (
                f"当前选中路径 {context_route['titleCn']} 的英语要求是：{english_line_cn}。"
                f"你当前的英语状态为 {english_check.get('actual', profile['englishStatus'])}。"
            ),
            "answerEn": (
                f"The English requirement for the selected route {context_route['titleEn']} is: {english_line_en}. "
                f"Your current English status is {english_check.get('actual', profile['englishStatus'])}."
            ),
            "citations": flatten_citation_tags(citations[:2]),
            "retrievedChunks": citations,
            "retrievalMode": "local-rag",
            "llmProvider": "template",
        }

    if (
        "campus" in lower
        or "mode" in lower
        or "subject" in lower
        or "校区" in question
        or "模式" in question
        or "专业" in question
    ):
        return {
            "answerCn": (
                f"当前选中的路径是 {context_route['titleCn']}。系统会同时检查目标专业、校区偏好和学习方式，"
                f"因此不同输入会改变可行路径与推荐顺序。"
            ),
            "answerEn": (
                f"The selected route is {context_route['titleEn']}. "
                f"The system checks target subject, campus preference, and study mode together, so changing them alters route feasibility and ranking."
            ),
            "citations": flatten_citation_tags(citations[:2]),
            "retrievedChunks": citations,
            "retrievalMode": "local-rag",
            "llmProvider": "template",
        }

    if (
        "最适合" in question
        or "推荐" in question
        or "哪条路径" in question
        or "哪个路径" in question
        or "什么路径" in question
        or "which route" in lower
        or "best route" in lower
        or "suit me" in lower
    ):
        top_gap_cn = "；".join(recommended.get("gapList", [])[:2]) if recommended.get("gapList") else "当前没有明显未满足项。"
        top_gap_en = " ".join(recommended.get("gapListEn", [])[:2]) if recommended.get("gapListEn") else "There are no major unmet conditions at present."
        return {
            "answerCn": (
                f"当前最适合你的路径是 {recommended['titleCn']}，状态为“{STATUS_LABELS[recommended['status']]['cn']}”。"
                f"系统会优先考虑你的目标专业、校区偏好、学习方式以及当前成绩与语言状态。{top_gap_cn}"
            ),
            "answerEn": (
                f"The route that currently fits you best is {recommended['titleEn']}, with status "
                f'"{STATUS_LABELS[recommended["status"]]["en"]}". The system prioritizes your target subject, '
                f"campus preference, study mode, grades, and English status. {top_gap_en}"
            ),
            "citations": flatten_citation_tags(citations[:2]),
            "retrievedChunks": citations,
            "retrievalMode": "local-rag",
            "llmProvider": "template",
        }

    return generalized_qa_fallback(profile, question, context_route, routes, citations, provider="template")


def build_graph_payload(routes: list[dict[str, Any]], edges: list[list[str]], target_subject: str) -> dict[str, Any]:
    primary_routes = PRIMARY_ROUTE_SETS.get(target_subject, set())
    nodes = [
        {
            "id": route["id"],
            "labelCn": route["titleCn"],
            "labelEn": route["titleEn"],
            "shortCn": route["shortCn"],
            "shortEn": route["shortEn"],
            "status": route["status"],
            "x": route["x"],
            "y": route["y"],
            "campus": route.get("campus", ""),
            "faculty": route.get("faculty", ""),
            "studyMode": route.get("studyMode", ""),
            "routeType": route.get("routeType", ""),
            "primaryVisible": route["id"] in primary_routes if primary_routes else (
                any(
                    check.get("type") == "subject" and check.get("passed")
                    for check in route.get("requirementChecks", [])
                ) and route.get("routeType") in {"Year 1", "Foundation"}
            ),
            "relevant": any(
                check.get("type") == "subject" and (check.get("passed") or check.get("close") or check.get("reviewRequired"))
                for check in route.get("requirementChecks", [])
            ),
        }
        for route in routes
    ]
    edge_payload = [
        {
            "from": edge[0],
            "to": edge[1],
            "label": "progression",
        }
        for edge in edges
    ]
    return {"nodes": nodes, "edges": edge_payload}


def build_graph_edges(routes: list[dict[str, Any]]) -> list[list[str]]:
    route_nodes = [route for route in routes if route.get("programmeId")]
    foundation_ids = [route["id"] for route in route_nodes if route.get("routeType") == "Foundation"]
    direct_ids = [route["id"] for route in route_nodes if route.get("routeType") != "Foundation"]

    edges: list[list[str]] = [["profile", "screening"]]
    edges.extend([["screening", route_id] for route_id in direct_ids])
    edges.extend([["screening", route_id] for route_id in foundation_ids])

    if foundation_ids:
        for route_id in direct_ids:
            for foundation_id in foundation_ids:
                edges.append([route_id, foundation_id])
    return edges


def evidence_detail(evidence_id: str) -> dict[str, Any]:
    evidence = next((item for item in DATA.evidence if item.evidenceId == evidence_id), None)
    if evidence is None:
        raise ApiError(f"Unknown evidence id: {evidence_id}", HTTPStatus.NOT_FOUND)
    related_chunks = [
        item.__dict__
        for item in DATA.evidence_chunks
        if item.sourceUrl == evidence.sourceUrl or item.sourceTitle == evidence.sourceTitle
    ]
    return evidence_response(evidence.__dict__, related_chunks)


class ApiHandler(BaseHTTPRequestHandler):
    server_version = "PathwayPrototype/0.2"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            llm_health = LLM.health()
            self.send_json(
                {
                    "ok": True,
                    "version": APP_VERSION,
                    "service": "pathway-api",
                    "retrievalMode": "local-rag",
                    "dataModel": {
                        "programmes": len(DATA.programmes),
                        "entryRoutes": len(DATA.entry_routes),
                        "requirements": len(DATA.requirements),
                        "evidence": len(DATA.evidence),
                        "evidenceChunks": len(DATA.evidence_chunks),
                    },
                    "llm": {
                        "configured": llm_health.configured,
                        "ready": llm_health.ready,
                        "provider": llm_health.provider,
                        "model": llm_health.model,
                        "error": llm_health.error,
                    },
                }
            )
            return
        if parsed.path == "/api/data-model":
            self.send_json(
                {
                    "programmes": [item.__dict__ for item in DATA.programmes],
                    "entryRoutes": [item.__dict__ for item in DATA.entry_routes],
                    "qualifications": [item.__dict__ for item in DATA.qualifications],
                    "requirements": [item.__dict__ for item in DATA.requirements],
                    "evidence": [item.__dict__ for item in DATA.evidence],
                    "evidenceChunks": [item.__dict__ for item in DATA.evidence_chunks],
                }
            )
            return
        if parsed.path.startswith("/api/evidence/"):
            evidence_id = parsed.path.removeprefix("/api/evidence/").strip()
            self.send_json(evidence_detail(evidence_id))
            return
        self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            payload = self.read_json()
            if parsed.path == "/api/profile/submit":
                profile = normalize_profile(payload)
                self.send_json(
                    {
                        "profile": profile,
                        "message": {
                            "cn": "学生画像已接收并标准化。",
                            "en": "Student profile received and normalized.",
                        },
                    }
                )
                return

            if parsed.path == "/api/pathways/generate":
                profile = normalize_profile(payload.get("profile", payload))
                self.send_json(generate_pathway_result(profile))
                return

            if parsed.path == "/api/plan":
                profile = normalize_profile(payload.get("profile", payload))
                result = generate_pathway_result(profile)
                self.send_json(
                    plan_response(
                        result["profile"],
                        result["summary"],
                        result["routes"],
                        result["graph"],
                        result["recommendedRouteId"],
                    )
                )
                return

            if parsed.path == "/api/routes/details":
                profile = normalize_profile(payload.get("profile", {}))
                route_id = str(payload.get("routeId", "")).strip()
                if not route_id:
                    raise ApiError("routeId is required")
                self.send_json(route_details(profile, route_id))
                return

            if parsed.path == "/api/pathways/what-if":
                current_profile = normalize_profile(payload.get("currentProfile", {}))
                modified_profile = normalize_profile(payload.get("modifiedProfile", {}))
                result = what_if_result(current_profile, modified_profile)
                self.send_json(
                    compare_response(
                        result["baselineProfile"],
                        result["scenarioProfile"],
                        result["summary"],
                        result["diffs"],
                    )
                )
                return

            if parsed.path == "/api/compare":
                current_profile = normalize_profile(payload.get("currentProfile", {}))
                modified_profile = normalize_profile(payload.get("modifiedProfile", {}))
                result = what_if_result(current_profile, modified_profile)
                self.send_json(
                    compare_response(
                        result["baselineProfile"],
                        result["scenarioProfile"],
                        result["summary"],
                        result["diffs"],
                    )
                )
                return

            if parsed.path == "/api/careers":
                profile = normalize_profile(payload.get("profile", payload))
                self.send_json(career_projection(profile))
                return

            if parsed.path == "/api/qa":
                profile = normalize_profile(payload.get("profile", {}))
                question = str(payload.get("question", "")).strip()
                route_id = str(payload.get("routeId", "")).strip() or None
                if not question:
                    raise ApiError("question is required")
                result = qa_answer(profile, question, route_id=route_id)
                self.send_json(
                    qa_response(
                        result["answerCn"],
                        result["answerEn"],
                        result["citations"],
                        {
                            "mode": result["retrievalMode"],
                            "provider": result["llmProvider"],
                            "chunks": result["retrievedChunks"],
                        },
                        {
                            "provider": result["llmProvider"],
                            "guarded": result["llmProvider"] == "guardrail",
                        },
                    )
                )
                return

            self.send_json(error_response("Not found", "not_found"), HTTPStatus.NOT_FOUND)
        except ApiError as error:
            self.send_json(error_response(error.message, "api_error"), error.status)
        except json.JSONDecodeError:
            self.send_json(error_response("Invalid JSON body", "invalid_json"), HTTPStatus.BAD_REQUEST)
        except Exception as error:  # pragma: no cover
            self.send_json(error_response(f"Internal server error: {error}", "internal_error"), HTTPStatus.INTERNAL_SERVER_ERROR)

    def read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def serve_static(self, path: str) -> None:
        target = "index.html" if path in {"/", ""} else path.lstrip("/")
        file_path = (ROOT / target).resolve()
        if ROOT not in file_path.parents and file_path != ROOT:
            self.send_json(error_response("Forbidden", "forbidden"), HTTPStatus.FORBIDDEN)
            return
        if not file_path.exists() or not file_path.is_file():
            self.send_json(error_response("File not found", "file_not_found"), HTTPStatus.NOT_FOUND)
            return

        content_type, _ = mimetypes.guess_type(str(file_path))
        data = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args: Any) -> None:
        return


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 8000), ApiHandler)
    print("Serving on http://127.0.0.1:8000")
    server.serve_forever()


if __name__ == "__main__":
    main()
