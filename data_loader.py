from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class LoadedData:
    programmes: list[dict[str, Any]]
    entry_routes: list[dict[str, Any]]
    qualifications: list[dict[str, Any]]
    requirements: list[dict[str, Any]]
    evidence: list[dict[str, Any]]
    evidence_chunks: list[dict[str, Any]]


class DataLoader:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self._cache: dict[str, list[dict[str, Any]]] = {}

    def load_all(self) -> LoadedData:
        requirements = [self.normalize_requirement_record(item) for item in self.load_json("requirements.json")]
        evidence = self.load_json("evidence.json")
        return LoadedData(
            programmes=self.load_json("programmes.json"),
            entry_routes=self.load_json("entry_routes.json"),
            qualifications=self.load_json("qualifications.json"),
            requirements=requirements,
            evidence=evidence,
            evidence_chunks=[
                self.normalize_evidence_chunk_record(item, requirements, evidence)
                for item in self.load_json("evidence_chunks.json")
            ],
        )

    def load_json(self, filename: str) -> list[dict[str, Any]]:
        if filename not in self._cache:
            with (self.data_dir / filename).open("r", encoding="utf-8") as handle:
                self._cache[filename] = json.load(handle)
        return [dict(item) for item in self._cache[filename]]

    def build_index(self, records: list[Any], key: str) -> dict[str, Any]:
        return {getattr(record, key): record for record in records}

    def normalize_requirement_record(self, item: dict[str, Any]) -> dict[str, Any]:
        target_field_map = {
            "qualification": "qualificationSystem",
            "grade": "predictedGrades",
            "english": "englishStatus",
            "subject": "targetSubject",
            "campus": "campusPreference",
            "studyMode": "studyMode",
        }
        rule_group_map = {
            "qualification": "eligibility",
            "grade": "eligibility",
            "english": "eligibility",
            "subject": "preference",
            "campus": "preference",
            "studyMode": "preference",
        }
        priority_map = {
            "qualification": 5,
            "grade": 5,
            "english": 4,
            "subject": 3,
            "campus": 2,
            "studyMode": 2,
        }
        normalized = dict(item)
        req_type = normalized.get("requirementType", "")
        normalized.setdefault("normalizedValue", normalized.get("threshold", ""))
        normalized.setdefault("targetField", target_field_map.get(req_type, "other"))
        normalized.setdefault("priority", priority_map.get(req_type, 1))
        normalized.setdefault("ruleGroup", rule_group_map.get(req_type, "general"))
        normalized.setdefault("sourceRequirementText", normalized.get("notes", ""))
        return normalized

    def normalize_evidence_chunk_record(
        self,
        item: dict[str, Any],
        requirements: list[dict[str, Any]],
        evidence: list[dict[str, Any]],
    ) -> dict[str, Any]:
        normalized = dict(item)
        if normalized.get("evidenceId") and normalized.get("requirementId"):
            return normalized

        route_id = normalized.get("routeId", "")
        requirement_type = normalized.get("requirementType", "")
        source_url = normalized.get("sourceUrl", "")

        matching_requirements = [
            req
            for req in requirements
            if req.get("routeId") == route_id and req.get("requirementType") == requirement_type
        ]
        requirement_ids = {req["requirementId"] for req in matching_requirements}
        matching_evidence = [
            item
            for item in evidence
            if item.get("requirementId") in requirement_ids and item.get("sourceUrl") == source_url
        ]

        if len(matching_evidence) == 1:
            normalized.setdefault("evidenceId", matching_evidence[0]["evidenceId"])
            normalized.setdefault("requirementId", matching_evidence[0]["requirementId"])
            return normalized

        if len(matching_requirements) == 1:
            normalized.setdefault("requirementId", matching_requirements[0]["requirementId"])
            linked = next(
                (item for item in evidence if item.get("requirementId") == matching_requirements[0]["requirementId"]),
                None,
            )
            if linked:
                normalized.setdefault("evidenceId", linked["evidenceId"])
            return normalized

        normalized.setdefault("evidenceId", "")
        normalized.setdefault("requirementId", "")
        return normalized
