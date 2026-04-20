from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ComparisonService:
    engine: Any
    status_labels: dict[str, Any]

    def compare(self, baseline_routes: list[dict[str, Any]], scenario_routes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        diffs: list[dict[str, Any]] = []
        for route in scenario_routes:
            previous = next(item for item in baseline_routes if item["id"] == route["id"])
            diffs.append(
                {
                    "routeId": route["id"],
                    "titleCn": route["titleCn"],
                    "titleEn": route["titleEn"],
                    "baselineStatus": previous["status"],
                    "scenarioStatus": route["status"],
                    "baselineLabel": self.status_labels[previous["status"]],
                    "scenarioLabel": self.status_labels[route["status"]],
                    "baselineGaps": previous.get("gapList", []),
                    "scenarioGaps": route.get("gapList", []),
                    "trend": self.engine.compare_statuses(previous["status"], route["status"]),
                }
            )
        return diffs
