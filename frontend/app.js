import { calculateBusinessImpact, SCENARIO_DISCLAIMER } from './business.js';

const app = document.querySelector('#app');

const reviewers = [
  { id: 'rv-101', name: 'Senior Reviewer', role: 'Senior GI annotator', specialty: 'Complex polyp boundaries', initials: 'SR' },
  { id: 'rv-204', name: 'QA Reviewer', role: 'QA reviewer', specialty: 'Missing and shifted masks', initials: 'QR' },
  { id: 'rv-318', name: 'Independent Adjudicator', role: 'Adjudicator', specialty: 'Multi-component findings', initials: 'IA' },
];

const fallback = {
  generated_at: 'Illustrative fallback',
  benchmark: { name: 'Controlled synthetic fallback (run `medmask evaluate` for Kvasir-SEG)', split_sizes: { train: 0, calibration: 0, test: 4 }, config: { seed: 20260901 } },
  metrics: { total_cases: 4, bad_masks: 2, auto_accepted: 2, proposed_corrections: 1, human_review: 1, detected_bad_masks: 2, bad_masks_incorrectly_accepted: 0, bad_mask_recall: 1, alert_precision: 1, workload_reduction: .5, review_rate: .5, average_latency_ms: 0, estimated_cost_per_case_usd: 0, decision_distribution: { AUTO_ACCEPT: 2, PROPOSE_CORRECTION: 1, HUMAN_REVIEW: 1 } },
  risk_coverage: [
    { risk_threshold: 0, auto_accept_coverage: 0, bad_mask_recall: 1 },
    { risk_threshold: .25, auto_accept_coverage: .25, bad_mask_recall: 1 },
    { risk_threshold: .5, auto_accept_coverage: .5, bad_mask_recall: 1 },
    { risk_threshold: .75, auto_accept_coverage: .75, bad_mask_recall: .5 },
    { risk_threshold: 1, auto_accept_coverage: 1, bad_mask_recall: 0 },
  ],
  cases: [
    { case_id: 'SYN-001', decision: 'HUMAN_REVIEW', risk_score: .91, confidence: .82, corruption_type: 'missing_mask', is_bad: true, explanation: 'Candidate mask is empty or structurally invalid; expensive disagreement analysis was skipped.', measurements: { candidate_area_ratio: 0 }, tool_trace: [{ tool: 'Input Validator', latency_ms: .2, status: 'ok' }, { tool: 'Audit Logger', latency_ms: 0, status: 'recorded' }], runtime: { latency_ms: .2 }, assets: {} },
    { case_id: 'SYN-002', decision: 'PROPOSE_CORRECTION', risk_score: .77, confidence: .54, corruption_type: 'shifted_mask', is_bad: true, explanation: 'Risk is above the calibrated threshold; spatial disagreement is the strongest signal.', measurements: { dice_candidate_independent: .31, boundary_f1: .22, area_difference: .12 }, tool_trace: [{ tool: 'Input Validator', latency_ms: .1, status: 'ok' }, { tool: 'Mask Geometry Inspector', latency_ms: 2.1, status: 'ok' }, { tool: 'Independent Segmentation', latency_ms: 4.2, status: 'cached' }, { tool: 'Decision Agent', latency_ms: .1, status: 'ok' }], runtime: { latency_ms: 6.5 }, assets: {} },
    { case_id: 'SYN-003', decision: 'AUTO_ACCEPT', risk_score: .08, confidence: .84, corruption_type: 'none', is_bad: false, explanation: 'Risk is below the calibrated threshold; geometry and the independent view are consistent.', measurements: { dice_candidate_independent: .82, boundary_f1: .74, area_difference: .02 }, tool_trace: [{ tool: 'Input Validator', latency_ms: .1, status: 'ok' }, { tool: 'Mask Geometry Inspector', latency_ms: 1.9, status: 'ok' }, { tool: 'Decision Agent', latency_ms: .1, status: 'ok' }], runtime: { latency_ms: 5.7 }, assets: {} },
    { case_id: 'SYN-004', decision: 'AUTO_ACCEPT', risk_score: .12, confidence: .76, corruption_type: 'none', is_bad: false, explanation: 'Risk is below the calibrated threshold.', measurements: { dice_candidate_independent: .76, boundary_f1: .7, area_difference: .03 }, tool_trace: [], runtime: { latency_ms: 5.2 }, assets: {} },
  ],
};

const state = {
  data: null,
  backend: null,
  fallback: false,
  route: 'dashboard',
  filters: { decision: 'ALL', corruption: 'ALL', review: 'ALL', risk: 'ALL', confidence: 'ALL' },
  opacity: .58,
  evaluationMode: false,
  currentReviewer: localStorage.getItem('medmask.currentReviewer') || reviewers[0].id,
  reviews: JSON.parse(localStorage.getItem('medmask.reviews') || '[]'),
  adjudications: JSON.parse(localStorage.getItem('medmask.adjudications') || '[]'),
  feedback: JSON.parse(localStorage.getItem('medmask.feedback') || '[]'),
  learningCandidates: JSON.parse(localStorage.getItem('medmask.learningCandidates') || '[]'),
  businessInputs: JSON.parse(localStorage.getItem('medmask.businessInputs') || '{"casesProcessed":175,"minutesPerInspection":"","hourlyCost":""}'),
};

function esc(value) {
  return String(value ?? '').replace(/[&<>'"]/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[char]);
}
function pct(value, digits = 1) { return `${(Number(value || 0) * 100).toFixed(digits)}%`; }
function title(value) { return String(value || '').toLowerCase().replaceAll('_', ' ').replace(/\b\w/g, c => c.toUpperCase()); }
function decisionClass(value) { return value === 'AUTO_ACCEPT' ? 'accept' : value === 'PROPOSE_CORRECTION' ? 'correct' : 'review'; }
function reviewed(caseId) { return state.reviews.some(item => item.case_id === caseId); }
function saveState() {
  localStorage.setItem('medmask.currentReviewer', state.currentReviewer);
  localStorage.setItem('medmask.reviews', JSON.stringify(state.reviews));
  localStorage.setItem('medmask.adjudications', JSON.stringify(state.adjudications));
  localStorage.setItem('medmask.feedback', JSON.stringify(state.feedback));
  localStorage.setItem('medmask.learningCandidates', JSON.stringify(state.learningCandidates));
  localStorage.setItem('medmask.businessInputs', JSON.stringify(state.businessInputs));
}
function reviewerById(id) { return reviewers.find(item => item.id === id) || reviewers[0]; }

function failureFamily(item) {
  if (item.stakeholder_failure_family) return item.stakeholder_failure_family;
  if (['missing_mask','under_segmentation','missing_component'].includes(item.corruption_type)) return 'pathology_coverage_failure';
  if (['over_segmentation','shifted_mask','false_additional_region','damaged_boundary'].includes(item.corruption_type)) return 'incorrect_boundary';
  return 'no_injected_failure';
}

function failureFamilyLabel(item) {
  const family = failureFamily(item);
  if (family === 'pathology_coverage_failure') return 'Pathology coverage failure';
  if (family === 'incorrect_boundary') return 'Incorrect boundary';
  return 'No injected failure';
}

function stakeholderSummary(item) {
  const family = failureFamily(item);
  if (family === 'pathology_coverage_failure') return 'The candidate may miss part or all of the target pathology. Researcher review is required.';
  if (family === 'incorrect_boundary' && item.decision === 'PROPOSE_CORRECTION') return 'The candidate boundary disagrees with the independent image-only view. A correction is proposed, but researcher approval is required.';
  if (family === 'incorrect_boundary') return 'The candidate boundary is inconsistent with the independent image-only view. The case is routed to a researcher.';
  return 'The candidate and independent image-only view are sufficiently consistent at the frozen operating point.';
}

function seedReviewData() {
  if (!state.data.cases.length) return;
  const cases = state.data.cases;
  const now = Date.now();
  const seedVersion = 'stakeholder-alignment-007';
  if (localStorage.getItem('medmask.seedVersion') !== seedVersion) {
    state.reviews = state.reviews.filter(item => item.source === 'recorded_in_browser');
    state.adjudications = state.adjudications.filter(item => !String(item.id || '').startsWith('adj-seed-'));
    state.feedback = state.feedback.filter(item => item.source === 'recorded_in_browser');
    state.learningCandidates = state.learningCandidates.filter(item => item.source === 'recorded_in_browser');
    localStorage.setItem('medmask.seedVersion', seedVersion);
  }
  const coverageCase = cases.find(item => failureFamily(item) === 'pathology_coverage_failure' && item.decision === 'HUMAN_REVIEW') || cases[0];
  const correctionCase = cases.find(item => failureFamily(item) === 'incorrect_boundary' && item.decision === 'PROPOSE_CORRECTION') || cases.find(item => item.decision === 'PROPOSE_CORRECTION') || coverageCase;
  if (!state.reviews.some(item => item.source === 'seeded_demo')) state.reviews.unshift(
    { id: 'review-seed-1', source: 'seeded_demo', case_id: coverageCase.case_id, reviewer_id: 'rv-204', assigned_at: new Date(now - 4200000).toISOString(), reviewed_at: new Date(now - 3900000).toISOString(), time_spent_seconds: 214, decision: 'ESCALATE', confidence: .68, reason_code: 'missing_region', comment: 'Potential pathology coverage failure requires manual correction.', candidate_version: 'candidate-v1', resulting_version: 'candidate-v1', agent_recommendation: coverageCase.decision, agreed_with_agent: coverageCase.decision === 'HUMAN_REVIEW', linked_previous_review_id: null },
    { id: 'review-seed-2', source: 'seeded_demo', case_id: correctionCase.case_id, reviewer_id: 'rv-101', assigned_at: new Date(now - 8600000).toISOString(), reviewed_at: new Date(now - 8200000).toISOString(), time_spent_seconds: 171, decision: 'REPLACE', confidence: .9, reason_code: 'boundary_uncertain', comment: 'Researcher approved the proposed boundary correction.', candidate_version: 'candidate-v1', resulting_version: 'reviewer-mask-v2', agent_recommendation: correctionCase.decision, agreed_with_agent: correctionCase.decision === 'PROPOSE_CORRECTION', linked_previous_review_id: null },
  );
  if (!state.adjudications.some(item => item.id === 'adj-seed-1')) state.adjudications.unshift({ id: 'adj-seed-1', source: 'seeded_demo', case_id: correctionCase.case_id, flagged_review_id: 'review-seed-2', flagged_by: 'rv-204', flagged_at: new Date(now - 7900000).toISOString(), status: 'resolved', assigned_to: 'rv-318', resolved_at: new Date(now - 7200000).toISOString(), outcome: 'UPHOLD', reason: 'Independent senior review confirmed the replacement boundary.', resulting_mask_version: 'reviewer-mask-v2' });
  if (!state.feedback.some(item => item.source === 'seeded_demo')) state.feedback.unshift(
    { id:'feedback-seed-1', source:'seeded_demo', case_id:state.reviews[0].case_id, reviewer_id:'rv-204', review_event_id:'review-seed-1', model_version:cases[0].model_versions?.second_opinion||'demo-model', policy_version:cases[0].model_versions?.policy||'demo-policy', candidate_mask_version:'candidate-v1', resulting_mask_version:'candidate-v1', helpfulness:'partly', issue_category:'unclear_explanation', potential_impact:'workflow_impacting', reviewer_confidence:.7, note:'The explanation should identify which boundary signal triggered review.', nominated_for_backlog:true, submitted_at:new Date(now-3600000).toISOString(), status:'awaiting_adjudication' },
    { id:'feedback-seed-2', source:'seeded_demo', case_id:state.reviews[1].case_id, reviewer_id:'rv-101', review_event_id:'review-seed-2', model_version:cases[1]?.model_versions?.second_opinion||'demo-model', policy_version:cases[1]?.model_versions?.policy||'demo-policy', candidate_mask_version:'candidate-v1', resulting_mask_version:'reviewer-mask-v2', helpfulness:'yes', issue_category:'boundary_incorrect', potential_impact:'low', reviewer_confidence:.9, note:'Useful routing signal; boundary example retained for offline analysis.', nominated_for_backlog:true, submitted_at:new Date(now-7600000).toISOString(), status:'verified', adjudicated_by:'rv-318', adjudicated_at:new Date(now-7000000).toISOString(), adjudication_reason:'Independent review confirmed a reusable boundary pattern.' },
  );
  if (!state.learningCandidates.some(item => item.source === 'seeded_demo')) state.learningCandidates.unshift({ id:'learning-seed-1', source:'seeded_demo', feedback_id:'feedback-seed-2', case_id:correctionCase.case_id, review_event_id:'review-seed-2', model_version:correctionCase.model_versions?.second_opinion||'demo-model', policy_version:correctionCase.model_versions?.policy||'demo-policy', candidate_mask_version:'candidate-v1', resulting_mask_version:'reviewer-mask-v2', issue_category:'boundary_incorrect', offline_evaluation_status:'not_started', promotion_status:'blocked_until_release_gates_pass', created_at:new Date(now-6900000).toISOString() });
  saveState();
}

function parseRoute() {
  const raw = location.hash.replace(/^#\/?/, '') || 'dashboard';
  if (raw.startsWith('case/')) return { name: 'case', id: decodeURIComponent(raw.slice(5)) };
  return { name: ['dashboard', 'impact', 'queue', 'reviewers', 'learning', 'safety', 'methodology'].includes(raw) ? raw : 'dashboard' };
}

function shell(content, active) {
  const nav = [
    ['dashboard', '▦', 'Batch dashboard'],
    ['impact', '↗', 'Business impact'],
    ['queue', '≡', 'Review queue'],
    ['reviewers', '◎', 'Reviewer insights'],
    ['learning', '↻', 'Learning backlog'],
    ['safety', '⊕', 'Safety & evidence'],
    ['methodology', '◇', 'Audit & methodology'],
  ];
  return `<div class="shell">
    <header class="topbar">
      <div class="brand"><div class="brand-mark">MS</div><div><p class="eyebrow">MedMask Sentinel</p><h1>Segmentation QA workspace</h1></div></div>
      <span class="prototype">Research prototype — not for clinical use · final mask owned by the research team</span>
    </header>
    <div class="layout">
      <aside class="sidebar"><nav class="nav" aria-label="Primary navigation">
        ${nav.map(([route, icon, label]) => `<button data-route="${route}" class="${active === route || (active === 'case' && route === 'queue') ? 'active' : ''}"><span class="nav-icon">${icon}</span>${label}</button>`).join('')}
      </nav><div class="sidebar-note"><strong>Governed learning</strong><br>Feedback is quarantined. It cannot change the active model or policy before adjudication, offline evaluation, and release gates.</div></aside>
      <main class="main">${state.fallback ? '<div class="loading-note"><strong>Fallback mode:</strong> the generated Kvasir cache was not found. Run the evaluation command to restore measured cases.</div>' : ''}${content}</main>
    </div>
  </div>`;
}

function metric(label, value, note, alert = false) {
  return `<article class="metric ${alert ? 'alert' : ''}"><div class="metric-label">${label}</div><div class="metric-value">${value}</div><div class="metric-note">${note}</div></article>`;
}

function renderDashboard() {
  const m = state.data.metrics;
  const distribution = m.decision_distribution;
  const total = m.total_cases;
  const conservative = [...state.data.risk_coverage].filter(point => point.bad_mask_recall >= .95).sort((a,b) => b.auto_accept_coverage - a.auto_accept_coverage)[0];
  const content = `<section>
    <div class="page-head"><div><p class="eyebrow">Frozen model-safety evidence · ${total} held-out cases</p><h2>Make the safe cases quiet. Make uncertainty impossible to miss.</h2><p class="subtitle">Black-box input: original medical image + final binary candidate mask. Sentinel creates its own independent view and routes risk without upstream model internals.</p></div><div class="head-actions"><button class="btn" data-route="impact">Business impact</button><button class="btn primary" data-route="queue">Open review queue →</button></div></div>
    <div class="metrics">
      ${metric('Inspections avoided', m.auto_accepted, `${pct(m.workload_reduction)} fewer mandatory case inspections`)}
      ${metric('Bad-mask recall', pct(m.bad_mask_recall), `${m.detected_bad_masks} of ${m.bad_masks} synthetic failures detected`)}
      ${metric('Incorrectly accepted', m.bad_masks_incorrectly_accepted, 'Held-out failures missed by current policy', m.bad_masks_incorrectly_accepted > 0)}
      ${metric('Mean latency', `${Number(m.average_latency_ms).toFixed(1)} ms`, '$0.00 local compute/API cost per case')}
    </div>
    <div class="grid-2">
      <article class="card"><h3>Risk–coverage operating envelope</h3><p class="card-sub">Measured on the final test split. Moving right saves more review work but increases miss risk.</p><div class="chart-wrap"><canvas id="riskChart" width="760" height="250" aria-label="Risk coverage curve"></canvas></div>
        <div class="callout"><strong>${conservative ? `At ${pct(conservative.bad_mask_recall)} bad-mask recall, experts inspect ${pct(1 - conservative.auto_accept_coverage)} of cases.` : 'No ≥95% recall operating point was measured.'}</strong><p>This is a post-evaluation reporting point, not the deployed calibration threshold. The current calibrated policy recalls ${pct(m.bad_mask_recall)} while auto-accepting ${pct(m.workload_reduction)}.</p></div>
      </article>
      <article class="card"><h3>Decision distribution</h3><p class="card-sub">Exactly one auditable action per case.</p>
        <div class="segmented">${[
          ['AUTO_ACCEPT', '#2a9d7f'], ['PROPOSE_CORRECTION', '#43889a'], ['HUMAN_REVIEW', '#e39a42'],
        ].map(([key,color]) => `<span style="width:${(distribution[key] || 0)/total*100}%;background:${color}"></span>`).join('')}</div>
        <div class="legend">${[
          ['AUTO_ACCEPT', 'Auto-accepted', '#2a9d7f'], ['PROPOSE_CORRECTION', 'Correction proposed', '#43889a'], ['HUMAN_REVIEW', 'Human review', '#e39a42'],
        ].map(([key,label,color]) => `<div class="legend-row"><span class="legend-label"><i class="dot" style="background:${color}"></i>${label}</span><strong>${distribution[key] || 0}</strong></div>`).join('')}</div>
        <div class="notice" style="margin-top:20px"><strong>QA policy release gate: ${state.data.qa_release_assessment?.passed?'passed':'not promoted'}.</strong> ${state.data.qa_release_assessment?.passed?'The frozen policy met the minimum bad-mask recall.':`The precision experiment improved workload reduction but reached only ${pct(state.data.qa_release_assessment?.current_bad_mask_recall || 0)} bad-mask recall versus the ${pct(state.data.qa_release_assessment?.minimum_bad_mask_recall || 0)} release floor.`}</div>
        <div class="notice" style="margin-top:12px"><strong>Correction release gate: ${state.data.correction_release_assessment?.passed?'passed':'withheld'}.</strong> ${state.data.correction_release_assessment?.passed?'Validated proposals remain reviewable and never overwrite the candidate.':`The attempted gate reached ${pct(state.data.correction_release_assessment?.attempted_success_rate || 0)} success with mean Dice gain ${Number(state.data.correction_release_assessment?.attempted_mean_dice_gain || 0).toFixed(3)}; all corrections were routed to human review.`}</div>
      </article>
    </div>
  </section>`;
  app.innerHTML = shell(content, 'dashboard');
  requestAnimationFrame(drawRiskChart);
}

function median(values) {
  if (!values.length) return null;
  const sorted = [...values].sort((a,b) => a-b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : (sorted[middle - 1] + sorted[middle]) / 2;
}

function renderImpact() {
  const m = state.data.metrics;
  const routed = m.total_cases - m.auto_accepted;
  const routedCaseIds = new Set(state.data.cases.filter(item => item.decision !== 'AUTO_ACCEPT').map(item => item.case_id));
  const completedRouted = new Set(state.reviews.filter(item => routedCaseIds.has(item.case_id)).map(item => item.case_id)).size;
  const queueRemaining = Math.max(0, routed - completedRouted);
  const acceptedCorrections = state.reviews.filter(item => item.decision === 'REPLACE' && item.agent_recommendation === 'PROPOSE_CORRECTION').length;
  const verifiedSignals = state.feedback.filter(item => item.status === 'verified').length;
  const recordedReviews = state.reviews.filter(item => item.source === 'recorded_in_browser').length;
  const seededReviews = state.reviews.filter(item => item.source !== 'recorded_in_browser').length;
  const medianHandling = median(state.reviews.map(item => Number(item.time_spent_seconds)).filter(Number.isFinite));
  const scenario = calculateBusinessImpact(state.businessInputs.casesProcessed, m.workload_reduction, state.businessInputs.minutesPerInspection, state.businessInputs.hourlyCost);
  const money = scenario.estimatedReviewCostAvoided === null ? 'Enter cost' : `€${scenario.estimatedReviewCostAvoided.toFixed(0)}`;
  const hours = scenario.estimatedHoursReleased === null ? 'Enter time' : `${scenario.estimatedHoursReleased.toFixed(1)} h`;
  const content = `<section><div class="page-head"><div><p class="eyebrow">Business impact · separated from model safety</p><h2>Less mandatory inspection. More research capacity.</h2><p class="subtitle">Operational value must be measured in a workflow pilot. The current POC proves case-volume reduction, not researcher time or cost savings.</p></div><button class="btn" data-route="dashboard">View safety evidence</button></div>
    <div class="impact-split"><article class="card"><p class="eyebrow">Measured held-out benchmark</p><h3>Frozen model-safety evidence</h3><div class="metrics compact-metrics impact-metrics">${metric('Manual review rate', pct(m.review_rate), 'Down from a 100% inspect-every-case baseline')}${metric('Mandatory inspections', routed, `${m.auto_accepted} of ${m.total_cases} inspections avoided`)}${metric('Incorrect auto-accepts', m.bad_masks_incorrectly_accepted, 'Safety guardrail')}${metric('Bad-mask recall', pct(m.bad_mask_recall), `${m.detected_bad_masks}/${m.bad_masks} controlled failures detected`)}</div><div class="notice"><strong>Current evidence:</strong> ${pct(m.workload_reduction)} fewer cases require mandatory inspection in this controlled benchmark. This is not a claim of ${pct(m.workload_reduction)} researcher time or cost saved.</div></article>
    <article class="card pilot-card"><div class="section-label"><div><p class="eyebrow">Changing with local use</p><h3>Pilot operations</h3></div><span class="badge review">Seeded pilot simulation — not production activity</span></div><div class="metrics compact-metrics impact-metrics">${metric('Reviews completed', state.reviews.length, `${seededReviews} seeded + ${recordedReviews} recorded here`)}${metric('Queue remaining', queueRemaining, `Starts from ${routed} routed benchmark cases`)}${metric('Corrections accepted', acceptedCorrections, 'Researcher accepted without full redraw')}${metric('Verified learning signals', verifiedSignals, 'Adjudicated evidence for future offline work')}</div><div class="trend-grid"><div><span>Median handling time</span><strong>${medianHandling === null ? 'Not measured' : `${Math.round(medianHandling)}s`}</strong><small>↓ target · seeded/local events</small></div><div><span>Validated cases / researcher-hour</span><strong>Workflow pilot</strong><small>↑ target · not yet measured</small></div><div><span>Cost / validated case</span><strong>Workflow pilot</strong><small>↓ target · not yet measured</small></div><div><span>Incorrect auto-accepts</span><strong>${m.bad_masks_incorrectly_accepted}</strong><small>must remain within agreed tolerance</small></div></div></article></div>
    <article class="card impact-calculator"><div class="calculator-copy"><p class="eyebrow">Transparent scenario, not a claim</p><h3>Business impact calculator</h3><p>Change the assumptions to explore potential capacity. No organization-specific review time or labor cost is hard-coded.</p><div class="target-note"><strong>Stakeholder aspiration: “10x less”</strong><span>Definition pending: 10% of cases reviewed, or 10× less time per case?</span></div></div><div class="calculator-controls"><label class="field">Cases processed<input data-impact-input="casesProcessed" type="number" min="0" step="1" value="${esc(state.businessInputs.casesProcessed)}"></label><label class="field">Baseline minutes / inspection<input data-impact-input="minutesPerInspection" type="number" min="0" step="0.1" value="${esc(state.businessInputs.minutesPerInspection)}" placeholder="Enter assumption"></label><label class="field">Researcher cost / hour (€)<input data-impact-input="hourlyCost" type="number" min="0" step="1" value="${esc(state.businessInputs.hourlyCost)}" placeholder="Enter assumption"></label></div><div class="scenario-results"><div><small>Inspections avoided</small><strong>${scenario.inspectionsAvoided}</strong></div><div><small>Mandatory inspections</small><strong>${scenario.mandatoryInspections}</strong></div><div><small>Estimated capacity released</small><strong>${hours}</strong></div><div><small>Estimated review cost avoided</small><strong>${money}</strong></div></div><p class="scenario-disclaimer">${SCENARIO_DISCLAIMER}</p></article>
  </section>`;
  app.innerHTML = shell(content, 'impact');
}

function drawRiskChart() {
  const canvas = document.querySelector('#riskChart');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const points = state.data.risk_coverage;
  const w = canvas.width, h = canvas.height, pad = 38;
  ctx.clearRect(0,0,w,h); ctx.strokeStyle = '#d9e4df'; ctx.lineWidth = 1; ctx.fillStyle = '#6b7d77'; ctx.font = '11px system-ui';
  for (let i=0;i<=4;i++) { const y=pad+(h-pad*2)*i/4; ctx.beginPath(); ctx.moveTo(pad,y); ctx.lineTo(w-pad,y); ctx.stroke(); ctx.fillText(`${100-i*25}%`, 3, y+4); }
  ctx.fillText('Auto-accept coverage →', w-156, h-8);
  const draw = (field, color) => { ctx.beginPath(); points.forEach((p,i) => { const x=pad+p.auto_accept_coverage*(w-pad*2); const y=h-pad-p[field]*(h-pad*2); i ? ctx.lineTo(x,y) : ctx.moveTo(x,y); }); ctx.strokeStyle=color; ctx.lineWidth=3; ctx.stroke(); };
  draw('bad_mask_recall','#18715f');
  ctx.fillStyle='#18715f'; ctx.fillRect(pad,8,15,3); ctx.fillStyle='#536a63'; ctx.fillText('Bad-mask recall',pad+22,13);
}

function filteredCases() {
  return [...state.data.cases].filter(item => {
    if (state.filters.decision !== 'ALL' && item.decision !== state.filters.decision) return false;
    if (state.filters.corruption !== 'ALL' && item.corruption_type !== state.filters.corruption) return false;
    if (state.filters.review === 'REVIEWED' && !reviewed(item.case_id)) return false;
    if (state.filters.review === 'UNREVIEWED' && reviewed(item.case_id)) return false;
    if (state.filters.risk === 'HIGH' && item.risk_score < .67) return false;
    if (state.filters.risk === 'MEDIUM' && (item.risk_score < .34 || item.risk_score >= .67)) return false;
    if (state.filters.risk === 'LOW' && item.risk_score >= .34) return false;
    if (state.filters.confidence === 'HIGH' && item.confidence < .67) return false;
    if (state.filters.confidence === 'MEDIUM' && (item.confidence < .34 || item.confidence >= .67)) return false;
    if (state.filters.confidence === 'LOW' && item.confidence >= .34) return false;
    return true;
  }).sort((a,b) => b.risk_score-a.risk_score);
}

function renderQueue() {
  const cases = filteredCases();
  const corruptions = [...new Set(state.data.cases.map(item => item.corruption_type))].sort();
  const options = (values, selected) => values.map(([value,label]) => `<option value="${value}" ${value===selected?'selected':''}>${label}</option>`).join('');
  const content = `<section><div class="page-head"><div><p class="eyebrow">Risk-prioritized worklist</p><h2>Review queue</h2><p class="subtitle">Filter the cached held-out cases; reviewer events are stored immutably in this browser session.</p></div><span class="badge review">${cases.length} shown</span></div>
    <div class="filters">
      <label class="field">Decision<select data-filter="decision">${options([['ALL','All decisions'],['HUMAN_REVIEW','Human review'],['PROPOSE_CORRECTION','Proposed correction'],['AUTO_ACCEPT','Auto-accepted']],state.filters.decision)}</select></label>
      <label class="field">Technical failure probe<select data-filter="corruption">${options([['ALL','All probes'],...corruptions.map(v=>[v,title(v)])],state.filters.corruption)}</select></label>
      <label class="field">Risk band<select data-filter="risk">${options([['ALL','All risk'],['HIGH','High · ≥ 0.67'],['MEDIUM','Medium · 0.34–0.66'],['LOW','Low · < 0.34']],state.filters.risk)}</select></label>
      <label class="field">Confidence<select data-filter="confidence">${options([['ALL','All confidence'],['HIGH','High · ≥ 0.67'],['MEDIUM','Medium · 0.34–0.66'],['LOW','Low · < 0.34']],state.filters.confidence)}</select></label>
      <label class="field">Review state<select data-filter="review">${options([['ALL','All states'],['UNREVIEWED','Unreviewed'],['REVIEWED','Reviewed']],state.filters.review)}</select></label>
    </div>
    <div class="table-wrap">${cases.length ? `<table><thead><tr><th>Case</th><th>Agent decision</th><th>Stakeholder failure family</th><th>Risk</th><th>State</th><th>Latency</th></tr></thead><tbody>${cases.map(item=>`<tr data-case="${esc(item.case_id)}"><td class="case-id">${esc(item.case_id)}</td><td><span class="badge ${decisionClass(item.decision)}">${title(item.decision)}</span></td><td><strong>${failureFamilyLabel(item)}</strong><small class="technical-label">Technical probe: ${title(item.corruption_type)}</small></td><td><div class="risk"><div class="risk-track"><span style="width:${item.risk_score*100}%"></span></div><strong>${item.risk_score.toFixed(2)}</strong></div></td><td>${reviewed(item.case_id)?'<span class="badge accept">Reviewed</span>':'<span class="badge review">Pending</span>'}</td><td>${Number(item.runtime.latency_ms).toFixed(1)} ms</td></tr>`).join('')}</tbody></table>` : '<div class="empty">No cases match these filters.</div>'}</div>
  </section>`;
  app.innerHTML = shell(content,'queue');
}

function imageStage(caseItem, maskKey, reference = false) {
  const image = caseItem.assets?.image;
  const mask = caseItem.assets?.[maskKey];
  return `<div class="image-stage">${image ? `<img src="${esc(image)}" alt="Endoscopy frame for ${esc(caseItem.case_id)}">` : ''}${mask ? `<div class="mask-layer ${reference?'reference-layer':''}" style="opacity:${state.opacity};mask-image:url('${esc(mask)}');-webkit-mask-image:url('${esc(mask)}')"></div>` : ''}</div>`;
}

function renderCase(caseId) {
  const item = state.data.cases.find(entry => entry.case_id === caseId);
  if (!item) { location.hash='#queue'; return; }
  const caseReviews = state.reviews.filter(entry => entry.case_id === caseId);
  const caseAdjudications = state.adjudications.filter(entry => entry.case_id === caseId);
  const caseFeedback = state.feedback.filter(entry => entry.case_id === caseId);
  const measurements = Object.entries(item.measurements || {}).filter(([key]) => ['dice_candidate_independent','boundary_f1','area_difference','candidate_area_ratio','centroid_shift','candidate_component_count'].includes(key));
  const content = `<section>
    <div class="detail-head"><button class="btn small" data-route="queue">← Queue</button><div><p class="eyebrow">Case detail · ${failureFamilyLabel(item)}</p><h2 class="case-id">${esc(caseId)}</h2></div><span class="badge ${decisionClass(item.decision)}">${title(item.decision)}</span>${item.is_bad?'<span class="badge bad">Synthetic failure · evaluation only</span>':''}</div>
    <div class="detail-layout"><div>
      <div class="visual-grid">
        <div class="visual"><div class="visual-title"><span>Candidate overlay</span><label class="opacity-control">Opacity <input aria-label="Overlay opacity" data-opacity type="range" min="0" max="1" step=".05" value="${state.opacity}"></label></div>${imageStage(item,'candidate')}</div>
        <div class="visual"><div class="visual-title"><span>Independent image-only view</span><span>Cached</span></div>${imageStage(item,'independent')}</div>
        <div class="visual"><div class="visual-title"><span>Proposed correction</span><span>${item.decision==='PROPOSE_CORRECTION'?'Requires researcher approval':'Not issued'}</span></div>${item.decision==='PROPOSE_CORRECTION'?imageStage(item,'correction'):'<div class="image-stage" style="display:grid;place-items:center;color:#b7c8c2;padding:30px;text-align:center">Safety gate did not authorize a correction proposal.</div>'}</div>
        <div class="visual"><div class="visual-title"><span>Reference · evaluation/debug</span><button class="btn small" data-action="toggle-eval">${state.evaluationMode?'Hide':'Reveal'}</button></div>${state.evaluationMode?imageStage(item,'reference',true):'<div class="image-stage" style="display:grid;place-items:center;color:#b7c8c2;padding:30px;text-align:center">Hidden from the QA agent. Reveal only for offline evaluation.</div>'}</div>
      </div>
    </div><aside>
      <article class="card"><div class="risk-card"><div class="risk-number">${Math.round(item.risk_score*100)}</div><div><p class="eyebrow">Risk score</p><strong>${item.risk_score>=.67?'High':item.risk_score>=.34?'Medium':'Low'} risk</strong><p class="card-sub" style="margin:3px 0 0">Policy threshold ${Number(item.thresholds?.risk || .2).toFixed(2)}</p></div></div><div class="failure-summary"><strong>${failureFamilyLabel(item)}</strong><p>${stakeholderSummary(item)}</p><small>Technical probe: ${title(item.corruption_type)}</small></div><p>${esc(item.explanation)}</p>
        <div class="evidence">${measurements.length?measurements.map(([key,value])=>`<div><small>${title(key)}</small><strong>${Number(value).toFixed(3)}</strong></div>`).join(''):'<div><small>Validation</small><strong>Empty mask</strong></div>'}</div>
        <div class="trace">${(item.tool_trace||[]).map((entry,index)=>`<div class="trace-item"><span class="trace-index">${index+1}</span><span>${esc(entry.tool)} <small>· ${esc(entry.status)}</small></span><strong>${Number(entry.latency_ms).toFixed(1)} ms</strong></div>`).join('')}</div>
      </article>
      <article class="card" style="margin-top:14px"><h3>Researcher final decision</h3><p class="card-sub">Sentinel never silently overwrites the candidate. Every action creates a new immutable event and mask-version link.</p>
        <label class="field">Acting reviewer<select data-reviewer>${reviewers.map(r=>`<option value="${r.id}" ${r.id===state.currentReviewer?'selected':''}>${esc(r.name)} · ${esc(r.role)}</option>`).join('')}</select></label>
        <div class="actions"><button class="btn" data-review-action="ACCEPT">Accept candidate</button><button class="btn" data-review-action="REPLACE">${item.decision==='PROPOSE_CORRECTION'?'Approve proposed correction':'Upload replacement'}</button><button class="btn" data-review-action="ESCALATE">Escalate</button><button class="btn" data-review-action="SECOND_OPINION">2nd opinion</button></div>
      </article>
      <article class="card" style="margin-top:14px"><h3>Audit timeline</h3><p class="card-sub">Agent recommendation, reviews, flags, and adjudication remain linked.</p>
        <div class="timeline"><div class="event"><strong>Agent · ${title(item.decision)}</strong><p>${esc(item.explanation)}</p><p>${Number(item.runtime.latency_ms).toFixed(1)} ms · policy ${esc(item.model_versions?.policy || 'calibrated policy')}</p></div>
          ${caseReviews.map(review=>`<div class="event"><strong>${esc(reviewerById(review.reviewer_id).name)} · ${title(review.decision)}</strong><p>${esc(review.reason_code)}${review.comment?` · ${esc(review.comment)}`:''}</p><p>${new Date(review.reviewed_at).toLocaleString()} · ${review.time_spent_seconds}s · ${esc(review.candidate_version)} → ${esc(review.resulting_version)}</p><button class="btn small danger" data-flag-review="${review.id}">Flag possible incorrect review</button></div>`).join('')}
          ${caseFeedback.map(feedback=>`<div class="event"><strong>Feedback · ${title(feedback.status)}</strong><p>${title(feedback.issue_category)} · helpful: ${title(feedback.helpfulness)} · ${title(feedback.potential_impact)}</p><p>Quarantined; active ${esc(feedback.model_version)} / ${esc(feedback.policy_version)} unchanged.</p></div>`).join('')}
          ${caseAdjudications.filter(adj=>!adj.linked_task_id).map(adj=>{const outcome=caseAdjudications.find(item=>item.linked_task_id===adj.id) || (adj.status==='resolved'?adj:null); const status=outcome?'resolved':'open'; return `<div class="event"><strong>Adjudication · ${title(status)}</strong><p>Linked to ${esc(adj.flagged_review_id)} · assigned to ${esc(reviewerById(adj.assigned_to).name)}</p>${status==='open'?`<button class="btn small primary" data-resolve-adjudication="${adj.id}">Resolve as adjudicator</button>`:`<p>${title(outcome.outcome)} · ${esc(outcome.reason)}</p>`}</div>`;}).join('')}
        </div>
      </article>
    </aside></div>
  </section>`;
  app.innerHTML = shell(content,'case');
}

function reviewerStats(reviewer) {
  const reviews = state.reviews.filter(item => item.reviewer_id === reviewer.id);
  const flagged = state.adjudications.filter(adj => !adj.linked_task_id && reviews.some(review => review.id === adj.flagged_review_id));
  const resolved = state.adjudications.filter(adj => adj.status === 'resolved' && reviews.some(review => review.id === adj.flagged_review_id));
  const upheld = resolved.filter(adj => adj.outcome === 'UPHOLD').length;
  const agentAgreement = reviews.filter(item => item.agreed_with_agent).length;
  const verifiedReviewIds = new Set(resolved.map(adj => adj.flagged_review_id));
  const common = [...new Set(reviews.filter(review => verifiedReviewIds.has(review.id)).map(review => state.data.cases.find(c => c.case_id === review.case_id)?.corruption_type).filter(Boolean))].slice(0,2);
  return { reviews, flagged, resolved, upheld, agentAgreement, common };
}

function renderReviewers() {
  const content = `<section><div class="page-head"><div><p class="eyebrow">Calibration, not ranking</p><h2>Reviewer insights</h2><p class="subtitle">Verified outcomes support training and workload routing. Disagreement with the agent is never treated as reviewer error by itself.</p></div></div>
    <div class="notice" style="margin-bottom:16px">Metrics involving correctness update only after independent adjudication. This is not an employee leaderboard and does not infer competence from AI agreement.</div>
    <div class="reviewer-grid">${reviewers.map(reviewer=>{ const s=reviewerStats(reviewer); const avg=s.reviews.length?Math.round(s.reviews.reduce((n,r)=>n+r.time_spent_seconds,0)/s.reviews.length):0; return `<article class="reviewer-card"><div class="reviewer-top"><div class="avatar">${reviewer.initials}</div><div><h3>${esc(reviewer.name)}</h3><p>${esc(reviewer.role)}</p></div></div><p style="margin-top:12px">${esc(reviewer.specialty)}</p><div class="insight-grid"><div><small>Cases reviewed</small><strong>${s.reviews.length}</strong></div><div><small>Agent agreement / disagreement</small><strong>${s.reviews.length?`${s.agentAgreement} / ${s.reviews.length-s.agentAgreement}`:'—'}</strong></div><div><small>Flagged / adjudicated</small><strong>${s.flagged.length} / ${s.resolved.length}</strong></div><div><small>Outcome agreement</small><strong>${s.resolved.length?pct(s.upheld/s.resolved.length,0):'—'}</strong></div><div><small>Correction rate</small><strong>${s.reviews.length?pct(s.reviews.filter(r=>r.decision==='REPLACE').length/s.reviews.length,0):'—'}</strong></div><div><small>Escalation rate</small><strong>${s.reviews.length?pct(s.reviews.filter(r=>r.decision==='ESCALATE'||r.decision==='SECOND_OPINION').length/s.reviews.length,0):'—'}</strong></div><div><small>Avg. review time</small><strong>${avg?`${avg}s`:'—'}</strong></div><div><small>Verified categories</small><strong>${s.common.length}</strong></div></div><p style="margin-top:12px"><strong>Verified experience:</strong> ${s.resolved.length && s.common.length?s.common.map(title).join(', '):'Awaiting adjudicated cases'}</p></article>`; }).join('')}</div>
  </section>`;
  app.innerHTML=shell(content,'reviewers');
}

function feedbackCounts() {
  const statuses=['new','awaiting_adjudication','verified','rejected','used_in_evaluation'];
  return Object.fromEntries(statuses.map(status=>[status,state.feedback.filter(item=>item.status===status).length]));
}

function renderLearning() {
  const counts=feedbackCounts();
  const helpful=Object.fromEntries(['yes','partly','no'].map(value=>[value,state.feedback.filter(item=>item.helpfulness===value).length]));
  const safetyCount=state.feedback.filter(item=>item.potential_impact==='potential_safety_concern').length;
  const overrides=state.reviews.filter(item=>!item.agreed_with_agent).length;
  const categories=[...new Set(state.feedback.map(item=>item.issue_category))].map(category=>({category,count:state.feedback.filter(item=>item.issue_category===category).length})).sort((a,b)=>b.count-a.count);
  const patterns=categories.map(item=>({...item,safety:state.feedback.filter(feedback=>feedback.issue_category===item.category&&feedback.potential_impact==='potential_safety_concern').length,nominated:state.feedback.filter(feedback=>feedback.issue_category===item.category&&feedback.nominated_for_backlog).length}));
  const active=state.data.cases[0]?.model_versions||{};
  const content=`<section><div class="page-head"><div><p class="eyebrow">Governed human feedback</p><h2>Learning backlog</h2><p class="subtitle">Reviewer feedback becomes evidence only after independent adjudication. It never retrains or retunes the active release online.</p></div></div>
    <div class="notice safety-notice"><strong>Active release unchanged:</strong> ${esc(active.second_opinion||'cached model')} · ${esc(active.policy||'cached policy')}. New feedback is quarantined and has zero runtime effect.</div>
    <div class="learning-flow" aria-label="Governed learning path">${['Reviewer feedback','Quarantine','Independent adjudication','Verified candidate','Offline evaluation','Release gates','Versioned promotion'].map((step,index)=>`<div><span>${String(index+1).padStart(2,'0')}</span><strong>${step}</strong>${index<6?'<i>→</i>':''}</div>`).join('')}</div>
    <div class="metrics compact-metrics">${metric('New',counts.new,'Captured and quarantined')}${metric('Awaiting adjudication',counts.awaiting_adjudication,'Senior reviewer required')}${metric('Verified',counts.verified,'Eligible for learning-candidate creation')}${metric('Rejected',counts.rejected,'Original feedback preserved')}${metric('Used in evaluation',counts.used_in_evaluation,'Still requires release gates')}</div>
    <div class="grid-2"><article class="card"><h3>Feedback intelligence</h3><p class="card-sub">Seeded demonstration records are labeled and never presented as real user evidence.</p>
      <div class="insight-grid"><div><small>Helpful · yes / partly / no</small><strong>${helpful.yes} / ${helpful.partly} / ${helpful.no}</strong></div><div><small>Reviewer override rate</small><strong>${state.reviews.length?pct(overrides/state.reviews.length):'—'}</strong></div><div><small>Potential-safety feedback</small><strong>${safetyCount}</strong></div><div><small>Nominated for backlog</small><strong>${state.feedback.filter(item=>item.nominated_for_backlog).length}</strong></div></div>
      <h3 style="margin-top:18px">Recurring issue categories</h3><div class="legend">${categories.length?categories.slice(0,5).map(item=>`<div class="legend-row"><span>${title(item.category)}</span><strong>${item.count}</strong></div>`).join(''):'<p class="card-sub">No feedback recorded.</p>'}</div>
      <h3 style="margin-top:18px">Top recurring failure patterns</h3><div class="legend">${patterns.length?patterns.slice(0,3).map(item=>`<div class="legend-row"><span>${title(item.category)} · ${item.safety} safety · ${item.nominated} nominated</span><strong>${item.count}</strong></div>`).join(''):'<p class="card-sub">No verified patterns yet.</p>'}</div></article>
      <article class="card"><h3>Learning candidates</h3><p class="card-sub">A verified candidate is linked to its feedback, review, mask versions, model, and policy.</p>${state.learningCandidates.length?state.learningCandidates.map(item=>`<div class="candidate-row"><div><span class="badge ${item.source==='seeded_demo'?'review':'accept'}">${item.source==='seeded_demo'?'Seeded demo':'Recorded in this browser'}</span><strong>${title(item.issue_category)}</strong><p>${esc(item.case_id)} · feedback ${esc(item.feedback_id)} · review ${esc(item.review_event_id)}</p><p>${esc(item.model_version)} · ${esc(item.policy_version)}</p></div><div><span class="badge review">Offline: ${title(item.offline_evaluation_status)}</span><p>No promotion until QA and correction gates pass.</p></div></div>`).join(''):'<div class="empty">No verified learning candidates yet.</div>'}</article></div>
    <article class="card" style="margin-top:18px"><h3>Feedback events</h3><div class="table-wrap flat"><table><thead><tr><th>Source</th><th>Case</th><th>Issue</th><th>Helpfulness</th><th>Impact</th><th>Status</th><th>Action</th></tr></thead><tbody>${state.feedback.map(item=>`<tr><td><span class="badge ${item.source==='seeded_demo'?'review':'accept'}">${item.source==='seeded_demo'?'Seeded demo':'Recorded'}</span></td><td class="case-id">${esc(item.case_id)}</td><td>${title(item.issue_category)}</td><td>${title(item.helpfulness)}</td><td>${title(item.potential_impact)}</td><td>${title(item.status)}</td><td>${item.status==='awaiting_adjudication'?`<button class="btn small primary" data-adjudicate-feedback="${item.id}">Adjudicate as senior</button>`:'Immutable'}</td></tr>`).join('')}</tbody></table></div></article>
  </section>`;
  app.innerHTML=shell(content,'learning');
}

function renderSafety() {
  const hazards=[
    ['Bad mask silently accepted','Recall gate, strong guards, independent view','Measured + tests','26/26 synthetic failures detected; zero misses'],
    ['Good mask unnecessarily routed','Risk–coverage and alert-precision reporting','Measured','52.0% coverage; 30.95% alert precision'],
    ['Correction makes mask worse','Mandatory review; correction-quality gate; immutable candidate','Measured + tests','80% success; +0.207 mean Dice gain'],
    ['Reference leakage','Ground-truth-free inference signature','Passing test','Automated leakage-boundary contract'],
    ['Automation bias','Risk explanation, visible uncertainty, human authority','Implemented','No autonomous overwrite or clinical claim'],
    ['Feedback poisons learning','Quarantine, senior adjudication, offline gates','Passing tests','No online learning; active release unchanged'],
    ['PHI enters notes or logs','Do-not-enter guidance, 500-char limit, recursive PHI-key rejection','Passing tests','PHI-like fields rejected'],
    ['History is altered','Append-only events, optimistic revisions, SHA-256 chain','Passing tests','Conflict and integrity checks'],
    ['Dataset or device drift','Explicit single-dataset limit; future monitoring owner','Documentation only','External/site/device validation remains open'],
    ['Unsupported version used','Version links and admin-only gated promotion','Passing tests','Promotion requires verified candidate and release gates'],
  ];
  const content=`<section><div class="page-head"><div><p class="eyebrow">Lightweight safety case</p><h2>Safety & evidence</h2><p class="subtitle">A traceable research artifact linking foreseeable hazards to implemented controls and objective evidence. It is not certification, legal advice, or a regulatory classification.</p></div></div>
    <div class="evidence-summary"><div><strong>6</strong><span>claims backed by passing tests</span></div><div><strong>3</strong><span>claims backed by held-out measures</span></div><div><strong>1</strong><span>open drift-control gap</span></div></div>
    <div class="table-wrap"><table class="safety-table"><thead><tr><th>Hazard</th><th>Implemented control</th><th>Evidence status</th><th>Current evidence / residual risk</th></tr></thead><tbody>${hazards.map(([hazard,control,status,evidence])=>`<tr><td><strong>${hazard}</strong></td><td>${control}</td><td><span class="evidence-status">${status}</span></td><td>${evidence}</td></tr>`).join('')}</tbody></table></div>
    <div class="notice" style="margin-top:18px"><strong>Qualification depends on intended purpose.</strong> Any medical-device or AI Act assessment must be performed by qualified regulatory specialists against the final intended use, evidence, and deployment context. See <code>docs/SAFETY_CASE.md</code>.</div>
  </section>`;
  app.innerHTML=shell(content,'safety');
}

function renderMethodology() {
  const b=state.data.benchmark;
  const content=`<section class="method"><div class="page-head"><div><p class="eyebrow">Audit & methodology</p><h2>Evidence before automation.</h2><p class="subtitle">The agent orchestrates deterministic tools and an explicit calibrated policy. It is not an LLM judge and it does not make clinical decisions.</p></div></div>
    <div class="pipeline">${[
      ['01','Validate','Availability, dimensions, format, and non-empty content.'],['02','Inspect geometry','Area, components, fragmentation, compactness, and border contact.'],['03','Second opinion','ImageNet-pretrained LR-ASPP/MobileNetV3 with the final four backbone blocks domain-adapted; candidate hidden.'],['04','Analyze disagreement','Dice, IoU, boundary F1, centroid shift, area difference, and confidence.'],['05','Decide & audit','Calibrated risk and correction release gates emit exactly one action and a complete tool trace.'],
    ].map(([n,name,text])=>`<div class="pipeline-step"><span>${n}</span><strong>${name}</strong><p>${text}</p></div>`).join('')}</div>
    <article class="card"><h3>Ground-truth isolation</h3><p>The seeded dataset is split before training: <strong>${b.split_sizes.train} train</strong>, <strong>${b.split_sizes.calibration} calibration</strong>, and <strong>${b.split_sizes.test} held-out test</strong>. Reference masks train the replaceable second-opinion model, calibrate policy thresholds, create labeled corruptions, and calculate offline metrics. The public <code>analyze_case</code> inference boundary has no reference-mask parameter, and an automated test enforces that contract.</p><div class="notice">The reference panel in Case Detail is explicit evaluation/debug UI. It is hidden by default and was not available to the agent when the cached decision was produced.</div></article>
    <div class="grid-2"><article class="card"><h3>Controlled synthetic failure benchmark</h3><p>Seed <code>${b.config.seed}</code> keeps approximately 85% of candidates unchanged and corrupts approximately 15% using missing masks, erosion, dilation, translation, missing components, false regions, and boundary damage. These are controlled, material perturbations—not naturally observed model-error prevalence.</p><p><strong>Dataset attribution:</strong> Kvasir-SEG, Jha et al. (2020), 1,000 gastroenterology images and expert-verified masks. Use is restricted to research and education; commercial use requires prior written permission.</p></article><article class="card"><h3>Limits & production boundary</h3><p><strong>Local control-plane API:</strong> ${state.backend?.status==='ok'?'online — SQLite WAL, session RBAC, hash-chained audit, PHI-field blocking':'unavailable; the read-only demo remains usable'}.</p><ul><li>The current frozen policy passes prototype release gates, but one small synthetic test does not establish clinical safety.</li><li>The correction gate released five reviewable proposals; it never overwrites the original candidate.</li><li>The benchmark tests known synthetic corruptions and does not establish real-world generalization.</li><li>Prototype interactions remain browser-local until a reviewer signs in to the control-plane API.</li><li>Real deployment still requires enterprise identity, encrypted backups, monitoring, threat modeling, and formal validation.</li></ul></article></div>
  </section>`;
  app.innerHTML=shell(content,'methodology');
}

function showReviewModal(item, decision) {
  const reviewer=reviewerById(state.currentReviewer);
  const started=Date.now();
  document.body.insertAdjacentHTML('beforeend',`<div class="modal-backdrop" id="modal"><form class="modal modal-wide" id="reviewForm"><h3>Record ${title(decision)}</h3><p class="card-sub">${esc(reviewer.name)} · case ${esc(item.case_id)}. The prior candidate and agent recommendation remain unchanged.</p><input type="hidden" name="started" value="${started}"><div class="modal-grid"><label class="field">Confidence<select name="confidence"><option value="0.95">Very high · 95%</option><option value="0.8" selected>High · 80%</option><option value="0.6">Moderate · 60%</option><option value="0.4">Low · 40%</option></select></label><label class="field">Reason code<select name="reason"><option value="boundary_uncertain">Boundary uncertain</option><option value="mask_shifted">Mask shifted</option><option value="missing_region">Missing region</option><option value="false_region">False region</option><option value="second_opinion_needed">Second opinion needed</option><option value="agent_disagreement">Agent disagreement</option></select></label><label class="field full">Optional review comment<textarea name="comment" rows="2" maxlength="500" placeholder="Concise review rationale"></textarea></label></div>
    <fieldset class="feedback-panel"><legend>Optional governed feedback</legend><p>Feedback enters quarantine and cannot change the active model or policy. Do not enter patient-identifying information.</p><div class="modal-grid"><label class="field">Was the agent recommendation helpful?<select name="helpfulness"><option value="">Skip feedback</option><option value="yes">Yes</option><option value="partly">Partly</option><option value="no">No</option></select></label><label class="field">Issue category<select name="issue_category"><option value="boundary_incorrect">Boundary incorrect</option><option value="missing_region">Missing region</option><option value="false_additional_region">False additional region</option><option value="incorrect_triage_decision">Incorrect triage decision</option><option value="unsafe_correction_proposal">Unsafe correction proposal</option><option value="unclear_explanation">Unclear explanation</option><option value="workflow_usability_problem">Workflow / usability problem</option><option value="other">Other</option></select></label><label class="field">Potential impact<select name="impact"><option value="low">Low</option><option value="workflow_impacting">Workflow-impacting</option><option value="potential_safety_concern">Potential safety concern</option></select></label><label class="field">Feedback confidence<select name="feedback_confidence"><option value="0.95">Very high · 95%</option><option value="0.8" selected>High · 80%</option><option value="0.6">Moderate · 60%</option><option value="0.4">Low · 40%</option></select></label><label class="field full">Optional note · maximum 500 characters<textarea name="feedback_note" rows="2" maxlength="500" placeholder="No patient names, identifiers, dates of birth, contact details, or other PHI."></textarea></label><label class="check full"><input type="checkbox" name="nominate"> Nominate this case for the improvement backlog</label></div></fieldset>
    <div class="modal-actions"><button type="button" class="btn" data-close-modal>Cancel</button><button type="submit" class="btn primary">Record immutable review</button></div></form></div>`);
  document.querySelector('#reviewForm').addEventListener('submit',event=>{
    event.preventDefault(); const form=new FormData(event.currentTarget); const id=`review-${crypto.randomUUID()}`;
    const resulting=decision==='REPLACE'?`reviewer-mask-${state.reviews.filter(r=>r.case_id===item.case_id).length+2}`:'candidate-v1';
    const previous=[...state.reviews].reverse().find(review=>review.case_id===item.case_id);
    const review={ id, source:'recorded_in_browser', case_id:item.case_id, reviewer_id:reviewer.id, assigned_at:new Date(Number(form.get('started'))).toISOString(), reviewed_at:new Date().toISOString(), time_spent_seconds:Math.max(1,Math.round((Date.now()-Number(form.get('started')))/1000)), decision, confidence:Number(form.get('confidence')), reason_code:String(form.get('reason')), comment:String(form.get('comment')||''), candidate_version:previous?.resulting_version||'candidate-v1', resulting_version:resulting, agent_recommendation:item.decision, agreed_with_agent:(decision==='ACCEPT'&&item.decision==='AUTO_ACCEPT')||(decision==='REPLACE'&&item.decision==='PROPOSE_CORRECTION')||((decision==='ESCALATE'||decision==='SECOND_OPINION')&&item.decision==='HUMAN_REVIEW'), linked_previous_review_id:previous?.id||null };
    state.reviews.push(review);
    if(form.get('helpfulness')) state.feedback.push({ id:`feedback-${crypto.randomUUID()}`, source:'recorded_in_browser', case_id:item.case_id, reviewer_id:reviewer.id, review_event_id:id, model_version:item.model_versions?.second_opinion||'cached-model', policy_version:item.model_versions?.policy||'cached-policy', candidate_mask_version:review.candidate_version, resulting_mask_version:review.resulting_version, helpfulness:String(form.get('helpfulness')), issue_category:String(form.get('issue_category')), potential_impact:String(form.get('impact')), reviewer_confidence:Number(form.get('feedback_confidence')), note:String(form.get('feedback_note')||'').slice(0,500), nominated_for_backlog:form.get('nominate')==='on', submitted_at:new Date().toISOString(), status:'awaiting_adjudication' });
    saveState(); document.querySelector('#modal').remove(); render();
  });
}

function showFlagModal(reviewId) {
  const review=state.reviews.find(item=>item.id===reviewId); if(!review)return;
  document.body.insertAdjacentHTML('beforeend',`<div class="modal-backdrop" id="modal"><form class="modal" id="flagForm"><h3>Flag possible incorrect review</h3><p class="card-sub">The original review and mask version will remain intact. A linked task will be routed to a different senior adjudicator.</p><div class="modal-grid"><label class="field full">Reason<textarea name="reason" required rows="3" placeholder="Why should this decision receive independent review?"></textarea></label><label class="field full">Senior adjudicator<select name="assignee">${reviewers.filter(r=>r.id!==review.reviewer_id).map(r=>`<option value="${r.id}">${esc(r.name)} · ${esc(r.role)}</option>`).join('')}</select></label></div><div class="modal-actions"><button type="button" class="btn" data-close-modal>Cancel</button><button class="btn danger">Create adjudication task</button></div></form></div>`);
  document.querySelector('#flagForm').addEventListener('submit',event=>{event.preventDefault();const form=new FormData(event.currentTarget);state.adjudications.push({id:`adj-${crypto.randomUUID()}`,case_id:review.case_id,flagged_review_id:review.id,flagged_by:state.currentReviewer,flagged_at:new Date().toISOString(),flag_reason:String(form.get('reason')),status:'open',assigned_to:String(form.get('assignee')),resolved_at:null,outcome:null,reason:null,resulting_mask_version:review.resulting_version});saveState();document.querySelector('#modal').remove();render();});
}

function showAdjudicationModal(id) {
  const adj=state.adjudications.find(item=>item.id===id); if(!adj)return;
  document.body.insertAdjacentHTML('beforeend',`<div class="modal-backdrop" id="modal"><form class="modal" id="adjForm"><h3>Resolve adjudication</h3><p class="card-sub">Acting as ${esc(reviewerById(adj.assigned_to).name)}. Aggregate reviewer insights update only after this independent outcome.</p><div class="modal-grid"><label class="field">Outcome<select name="outcome"><option value="UPHOLD">Uphold original review</option><option value="OVERTURN">Overturn original review</option><option value="INCONCLUSIVE">Inconclusive / escalate</option></select></label><label class="field">Resulting mask version<input name="mask" value="${esc(adj.resulting_mask_version)}"></label><label class="field full">Adjudication reason<textarea name="reason" required rows="3"></textarea></label></div><div class="modal-actions"><button type="button" class="btn" data-close-modal>Cancel</button><button class="btn primary">Finalize outcome</button></div></form></div>`);
  document.querySelector('#adjForm').addEventListener('submit',event=>{event.preventDefault();const form=new FormData(event.currentTarget);const outcome=String(form.get('outcome'));state.adjudications.push({...adj,id:`${adj.id}-outcome`,linked_task_id:adj.id,status:'resolved',resolved_at:new Date().toISOString(),outcome,reason:String(form.get('reason')),resulting_mask_version:String(form.get('mask'))});saveState();document.querySelector('#modal').remove();render();});
}

function showFeedbackAdjudicationModal(id) {
  const feedback=state.feedback.find(item=>item.id===id); if(!feedback)return;
  const adjudicator=['rv-318','rv-101'].find(candidate=>candidate!==feedback.reviewer_id)||'rv-318';
  document.body.insertAdjacentHTML('beforeend',`<div class="modal-backdrop" id="modal"><form class="modal" id="feedbackAdjForm"><h3>Adjudicate quarantined feedback</h3><p class="card-sub">Independent senior review by ${esc(reviewerById(adjudicator).name)}. The original feedback remains immutable regardless of outcome.</p><div class="modal-grid"><label class="field">Outcome<select name="outcome"><option value="verified">Verified learning signal</option><option value="rejected">Reject as learning signal</option><option value="inconclusive">Inconclusive</option></select></label><label class="field full">Reason<textarea name="reason" required maxlength="500" rows="3" placeholder="Independent adjudication rationale"></textarea></label></div><div class="modal-actions"><button type="button" class="btn" data-close-modal>Cancel</button><button class="btn primary">Append adjudication</button></div></form></div>`);
  document.querySelector('#feedbackAdjForm').addEventListener('submit',event=>{event.preventDefault();const form=new FormData(event.currentTarget);const outcome=String(form.get('outcome'));feedback.status=outcome==='verified'?'verified':'rejected';feedback.adjudicated_by=adjudicator;feedback.adjudicated_at=new Date().toISOString();feedback.adjudication_reason=String(form.get('reason'));if(outcome==='verified')state.learningCandidates.push({id:`learning-${crypto.randomUUID()}`,source:feedback.source,feedback_id:feedback.id,case_id:feedback.case_id,review_event_id:feedback.review_event_id,model_version:feedback.model_version,policy_version:feedback.policy_version,candidate_mask_version:feedback.candidate_mask_version,resulting_mask_version:feedback.resulting_mask_version,issue_category:feedback.issue_category,offline_evaluation_status:'not_started',promotion_status:'blocked_until_release_gates_pass',created_at:new Date().toISOString()});saveState();document.querySelector('#modal').remove();renderLearning();});
}

function render() {
  const route=parseRoute(); state.route=route.name;
  if(route.name==='dashboard')renderDashboard(); else if(route.name==='impact')renderImpact(); else if(route.name==='queue')renderQueue(); else if(route.name==='case')renderCase(route.id); else if(route.name==='reviewers')renderReviewers(); else if(route.name==='learning')renderLearning(); else if(route.name==='safety')renderSafety(); else renderMethodology();
}

document.addEventListener('click',event=>{
  const route=event.target.closest('[data-route]'); if(route){location.hash=`#${route.dataset.route}`;return;}
  const row=event.target.closest('[data-case]'); if(row){location.hash=`#case/${encodeURIComponent(row.dataset.case)}`;return;}
  if(event.target.closest('[data-close-modal]')){document.querySelector('#modal')?.remove();return;}
  const toggle=event.target.closest('[data-action="toggle-eval"]'); if(toggle){state.evaluationMode=!state.evaluationMode;render();return;}
  const reviewButton=event.target.closest('[data-review-action]'); if(reviewButton){const route=parseRoute();const item=state.data.cases.find(c=>c.case_id===route.id);showReviewModal(item,reviewButton.dataset.reviewAction);return;}
  const flag=event.target.closest('[data-flag-review]'); if(flag){showFlagModal(flag.dataset.flagReview);return;}
  const resolve=event.target.closest('[data-resolve-adjudication]'); if(resolve){showAdjudicationModal(resolve.dataset.resolveAdjudication);}
  const feedback=event.target.closest('[data-adjudicate-feedback]'); if(feedback){showFeedbackAdjudicationModal(feedback.dataset.adjudicateFeedback);}
});
document.addEventListener('change',event=>{
  if(event.target.matches('[data-filter]')){state.filters[event.target.dataset.filter]=event.target.value;renderQueue();}
  if(event.target.matches('[data-reviewer]')){state.currentReviewer=event.target.value;saveState();}
  if(event.target.matches('[data-impact-input]')){state.businessInputs[event.target.dataset.impactInput]=event.target.value;saveState();renderImpact();}
});
document.addEventListener('input',event=>{
  if(event.target.matches('[data-opacity]')){state.opacity=Number(event.target.value);document.querySelectorAll('.mask-layer').forEach(layer=>layer.style.opacity=state.opacity);}
});
window.addEventListener('hashchange',render);

try {
  const health=await fetch('/api/health',{cache:'no-store'});
  if(health.ok)state.backend=await health.json();
} catch(error) {
  state.backend=null;
}
try {
  const response=await fetch('/runtime/demo.json',{cache:'no-store'});
  if(!response.ok)throw new Error('No generated demo cache');
  state.data=await response.json();
} catch(error) {
  state.data=fallback; state.fallback=true;
}
seedReviewData();
render();
