"""Deterministic tools the analyst can call.

Lesson learned: LLMs are good at deciding *what* to compute and bad at doing
arithmetic over hundreds of rows. Totals, filters and thresholds run in code;
the model orchestrates them and interprets the results.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..core.agent import Tool


def build_cloud_tools(records: list[dict[str, Any]]) -> list[Tool]:
    def aggregate_cost(group_by: str = "service") -> dict[str, Any]:
        if group_by not in {"service", "region", "team"}:
            raise ValueError("group_by must be one of: service, region, team")
        totals: dict[str, float] = defaultdict(float)
        for r in records:
            key = r.get(group_by) or r.get("tags", {}).get(group_by, "untagged")
            totals[key] += r.get("monthly_cost", 0.0)
        return {
            "group_by": group_by,
            "totals": {k: round(v, 2) for k, v in totals.items()},
            "grand_total": round(sum(totals.values()), 2),
        }

    def find_idle_resources(cpu_threshold: float = 10) -> dict[str, Any]:
        idle = [
            {k: r[k] for k in ("resource_id", "service", "region", "monthly_cost", "cpu_avg")}
            for r in records
            if r.get("cpu_avg") is not None and r["cpu_avg"] < cpu_threshold
        ]
        idle.sort(key=lambda r: r["monthly_cost"], reverse=True)
        return {"cpu_threshold": cpu_threshold, "count": len(idle), "resources": idle}

    return [
        Tool(
            name="aggregate_cost",
            description="Sum monthly cost of the user's cloud resources grouped by service, region or team.",
            schema={
                "type": "object",
                "properties": {"group_by": {"type": "string", "enum": ["service", "region", "team"]}},
                "required": ["group_by"],
            },
            fn=aggregate_cost,
        ),
        Tool(
            name="find_idle_resources",
            description="List resources whose 30-day average CPU is below a threshold percentage.",
            schema={
                "type": "object",
                "properties": {"cpu_threshold": {"type": "number"}},
                "required": ["cpu_threshold"],
            },
            fn=find_idle_resources,
        ),
    ]
