from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class GuardrailDecision:
    allowed: bool
    reason: str
    answer_cn: str = ""
    answer_en: str = ""
    citations: list[str] | None = None
    details: dict[str, Any] | None = None


class GuardrailService:
    def __init__(self, minimum_citations: int = 1, minimum_chunks: int = 1):
        self.minimum_citations = minimum_citations
        self.minimum_chunks = minimum_chunks

    def evidence_check(self, chunks: list[Any]) -> GuardrailDecision:
        if len(chunks) < self.minimum_chunks:
            return GuardrailDecision(
                allowed=False,
                reason="insufficient_evidence",
                answer_cn="当前检索到的证据不足，系统无法给出可靠回答，建议人工核对官方来源。",
                answer_en="The retrieved evidence is insufficient, so the system cannot provide a reliable answer and recommends manual checking against official sources.",
                citations=[],
                details={"chunk_count": len(chunks)},
            )
        return GuardrailDecision(allowed=True, reason="enough_evidence")

    def citation_check(self, citations: list[str]) -> GuardrailDecision:
        if len(citations) < self.minimum_citations:
            return GuardrailDecision(
                allowed=False,
                reason="missing_citations",
                answer_cn="当前回答缺少足够证据引用，系统不会直接输出该结果。",
                answer_en="The current answer lacks sufficient citations, so the system will not return it directly.",
                citations=[],
                details={"citation_count": len(citations)},
            )
        return GuardrailDecision(allowed=True, reason="enough_citations")

    def rule_consistency_check(self, route: dict[str, Any], answer_cn: str, answer_en: str) -> GuardrailDecision:
        status = route.get("status", "")
        if not status:
            return GuardrailDecision(allowed=True, reason="no_status")

        if status == "eligible" and ("不符合" in answer_cn or "not eligible" in answer_en.lower()):
            return GuardrailDecision(
                allowed=False,
                reason="rule_conflict",
                answer_cn=route.get("explanationCn", ""),
                answer_en=route.get("explanationEn", ""),
                details={"status": status},
            )

        if status in {"adviser review", "not eligible", "not eligible but close", "foundation available"} and (
            "符合要求" in answer_cn or "eligible" in answer_en.lower()
        ):
            return GuardrailDecision(
                allowed=False,
                reason="rule_conflict",
                answer_cn=route.get("explanationCn", ""),
                answer_en=route.get("explanationEn", ""),
                details={"status": status},
            )

        return GuardrailDecision(allowed=True, reason="rule_consistent")
