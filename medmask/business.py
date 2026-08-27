from __future__ import annotations


SCENARIO_DISCLAIMER = "Scenario estimate based on configurable assumptions — to be validated in a workflow pilot."


def calculate_business_impact(
    cases_processed: int,
    auto_accept_coverage: float,
    minutes_per_manual_inspection: float | None = None,
    researcher_cost_per_hour: float | None = None,
) -> dict[str, float | int | None | str]:
    """Calculate transparent scenario estimates without treating them as measured savings."""
    cases = max(0, int(cases_processed))
    coverage = min(1.0, max(0.0, float(auto_accept_coverage)))
    avoided = int(round(cases * coverage))
    mandatory = max(0, cases - avoided)
    minutes = None if minutes_per_manual_inspection is None else max(0.0, float(minutes_per_manual_inspection))
    hourly_cost = None if researcher_cost_per_hour is None else max(0.0, float(researcher_cost_per_hour))
    hours_released = None if minutes is None else avoided * minutes / 60.0
    estimated_cost_avoided = None if hours_released is None or hourly_cost is None else hours_released * hourly_cost
    return {
        "cases_processed": cases,
        "inspections_avoided": avoided,
        "mandatory_inspections": mandatory,
        "manual_review_rate": 1.0 - coverage,
        "estimated_hours_released": hours_released,
        "estimated_review_cost_avoided": estimated_cost_avoided,
        "disclaimer": SCENARIO_DISCLAIMER,
    }
