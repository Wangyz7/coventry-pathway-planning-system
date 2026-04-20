from __future__ import annotations

from typing import Any

from models import EvidenceChunk


REQUIREMENT_LABELS = {
    "qualification": ("学历体系", "Qualification"),
    "grade": ("成绩要求", "Grade"),
    "english": ("英语要求", "English"),
    "subject": ("专业匹配", "Subject fit"),
    "campus": ("校区要求", "Campus"),
    "studyMode": ("学习方式", "Study mode"),
}


def build_citations(chunks: list[EvidenceChunk]) -> list[dict[str, str]]:
    citations: list[dict[str, str]] = []
    for index, chunk in enumerate(chunks, start=1):
        req_cn, req_en = REQUIREMENT_LABELS.get(chunk.requirementType, (chunk.requirementType, chunk.requirementType))
        citations.append(
            {
                "id": f"C{index}",
                "cn": f"{chunk.sourceTitle} [{req_cn}]：{chunk.evidenceSnippet}",
                "en": f"{chunk.sourceTitle} [{req_en}]: {chunk.evidenceSnippet}",
                "url": chunk.sourceUrl,
                "chunkId": chunk.chunkId,
                "requirementType": chunk.requirementType,
                "requirementId": chunk.requirementId,
                "evidenceId": chunk.evidenceId,
            }
        )
    return citations


def flatten_citation_tags(citations: list[dict[str, Any]]) -> list[str]:
    return [f"{item['id']} {item['cn']}" for item in citations]
