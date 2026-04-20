from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class CareerService:
    def __init__(self, data_file: Path) -> None:
        raw = json.loads(data_file.read_text(encoding="utf-8"))
        self._paths = {item["subject"]: item for item in raw}

    def get_path(self, subject: str) -> dict[str, Any]:
        if subject in self._paths:
            return self._paths[subject]
        return {
            "subject": subject,
            "headlineCn": f"{subject} 方向就业发展",
            "headlineEn": f"{subject} employment outlook",
            "overviewCn": "当前页面暂未配置该专业的细分就业画像，但系统仍会保留目标专业级的就业展示框架。",
            "overviewEn": "A detailed career profile is not configured for this subject yet, but the page still keeps the subject-level career view in place.",
            "basisCn": "当前专业暂无已核验的考文垂课程就业画像，建议继续补充该专业官方课程页或学院页面后再生成更细化结果。",
            "basisEn": "There is no verified Coventry course-based career profile for this subject yet, so a more detailed result should be generated after adding the relevant official course or school pages.",
            "rolesCn": ["结合目标专业继续补充岗位方向"],
            "rolesEn": ["Extend role directions around the chosen subject"],
            "industriesCn": ["结合官方来源继续补充行业方向"],
            "industriesEn": ["Extend industry directions from official sources"],
            "skillsCn": ["结合课程要求继续补充核心能力"],
            "skillsEn": ["Extend core skills from course requirements"],
            "sources": [],
            "milestones": [
                {
                    "stageCn": "当前阶段",
                    "stageEn": "Current stage",
                    "titleCn": "先明确目标专业方向",
                    "titleEn": "Clarify the target subject first",
                    "bodyCn": "优先围绕当前目标专业补充课程理解、项目经历与职业准备，再继续细化就业画像。",
                    "bodyEn": "First build subject understanding, project experience, and career preparation around the chosen target subject, then refine the employment profile further.",
                }
            ],
        }
