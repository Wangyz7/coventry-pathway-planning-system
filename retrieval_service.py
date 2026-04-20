from __future__ import annotations

import re
from dataclasses import dataclass

from models import DataStore, EvidenceChunk


@dataclass(frozen=True)
class RetrievalResult:
    chunks: list[EvidenceChunk]
    query: str


class RetrievalService:
    def __init__(self, data_store: DataStore):
        self.data = data_store

    def _tokenize(self, value: str) -> set[str]:
        return {token for token in re.findall(r"[a-z0-9]+", value.lower()) if len(token) > 1}

    def _infer_focus_requirement_types(self, question: str, route: dict[str, object] | None) -> set[str]:
        lower = question.lower()
        focus: set[str] = set()
        keyword_map = {
            "qualification": ["qualification", "btec", "a-level", "ib", "international", "学历", "资格"],
            "grade": ["grade", "grades", "score", "scores", "ucas", "points", "成绩", "分数"],
            "english": ["english", "ielts", "language", "英语", "语言"],
            "subject": ["subject", "course", "programme", "专业", "课程"],
            "campus": ["campus", "city", "main campus", "校区"],
            "studyMode": ["mode", "part-time", "full-time", "study mode", "学习方式", "模式"],
        }
        for requirement_type, keywords in keyword_map.items():
            if any(keyword in lower for keyword in keywords):
                focus.add(requirement_type)

        if (
            "why" in lower
            or "gap" in lower
            or "eligible" in lower
            or "not eligible" in lower
            or "为什么" in question
            or "差距" in question
            or "符合" in question
        ) and route:
            for check in route.get("requirementChecks", []):
                if not check.get("passed"):
                    focus.add(str(check.get("type", "")))

        return {item for item in focus if item}

    def _route_context(
        self,
        route: dict[str, object] | None,
        route_id: str | None,
    ) -> tuple[set[str], set[str], set[str], set[str]]:
        if not route_id and not route:
            return set(), set(), set(), set()

        context_route_id = route_id or str(route.get("id", ""))
        route_requirements = self.data.get_requirements_for_route(context_route_id)
        route_requirement_ids = {item.requirementId for item in route_requirements}
        route_evidence_ids = {
            evidence.evidenceId
            for requirement_id in route_requirement_ids
            for evidence in self.data.get_evidence_for_requirement(requirement_id)
        }
        unmet_requirement_ids: set[str] = set()
        unmet_requirement_types: set[str] = set()
        for check in (route or {}).get("requirementChecks", []):
            if check.get("passed"):
                continue
            requirement_id = str(check.get("requirementId", ""))
            requirement_type = str(check.get("type", ""))
            if requirement_id:
                unmet_requirement_ids.add(requirement_id)
            if requirement_type:
                unmet_requirement_types.add(requirement_type)
        return route_requirement_ids, route_evidence_ids, unmet_requirement_ids, unmet_requirement_types

    def _match_profile_value(self, value: str, text: str) -> bool:
        lowered = value.lower()
        if lowered in text:
            return True
        return bool(self._tokenize(value).intersection(self._tokenize(text)))

    def _score_chunk(
        self,
        chunk: EvidenceChunk,
        query_tokens: set[str],
        profile: dict[str, str],
        route_id: str | None,
        focus_types: set[str],
        route_requirement_ids: set[str],
        route_evidence_ids: set[str],
        unmet_requirement_ids: set[str],
        unmet_requirement_types: set[str],
    ) -> int:
        score = 0
        text = " ".join(
            [
                chunk.programmeName,
                chunk.routeType,
                chunk.requirementType,
                chunk.chunkText,
                chunk.evidenceSnippet,
            ]
        ).lower()
        text_tokens = self._tokenize(text)
        score += len(query_tokens.intersection(text_tokens)) * 4

        if route_id and chunk.routeId == route_id:
            score += 12
        elif route_id:
            score -= 4

        if chunk.requirementId and chunk.requirementId in route_requirement_ids:
            score += 8
        if chunk.evidenceId and chunk.evidenceId in route_evidence_ids:
            score += 4
        if focus_types and chunk.requirementType in focus_types:
            score += 14
        elif focus_types:
            score -= 4
        if unmet_requirement_types and chunk.requirementType in unmet_requirement_types:
            score += 6
        if chunk.requirementId and chunk.requirementId in unmet_requirement_ids:
            score += 10

        subject_tokens = self._tokenize(profile["targetSubject"])
        if profile["targetSubject"].lower() in text or subject_tokens.intersection(text_tokens):
            score += 5
        elif subject_tokens:
            score -= 3

        if self._match_profile_value(profile["campusPreference"], text):
            score += 3
        if self._match_profile_value(profile["studyMode"], text):
            score += 3
        if self._match_profile_value(profile["englishStatus"], text) and chunk.requirementType == "english":
            score += 4
        if self._match_profile_value(profile["predictedGrades"], text) and chunk.requirementType == "grade":
            score += 2
        return score

    def _select_diverse_chunks(
        self,
        ranked: list[tuple[EvidenceChunk, int]],
        top_k: int,
    ) -> list[EvidenceChunk]:
        selected: list[EvidenceChunk] = []
        seen_requirements: set[str] = set()
        for chunk, score in ranked:
            if score <= 0:
                continue
            requirement_key = chunk.requirementId or f"{chunk.routeId}:{chunk.requirementType}"
            if requirement_key in seen_requirements:
                continue
            seen_requirements.add(requirement_key)
            selected.append(chunk)
            if len(selected) >= top_k:
                return selected

        for chunk, score in ranked:
            if score <= 0 or chunk in selected:
                continue
            selected.append(chunk)
            if len(selected) >= top_k:
                break
        return selected

    def retrieve(
        self,
        question: str,
        profile: dict[str, str],
        route_id: str | None = None,
        route: dict[str, object] | None = None,
        top_k: int = 4,
    ) -> RetrievalResult:
        chunks = self.data.get_evidence_chunks()
        focus_types = self._infer_focus_requirement_types(question, route)
        route_requirement_ids, route_evidence_ids, unmet_requirement_ids, unmet_requirement_types = self._route_context(
            route,
            route_id,
        )
        query_tokens = self._tokenize(
            " ".join(
                [
                    question,
                    profile["targetSubject"],
                    profile["campusPreference"],
                    profile["studyMode"],
                    profile["englishStatus"],
                    profile["predictedGrades"],
                ]
            )
        )
        ranked = sorted(
            [
                (
                    chunk,
                    self._score_chunk(
                        chunk,
                        query_tokens,
                        profile,
                        route_id,
                        focus_types,
                        route_requirement_ids,
                        route_evidence_ids,
                        unmet_requirement_ids,
                        unmet_requirement_types,
                    ),
                )
                for chunk in chunks
            ],
            key=lambda item: item[1],
            reverse=True,
        )
        if route_id:
            route_ranked = [item for item in ranked if item[0].routeId == route_id]
            route_picked = self._select_diverse_chunks(route_ranked, top_k)
            if len(route_picked) >= min(top_k, 2):
                return RetrievalResult(chunks=route_picked[:top_k], query=question)

        picked = self._select_diverse_chunks(ranked, top_k)
        if picked:
            return RetrievalResult(chunks=picked[:top_k], query=question)
        return RetrievalResult(chunks=[chunk for chunk, _ in ranked[:top_k]], query=question)
