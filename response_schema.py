from __future__ import annotations

from typing import Any


def split_routes(routes: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    eligible_statuses = {"eligible", "conditionally eligible", "adviser review", "foundation available"}
    eligible = [route for route in routes if route.get("programmeId") and route["status"] in eligible_statuses]
    ineligible = [route for route in routes if route.get("programmeId") and route["status"] not in eligible_statuses]
    return eligible, ineligible


def plan_response(
    profile: dict[str, str],
    summary: dict[str, str],
    routes: list[dict[str, Any]],
    graph: dict[str, Any],
    recommended_route_id: str,
    citations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    eligible_routes, ineligible_routes = split_routes(routes)
    recommended_route = next((route for route in routes if route.get("id") == recommended_route_id), None)
    return {
        "summary": summary,
        "profile": profile,
        "recommended_route_id": recommended_route_id,
        "recommended_route": recommended_route,
        "eligible_routes": eligible_routes,
        "ineligible_routes": ineligible_routes,
        "gaps": {
            "recommended": recommended_route.get("gapList", []) if recommended_route else [],
        },
        "why_chain": {
            "recommended": recommended_route.get("whyChain", []) if recommended_route else [],
        },
        "citations": citations or [],
        "graph": graph,
        "routes": routes,
    }


def compare_response(
    baseline_profile: dict[str, str],
    scenario_profile: dict[str, str],
    summary: dict[str, str],
    diffs: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "summary": summary,
        "baselineProfile": baseline_profile,
        "scenarioProfile": scenario_profile,
        "baseline_profile": baseline_profile,
        "diffs": diffs,
        "scenario_profile": scenario_profile,
        "route_changes": diffs,
        "gaps": {
            "changed_routes": [item for item in diffs if item.get("baselineGaps") != item.get("scenarioGaps")],
        },
        "citations": [],
    }


def qa_response(
    answer_cn: str,
    answer_en: str,
    citations: list[str],
    retrieval: dict[str, Any],
    guardrail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "summary": {"cn": answer_cn, "en": answer_en},
        "answer": {
            "cn": answer_cn,
            "en": answer_en,
        },
        "citations": citations,
        "retrieval": retrieval,
        "guardrail": guardrail or {},
    }


def evidence_response(evidence: dict[str, Any], related_chunks: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "summary": {
            "cn": f"证据 {evidence['evidenceId']} 已返回。",
            "en": f"Evidence {evidence['evidenceId']} returned.",
        },
        "evidence": evidence,
        "citations": related_chunks,
    }


def error_response(message: str, code: str = "bad_request", details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
        }
    }
