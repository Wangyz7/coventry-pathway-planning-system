from __future__ import annotations

import re
from typing import Any

from models import DataStore, Evidence, Requirement


STATUS_LABELS = {
    "eligible": {"cn": "符合要求", "en": "Eligible"},
    "conditionally eligible": {"cn": "有条件符合", "en": "Conditionally eligible"},
    "adviser review": {"cn": "建议人工审核", "en": "Adviser review"},
    "not eligible": {"cn": "当前不符合", "en": "Not eligible"},
    "not eligible but close": {"cn": "暂不符合但接近", "en": "Not eligible but close"},
    "foundation available": {"cn": "可走预科路径", "en": "Foundation available"},
}

STATUS_SCORES = {
    "eligible": 5,
    "conditionally eligible": 4,
    "adviser review": 3,
    "foundation available": 2,
    "not eligible but close": 1,
    "not eligible": 0,
}


class ReasoningEngine:
    def __init__(self, data_store: DataStore):
        self.data = data_store

    def tokenize_a_level_grades(self, raw_grade: str) -> list[str]:
        grade_order = {"A*": 6, "A": 5, "B": 4, "C": 3, "D": 2, "E": 1}
        clean = raw_grade.upper().replace(" ", "")
        tokens: list[str] = []
        i = 0
        while i < len(clean):
            if clean[i : i + 2] == "A*":
                tokens.append("A*")
                i += 2
                continue
            if clean[i] in grade_order:
                tokens.append(clean[i])
            i += 1
        return tokens

    def tokenize_btec_grades(self, raw_grade: str) -> list[str]:
        grade_order = {"D*": 5, "D": 4, "M": 3, "P": 2}
        clean = raw_grade.upper().replace(" ", "")
        tokens: list[str] = []
        i = 0
        while i < len(clean):
            if clean[i : i + 2] == "D*":
                tokens.append("D*")
                i += 2
                continue
            if clean[i] in grade_order:
                tokens.append(clean[i])
            i += 1
        return tokens

    def extract_numeric_grade(self, raw_grade: str) -> int | None:
        match = re.search(r"\d+", raw_grade)
        return int(match.group()) if match else None

    def extract_ielts_score(self, raw_status: str) -> float | None:
        match = re.search(r"IELTS\s*(\d+(?:\.\d+)?)", raw_status, re.IGNORECASE)
        return float(match.group(1)) if match else None

    def normalize_grade(self, raw_grade: str, qualification_system: str = "A-level") -> int:
        if qualification_system == "BTEC":
            grade_order = {"D*": 5, "D": 4, "M": 3, "P": 2}
            return sum(grade_order.get(token, 0) for token in self.tokenize_btec_grades(raw_grade))
        if qualification_system in {"IB", "International"}:
            return self.extract_numeric_grade(raw_grade) or 0

        grade_order = {"A*": 6, "A": 5, "B": 4, "C": 3, "D": 2, "E": 1}
        return sum(grade_order.get(token, 0) for token in self.tokenize_a_level_grades(raw_grade))

    def estimate_ucas_tariff(self, raw_grade: str, qualification_system: str) -> int | None:
        if qualification_system == "A-level":
            tariff = {"A*": 56, "A": 48, "B": 40, "C": 32, "D": 24, "E": 16}
            return sum(tariff.get(token, 0) for token in self.tokenize_a_level_grades(raw_grade))
        if qualification_system == "BTEC":
            tariff = {"D*": 56, "D": 48, "M": 32, "P": 16}
            return sum(tariff.get(token, 0) for token in self.tokenize_btec_grades(raw_grade))
        return None

    def parse_grade_thresholds(self, threshold: str) -> dict[str, str]:
        if ";" not in threshold or ":" not in threshold:
            return {}

        mapping: dict[str, str] = {}
        for segment in threshold.split(";"):
            item = segment.strip()
            if not item or ":" not in item:
                return {}
            key, value = item.split(":", 1)
            mapping[key.strip()] = value.strip()
        return mapping

    def format_requirement_threshold(self, requirement: Requirement) -> str:
        if requirement.requirementType != "grade":
            return requirement.threshold

        if requirement.threshold.startswith("UCAS:"):
            target = self.extract_numeric_grade(requirement.threshold)
            return f"{target} UCAS tariff points" if target is not None else requirement.threshold

        grade_thresholds = self.parse_grade_thresholds(requirement.threshold)
        if not grade_thresholds:
            return requirement.threshold

        return " / ".join(f"{system} {offer}" for system, offer in grade_thresholds.items())

    def display_requirement_operator(self, requirement: Requirement, language: str) -> str:
        if (
            requirement.requirementType == "english"
            and requirement.operator == "equals"
            and requirement.threshold.startswith("IELTS ")
        ):
            return "至少达到" if language == "cn" else "at least"
        return requirement.operator

    def explanation_copy(self, status: str, language: str) -> str:
        cn = {
            "eligible": "该学生当前满足这条路线的学术与语言要求。",
            "conditionally eligible": "学术条件基本满足，但英语证明仍待补充。",
            "adviser review": "这条路线需要招生团队根据更详细的背景材料做人工审核。",
            "not eligible": "该学生当前不满足这条路线的关键录取条件。",
            "not eligible but close": "该学生接近直录门槛，可能需要提分或考虑相关替代路线。",
            "foundation available": "直录较弱，但仍可通过预科路径进入。",
        }
        en = {
            "eligible": "The student currently meets the academic and language entry pattern for this route.",
            "conditionally eligible": "The academic profile is viable, but English evidence is still outstanding.",
            "adviser review": "This route needs admissions review against more detailed background evidence before a firm decision can be made.",
            "not eligible": "The student does not currently meet the key entry conditions for this route.",
            "not eligible but close": "The student is close to the direct-entry threshold and may need a grade uplift or related alternative.",
            "foundation available": "Direct entry is weak, but a supported foundation pathway remains available.",
        }
        return cn[status] if language == "cn" else en[status]

    def translate_requirement_type(self, req_type: str) -> dict[str, str]:
        mapping = {
            "qualification": {"cn": "学历体系要求", "en": "Qualification requirement"},
            "grade": {"cn": "成绩要求", "en": "Grade requirement"},
            "english": {"cn": "英语要求", "en": "English requirement"},
            "subject": {"cn": "科目要求", "en": "Subject requirement"},
            "campus": {"cn": "校区要求", "en": "Campus requirement"},
            "studyMode": {"cn": "学习方式要求", "en": "Study mode requirement"},
            "age": {"cn": "年龄要求", "en": "Age requirement"},
            "other": {"cn": "其他要求", "en": "Other requirement"},
        }
        return mapping.get(req_type, {"cn": req_type, "en": req_type})

    def describe_requirement(self, requirement: Requirement) -> tuple[str, str]:
        type_label = self.translate_requirement_type(requirement.requirementType)
        threshold = self.format_requirement_threshold(requirement)
        operator_cn = self.display_requirement_operator(requirement, "cn")
        operator_en = self.display_requirement_operator(requirement, "en")
        return (
            f"{type_label['cn']}：{operator_cn} {threshold}",
            f"{type_label['en']}: {operator_en} {threshold}",
        )

    def requirement_evidence(self, requirement: Requirement) -> list[Evidence]:
        return self.data.get_evidence_for_requirement(requirement.requirementId)

    def flatten_route_evidence(self, route_id: str) -> list[dict[str, str]]:
        evidence_items = self.data.get_evidence_for_route(route_id)
        return [
            {
                "cn": f"{item.sourceTitle}（版本 {item.version}，更新于 {item.updatedTime}）",
                "en": f"{item.sourceTitle} (version {item.version}, updated {item.updatedTime})",
                "url": item.sourceUrl,
                "evidenceId": item.evidenceId,
            }
            for item in evidence_items
        ]

    def check_qualification_match(self, profile: dict[str, str], requirement: Requirement) -> dict[str, Any]:
        accepted = requirement.threshold.split("|")
        return {
            "passed": profile["qualificationSystem"] in accepted,
            "close": False,
            "actual": profile["qualificationSystem"],
            "reviewRequired": False,
        }

    def check_grade_requirement(self, profile: dict[str, str], requirement: Requirement) -> dict[str, Any]:
        qualification_system = profile["qualificationSystem"]

        if requirement.threshold.startswith("UCAS:"):
            expected_tariff = self.extract_numeric_grade(requirement.threshold)
            actual_tariff = self.estimate_ucas_tariff(profile["predictedGrades"], qualification_system)
            if expected_tariff is None or actual_tariff is None:
                return {
                    "passed": False,
                    "close": False,
                    "actual": profile["predictedGrades"],
                    "reviewRequired": False,
                }
            return {
                "passed": actual_tariff >= expected_tariff,
                "close": actual_tariff + 8 >= expected_tariff,
                "actual": f"{profile['predictedGrades']} ({actual_tariff} UCAS)",
                "reviewRequired": False,
            }

        grade_thresholds = self.parse_grade_thresholds(requirement.threshold)
        if grade_thresholds:
            expected = grade_thresholds.get(qualification_system)
            if expected is None:
                return {
                    "passed": False,
                    "close": False,
                    "actual": profile["predictedGrades"],
                    "reviewRequired": False,
                }
            if expected.lower() in {"review", "country-specific"}:
                return {
                    "passed": False,
                    "close": True,
                    "actual": profile["predictedGrades"],
                    "reviewRequired": True,
                }

            if qualification_system in {"IB", "International"}:
                actual_score = self.extract_numeric_grade(profile["predictedGrades"])
                expected_score = self.extract_numeric_grade(expected)
                if actual_score is None or expected_score is None:
                    return {
                        "passed": False,
                        "close": False,
                        "actual": profile["predictedGrades"],
                        "reviewRequired": False,
                    }
                return {
                    "passed": actual_score >= expected_score,
                    "close": actual_score + 1 >= expected_score,
                    "actual": profile["predictedGrades"],
                    "reviewRequired": False,
                }

            actual_score = self.normalize_grade(profile["predictedGrades"], qualification_system)
            expected_score = self.normalize_grade(expected, qualification_system)
            return {
                "passed": actual_score >= expected_score,
                "close": actual_score + 1 >= expected_score,
                "actual": profile["predictedGrades"],
                "reviewRequired": False,
            }

        actual_score = self.normalize_grade(profile["predictedGrades"], qualification_system)
        expected_score = self.normalize_grade(requirement.threshold, qualification_system)
        return {
            "passed": actual_score >= expected_score,
            "close": actual_score + 1 >= expected_score,
            "actual": profile["predictedGrades"],
            "reviewRequired": False,
        }

    def check_language_requirement(self, profile: dict[str, str], requirement: Requirement) -> dict[str, Any]:
        actual = profile["englishStatus"]
        pending = actual in {"IELTS pending", "Waiver possible"}
        if actual == requirement.threshold:
            return {"passed": True, "close": False, "actual": actual, "reviewRequired": False}

        actual_score = self.extract_ielts_score(actual)
        required_score = self.extract_ielts_score(requirement.threshold)
        if actual_score is not None and required_score is not None:
            return {
                "passed": actual_score >= required_score,
                "close": actual_score + 0.5 >= required_score,
                "actual": actual,
                "reviewRequired": False,
            }

        if requirement.threshold in {"IELTS 6.0 achieved", "IELTS 6.5 achieved"} and pending:
            return {"passed": False, "close": True, "actual": actual, "reviewRequired": False}
        if requirement.threshold == "Needs test":
            return {"passed": True, "close": False, "actual": actual, "reviewRequired": False}
        return {"passed": False, "close": False, "actual": actual, "reviewRequired": False}

    def check_subject_requirement(self, profile: dict[str, str], requirement: Requirement) -> dict[str, Any]:
        actual = profile["targetSubject"]
        accepted = requirement.threshold.split("|")
        close_subjects = {
            "Computer Science": {"Engineering"},
            "Engineering": set(),
            "Business Analytics": set(),
            "Health Sciences": set(),
        }
        return {
            "passed": actual in accepted,
            "close": actual in close_subjects and any(item in close_subjects[actual] for item in accepted),
            "actual": actual,
            "reviewRequired": False,
        }

    def check_campus_requirement(self, profile: dict[str, str], requirement: Requirement) -> dict[str, Any]:
        actual = profile["campusPreference"]
        accepted = requirement.threshold.split("|")
        return {
            "passed": actual in accepted,
            "close": actual == "Either" and "Either" not in accepted,
            "actual": actual,
            "reviewRequired": False,
        }

    def check_study_mode_requirement(self, profile: dict[str, str], requirement: Requirement) -> dict[str, Any]:
        actual = profile["studyMode"]
        accepted = requirement.threshold.split("|")
        close_pairs = {
            ("Flexible", "Full-time"),
            ("Flexible", "Part-time"),
            ("Part-time", "Flexible"),
            ("Full-time", "Flexible"),
        }
        return {
            "passed": actual in accepted,
            "close": any((actual, item) in close_pairs for item in accepted),
            "actual": actual,
            "reviewRequired": False,
        }

    def evaluate_requirement(self, profile: dict[str, str], requirement: Requirement) -> dict[str, Any]:
        if requirement.requirementType == "qualification":
            return self.check_qualification_match(profile, requirement)
        if requirement.requirementType == "grade":
            return self.check_grade_requirement(profile, requirement)
        if requirement.requirementType == "english":
            return self.check_language_requirement(profile, requirement)
        if requirement.requirementType == "subject":
            return self.check_subject_requirement(profile, requirement)
        if requirement.requirementType == "campus":
            return self.check_campus_requirement(profile, requirement)
        if requirement.requirementType == "studyMode":
            return self.check_study_mode_requirement(profile, requirement)
        return {"passed": True, "close": False, "actual": "", "reviewRequired": False}

    def determine_route_feasibility(self, route_type: str, checks: list[dict[str, Any]]) -> str:
        failures = [item for item in checks if not item["passed"]]
        review_failures = [item for item in failures if item.get("reviewRequired")]
        hard_failures = [item for item in failures if not item["close"] and not item.get("reviewRequired")]
        if route_type == "Foundation":
            if not failures:
                return "foundation available"
            if review_failures and not hard_failures:
                return "adviser review"
            if all(item["close"] or item.get("reviewRequired") for item in failures):
                return "not eligible but close"
            return "not eligible"

        if not failures:
            return "eligible"

        english_failures = [item for item in failures if item["requirement"].requirementType == "english"]
        non_english_failures = [item for item in failures if item["requirement"].requirementType != "english"]
        preference_failures = [
            item for item in failures if item["requirement"].requirementType in {"subject", "campus", "studyMode"}
        ]
        academic_failures = [
            item for item in failures if item["requirement"].requirementType in {"qualification", "grade", "english"}
        ]
        non_review_failures = [item for item in failures if not item.get("reviewRequired")]

        if english_failures and all(item["close"] for item in english_failures) and not non_english_failures:
            return "conditionally eligible"
        if review_failures and not hard_failures and all(item["close"] for item in non_review_failures):
            return "adviser review"
        if preference_failures and not academic_failures:
            return "not eligible but close"
        if preference_failures and all(item["close"] for item in failures):
            return "not eligible but close"
        if all(item["close"] for item in failures):
            return "not eligible but close"
        if preference_failures and len(preference_failures) == len(failures):
            return "not eligible but close"
        return "not eligible"

    def generate_gap_list(self, checks: list[dict[str, Any]]) -> tuple[list[str], list[str]]:
        gap_cn: list[str] = []
        gap_en: list[str] = []
        for check in checks:
            if check["passed"]:
                continue
            req_cn, req_en = self.describe_requirement(check["requirement"])
            if check.get("reviewRequired"):
                gap_cn.append(f"待人工审核：{req_cn}；当前值为 {check['actual']}。")
                gap_en.append(f"Review required: {req_en}; current value is {check['actual']}.")
                continue
            gap_cn.append(f"未满足：{req_cn}；当前值为 {check['actual']}。")
            gap_en.append(f"Unmet: {req_en}; current value is {check['actual']}.")
        return gap_cn, gap_en

    def generate_why_chain(
        self,
        profile: dict[str, str],
        programme_name: str,
        route_type: str,
        qualification_note: str | None,
    ) -> tuple[list[str], list[str]]:
        why_cn = [
            f"学生资格体系 {profile['qualificationSystem']} 已匹配 qualification rule。",
            f"预测成绩 {profile['predictedGrades']} 已用于 grade rule 判断。",
            f"英语状态 {profile['englishStatus']} 已用于 language rule 判断。",
            f"目标专业 {profile['targetSubject']}、校区偏好 {profile['campusPreference']} 与学习方式 {profile['studyMode']} 已用于偏好约束判断。",
            f"综合约束判断后，系统为 {programme_name} 的 {route_type} 路径生成可行性结论。",
        ]
        why_en = [
            f"Student qualification {profile['qualificationSystem']} matched the qualification rule.",
            f"Predicted grades {profile['predictedGrades']} were checked against the grade rule.",
            f"English status {profile['englishStatus']} was checked against the language rule.",
            f"Target subject {profile['targetSubject']}, campus preference {profile['campusPreference']}, and study mode {profile['studyMode']} were checked as preference constraints.",
            f"After constraint evaluation, the system produced a feasibility decision for the {route_type} route of {programme_name}.",
        ]
        if qualification_note:
            why_cn.append(f"资格等效说明：{qualification_note}")
            why_en.append(f"Qualification equivalence note: {qualification_note}")
        return why_cn, why_en

    def build_route_result(self, profile: dict[str, str], route_id: str) -> dict[str, Any]:
        route = self.data.get_route(route_id)
        programme = self.data.get_programme(route.programmeId)
        requirements = self.data.get_requirements_for_route(route.routeId)
        checks = [{"requirement": req, **self.evaluate_requirement(profile, req)} for req in requirements]
        qualification = self.data.get_qualification(profile["qualificationSystem"])
        status = self.determine_route_feasibility(route.routeType, checks)
        requirements_cn, requirements_en = zip(*[self.describe_requirement(item) for item in requirements])
        why_cn, why_en = self.generate_why_chain(
            profile,
            programme.programmeName,
            route.routeType,
            qualification.equivalenceNotes if qualification else None,
        )
        gap_cn, gap_en = self.generate_gap_list(checks)
        evidence = self.flatten_route_evidence(route.routeId)
        return {
            "id": route.routeId,
            "programmeId": programme.programmeId,
            "titleCn": programme.programmeNameCn,
            "titleEn": programme.programmeName,
            "shortCn": route.routeTitleCn,
            "shortEn": route.routeTitle,
            "routeType": route.routeType,
            "faculty": programme.faculty,
            "campus": programme.campus,
            "studyMode": programme.studyMode,
            "degreeType": programme.degreeType,
            "x": route.graphX,
            "y": route.graphY,
            "status": status,
            "requirements": list(requirements_cn),
            "requirementsEn": list(requirements_en),
            "whyChain": why_cn,
            "whyChainEn": why_en,
            "gapList": gap_cn,
            "gapListEn": gap_en,
            "evidence": evidence,
            "tags": [programme.campus, programme.studyMode, route.routeType, programme.faculty],
            "tagsEn": [programme.campus, programme.studyMode, route.routeType, programme.faculty],
            "explanationCn": self.explanation_copy(status, "cn"),
            "explanationEn": self.explanation_copy(status, "en"),
            "requirementChecks": [
                {
                    "requirementId": item["requirement"].requirementId,
                    "type": item["requirement"].requirementType,
                    "operator": item["requirement"].operator,
                    "threshold": item["requirement"].threshold,
                    "normalizedValue": item["requirement"].normalizedValue,
                    "targetField": item["requirement"].targetField,
                    "priority": item["requirement"].priority,
                    "ruleGroup": item["requirement"].ruleGroup,
                    "sourceRequirementText": item["requirement"].sourceRequirementText,
                    "notes": item["requirement"].notes,
                    "passed": item["passed"],
                    "close": item["close"],
                    "reviewRequired": item.get("reviewRequired", False),
                    "actual": item["actual"],
                    "evidenceIds": [ev.evidenceId for ev in self.requirement_evidence(item["requirement"])],
                }
                for item in checks
            ],
        }

    def build_routes(self, profile: dict[str, str]) -> list[dict[str, Any]]:
        qualification = self.data.get_qualification(profile["qualificationSystem"])
        routes: list[dict[str, Any]] = [
            {
                "id": "profile",
                "titleCn": "学生画像",
                "titleEn": "Student Profile",
                "shortCn": "输入摘要",
                "shortEn": "Input summary",
                "x": 10,
                "y": 40,
                "status": "eligible",
                "whyChain": [
                    f"学历体系记录为 {profile['qualificationSystem']}。",
                    f"预测成绩记录为 {profile['predictedGrades']}。",
                    f"目标专业设置为 {profile['targetSubject']}。",
                ],
                "whyChainEn": [
                    f"Qualification system captured as {profile['qualificationSystem']}.",
                    f"Predicted grades recorded as {profile['predictedGrades']}.",
                    f"Target subject set to {profile['targetSubject']}.",
                ],
                "requirements": ["已录入学生画像", "已捕捉学习意向"],
                "requirementsEn": ["Profile present", "Intent to study captured"],
                "gapList": [],
                "gapListEn": [],
                "explanationCn": "这个节点汇总了当前学生输入信息，是后续路径计算的起点。",
                "explanationEn": "This node summarises the current student inputs and acts as the starting point for route generation.",
                "evidence": [],
                "tags": [profile["qualificationSystem"], profile["targetSubject"]],
                "tagsEn": [profile["qualificationSystem"], profile["targetSubject"]],
                "qualificationNote": qualification.equivalenceNotes if qualification else "",
            },
            {
                "id": "screening",
                "titleCn": "录取规则筛查",
                "titleEn": "Admissions Screening",
                "shortCn": "规则校验",
                "shortEn": "Rules check",
                "x": 20,
                "y": 40,
                "status": "eligible",
                "whyChain": [
                    "系统先执行 qualification matching、grade checking 和 language checking。",
                    "随后基于约束推理生成 route feasibility、gap list 与 why chain。",
                ],
                "whyChainEn": [
                    "The system first runs qualification matching, grade checking, and language checking.",
                    "It then derives route feasibility, gap lists, and explainable why chains through constraint reasoning.",
                ],
                "requirements": [
                    f"校区偏好：{profile['campusPreference']}",
                    f"学习方式：{profile['studyMode']}",
                    f"英语状态：{profile['englishStatus']}",
                ],
                "requirementsEn": [
                    f"Campus preference: {profile['campusPreference']}",
                    f"Study mode: {profile['studyMode']}",
                    f"English status: {profile['englishStatus']}",
                ],
                "gapList": [],
                "gapListEn": [],
                "explanationCn": "这个节点表示系统已完成规则筛查，正在把学生画像映射到可行路径。",
                "explanationEn": "This node indicates the rules screening stage that maps the student profile to feasible pathways.",
                "evidence": [],
                "tags": ["Reasoning Engine", "Rules", "Constraints"],
                "tagsEn": ["Reasoning Engine", "Rules", "Constraints"],
            },
        ]

        for route in self.data.get_routes():
            routes.append(self.build_route_result(profile, route.routeId))
        return routes

    def compare_statuses(self, current_status: str, next_status: str) -> dict[str, str]:
        if STATUS_SCORES[next_status] > STATUS_SCORES[current_status]:
            return {"tone": "status-positive", "cn": "结果改善", "en": "Improved scenario"}
        if STATUS_SCORES[next_status] < STATUS_SCORES[current_status]:
            return {"tone": "status-negative", "cn": "结果变差", "en": "Worse scenario"}
        return {"tone": "status-neutral", "cn": "状态不变", "en": "No status change"}
