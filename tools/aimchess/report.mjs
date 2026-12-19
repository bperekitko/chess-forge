const categories = [
  'opening', 'tactics', 'endgame', 'advantage_capitalization', 'resourcefulness', 'time_management',
];

export const object = (value) => value !== null && typeof value === 'object'
  && !Array.isArray(value);
const number = (value) => Number.isFinite(value) ? value : null;
const count = (value) => Number.isSafeInteger(value) && value >= 0 ? value : null;
export const REPORT_PERIODS = Object.freeze([7, 14, 30, 90, 180, 365, 0]);
const DAY_MS = 86_400_000;
const date = (value) => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(value)
  && Number.isFinite(Date.parse(value))
  && new Date(value).toISOString().slice(0, 10) === value ? value : null;

const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

function statisticsDate(value) {
  const match = typeof value === 'string' && /^(\d{2}) ([A-Z][a-z]{2}|Sept) (\d{4})$/.exec(value);
  if (!match) return date(value);
  const [, day, month, year] = match;
  const monthNumber = months.indexOf(month === 'Sept' ? 'Sep' : month) + 1;
  return date(`${year}-${String(monthNumber).padStart(2, '0')}-${day}`);
}

const reportedStatisticsDate = (value) => statisticsDate(value) ? value : null;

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

const providerCategories = new Map(categories.map((category) => [
  category === 'endgame' ? 'ending' : category, category,
]));

const oneOf = (...choices) => (value) => choices.includes(value) ? value : null;
const codeLabel = (value) => typeof value === 'string' && /^[a-z][a-z _-]{0,31}$/i.test(value)
  && !/token|secret|password|credential|bearer|jwt/i.test(value) ? value : null;
const boolean = (value) => typeof value === 'boolean' ? value : null;
function label(value) {
  // Comparison operators occur in provider labels, including time and rating bands.
  return typeof value === 'string' && value.length <= 500
    && reviewedText(value.replace(/(?:<=?|>=?)(?=\s*[-+]?\d)/g, '=')) ? value : null;
}
const timestamp = (value) => typeof value === 'string'
  && /^\d{4}-\d{2}-\d{2}[T ](?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.\d{1,9})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)?$/.test(value)
  && date(value.slice(0, 10)) ? value : null;
const dateOrTimestamp = (value) => date(value) ?? timestamp(value);

function openingEcoRow(row, fields) {
  if (!object(row)) return null;
  const match = typeof row.eco === 'string' && /^([A-E]\d{2})(?: \((\d+)\))?$/.exec(row.eco);
  return {
    ...project(row, fields),
    eco: match ? row.eco : null,
    eco_code: match ? match[1] : null,
    sample_count: match?.[2] === undefined ? null : count(Number(match[2])),
  };
}

function project(value, schema) {
  if (typeof schema === 'function') return schema(value);
  if (Array.isArray(schema)) {
    return Array.isArray(value) ? value.map((entry) => project(entry, schema[0])) : null;
  }
  if (!object(value)) return null;
  return Object.fromEntries(Object.entries(schema).map(([field, rule]) => [
    field, project(value[field], rule),
  ]));
}

const results = {win: number, draw: number, lose: number};
const color = oneOf('white', 'black', 'White', 'Black', 'all', 'All', 'both', 'Both');
const score = {gain: number, loss: number};
const errors = [{id: label, inaccuracies: number, mistakes: number, blunders: number}];
const percentage = [{id: label, percentage: number}];
const diagnosticSchemas = {
  winrate: {wdl: [{...results, played_as: color, total: count}]},
  opening: {
    wdl_per_eco_code: [{id: label, data: [(row) => openingEcoRow(row, results)]}],
    opening_score_per_eco_code: [{id: label, data: [(row) => openingEcoRow(row, score)]}],
    opening_score_per_color: [{id: label, data: [{...score, color}]}],
    opening_score_per_eco_name: [{id: label, data: [(row) => openingEcoRow(row, {...score, name: label})]}],
  },
  advantage_capitalization: {
    lose_games: [{id: label, 'has 1.5+': number, 'has 2+': number, 'has 3+': number, 'has 4+': number}],
  },
  resourcefulness: {
    won_games: [{id: label, 'has -1.5': number, 'has -2': number, 'has -3': number, 'has -4': number}],
  },
  tactics: {
    against_same_rating: errors,
    against_opponents: errors,
    per_phase: {opening: errors, middlegame: errors, endgame: errors},
  },
  ending: {
    overall: percentage, equal: percentage, withAdvantage: percentage, withDisadvantage: percentage,
  },
  time_management: {
    outcomes: [{id: label, ...results}],
    long_thinking_outcome: [{id: label, You: number, Peers: number}],
    spent_per_move: [{label, data: [{id: label, values: [number]}]}],
  },
  winrate_per_weekday: {wdl_per_day: [{id: label, ...results}]},
};

function reportingFields(metadata) {
  const reporting = project(metadata, {days: count, game_count: count, since: date, until: date});
  if (reporting.since && reporting.until && reporting.since > reporting.until) {
    reporting.since = null;
    reporting.until = null;
  }
  return reporting;
}

export function snapshot(body, scope, source, now = new Date()) {
  if (!object(body)) throw new Error('Expected a report JSON object.');
  const blocks = Array.isArray(body.data?.blocks) ? body.data.blocks : [];
  const legacy = !Array.isArray(body.data?.blocks) && source === 'manual' && body.schema_version === 1 && object(body.metrics);
  if (source === 'manual' && !Array.isArray(body.data?.blocks) && !legacy) {
    throw new Error('Expected Aimchess data.blocks or a version 1 manual transcription.');
  }
  const scores = new Map();
  const details = {};
  for (const block of blocks) {
    if (block?.block === 'overview' && Array.isArray(block.data)) {
      for (const row of block.data) {
        const category = providerCategories.get(row?.id);
        if (category && !scores.has(category)) {
          scores.set(category, {value: row.you, peer_benchmark: row.peers});
        }
      }
    } else if (Object.hasOwn(diagnosticSchemas, block?.block) && object(block.data)) {
      const key = providerCategories.get(block.block) ?? block.block;
      details[key] ??= project(block.data, diagnosticSchemas[block.block]);
    }
  }
  const metrics = Object.fromEntries(categories.map((category) => [
    category, readMetric(legacy ? body.metrics[category] : scores.get(category), legacy),
  ]));
  const recognized = Object.values(metrics).some((metric) => metric.value !== null
    || metric.peer_benchmark !== null);
  return {
    schema_version: 1,
    captured_at: now.toISOString(),
    dataset: 'full_report',
    requested_period_mapping: scope.days === 0 ? 'all_available_games' : 'provisional',
    source,
    scope,
    reporting: reportingFields(legacy ? body.reporting ?? {} : {
      game_count: body.total_games, days: body.days, since: body.period_from, until: body.period_to,
    }),
    provider_report: legacy ? null : project(body, {
      created_at: timestamp, version: count, status: oneOf('completed'),
      service: oneOf('SERVICE_CHESSCOM'), time_class: oneOf('rapid'),
    }),
    coverage: recognized ? 'recognized_metrics'
      : Object.keys(details).length ? 'recognized_details' : 'unrecognized_or_missing_metrics',
    metrics,
    diagnostic_blocks: details,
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
              : reporting.game_count !== null ? 'game_count_observed'
              : 'insufficient_metadata',
    };
  });
}

export function trainingInventory(home, plan) {
  return {
    home: project(home, {
      daily_plan: {
        date: dateOrTimestamp, completed: boolean,
        lessons: [{type: count, count, attempted: count, completed: boolean}],
      },
      daily_plan_history: [{date: dateOrTimestamp, completed: boolean}],
      weekly_goals: {
        period_from: dateOrTimestamp, period_to: dateOrTimestamp,
        goals: [{
          type: codeLabel,
          data: {count, current_count: count, time_class: oneOf('rapid', 'blitz', 'bullet', 'classical')},
        }],
      },
    }),
    weekly_plan: project(plan, {
      periodFrom: date, periodTo: date, lastUpdatedAt: timestamp,
      status: codeLabel,
    }),
    methodology: 'unknown',
  };
}

const statisticSeries = {
  guides: [{label, value: number}], change: {value: number, unit: label}, values: [number],
};

function datedSeries(widget, period, axis) {
  const series = project(widget, statisticSeries);
  if (!series) return null;
  const {period_from, period_to} = period;
  const since = statisticsDate(period_from);
  const until = statisticsDate(period_to);
  const validBounds = (period_from == null || since !== null) && (period_to == null || until !== null);
  const reportedDates = project(axis, [reportedStatisticsDate]);
  const dates = reportedDates?.map(statisticsDate);
  const start = Date.parse(since);
  const end = Date.parse(until);
  const size = series.values?.length;
  let alignedDates = null;
  let dateAlignment = 'unverified';
  if (size && validBounds && axis !== undefined && dates?.length === size && dates.every((day, index) =>
    day && (!index || day > dates[index - 1]) && (!since || day >= since) && (!until || day <= until))) {
    alignedDates = dates;
    dateAlignment = 'provided_dates';
  } else if (size && axis === undefined && size === (end - start) / DAY_MS + 1) {
    alignedDates = Array.from({length: size}, (_, index) =>
      new Date(start + index * DAY_MS).toISOString().slice(0, 10));
    dateAlignment = 'inclusive_daily_period';
  }
  return {...series, reported_dates: reportedDates, dates: alignedDates, date_alignment: dateAlignment};
}

export function statisticsInventory(body, scope, source = 'manual', now = new Date()) {
  const period = {period_from: body?.period_from, period_to: body?.period_to};
  const reporting = reportingFields({
    since: statisticsDate(period.period_from), until: statisticsDate(period.period_to),
    days: body?.days, game_count: body?.total_games,
  });
  return {
    schema_version: 1,
    dataset: 'statistics',
    captured_at: now.toISOString(),
    source,
    scope,
    reporting,
    provider_statistics: project(body, {
      created_at: timestamp, version: count,
      period_from: reportedStatisticsDate, period_to: reportedStatisticsDate,
    }),
    statistics: Object.fromEntries([
      ['games', project(body?.widgets?.games, results)],
      ...[['rating', 'rating'], ...providerCategories].map(([id, category]) => {
        const widget = body?.widgets?.[id];
        const axis = object(widget) && Object.hasOwn(widget, 'dates') ? widget.dates : body?.dates;
        return [category, datedSeries(widget, period, axis)];
      }),
    ]),
    methodology: 'unknown',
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
    days: count(aimchess.scope.days),
    service: aimchess.scope.service === 'SERVICE_CHESSCOM' ? 'SERVICE_CHESSCOM' : null,
    time_class: aimchess.scope.time_class === 'rapid' ? 'rapid' : null,
    username: typeof aimchess.scope.username === 'string'
      && /^[a-z0-9_-]{1,32}$/i.test(aimchess.scope.username) ? aimchess.scope.username : null,
  };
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
    aimchess_scope: scope,
    aimchess_reporting: reportingFields(aimchess.reporting),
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
        aimchess: readMetric(aimchess.metrics[category], aimchess.source === 'manual'),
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
