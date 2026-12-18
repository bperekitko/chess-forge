const categories = [
  'opening', 'tactics', 'endgame', 'advantage_capitalization', 'resourcefulness', 'time_management',
];

export const object = (value) => value !== null && typeof value === 'object'
  && !Array.isArray(value);
const number = (value) => Number.isFinite(value) ? value : null;
const count = (value) => Number.isSafeInteger(value) && value >= 0 ? value : null;
const days = (value) => Number.isSafeInteger(value) && value > 0 ? value : null;
const date = (value) => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
  && Number.isFinite(Date.parse(value))
  && new Date(value).toISOString().slice(0, 10) === value ? value : null;

function reviewedText(value) {
  if (typeof value !== 'string' || value.length > 500) return null;
  if (/[<>\x00-\x1f\x7f]|(?:authorization|\b(?:jwt|bearer)\s|token\s*[:=])|[\w-]+\.[\w-]+\.[\w-]+/i.test(value)) {
    return null;
  }
  return value.trim() || null;
}

function readMetric(raw, reviewed) {
  const metric = object(raw) ? raw : {};
  const definition = reviewed ? reviewedText(metric.definition) : null;
  return {
    value: number(metric.value),
    peer_benchmark: number(metric.peer_benchmark),
    denominator: count(metric.denominator),
    definition,
    unit: reviewed ? reviewedText(metric.unit) : null,
    methodology: definition ? 'user_transcribed_provider_definition' : 'unknown',
  };
}

export function snapshot(body, scope, source, now = new Date()) {
  if (!object(body)) throw new Error('Expected a report JSON object.');
  if (source === 'manual' && body.schema_version !== 1) {
    throw new Error('Expected manual input schema_version 1.');
  }

  const metadata = object(body.reporting) ? body.reporting : {};
  const reporting = {
    days: days(metadata.days),
    game_count: count(metadata.game_count),
    since: date(metadata.since),
    until: date(metadata.until),
  };
  if (reporting.since && reporting.until && reporting.since > reporting.until) {
    reporting.since = null;
    reporting.until = null;
  }
  const metrics = Object.fromEntries(categories.map((category) => [
    category, readMetric(body.metrics?.[category], source === 'manual'),
  ]));
  const recognized = Object.values(metrics).some((metric) => metric.value !== null
    || metric.peer_benchmark !== null);
  return {
    schema_version: 1,
    captured_at: now.toISOString(),
    source,
    scope,
    reporting,
    coverage: recognized ? 'recognized_metrics' : 'unrecognized_or_missing_metrics',
    metrics,
  };
}

export function periodEvidence(reports) {
  const baseline = reports[0]?.reporting;
  return reports.map(({scope, reporting}) => {
    const completeWindow = reporting.since !== null && reporting.until !== null;
    const sameWindow = completeWindow && reporting.since === baseline.since
      && reporting.until === baseline.until;
    const sameCount = reporting.game_count !== null && reporting.game_count === baseline.game_count;
    return {
      requested_days: scope.days,
      reporting,
      assessment: reporting.days !== null && reporting.days !== scope.days
        ? 'returned_days_differ'
        : scope.days !== reports[0].scope.days && sameWindow
          ? 'same_returned_window_as_baseline'
          : scope.days !== reports[0].scope.days && sameCount
            ? 'same_game_count_inconclusive'
            : reporting.days !== null || completeWindow
              ? 'metadata_observed'
              : 'insufficient_metadata',
    };
  });
}

export function trainingInventory(body) {
  if (!object(body) && !Array.isArray(body)) throw new Error('Expected plan JSON data.');
  const fields = ['plan', 'tasks', 'exercises', 'lessons', 'recommendations'];
  return {
    endpoint: '/api/weekly_plan/',
    response_shape: Array.isArray(body) ? 'array' : 'object',
    top_level_entries: Object.keys(body).length,
    candidate_fields: Object.fromEntries(fields.filter((key) => Object.hasOwn(body, key))
      .map((key) => [key, Array.isArray(body[key])
        ? {shape: 'array', entries: body[key].length}
        : {shape: body[key] === null ? 'null' : typeof body[key]}])),
    interpretation: 'Structural discovery only. Training data semantics are unknown.',
  };
}

export function compare(aimchess, chessforge) {
  if (!object(aimchess) || aimchess.schema_version !== 1 || !object(aimchess.metrics)
      || !object(aimchess.scope) || !object(aimchess.reporting)) {
    throw new Error('Expected an Aimchess snapshot with schema_version 1.');
  }
  if (chessforge?.version !== '09.5.4-v1' || chessforge.status !== 'ready'
      || !object(chessforge.current) || !object(chessforge.current.metrics)) {
    throw new Error('Expected a ready ChessForge Performance JSON response (09.5.4-v1).');
  }
  const current = chessforge.current;
  const scope = {
    days: days(aimchess.scope.days),
    service: aimchess.scope.service === 'SERVICE_CHESSCOM' ? 'SERVICE_CHESSCOM' : null,
    time_class: aimchess.scope.time_class === 'rapid' ? 'rapid' : null,
    username: typeof aimchess.scope.username === 'string'
      && /^[a-z0-9_-]{1,32}$/i.test(aimchess.scope.username) ? aimchess.scope.username : null,
  };
  const safeAimchess = snapshot(aimchess, scope, aimchess.source === 'manual' ? 'manual' : 'live');
  const phase = current.phase_analytics?.phases;
  const context = {
    opening: ['phase_analytics.phases.opening.loss', phase?.opening?.loss],
    tactics: ['metrics.preliminary_major', current.metrics.preliminary_major],
    endgame: ['phase_analytics.phases.endgame.loss', phase?.endgame?.loss],
    advantage_capitalization: ['metrics.converted', current.metrics.converted],
    resourcefulness: ['metrics.recovery_nonloss', current.metrics.recovery_nonloss],
    time_management: ['time_analytics.means.debit_seconds',
      current.time_analytics?.means?.debit_seconds],
  };
  return {
    schema_version: 1,
    interpretation: 'Descriptive context. Metric equivalence and cohort alignment are unverified.',
    aimchess_scope: safeAimchess.scope,
    aimchess_reporting: safeAimchess.reporting,
    chessforge_scope: {
      period: {since: date(chessforge.period?.since), until: date(chessforge.period?.until)},
      filters: {
        provider: reviewedText(chessforge.filters?.provider),
        time_control: reviewedText(chessforge.filters?.time_control),
        color: ['white', 'black'].includes(chessforge.filters?.color)
          ? chessforge.filters.color : null,
        rated: typeof chessforge.filters?.rated === 'boolean' ? chessforge.filters.rated : null,
        attained_depth: count(chessforge.filters?.attained_depth),
      },
      population: count(current.population),
      analyzed_games: count(current.analyzed_games),
    },
    categories: Object.fromEntries(categories.map((category) => {
      const [path, metric] = context[category];
      return [category, {
        aimchess: safeAimchess.metrics[category],
        chessforge: {
          path,
          value: number(metric?.value),
          denominator: count(metric?.denominator),
          supported: typeof metric?.supported === 'boolean' ? metric.supported : null,
        },
      }];
    })),
  };
}
