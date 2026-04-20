from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from data_loader import DataLoader


DATA_DIR = Path(__file__).resolve().parent / "data"


@dataclass(frozen=True)
class Programme:
    programmeId: str
    programmeName: str
    programmeNameCn: str
    faculty: str
    campus: str
    studyMode: str
    degreeType: str


@dataclass(frozen=True)
class EntryRoute:
    routeId: str
    programmeId: str
    routeType: str
    routeTitle: str
    routeTitleCn: str
    graphX: int
    graphY: int


@dataclass(frozen=True)
class Qualification:
    qualificationId: str
    type: str
    equivalenceNotes: str


@dataclass(frozen=True)
class Requirement:
    requirementId: str
    routeId: str
    requirementType: str
    operator: str
    threshold: str
    notes: str
    normalizedValue: str = ""
    targetField: str = ""
    priority: int = 1
    ruleGroup: str = "general"
    sourceRequirementText: str = ""


@dataclass(frozen=True)
class Evidence:
    evidenceId: str
    requirementId: str
    sourceTitle: str
    sourceUrl: str
    updatedTime: str
    version: str


@dataclass(frozen=True)
class EvidenceChunk:
    docId: str
    chunkId: str
    chunkText: str
    sourceUrl: str
    sourceTitle: str
    programmeName: str
    routeId: str
    routeType: str
    requirementType: str
    country: str
    lastVerifiedAt: str
    evidenceSnippet: str
    evidenceId: str = ""
    requirementId: str = ""


class DataStore:
    def __init__(self, data_dir: Path = DATA_DIR):
        self.data_dir = data_dir
        self.loader = DataLoader(data_dir)
        loaded = self.loader.load_all()
        self.programmes = [Programme(**item) for item in loaded.programmes]
        self.entry_routes = [EntryRoute(**item) for item in loaded.entry_routes]
        self.qualifications = [Qualification(**item) for item in loaded.qualifications]
        self.requirements = [Requirement(**item) for item in loaded.requirements]
        self.evidence = [Evidence(**item) for item in loaded.evidence]
        self.evidence_chunks = [EvidenceChunk(**item) for item in loaded.evidence_chunks]

        self.programme_by_id = self.loader.build_index(self.programmes, "programmeId")
        self.route_by_id = self.loader.build_index(self.entry_routes, "routeId")
        self.qualification_by_type = self.loader.build_index(self.qualifications, "type")
        self.requirement_by_id = self.loader.build_index(self.requirements, "requirementId")
        self.evidence_by_id = self.loader.build_index(self.evidence, "evidenceId")
        self.evidence_chunks.extend(self._generate_missing_chunks())

    def _generate_missing_chunks(self) -> list[EvidenceChunk]:
        existing_evidence_ids = {item.evidenceId for item in self.evidence_chunks if item.evidenceId}
        generated: list[EvidenceChunk] = []
        for evidence in self.evidence:
            if evidence.evidenceId in existing_evidence_ids:
                continue
            requirement = self.get_requirement(evidence.requirementId)
            if requirement is None:
                continue
            route = self.get_route(requirement.routeId)
            programme = self.get_programme(route.programmeId)
            snippet = requirement.sourceRequirementText.strip() or requirement.notes.strip() or requirement.threshold
            generated.append(
                EvidenceChunk(
                    docId=f"doc-generated-{route.routeId}",
                    chunkId=f"chunk-generated-{evidence.evidenceId}",
                    chunkText=snippet,
                    sourceUrl=evidence.sourceUrl,
                    sourceTitle=evidence.sourceTitle,
                    programmeName=programme.programmeName,
                    routeId=route.routeId,
                    routeType=route.routeType,
                    requirementType=requirement.requirementType,
                    country="UK",
                    lastVerifiedAt=evidence.updatedTime,
                    evidenceSnippet=snippet,
                    evidenceId=evidence.evidenceId,
                    requirementId=requirement.requirementId,
                )
            )
        return generated

    def get_programme(self, programme_id: str) -> Programme:
        return self.programme_by_id[programme_id]

    def get_route(self, route_id: str) -> EntryRoute:
        return self.route_by_id[route_id]

    def get_routes(self) -> list[EntryRoute]:
        return self.entry_routes

    def get_requirements_for_route(self, route_id: str) -> list[Requirement]:
        return [item for item in self.requirements if item.routeId == route_id]

    def get_evidence_for_requirement(self, requirement_id: str) -> list[Evidence]:
        return [item for item in self.evidence if item.requirementId == requirement_id]

    def get_evidence_for_route(self, route_id: str) -> list[Evidence]:
        requirement_ids = {item.requirementId for item in self.get_requirements_for_route(route_id)}
        return [item for item in self.evidence if item.requirementId in requirement_ids]

    def get_qualification(self, qualification_type: str) -> Qualification | None:
        return self.qualification_by_type.get(qualification_type)

    def get_requirement(self, requirement_id: str) -> Requirement | None:
        return self.requirement_by_id.get(requirement_id)

    def get_evidence(self, evidence_id: str) -> Evidence | None:
        return self.evidence_by_id.get(evidence_id)

    def get_evidence_chunks(self) -> list[EvidenceChunk]:
        return self.evidence_chunks

    def get_evidence_chunks_for_route(self, route_id: str) -> list[EvidenceChunk]:
        return [item for item in self.evidence_chunks if item.routeId == route_id]
