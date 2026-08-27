export const SCENARIO_DISCLAIMER = 'Scenario estimate based on configurable assumptions — to be validated in a workflow pilot.';

export function calculateBusinessImpact(casesProcessed, autoAcceptCoverage, minutesPerInspection = null, hourlyCost = null) {
  const cases = Math.max(0, Math.trunc(Number(casesProcessed) || 0));
  const coverage = Math.min(1, Math.max(0, Number(autoAcceptCoverage) || 0));
  const inspectionsAvoided = Math.round(cases * coverage);
  const mandatoryInspections = Math.max(0, cases - inspectionsAvoided);
  const minutes = minutesPerInspection === null || minutesPerInspection === '' ? null : Math.max(0, Number(minutesPerInspection));
  const cost = hourlyCost === null || hourlyCost === '' ? null : Math.max(0, Number(hourlyCost));
  const estimatedHoursReleased = minutes === null ? null : inspectionsAvoided * minutes / 60;
  const estimatedReviewCostAvoided = estimatedHoursReleased === null || cost === null ? null : estimatedHoursReleased * cost;
  return {
    casesProcessed: cases,
    inspectionsAvoided,
    mandatoryInspections,
    manualReviewRate: 1 - coverage,
    estimatedHoursReleased,
    estimatedReviewCostAvoided,
    disclaimer: SCENARIO_DISCLAIMER,
  };
}
